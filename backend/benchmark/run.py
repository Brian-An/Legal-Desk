"""Run the exact-citation retrieval benchmark.

Runs every labeled question through query enhancement, hybrid search,
relevance boosting, and context assembly against the fixed corpus, without
calling an answer model. Embeddings still use the OpenAI embedding API, so
OPENAI_API_KEY must be set the first time a corpus/chunker pair is indexed.

Usage:
    python -m backend.benchmark.run [--label latest] [--k 5]
    python -m backend.benchmark.run --chunking [--label chunking]
    python -m backend.benchmark.run --retrieval [--label retrieval]

The second form compares the chunking variants in VARIANTS on the same
corpus, embedding model, questions, and context budget. The third compares
reranking and MMR settings (retrieval_variants()) on the configured chunker.
Cross-encoder models are downloaded on first use.
"""

import argparse
import json
import logging
import shlex
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from openai import APIConnectionError
from pydantic import ValidationError

from backend.benchmark.corpus import (
    DEFAULT_CACHE_DIR,
    ChunkedDocument,
    benchmark_index,
    chunk_corpus,
    index_fingerprint,
    source_file_to_document_id,
)
from backend.benchmark.dataset import (
    BENCHMARK_DIR,
    CORPUS_MANIFEST_PATH,
    QUESTIONS_PATH,
    Category,
    Corpus,
    Question,
    find_missing_quotes,
    load_corpus,
    load_questions,
    validate_labels,
    verify_corpus_files,
)
from backend.benchmark.metrics import (
    QuestionResult,
    RetrievedChunk,
    duplicated_chars,
    evaluate_question,
    provision_chunk_coverage,
    summarize,
)
from backend.benchmark.uncertainty import Interval, bootstrap_comparison
from backend.config import MINILM_RERANK_MODEL, ChunkStrategy, settings
from backend.generation.formatter import compute_response_metadata
from backend.ingestion.extract import embedding_text
from backend.retrieval.context import expand_to_section
from backend.retrieval.hybrid_search import CorpusSnapshot, get_corpus_snapshot
from backend.retrieval.pipeline import retrieve
from backend.retrieval.rerank import top_rerank_probability
from backend.retrieval.scope import resolve_scope

logger = logging.getLogger("backend.benchmark.run")

DEFAULT_RESULTS_DIR = BENCHMARK_DIR / "results"
# The context budget every variant gets, as in the API.
CONTEXT_TOKEN_LIMIT = 4000


class BenchmarkSetupError(Exception):
    pass


@dataclass(frozen=True)
class Variant:
    name: str
    description: str
    # None uses the configured strategy for each document type.
    strategy: ChunkStrategy | None
    # Send each structural hit with its section (settings.PARENT_CONTEXT).
    parent_context: bool
    # The cross-encoder that reranks candidates (settings.RERANK_MODEL), or "".
    rerank_model: str = ""
    # settings.MMR_LAMBDA; 1.0 ranks by relevance alone.
    mmr_lambda: float = 1.0


VARIANTS = (
    Variant(
        "window",
        "about 1,000-token chunks with 15% overlap, split at section boundaries",
        "window", parent_context=False,
    ),
    Variant(
        "structural",
        "rule-part chunks (subsections, opinion paragraphs, policy steps) packed to 300 tokens, no overlap",
        "structural", parent_context=False,
    ),
    Variant(
        "structural-parent",
        "the structural chunks, each sent with its section, or its lead-in and definitions when over 1,000 tokens",
        "structural", parent_context=True,
    ),
)


def _ranking(rerank_model: str, mmr_lambda: float) -> str:
    rerank = f"reranked by `{rerank_model}`" if rerank_model else "RRF order"
    return f"{rerank}, {f'MMR at lambda {mmr_lambda}' if mmr_lambda < 1.0 else 'no MMR'}"


def configured_variant() -> Variant:
    strategies = ", ".join(f"{t}: {s}" for t, s in sorted(settings.CHUNK_STRATEGIES.items()))
    return Variant(
        "configured",
        f"the configured chunker ({strategies or 'window'}; other types window), "
        f"parent context {'on' if settings.PARENT_CONTEXT else 'off'}, "
        f"{_ranking(settings.RERANK_MODEL, settings.MMR_LAMBDA)}",
        None, settings.PARENT_CONTEXT, settings.RERANK_MODEL, settings.MMR_LAMBDA,
    )


RERANK_MODELS = {
    "minilm": MINILM_RERANK_MODEL,
    "bge": "BAAI/bge-reranker-base",
}
MMR_LAMBDAS = (0.85, 0.7, 0.5)


def retrieval_variants() -> tuple[Variant, ...]:
    """Reranking and MMR settings, each on the configured chunker."""
    base = configured_variant()
    settings_grid = [
        ("rrf", "", 1.0),
        *[(f"rerank-{short}", model, 1.0) for short, model in RERANK_MODELS.items()],
        *[(f"mmr-{lam}", "", lam) for lam in MMR_LAMBDAS],
        ("rerank-minilm+mmr-0.85", RERANK_MODELS["minilm"], 0.85),
        ("rerank-minilm+mmr-0.7", RERANK_MODELS["minilm"], 0.7),
        ("rerank-bge+mmr-0.85", RERANK_MODELS["bge"], 0.85),
    ]
    return tuple(
        Variant(name, _ranking(model, lam), base.strategy, base.parent_context, model, lam)
        for name, model, lam in settings_grid
    )


@contextmanager
def _variant_settings(variant: Variant) -> Iterator[None]:
    overrides = {
        "PARENT_CONTEXT": variant.parent_context,
        "RERANK_MODEL": variant.rerank_model,
        "MMR_LAMBDA": variant.mmr_lambda,
    }
    saved = {name: getattr(settings, name) for name in overrides}
    for name, value in overrides.items():
        setattr(settings, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(settings, name, value)


def _check_inputs(corpus: Corpus, questions: tuple[Question, ...]) -> None:
    problems = verify_corpus_files(corpus) + validate_labels(corpus, questions)
    if problems:
        raise BenchmarkSetupError("\n".join(problems))


def _duplicated_tokens(passages: list[dict], snapshot: CorpusSnapshot, context_tokens: int) -> int:
    """Context tokens that repeat source text already in the context."""
    spans = []
    for passage in passages:
        for chunk_id in passage["chunk_ids"]:
            meta = snapshot.metadatas[snapshot.positions[chunk_id]]
            spans.append((meta["source_file"], meta["start_char"], meta["end_char"]))
    total, repeated = duplicated_chars(spans)
    return round(context_tokens * repeated / total) if total else 0


def _run_question(
    question: Question,
    corpus: Corpus,
    source_ids: dict[str, str],
    k: int,
    today: date,
) -> QuestionResult:
    # State and date come from the question text. An agency, if supplied,
    # represents the scope selected in the API request.
    resolution = resolve_scope(
        question.question,
        indexed_jurisdictions={doc.jurisdiction for doc in corpus.documents},
        agency=question.agency,
        today=today,
    )
    started = time.perf_counter()
    retrieval = retrieve(question.question, resolution.scopes, token_limit=CONTEXT_TOKEN_LIMIT)
    retrieval_ms = (time.perf_counter() - started) * 1000
    boosted = retrieval.ranked
    metadata = compute_response_metadata(boosted, "", retrieval.enhanced)

    # With parent context, the unit a hit puts in front of the model is its
    # section passage, so recall is scored on that.
    snapshot = get_corpus_snapshot()
    ranked = [
        RetrievedChunk(
            document_id=source_ids.get(r["metadata"].get("source_file", "")),
            text=expand_to_section(r, snapshot)["document"],
            header=r["metadata"].get("context_header", ""),
        )
        for r in boosted
    ]
    context_chunks = [
        RetrievedChunk(
            document_id=source_ids.get(s["source_file"]),
            text=s["document"],
            header=s["context_header"],
        )
        for s in retrieval.passages
    ]
    context_tokens = sum(e.context["total_tokens"] for e in retrieval.evidence)
    return evaluate_question(
        question,
        corpus,
        ranked,
        context_chunks,
        confidence=metadata["confidence_score"],
        low_confidence=metadata["LOW_CONFIDENCE"],
        k=k,
        context_tokens=context_tokens,
        duplicated_tokens=_duplicated_tokens(retrieval.passages, snapshot, context_tokens),
        retrieval_ms=retrieval_ms,
        rerank_probability=top_rerank_probability(boosted),
    )


def _run_question_with_retries(
    question: Question, corpus: Corpus, source_ids: dict[str, str], k: int, today: date,
) -> QuestionResult:
    # The SDK handles short interruptions. Give a longer outage time to clear
    # without including the failed attempts in the recorded retrieval time.
    for delay in (5, 15, 30):
        try:
            return _run_question(question, corpus, source_ids, k, today)
        except APIConnectionError:
            logger.warning("Embedding connection failed for %s. Retrying in %s seconds.", question.id, delay)
            time.sleep(delay)
    return _run_question(question, corpus, source_ids, k, today)


def _retrievable_units(chunked: list[ChunkedDocument], parent_context: bool) -> list[RetrievedChunk]:
    """What one hit can put in front of the model, for every indexed chunk."""
    if not parent_context:
        return [RetrievedChunk(item.document.id, embedding_text(c)) for item in chunked for c in item.chunks]
    snapshot = get_corpus_snapshot()
    by_file = {str(item.document.absolute_path.resolve()): item.document.id for item in chunked}
    return [
        RetrievedChunk(
            by_file[snapshot.metadatas[i]["source_file"]],
            expand_to_section(
                {"id": chunk_id, "document": snapshot.documents[i], "metadata": snapshot.metadatas[i]}, snapshot,
            )["document"],
        )
        for i, chunk_id in enumerate(snapshot.ids)
    ]


def _primary_source_type(question: Question, corpus: Corpus) -> str | None:
    """The source type of the documents a question's provisions come from."""
    if not question.provisions:
        return None
    return corpus.by_id()[question.provisions[0].document].source_type


def _checked_chunks(
    corpus: Corpus, questions: tuple[Question, ...], strategy: ChunkStrategy | None,
) -> list[ChunkedDocument]:
    _check_inputs(corpus, questions)
    chunked = chunk_corpus(corpus, strategy=strategy)
    missing = find_missing_quotes(
        questions, {item.document.id: item.normalized_text for item in chunked},
    )
    if missing:
        raise BenchmarkSetupError("\n".join(missing))
    return chunked


def run_benchmark(
    k: int = 5,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    variant: Variant | None = None,
) -> dict:
    variant = variant or configured_variant()
    corpus, questions = load_corpus(), load_questions()
    chunked = _checked_chunks(corpus, questions, variant.strategy)
    return _score_variant(corpus, questions, chunked, variant, k, cache_dir)


def _score_variant(
    corpus: Corpus,
    questions: tuple[Question, ...],
    chunked: list[ChunkedDocument],
    variant: Variant,
    k: int,
    cache_dir: Path,
) -> dict:
    source_ids = source_file_to_document_id(corpus)
    with benchmark_index(chunked, cache_dir), _variant_settings(variant):
        provision_count, split_provisions = provision_chunk_coverage(
            questions, _retrievable_units(chunked, variant.parent_context),
        )
        today = date.today()
        abstention_threshold = settings.rerank_abstention_threshold
        results = [_run_question_with_retries(q, corpus, source_ids, k, today) for q in questions]

    documents = corpus.by_id()
    source_types = {q.id: _primary_source_type(q, corpus) for q in questions}
    source_series = {q.id: documents[q.provisions[0].document].series for q in questions if q.provisions}
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "corpus": corpus.name,
        "k": k,
        "variant": asdict(variant),
        "config": {
            "chunk_strategies": (
                dict(settings.CHUNK_STRATEGIES) if variant.strategy is None else {"all": variant.strategy}
            ),
            "chunk_target_tokens": settings.CHUNK_TARGET_TOKENS,
            "chunk_overlap_fraction": settings.CHUNK_OVERLAP_FRACTION,
            "chunk_part_target_tokens": settings.CHUNK_PART_TARGET_TOKENS,
            "parent_context": variant.parent_context,
            "parent_context_max_tokens": settings.PARENT_CONTEXT_MAX_TOKENS,
            "rerank_model": variant.rerank_model,
            "rerank_candidates": settings.RERANK_CANDIDATES,
            "rerank_abstention_threshold": abstention_threshold,
            "mmr_lambda": variant.mmr_lambda,
            "context_token_limit": CONTEXT_TOKEN_LIMIT,
            "embedding_model": settings.EMBEDDING_MODEL,
            "index_fingerprint": index_fingerprint(chunked),
        },
        "corpus_stats": _corpus_stats(chunked),
        "chunker": {
            "labeled_provisions": provision_count,
            "split_provisions": split_provisions,
        },
        "summary": asdict(summarize(results)),
        "by_category": {
            category.value: asdict(summarize([r for r in results if r.category == category]))
            for category in Category
        },
        "by_source_type": {
            source_type: asdict(summarize([r for r in results if source_types[r.id] == source_type]))
            for source_type in sorted({t for t in source_types.values() if t})
        },
        "questions": [
            asdict(r) | {"source_type": source_types[r.id], "source_series": source_series.get(r.id)}
            for r in results
        ],
    }


def _corpus_stats(chunked: list[ChunkedDocument]) -> dict:
    tokens = sorted(c.token_count for item in chunked for c in item.chunks)
    return {
        "documents": len(chunked),
        "chunks": len(tokens),
        "median_chunk_tokens": tokens[len(tokens) // 2] if tokens else 0,
        "jurisdictions": sorted({item.document.jurisdiction for item in chunked}),
    }


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------

def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _num(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def _breakdown_table(name: str, k: int, rows: dict[str, dict]) -> list[str]:
    return [
        f"| {name} | Questions | Recall@{k} | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions "
        "| LOW_CONFIDENCE | Context tokens |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        *[_summary_row(key, row) for key, row in rows.items()],
    ]


def _summary_row(name: str, s: dict) -> str:
    return (
        f"| {name} | {s['questions']} | {_pct(s['recall_at_k'])} | {_pct(s['full_recall_rate'])} | "
        f"{_num(s['mrr'])} | {s['wrong_jurisdiction_hits']} | {s['wrong_version_hits']} | "
        f"{_pct(s['exception_coverage'])} | {_pct(s['low_confidence_rate'])} | {_tokens(s['mean_context_tokens'])} |"
    )


def _tokens(value: float | None) -> str:
    return "-" if value is None else f"{value:,.0f}"


def _command(label: str, mode: str | None = None, inputs: str = "") -> str:
    return f"python -m backend.benchmark.run {f'--{mode} ' if mode else ''}--label {shlex.quote(label)}{inputs}"


def _ms(value: float | None) -> str:
    return "-" if value is None else f"{value:,.0f} ms"


def _intact(run: dict) -> str:
    chunker = run["chunker"]
    return f"{chunker['labeled_provisions'] - len(chunker['split_provisions'])}/{chunker['labeled_provisions']}"


def render_report(run: dict, label: str, command: str | None = None) -> str:
    k = run["k"]
    s = run["summary"]
    cfg = run["config"]
    stats = run["corpus_stats"]
    lines = [
        f"# Exact-Citation Retrieval Benchmark: {label}",
        "",
        f"Generated {run['generated_at']} from `{command or _command(label)}`.",
        (
            f"Corpus `{run['corpus']}`: {stats['documents']} documents, {stats['chunks']} chunks "
            f"(median {stats['median_chunk_tokens']} tokens), jurisdictions {', '.join(stats['jurisdictions'])}."
        ),
        f"Chunking variant `{run['variant']['name']}`: {run['variant']['description']}.",
        (
            f"Embeddings `{cfg['embedding_model']}`, index `{cfg['index_fingerprint']}`, "
            f"context budget {cfg['context_token_limit']:,} tokens."
        ),
        "No answer model is called.",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Exact-provision recall@{k} | {_pct(s['recall_at_k'])} |",
        f"| Questions with every provision in top {k} | {_pct(s['full_recall_rate'])} |",
        f"| MRR (first exact provision, top 20) | {_num(s['mrr'])} |",
        f"| Exact provisions in context | {_pct(s['context_recall'])} |",
        f"| Wrong-jurisdiction hits in top {k} | {s['wrong_jurisdiction_hits']} ({_pct(s['wrong_jurisdiction_rate'])} of slots) |",
        f"| Wrong-version hits in top {k} | {s['wrong_version_hits']} ({_pct(s['wrong_version_rate'])} of slots) |",
        f"| Required exceptions in context | {_pct(s['exception_coverage'])} |",
        f"| Questions with every exception in context | {_pct(s['full_exception_rate'])} |",
        f"| LOW_CONFIDENCE rate (all questions) | {_pct(s['low_confidence_rate'])} |",
        (
            f"| LOW_CONFIDENCE rate (answerable / unanswerable) | {_pct(s['low_confidence_answerable'])} / "
            f"{_pct(s['low_confidence_unanswerable'])} |"
        ),
        f"| Context tokens sent to the model (mean / max) | {_tokens(s['mean_context_tokens'])} / {s['max_context_tokens']:,} |",
        f"| Context tokens repeating text already sent | {_pct(s['duplicated_token_share'])} |",
        f"| Labeled provisions intact in one retrievable unit | {_intact(run)} |",
        f"| Median retrieval time, with the query embedding request | {_ms(s['median_retrieval_ms'])} |",
        "",
        "## By Category",
        "",
        *_breakdown_table("Category", k, run["by_category"]),
        "",
        "## By Source Type",
        "",
        "Answerable questions, by the source type of their labeled provisions.",
        "",
        *_breakdown_table("Source type", k, run["by_source_type"]),
        "",
        "## Per Question",
        "",
        f"| Question | Category | Recall@{k} | First rank | Wrong jurisdiction | Wrong version | Exceptions | Confidence |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for q in run["questions"]:
        lines.append(
            f"| `{q['id']}` | {q['category']} | {_pct(q['recall_at_k'])} | {q['first_relevant_rank'] or '-'} | "
            f"{q['wrong_jurisdiction_hits']} | {q['wrong_version_hits']} | {_pct(q['exception_coverage'])} | "
            f"{q['confidence']:.2f}{' (low)' if q['low_confidence'] else ''} |"
        )

    misses = [
        q for q in run["questions"]
        if q["provisions_missed"] or q["exceptions_missed"]
        or q["wrong_jurisdiction_hits"] or q["wrong_version_hits"]
    ]
    if misses:
        lines += ["", "## Misses", ""]
        for q in misses:
            lines.append(f"### `{q['id']}`")
            lines.append("")
            lines.append(f"> {q['question']}")
            lines.append("")
            if q["provisions_missed"]:
                lines.append(f"Missed in top {k}: {'; '.join(q['provisions_missed'])}.")
            if q["exceptions_missed"]:
                lines.append(f"Exceptions missing from context: {'; '.join(q['exceptions_missed'])}.")
            lines.append("")
            lines.append("| Rank | Document | Header | Flags |")
            lines.append("| --- | --- | --- | --- |")
            for hit in q["top_k"]:
                flags = [*hit["matches"]]
                if hit["wrong_jurisdiction"]:
                    flags.append("wrong jurisdiction")
                if hit["wrong_version"]:
                    flags.append("wrong version")
                header = hit["header"].replace("|", "\\|")[:80]
                lines.append(f"| {hit['rank']} | `{hit['document']}` | {header} | {', '.join(flags) or '-'} |")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _format_interval(interval: Interval | None, fmt: Callable[[float], str]) -> str:
    if interval is None:
        return "-"
    return f"[{fmt(interval[0])}, {fmt(interval[1])}]"


def render_comparison(runs: list[dict], label: str, mode: str, command: str | None = None) -> str:
    """A side-by-side report of ``mode`` ("chunking" or "retrieval") variants run on the same inputs."""
    k = runs[0]["k"]
    names = [run["variant"]["name"] for run in runs]
    header = "| Metric | " + " | ".join(f"`{n}`" for n in names) + " |"
    rule = "| --- |" + " --- |" * len(runs)

    def row(metric: str, render) -> str:
        return f"| {metric} | " + " | ".join(render(run) for run in runs) + " |"

    def summary(key: str, fmt):
        return lambda run: fmt(run["summary"][key])

    lines = [
        f"# {mode.capitalize()} Benchmark: {label}",
        "",
        f"Generated {runs[0]['generated_at']} from `{command or _command(label, mode)}`.",
        (
            f"Every variant uses corpus `{runs[0]['corpus']}` ({runs[0]['corpus_stats']['documents']} documents), "
            f"embeddings `{runs[0]['config']['embedding_model']}`, the same {len(runs[0]['questions'])} questions, "
            f"and a {runs[0]['config']['context_token_limit']:,}-token context budget."
        ),
        "No answer model is called.",
        "",
        "## Variants",
        "",
        *[f"- `{run['variant']['name']}`: {run['variant']['description']}." for run in runs],
        "",
        "## Summary",
        "",
        header,
        rule,
        row("Chunks indexed", lambda run: f"{run['corpus_stats']['chunks']:,}"),
        row("Median chunk tokens", lambda run: str(run["corpus_stats"]["median_chunk_tokens"])),
        row(f"Exact-provision recall@{k}", summary("recall_at_k", _pct)),
        row("MRR (top 20)", summary("mrr", _num)),
        row("Exact provisions in context", summary("context_recall", _pct)),
        row("Required exceptions in context", summary("exception_coverage", _pct)),
        row(f"Wrong-jurisdiction hits in top {k}", summary("wrong_jurisdiction_hits", str)),
        row(f"Wrong-version hits in top {k}", summary("wrong_version_hits", str)),
        row("Context tokens sent (mean)", summary("mean_context_tokens", _tokens)),
        row("Context tokens sent (max)", lambda run: f"{run['summary']['max_context_tokens']:,}"),
        row("Context tokens repeating text already sent", summary("duplicated_token_share", _pct)),
        row("LOW_CONFIDENCE rate", summary("low_confidence_rate", _pct)),
        row(
            "LOW_CONFIDENCE rate (answerable / unanswerable)",
            lambda run: (
                f"{_pct(run['summary']['low_confidence_answerable'])} / "
                f"{_pct(run['summary']['low_confidence_unanswerable'])}"
            ),
        ),
        row("Labeled provisions intact in one retrievable unit", _intact),
        row("Median retrieval time", summary("median_retrieval_ms", _ms)),
    ]
    intervals = bootstrap_comparison([run["questions"] for run in runs])
    lines += [
        "",
        "## Uncertainty",
        "",
        (
            "95% percentile bootstrap intervals use 10,000 draws of answerable source series. "
            "Questions sharing a primary source series stay together, including across editions. "
            "Each draw uses the same series for every variant."
        ),
        (
            "A paired interval that excludes zero indicates a difference at the nominal 5% level "
            "for that comparison. Intervals omit run-to-run variation and use no multiple-comparison correction."
        ),
        "",
        f"| Variant | Recall@{k} 95% CI | MRR 95% CI | Recall@{k} change vs. {names[0]} (pp) | MRR change vs. {names[0]} |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, estimate in zip(names, intervals, strict=True):
        recall, mrr, recall_delta, mrr_delta = estimate
        change = (
            f"{_format_interval(recall_delta, lambda x: f'{100 * x:+.2f}')} | "
            f"{_format_interval(mrr_delta, lambda x: f'{x:+.4f}')}"
            if name != names[0] else "- | -"
        )
        lines.append(f"| `{name}` | {_format_interval(recall, _pct)} | {_format_interval(mrr, _num)} | {change} |")

    for title, key in (("By Source Type", "by_source_type"), ("By Category", "by_category")):
        groups = list(runs[0][key])
        lines += ["", f"## {title}: Recall@{k} / MRR / Exceptions / Mean Context Tokens", "", header, rule]
        for group in groups:
            lines.append(row(
                f"{group} ({runs[0][key][group]['questions']})",
                lambda run, g=group: (
                    f"{_pct(run[key][g]['recall_at_k'])} / {_num(run[key][g]['mrr'])} / "
                    f"{_pct(run[key][g]['exception_coverage'])} / {_tokens(run[key][g]['mean_context_tokens'])}"
                ),
            ))

    def outcome(q: dict) -> tuple:
        return q["recall_at_k"], q["exception_coverage"], q["first_relevant_rank"], q["low_confidence"]

    by_id = [{q["id"]: q for q in run["questions"]} for run in runs]
    differing = [q["id"] for q in runs[0]["questions"] if len({outcome(r[q["id"]]) for r in by_id}) > 1]
    lines += [
        "",
        "## Questions Where Variants Differ",
        "",
        "Recall@k / exception coverage / first rank of an exact provision, marked (low) under LOW_CONFIDENCE.",
        "",
        "| Question | Source type | " + " | ".join(f"`{n}`" for n in names) + " |",
        "| --- | --- |" + " --- |" * len(runs),
    ]
    for qid in differing:
        cells = [
            f"{_pct(r[qid]['recall_at_k'])} / {_pct(r[qid]['exception_coverage'])} / "
            f"{r[qid]['first_relevant_rank'] or '-'}{' (low)' if r[qid]['low_confidence'] else ''}"
            for r in by_id
        ]
        lines.append(f"| `{qid}` | {by_id[0][qid]['source_type'] or '-'} | " + " | ".join(cells) + " |")
    if not differing:
        lines.append("| (none) | |" + " |" * len(runs))
    lines += [
        "",
        f"Per-variant reports with the top {k} for every miss: "
        + ", ".join(f"[`{n}`]({label}-{n}.md)" for n in names) + ".",
    ]
    return "\n".join(lines).rstrip() + "\n"


def _write(results_dir: Path, name: str, run: dict, report: str) -> Path:
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / f"{name}.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    md_path = results_dir / f"{name}.md"
    md_path.write_text(report, encoding="utf-8")
    return md_path


def _display(path: Path) -> Path:
    return path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", help="name for the result files (default: latest, or the comparison's name)")
    parser.add_argument("--k", type=int, default=5, help="cutoff for recall and hit counts")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument(
        "--chunking", action="store_const", const="chunking", dest="mode", help="compare the chunking variants",
    )
    comparison.add_argument(
        "--retrieval", action="store_const", const="retrieval", dest="mode",
        help="compare reranking and MMR settings",
    )
    parser.add_argument("--corpus", type=Path, default=CORPUS_MANIFEST_PATH, help="corpus manifest to score")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_PATH, help="question set to score")
    parser.add_argument("--validate-only", action="store_true", help="check corpus files and labels without embedding")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    args = parser.parse_args(argv)
    label = args.label or args.mode or "latest"

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("backend.benchmark").setLevel(logging.INFO)

    variants = {"chunking": VARIANTS, "retrieval": retrieval_variants()}.get(args.mode, (configured_variant(),))
    chunks_by_strategy: dict[ChunkStrategy | None, list[ChunkedDocument]] = {}
    try:
        corpus, questions = load_corpus(args.corpus), load_questions(args.questions)
        strategies = (None,) if args.validate_only else dict.fromkeys(variant.strategy for variant in variants)
        for strategy in strategies:
            chunks_by_strategy[strategy] = _checked_chunks(corpus, questions, strategy)
    except (BenchmarkSetupError, OSError, ValidationError) as e:
        print(f"Benchmark inputs are invalid:\n{e}", file=sys.stderr)
        return 1
    if args.validate_only:
        print(f"Validated {len(questions)} questions against {len(corpus.documents)} documents.")
        return 0

    inputs = "".join(
        f" --{name} {shlex.quote(str(path))}"
        for name, path, default in (
            ("corpus", args.corpus, CORPUS_MANIFEST_PATH), ("questions", args.questions, QUESTIONS_PATH),
        )
        if path != default
    )
    if args.k != 5:
        inputs += f" --k {args.k}"
    command = _command(label, args.mode, inputs)

    runs = []
    for variant in variants:
        logger.info("Running variant %s", variant.name)
        run = _score_variant(
            corpus, questions, chunks_by_strategy[variant.strategy], variant, args.k, args.cache_dir,
        )
        runs.append(run)
        name = f"{label}-{variant.name}" if args.mode else label
        md_path = _write(args.results_dir, name, run, render_report(run, name, command))
        s = run["summary"]
        print(
            f"{variant.name}: recall@{args.k} {_pct(s['recall_at_k'])}, "
            f"exceptions {_pct(s['exception_coverage'])}, "
            f"wrong jurisdiction {s['wrong_jurisdiction_hits']}, wrong version {s['wrong_version_hits']}, "
            f"mean context tokens {_tokens(s['mean_context_tokens'])}, "
            f"median retrieval {_ms(s['median_retrieval_ms'])}",
            flush=True,
        )

    if args.mode:
        md_path = args.results_dir / f"{label}.md"
        md_path.write_text(render_comparison(runs, label, args.mode, command), encoding="utf-8")
    print(f"Wrote {_display(md_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
