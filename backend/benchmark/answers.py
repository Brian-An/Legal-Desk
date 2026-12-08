"""Evaluate exact citation lookups and whether answers' excerpts support their claims.

Runs against the fixed benchmark corpus through the real /chat endpoint:

1. Citation lookups. Every statute provision labeled in questions.json is
   requested by citation alone. The query embedding and the answer model
   are blocked, so a lookup that reaches either fails. A current provision
   must resolve to its labeled document, with every labeled quote in the
   returned section, and carry a publisher link. A provision on a past date
   must come back as insufficient evidence, because the corpus records no
   effective dates for superseded editions.
2. Support check calibration. The configured judge model labels each
   manually reviewed claim in answer_support.json, and its verdicts are
   scored against the reviewers'.
3. Generated answers. The reviewed set's questions go through the answer
   path with the configured answer model. Each paragraph is checked against
   the quotes it cites, and questions the corpus cannot answer must come
   back as insufficient evidence.

Usage:
    python -m backend.benchmark.answers [--label answer-support] [--skip-generation]

Parts 2 and 3 call the configured models (JUDGE_MODEL, LLM_MODEL), and the
index needs OPENAI_API_KEY for embeddings the first time it is built.
"""

import argparse
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.benchmark.corpus import benchmark_index, chunk_corpus, source_file_to_document_id
from backend.benchmark.dataset import Category, Corpus, Question, load_corpus, load_questions, squash
from backend.benchmark.run import DEFAULT_RESULTS_DIR, BenchmarkSetupError
from backend.benchmark.support import SupportSet, check_support, load_support_set, validate_support_set
from backend.config import settings
from backend.main import app
from backend.retrieval.citations import unambiguous_citation

logger = logging.getLogger(__name__)


class ModelCalled(Exception):
    """A lookup reached the query embedding or the answer model."""


@contextmanager
def _models_blocked() -> Iterator[None]:
    with (
        patch("backend.retrieval.hybrid_search.generate_embeddings", side_effect=ModelCalled("embedding")),
        patch("backend.api.routes.generate_response", side_effect=ModelCalled("answer model")),
    ):
        yield


# ---------------------------------------------------------------------------
# 1. Citation lookups
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LookupResult:
    question: str
    citation: str
    query: str
    # The labeled provision is in force on the question's date in this corpus.
    expect_text: bool
    status_code: int
    evidence_status: str | None
    resolved_citation: str | None
    document: str | None
    publisher_url: str | None
    quotes_found: bool
    # The response explains why the provision did not resolve.
    answer: str

    @property
    def passed(self) -> bool:
        if self.status_code != 200:
            return False
        if not self.expect_text:
            return self.evidence_status == "insufficient"
        return self.quotes_found and bool(self.publisher_url) and self.evidence_status == "supported"


def run_lookups(client: TestClient, corpus: Corpus, questions: tuple[Question, ...]) -> list[LookupResult]:
    docs = corpus.by_id()
    source_ids = source_file_to_document_id(corpus)
    results = []
    for question in questions:
        for label in question.labels:
            citation = unambiguous_citation(label.citation)
            if citation is None or citation.jurisdiction is None:
                continue  # Case law and manuals have no statute citation.
            if "history note" in label.citation:
                continue  # Lookups return statutory text, which ends at the history note.
            query = citation.text if question.as_of is None else f"{citation.text} as of {question.as_of.isoformat()}"
            # Superseded editions record no effective dates, so their text
            # cannot be shown to apply on a past date (see backend.benchmark.corpus).
            expect_text = docs[label.document].superseded_by is None and question.as_of is None
            with _models_blocked():
                response = client.post("/api/chat", json={"query": query})
            body = response.json() if response.status_code == 200 else {}
            sources = body.get("sources") or []
            provision = body.get("provision") or {}
            text = sources[0]["document"] if sources else ""
            results.append(LookupResult(
                question=question.id,
                citation=label.citation,
                query=query,
                expect_text=expect_text,
                status_code=response.status_code,
                evidence_status=body.get("evidence_status"),
                resolved_citation=provision.get("citation"),
                document=source_ids.get(sources[0]["source_file"]) if sources else None,
                publisher_url=provision.get("publisher_url"),
                quotes_found=bool(sources) and source_ids.get(sources[0]["source_file"]) == label.document
                and all(squash(quote) in squash(text) for quote in label.quotes),
                answer=body.get("answer", "")[:300],
            ))
    return results


# ---------------------------------------------------------------------------
# 2. Support check calibration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CalibrationResult:
    id: str
    claim: str
    labeled: bool
    judged: bool | None


def run_calibration(support: SupportSet) -> list[CalibrationResult]:
    return [
        CalibrationResult(label.id, label.claim, label.supported, check_support(label.claim, list(label.excerpts)))
        for label in support.claims
    ]


def summarize_calibration(results: list[CalibrationResult]) -> dict:
    judged = [r for r in results if r.judged is not None]
    flagged = [r for r in judged if r.judged is False]
    unsupported = [r for r in judged if r.labeled is False]
    return {
        "claims": len(results),
        "unreadable_verdicts": len(results) - len(judged),
        "accuracy": sum(r.judged == r.labeled for r in judged) / len(judged) if judged else None,
        # Of the claims reviewers marked unsupported, the share the check catches.
        "unsupported_recall": (
            sum(r.judged is False for r in unsupported) / len(unsupported) if unsupported else None
        ),
        # Of the claims the check flags, the share reviewers marked unsupported.
        "unsupported_precision": sum(r.labeled is False for r in flagged) / len(flagged) if flagged else None,
    }


# ---------------------------------------------------------------------------
# 3. Generated answers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ParagraphResult:
    text: str
    quotes: list[str]
    supported: bool | None


@dataclass(frozen=True)
class AnswerResult:
    question: str
    category: str
    answerable: bool
    status_code: int
    evidence_status: str | None
    paragraphs: list[ParagraphResult]
    notes: list[str]

    @property
    def reported_insufficient(self) -> bool:
        return self.status_code == 200 and self.evidence_status == "insufficient" and not self.paragraphs


def run_answers(client: TestClient, support: SupportSet, questions: tuple[Question, ...]) -> list[AnswerResult]:
    by_id = {q.id: q for q in questions}
    results = []
    for qid in support.questions:
        question = by_id[qid]
        response = client.post("/api/chat", json={"query": question.question})
        body = response.json() if response.status_code == 200 else {}
        paragraphs = []
        for paragraph in body.get("answer_paragraphs") or []:
            quotes = [citation["quote"] for citation in paragraph["citations"]]
            paragraphs.append(ParagraphResult(paragraph["text"], quotes, check_support(paragraph["text"], quotes)))
        results.append(AnswerResult(
            question=qid,
            category=question.category.value,
            answerable=question.category is not Category.UNANSWERABLE,
            status_code=response.status_code,
            evidence_status=body.get("evidence_status"),
            paragraphs=paragraphs,
            notes=(body.get("scope") or {}).get("notes", []),
        ))
    return results


def summarize_answers(results: list[AnswerResult]) -> dict:
    answerable = [r for r in results if r.answerable]
    unanswerable = [r for r in results if not r.answerable]
    paragraphs = [p for r in answerable for p in r.paragraphs]
    judged = [p for p in paragraphs if p.supported is not None]

    def share(items: list, predicate) -> float | None:
        return sum(1 for item in items if predicate(item)) / len(items) if items else None

    return {
        "questions": len(results),
        "errors": sum(r.status_code != 200 for r in results),
        "answered": share(answerable, lambda r: bool(r.paragraphs)),
        "fully_supported_status": share(answerable, lambda r: r.evidence_status == "supported"),
        "paragraphs": len(paragraphs),
        "unreadable_verdicts": len(paragraphs) - len(judged),
        "paragraph_support_rate": share(judged, lambda p: p.supported),
        "answers_with_every_paragraph_supported": share(
            [r for r in answerable if r.paragraphs], lambda r: all(p.supported for p in r.paragraphs),
        ),
        "unanswerable_reported_insufficient": share(unanswerable, lambda r: r.reported_insufficient),
    }


# ---------------------------------------------------------------------------
# Running and reporting
# ---------------------------------------------------------------------------


def run(skip_generation: bool = False) -> dict:
    corpus = load_corpus()
    questions = load_questions()
    support = load_support_set()
    chunked = chunk_corpus(corpus)
    problems = validate_support_set(
        support, corpus, questions, {item.document.id: item.normalized_text for item in chunked},
    )
    if problems:
        raise BenchmarkSetupError("\n".join(problems))

    with benchmark_index(chunked):
        client = TestClient(app)
        lookups = run_lookups(client, corpus, questions)
        calibration = [] if skip_generation else run_calibration(support)
        answers = [] if skip_generation else run_answers(client, support, questions)

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "corpus": corpus.name,
        "reviewed": support.reviewed,
        "models": {
            "answer": settings.LLM_MODEL,
            "answer_reasoning_effort": settings.LLM_REASONING_EFFORT,
            "judge": settings.JUDGE_MODEL,
            "judge_reasoning_effort": settings.JUDGE_REASONING_EFFORT,
            "embedding": settings.EMBEDDING_MODEL,
        },
        "lookups": {
            "summary": {
                "citations": len(lookups),
                "passed": sum(r.passed for r in lookups),
                "current": sum(r.expect_text for r in lookups),
                "current_resolved_with_quotes": sum(r.expect_text and r.passed for r in lookups),
            },
            "results": [asdict(r) | {"passed": r.passed} for r in lookups],
        },
        "calibration": {
            "summary": summarize_calibration(calibration) if calibration else None,
            "results": [asdict(r) for r in calibration],
        },
        "answers": {
            "summary": summarize_answers(answers) if answers else None,
            "results": [asdict(r) | {"reported_insufficient": r.reported_insufficient} for r in answers],
        },
    }


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _verdict(value: bool | None) -> str:
    return {True: "supported", False: "unsupported", None: "unreadable"}[value]


def render_report(run_data: dict, label: str) -> str:
    models = run_data["models"]
    lookups = run_data["lookups"]
    ls = lookups["summary"]
    lines = [
        f"# Answer Support Evaluation: {label}",
        "",
        f"Generated {run_data['generated_at']} from `python -m backend.benchmark.answers --label {label}`.",
        f"Corpus `{run_data['corpus']}`; claims reviewed {run_data['reviewed']}.",
        (
            f"Answer model `{models['answer']}` (reasoning `{models['answer_reasoning_effort']}`), "
            f"support check `{models['judge']}` (reasoning `{models['judge_reasoning_effort']}`), "
            f"embeddings `{models['embedding']}`."
        ),
        "",
        "## Citation Lookups",
        "",
        "Each labeled statute provision requested by citation alone, with the query embedding and answer model blocked.",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Citations requested | {ls['citations']} |",
        f"| Passed | {ls['passed']}/{ls['citations']} |",
        f"| Current provisions resolved with every labeled quote and a publisher link | "
        f"{ls['current_resolved_with_quotes']}/{ls['current']} |",
        "",
        "| Question | Citation | Expected | Result | Resolved as | Publisher link |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in lookups["results"]:
        expected = "text" if r["expect_text"] else "insufficient"
        result = "pass" if r["passed"] else "**fail**"
        link = f"[link]({r['publisher_url']})" if r["publisher_url"] else "-"
        lines.append(
            f"| `{r['question']}` | {r['citation']} | {expected} | {result} | {r['resolved_citation'] or '-'} | {link} |"
        )
    failures = [r for r in lookups["results"] if not r["passed"]]
    if failures:
        lines += ["", "Failed lookups:", ""]
        for r in failures:
            lines.append(f"- `{r['question']}` {r['citation']} (`{r['query']}`): {r['answer'] or r['status_code']}")

    calibration = run_data["calibration"]
    if calibration["summary"]:
        cs = calibration["summary"]
        lines += [
            "",
            "## Support Check Calibration",
            "",
            "The support check against the manually reviewed claims in `answer_support.json`.",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Reviewed claims | {cs['claims']} |",
            f"| Agreement with reviewers | {_pct(cs['accuracy'])} |",
            f"| Unsupported claims caught (recall) | {_pct(cs['unsupported_recall'])} |",
            f"| Flags that reviewers agree with (precision) | {_pct(cs['unsupported_precision'])} |",
            f"| Unreadable verdicts | {cs['unreadable_verdicts']} |",
        ]
        disagreements = [r for r in calibration["results"] if r["judged"] != r["labeled"]]
        if disagreements:
            lines += ["", "| Claim | Reviewed | Check |", "| --- | --- | --- |"]
            for r in disagreements:
                lines.append(f"| `{r['id']}` | {_verdict(r['labeled'])} | {_verdict(r['judged'])} |")

    answers = run_data["answers"]
    if answers["summary"]:
        s = answers["summary"]
        lines += [
            "",
            "## Generated Answers",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Questions (errors) | {s['questions']} ({s['errors']}) |",
            f"| Answerable questions answered | {_pct(s['answered'])} |",
            f"| Answerable questions marked fully supported | {_pct(s['fully_supported_status'])} |",
            f"| Paragraphs whose cited excerpts support them | {_pct(s['paragraph_support_rate'])} of {s['paragraphs']} |",
            f"| Answers with every paragraph supported | {_pct(s['answers_with_every_paragraph_supported'])} |",
            f"| Unanswerable questions reported as insufficient evidence | {_pct(s['unanswerable_reported_insufficient'])} |",
            "",
            "| Question | Category | Evidence status | Paragraphs supported |",
            "| --- | --- | --- | --- |",
        ]
        for r in answers["results"]:
            paragraphs = r["paragraphs"]
            supported = sum(p["supported"] is True for p in paragraphs)
            lines.append(
                f"| `{r['question']}` | {r['category']} | {r['evidence_status'] or r['status_code']} | "
                f"{supported}/{len(paragraphs)} |"
            )
        unsupported = [(r, p) for r in answers["results"] for p in r["paragraphs"] if p["supported"] is not True]
        if unsupported:
            lines += ["", "### Paragraphs the check did not find supported", ""]
            for r, p in unsupported:
                lines.append(f"- `{r['question']}` ({_verdict(p['supported'])}): {p['text']}")
                for quote in p["quotes"]:
                    lines.append(f"  - Cited: \"{' '.join(quote.split())[:300]}\"")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", default="answer-support")
    parser.add_argument("--skip-generation", action="store_true", help="run only the citation lookups")
    args = parser.parse_args()
    # backend.main configures INFO logging for the server.
    logging.getLogger().setLevel(logging.WARNING)

    try:
        run_data = run(skip_generation=args.skip_generation)
    except BenchmarkSetupError as e:
        print(f"Benchmark setup is invalid:\n{e}", file=sys.stderr)
        return 1

    DEFAULT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (DEFAULT_RESULTS_DIR / f"{args.label}.json").write_text(json.dumps(run_data, indent=2) + "\n", encoding="utf-8")
    (DEFAULT_RESULTS_DIR / f"{args.label}.md").write_text(render_report(run_data, args.label), encoding="utf-8")
    print(f"Wrote {DEFAULT_RESULTS_DIR / args.label}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
