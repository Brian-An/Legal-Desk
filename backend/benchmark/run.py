"""Run the exact-citation retrieval benchmark.

Runs every labeled question through query enhancement, hybrid search,
relevance boosting, and context assembly against the fixed corpus, without
calling an answer model. Embeddings still use the OpenAI embedding API, so
OPENAI_API_KEY must be set the first time a corpus/chunker pair is indexed.

Usage:
    python -m backend.benchmark.run [--label latest] [--k 5]
    python -m backend.benchmark.run --chunking [--label chunking]

The second form compares the chunking variants in VARIANTS on the same
corpus, embedding model, questions, and context budget.
"""

import argparse
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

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
from backend.config import ChunkStrategy, settings
from backend.generation.formatter import compute_response_metadata
from backend.ingestion.extract import embedding_text
from backend.retrieval.context import expand_to_section
from backend.retrieval.hybrid_search import CorpusSnapshot, get_corpus_snapshot
from backend.retrieval.pipeline import retrieve
from backend.retrieval.scope import resolve_scope

logger = logging.getLogger(__name__)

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


def configured_variant() -> Variant:
    strategies = ", ".join(f"{t}: {s}" for t, s in sorted(settings.CHUNK_STRATEGIES.items()))
    return Variant(
        "configured",
        f"the configured chunker ({strategies or 'window'}; other types window), "
        f"parent context {'on' if settings.PARENT_CONTEXT else 'off'}",
        None, settings.PARENT_CONTEXT,
    )


@contextmanager
def _parent_context(enabled: bool) -> Iterator[None]:
    saved = settings.PARENT_CONTEXT
    settings.PARENT_CONTEXT = enabled
    try:
        yield
    finally:
        settings.PARENT_CONTEXT = saved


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
    # Scope comes from the question text, as in the API; the resolver is
    # tested to agree with each question's jurisdiction and as_of labels.
    resolution = resolve_scope(
        question.question,
        indexed_jurisdictions={doc.jurisdiction for doc in corpus.documents},
        today=today,
    )
    retrieval = retrieve(question.question, resolution.scopes, token_limit=CONTEXT_TOKEN_LIMIT)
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
    )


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


def run_benchmark(
    k: int = 5,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    variant: Variant | None = None,
) -> dict:
    variant = variant or configured_variant()
    corpus = load_corpus()
    questions = load_questions()
    _check_inputs(corpus, questions)

    chunked = chunk_corpus(corpus, strategy=variant.strategy)
    missing = find_missing_quotes(
        questions, {item.document.id: item.normalized_text for item in chunked},
    )
    if missing:
        raise BenchmarkSetupError("\n".join(missing))

    source_ids = source_file_to_document_id(corpus)
    with benchmark_index(chunked, cache_dir), _parent_context(variant.parent_context):
        provision_count, split_provisions = provision_chunk_coverage(
            questions, _retrievable_units(chunked, variant.parent_context),
        )
        today = date.today()
        results = [_run_question(q, corpus, source_ids, k, today) for q in questions]

    source_types = {q.id: _primary_source_type(q, corpus) for q in questions}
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
        "questions": [asdict(r) | {"source_type": source_types[r.id]} for r in results],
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


def _command(label: str, chunking: bool) -> str:
    return f"python -m backend.benchmark.run {'--chunking ' if chunking else ''}--label {label}"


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
        f"Generated {run['generated_at']} from `{command or _command(label, chunking=False)}`.",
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
        f"| Wrong-jurisdiction hits in top {k} | {s['wrong_jurisdiction_hits']} ({_pct(s['wrong_jurisdiction_rate'])} of slots) |",
        f"| Wrong-version hits in top {k} | {s['wrong_version_hits']} ({_pct(s['wrong_version_rate'])} of slots) |",
        f"| Required exceptions in context | {_pct(s['exception_coverage'])} |",
        f"| Questions with every exception in context | {_pct(s['full_exception_rate'])} |",
        f"| LOW_CONFIDENCE rate (all questions) | {_pct(s['low_confidence_rate'])} |",
        f"| Context tokens sent to the model (mean / max) | {_tokens(s['mean_context_tokens'])} / {s['max_context_tokens']:,} |",
        f"| Context tokens repeating text already sent | {_pct(s['duplicated_token_share'])} |",
        f"| Labeled provisions intact in one retrievable unit | {_intact(run)} |",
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


def render_comparison(runs: list[dict], label: str) -> str:
    """A side-by-side report of chunking variants run on the same inputs."""
    k = runs[0]["k"]
    names = [run["variant"]["name"] for run in runs]
    header = "| Metric | " + " | ".join(f"`{n}`" for n in names) + " |"
    rule = "| --- |" + " --- |" * len(runs)

    def row(metric: str, render) -> str:
        return f"| {metric} | " + " | ".join(render(run) for run in runs) + " |"

    def summary(key: str, fmt):
        return lambda run: fmt(run["summary"][key])

    lines = [
        f"# Chunking Benchmark: {label}",
        "",
        f"Generated {runs[0]['generated_at']} from `{_command(label, chunking=True)}`.",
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
        row("Required exceptions in context", summary("exception_coverage", _pct)),
        row(f"Wrong-jurisdiction hits in top {k}", summary("wrong_jurisdiction_hits", str)),
        row(f"Wrong-version hits in top {k}", summary("wrong_version_hits", str)),
        row("Context tokens sent (mean)", summary("mean_context_tokens", _tokens)),
        row("Context tokens sent (max)", lambda run: f"{run['summary']['max_context_tokens']:,}"),
        row("Context tokens repeating text already sent", summary("duplicated_token_share", _pct)),
        row("LOW_CONFIDENCE rate", summary("low_confidence_rate", _pct)),
        row("Labeled provisions intact in one retrievable unit", _intact),
    ]
    for title, key in (("By Source Type", "by_source_type"), ("By Category", "by_category")):
        groups = list(runs[0][key])
        lines += ["", f"## {title}: Recall@{k} / Exceptions / Mean Context Tokens", "", header, rule]
        for group in groups:
            lines.append(row(
                f"{group} ({runs[0][key][group]['questions']})",
                lambda run, g=group: (
                    f"{_pct(run[key][g]['recall_at_k'])} / {_pct(run[key][g]['exception_coverage'])} / "
                    f"{_tokens(run[key][g]['mean_context_tokens'])}"
                ),
            ))

    by_id = [{q["id"]: q for q in run["questions"]} for run in runs]
    differing = [
        q["id"] for q in runs[0]["questions"]
        if len({(r[q["id"]]["recall_at_k"], r[q["id"]]["exception_coverage"]) for r in by_id}) > 1
    ]
    lines += [
        "",
        "## Questions Where Variants Differ",
        "",
        "Recall@k / exception coverage / first rank of an exact provision.",
        "",
        "| Question | Source type | " + " | ".join(f"`{n}`" for n in names) + " |",
        "| --- | --- |" + " --- |" * len(runs),
    ]
    for qid in differing:
        cells = [
            f"{_pct(r[qid]['recall_at_k'])} / {_pct(r[qid]['exception_coverage'])} / "
            f"{r[qid]['first_relevant_rank'] or '-'}"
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
    parser.add_argument("--label", help="name for the result files (default: latest, or chunking with --chunking)")
    parser.add_argument("--k", type=int, default=5, help="cutoff for recall and hit counts")
    parser.add_argument("--chunking", action="store_true", help="compare the chunking variants")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    args = parser.parse_args(argv)
    label = args.label or ("chunking" if args.chunking else "latest")

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("backend.benchmark").setLevel(logging.INFO)

    variants = VARIANTS if args.chunking else (configured_variant(),)
    runs = []
    try:
        for variant in variants:
            logger.info(f"Running variant {variant.name}")
            runs.append(run_benchmark(k=args.k, cache_dir=args.cache_dir, variant=variant))
    except BenchmarkSetupError as e:
        print(f"Benchmark inputs are invalid:\n{e}", file=sys.stderr)
        return 1

    for run in runs:
        s = run["summary"]
        print(
            f"{run['variant']['name']}: recall@{args.k} {_pct(s['recall_at_k'])}, "
            f"exceptions {_pct(s['exception_coverage'])}, "
            f"wrong jurisdiction {s['wrong_jurisdiction_hits']}, wrong version {s['wrong_version_hits']}, "
            f"mean context tokens {_tokens(s['mean_context_tokens'])}"
        )

    if args.chunking:
        command = _command(label, chunking=True)
        for run in runs:
            name = f"{label}-{run['variant']['name']}"
            _write(args.results_dir, name, run, render_report(run, name, command))
        md_path = args.results_dir / f"{label}.md"
        md_path.write_text(render_comparison(runs, label), encoding="utf-8")
    else:
        md_path = _write(args.results_dir, label, runs[0], render_report(runs[0], label))
    print(f"Wrote {_display(md_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
