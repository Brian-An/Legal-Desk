"""Run the exact-citation retrieval benchmark.

Runs every labeled question through query enhancement, hybrid search,
relevance boosting, and context assembly against the fixed corpus, without
calling an answer model. Embeddings still use the OpenAI embedding API, so
OPENAI_API_KEY must be set the first time a corpus/chunker pair is indexed.

Usage:
    python -m backend.benchmark.run [--label baseline] [--k 5]
"""

import argparse
import json
import logging
import sys
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path

from backend.benchmark.corpus import (
    DEFAULT_CACHE_DIR,
    ChunkedDocument,
    benchmark_index,
    chunk_corpus,
    embedding_text,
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
    evaluate_question,
    provision_chunk_coverage,
    summarize,
)
from backend.config import settings
from backend.generation.formatter import compute_response_metadata
from backend.retrieval.pipeline import retrieve
from backend.retrieval.scope import resolve_scope

logger = logging.getLogger(__name__)

DEFAULT_RESULTS_DIR = BENCHMARK_DIR / "results"


class BenchmarkSetupError(Exception):
    pass


def _check_inputs(corpus: Corpus, questions: tuple[Question, ...]) -> None:
    problems = verify_corpus_files(corpus) + validate_labels(corpus, questions)
    if problems:
        raise BenchmarkSetupError("\n".join(problems))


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
    retrieval = retrieve(question.question, resolution.scopes)
    boosted = retrieval.ranked
    metadata = compute_response_metadata(boosted, "", retrieval.enhanced)

    ranked = [
        RetrievedChunk(
            document_id=source_ids.get(r["metadata"].get("source_file", "")),
            text=r["document"],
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
    return evaluate_question(
        question,
        corpus,
        ranked,
        context_chunks,
        confidence=metadata["confidence_score"],
        low_confidence=metadata["LOW_CONFIDENCE"],
        k=k,
    )


def run_benchmark(
    k: int = 5,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> dict:
    corpus = load_corpus()
    questions = load_questions()
    _check_inputs(corpus, questions)

    chunked = chunk_corpus(corpus)
    missing = find_missing_quotes(
        questions, {item.document.id: item.normalized_text for item in chunked},
    )
    if missing:
        raise BenchmarkSetupError("\n".join(missing))

    all_chunks = [
        RetrievedChunk(item.document.id, embedding_text(c))
        for item in chunked for c in item.chunks
    ]
    provision_count, split_provisions = provision_chunk_coverage(questions, all_chunks)

    source_ids = source_file_to_document_id(corpus)
    with benchmark_index(chunked, cache_dir):
        today = date.today()
        results = [_run_question(q, corpus, source_ids, k, today) for q in questions]

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "corpus": corpus.name,
        "k": k,
        "config": {
            "chunk_target_tokens": settings.CHUNK_TARGET_TOKENS,
            "chunk_overlap_fraction": settings.CHUNK_OVERLAP_FRACTION,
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
        "questions": [asdict(r) for r in results],
    }


def _corpus_stats(chunked: list[ChunkedDocument]) -> dict:
    return {
        "documents": len(chunked),
        "chunks": sum(len(item.chunks) for item in chunked),
        "jurisdictions": sorted({item.document.jurisdiction for item in chunked}),
    }


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------

def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _num(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def _summary_row(name: str, s: dict) -> str:
    return (
        f"| {name} | {s['questions']} | {_pct(s['recall_at_k'])} | {_pct(s['full_recall_rate'])} | "
        f"{_num(s['mrr'])} | {s['wrong_jurisdiction_hits']} | {s['wrong_version_hits']} | "
        f"{_pct(s['exception_coverage'])} | {_pct(s['low_confidence_rate'])} |"
    )


def render_report(run: dict, label: str) -> str:
    k = run["k"]
    s = run["summary"]
    cfg = run["config"]
    stats = run["corpus_stats"]
    intact = run["chunker"]["labeled_provisions"] - len(run["chunker"]["split_provisions"])
    lines = [
        f"# Exact-Citation Retrieval Benchmark: {label}",
        "",
        f"Generated {run['generated_at']} from `python -m backend.benchmark.run --label {label}`.",
        (
            f"Corpus `{run['corpus']}`: {stats['documents']} documents, {stats['chunks']} chunks, "
            f"jurisdictions {', '.join(stats['jurisdictions'])}."
        ),
        (
            f"Chunker target {cfg['chunk_target_tokens']} tokens with {cfg['chunk_overlap_fraction']:.0%} overlap, "
            f"embeddings `{cfg['embedding_model']}`, index `{cfg['index_fingerprint']}`."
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
        f"| Labeled provisions intact in some chunk | {intact}/{run['chunker']['labeled_provisions']} |",
        "",
        "## By Category",
        "",
        f"| Category | Questions | Recall@{k} | All found | MRR | Wrong jurisdiction | Wrong version | Exceptions | LOW_CONFIDENCE |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        *[_summary_row(name, cat) for name, cat in run["by_category"].items()],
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", default="latest", help="name for the result files")
    parser.add_argument("--k", type=int, default=5, help="cutoff for recall and hit counts")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("backend.benchmark").setLevel(logging.INFO)

    try:
        run = run_benchmark(k=args.k, cache_dir=args.cache_dir)
    except BenchmarkSetupError as e:
        print(f"Benchmark inputs are invalid:\n{e}", file=sys.stderr)
        return 1

    args.results_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.results_dir / f"{args.label}.json"
    md_path = args.results_dir / f"{args.label}.md"
    json_path.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_report(run, args.label), encoding="utf-8")

    s = run["summary"]
    print(f"Exact-provision recall@{args.k}: {_pct(s['recall_at_k'])}")
    print(f"Wrong-jurisdiction hits: {s['wrong_jurisdiction_hits']}, wrong-version hits: {s['wrong_version_hits']}")
    print(f"Required exceptions in context: {_pct(s['exception_coverage'])}")
    print(f"Wrote {md_path.relative_to(Path.cwd()) if md_path.is_relative_to(Path.cwd()) else md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
