"""Corpus manifest and labeled questions for the exact-citation benchmark.

The corpus manifest pins every document by SHA-256 and records its
jurisdiction, edition, and which later edition supersedes it. Questions
name the exact document each required provision must be retrieved from and
verbatim quotes that locate the pinpoint, so a chunk on the right topic but
from the wrong state or edition never counts.

Which edition a question expects is a reviewed label, not something derived
from publication or fetch dates (see ``backend.sources.models``).
"""

import re
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)

from backend.retrieval.scope import state_code
from backend.sources.models import (
    Collection,
    JurisdictionCode,
    Sha256Hex,
    Slug,
    make_provision_id,
)
from backend.sources.registry import hash_file

BENCHMARK_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARK_DIR.parents[1]
CORPUS_MANIFEST_PATH = BENCHMARK_DIR / "corpus.json"
QUESTIONS_PATH = BENCHMARK_DIR / "questions.json"

# Like the registry's Slug, but allowing dots for section numbers, e.g. "mn-stat-169a.20-2026".
DocumentId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")]

# PDF extraction drops or keeps spaces inconsistently (two-column statute
# pages, tightly kerned Iowa Code pages), so quotes are compared with all
# whitespace removed and typographic punctuation folded to ASCII.
_PUNCTUATION_FOLD = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "−": "-", "–": "-", "—": "-", "­": "",
})
_WHITESPACE = re.compile(r"\s+")


def squash(text: str) -> str:
    """Fold text to the whitespace-free, lowercase form used for quote matching."""
    return _WHITESPACE.sub("", text.translate(_PUNCTUATION_FOLD)).lower()


class Category(StrEnum):
    EXACT_LOOKUP = "exact_lookup"
    CONCEPTUAL = "conceptual"
    CROSS_STATE = "cross_state"
    AMENDED = "amended"
    EXCEPTION = "exception"
    UNANSWERABLE = "unanswerable"


class _Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------------------------------------------------------------------------
# Corpus manifest
# ---------------------------------------------------------------------------


class CorpusDocument(_Contract):
    id: DocumentId
    # Relative to the repository root.
    path: str
    sha256: Sha256Hex
    source_type: Literal["statute", "rule", "case_law", "policy", "training"]
    jurisdiction: JurisdictionCode
    agency: Slug | None = None
    effective_start: date | None = None
    effective_end: date | None = None
    # Documents in one series are editions of the same text.
    series: DocumentId
    edition: str = Field(min_length=1)
    # When the publisher states it; None otherwise.
    publication_date: date | None = None
    # The later edition in this corpus that replaces this one, if any.
    superseded_by: DocumentId | None = None
    source_url: HttpUrl | None = None
    retrieved_at: date | None = None

    @property
    def absolute_path(self) -> Path:
        return REPO_ROOT / self.path


class Corpus(_Contract):
    name: str
    documents: tuple[CorpusDocument, ...]

    @model_validator(mode="after")
    def _check_documents(self) -> Self:
        docs = {d.id: d for d in self.documents}
        if len(docs) != len(self.documents):
            raise ValueError("duplicate document ids")
        for doc in self.documents:
            if doc.superseded_by is None:
                continue
            successor = docs.get(doc.superseded_by)
            if successor is None or successor.series != doc.series:
                raise ValueError(f"{doc.id} is superseded by {doc.superseded_by!r}, not an edition in its series")
        return self

    def by_id(self) -> dict[str, CorpusDocument]:
        return {doc.id: doc for doc in self.documents}


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class ProvisionLabel(_Contract):
    # As an officer would cite it, e.g. "Wis. Stat. § 346.63(1)".
    citation: str = Field(min_length=1)
    # The stable ID from the provision contract, e.g. "us-wi:statutes:346.63".
    provision_id: str
    # The subsection or paragraph within the provision, e.g. "(1)(a)" or "¶29".
    pinpoint: str | None = None
    document: DocumentId
    # Verbatim fragments of the pinpoint passage; one chunk must contain them all.
    quotes: tuple[Annotated[str, StringConstraints(min_length=1)], ...] = Field(min_length=1)


class Question(_Contract):
    id: DocumentId
    category: Category
    question: str = Field(min_length=1)
    jurisdiction: JurisdictionCode | None = None
    # The agency selected in the request for a publicly available local policy.
    agency: Slug | None = None
    # Set when the question asks about the law on a past date.
    as_of: date | None = None
    provisions: tuple[ProvisionLabel, ...] = ()
    # Exceptions and defenses the retrieval context must include.
    exceptions: tuple[ProvisionLabel, ...] = ()
    notes: str = ""

    @model_validator(mode="after")
    def _check_shape(self) -> Self:
        if self.category is Category.UNANSWERABLE:
            if self.provisions or self.exceptions:
                raise ValueError(f"{self.id}: unanswerable questions take no provisions")
        elif not self.provisions:
            raise ValueError(f"{self.id}: answerable questions need at least one provision")
        if self.category is Category.EXCEPTION and not self.exceptions:
            raise ValueError(f"{self.id}: exception questions need at least one exception")
        return self

    @property
    def labels(self) -> tuple[ProvisionLabel, ...]:
        return self.provisions + self.exceptions

    def expected_editions(self, corpus: Corpus) -> dict[str, set[str]]:
        """The acceptable document ids per series for this question.

        A series the labels cite accepts exactly the cited editions. Any
        other series accepts its current edition, the one nothing supersedes.
        """
        docs = corpus.by_id()
        expected: dict[str, set[str]] = {}
        for doc in corpus.documents:
            if doc.superseded_by is None:
                expected.setdefault(doc.series, set()).add(doc.id)
        cited: dict[str, set[str]] = {}
        for label in self.labels:
            cited.setdefault(docs[label.document].series, set()).add(label.document)
        expected.update(cited)
        return expected


class QuestionSet(_Contract):
    questions: tuple[Question, ...]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        ids = [q.id for q in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate question ids")
        return self


def load_corpus(path: Path = CORPUS_MANIFEST_PATH) -> Corpus:
    return Corpus.model_validate_json(path.read_bytes())


def load_questions(path: Path = QUESTIONS_PATH) -> tuple[Question, ...]:
    return QuestionSet.model_validate_json(path.read_bytes()).questions


# ---------------------------------------------------------------------------
# Validation against the corpus
# ---------------------------------------------------------------------------


def verify_corpus_files(corpus: Corpus) -> list[str]:
    """Return a problem description for each missing or changed corpus file."""
    problems: list[str] = []
    for doc in corpus.documents:
        if not doc.absolute_path.is_file():
            problems.append(f"{doc.id}: missing file {doc.path}")
        elif hash_file(doc.absolute_path) != doc.sha256:
            problems.append(f"{doc.id}: {doc.path} does not match its pinned SHA-256")
    return problems


def _provision_id_problem(label: ProvisionLabel, doc: CorpusDocument) -> str | None:
    jurisdiction, _, rest = label.provision_id.partition(":")
    collection, _, designation = rest.partition(":")
    if jurisdiction != doc.jurisdiction:
        return f"provision_id {label.provision_id!r} is not in {doc.jurisdiction}"
    try:
        expected = make_provision_id(jurisdiction, Collection(collection), designation)
    except ValueError as e:
        return f"provision_id {label.provision_id!r} is invalid: {e}"
    if expected != label.provision_id:
        return f"provision_id {label.provision_id!r} should be {expected!r}"
    return None


def validate_labels(corpus: Corpus, questions: tuple[Question, ...]) -> list[str]:
    """Check labels against the corpus manifest.

    Quote presence is checked separately, against parsed document text, by
    :func:`find_missing_quotes`.
    """
    problems: list[str] = []
    docs = corpus.by_id()
    jurisdictions = {d.jurisdiction for d in corpus.documents}

    for q in questions:
        cited_series: dict[str, set[str]] = {}
        for label in q.labels:
            doc = docs.get(label.document)
            if doc is None:
                problems.append(f"{q.id}: {label.citation} names unknown document {label.document!r}")
                continue
            cited_series.setdefault(doc.series, set()).add(doc.id)
            if q.jurisdiction and doc.jurisdiction not in (q.jurisdiction, state_code(q.jurisdiction)):
                problems.append(f"{q.id}: {label.citation} is in {doc.jurisdiction}, question expects {q.jurisdiction}")
            if doc.agency is not None and q.agency != doc.agency:
                problems.append(f"{q.id}: {label.citation} is scoped to agency {doc.agency!r}")
            if q.as_of is None and doc.superseded_by is not None:
                problems.append(f"{q.id}: {label.citation} cites superseded {doc.id} without an as_of date")
            if problem := _provision_id_problem(label, doc):
                problems.append(f"{q.id}: {problem}")

        for series, editions in cited_series.items():
            if len(editions) > 1:
                problems.append(f"{q.id}: cites several editions of {series}: {sorted(editions)}")

        # Unanswerable questions may name a jurisdiction the corpus lacks.
        if q.jurisdiction and q.category is not Category.UNANSWERABLE and q.jurisdiction not in jurisdictions:
            problems.append(f"{q.id}: jurisdiction {q.jurisdiction} has no corpus documents")

    missing = set(Category) - {q.category for q in questions}
    if missing:
        problems.append(f"questions: no coverage for {sorted(missing)}")
    return problems


def find_missing_quotes(
    questions: tuple[Question, ...],
    document_texts: dict[str, str],
) -> list[str]:
    """Return each labeled quote that does not occur in its document's text."""
    squashed = {doc_id: squash(text) for doc_id, text in document_texts.items()}
    problems: list[str] = []
    for q in questions:
        for label in q.labels:
            text = squashed.get(label.document, "")
            for quote in label.quotes:
                if squash(quote) not in text:
                    problems.append(f"{q.id}: quote for {label.citation} not in {label.document}: {quote!r}")
    return problems
