"""Scoring for the exact-citation benchmark.

A retrieved chunk satisfies a labeled provision only when it comes from the
exact document the label names (which fixes jurisdiction and edition) and
contains every quote of the pinpoint passage. These functions are pure so
they can be tested without a vector store or API key.
"""

import statistics
from dataclasses import dataclass, field

from backend.benchmark.dataset import Category, Corpus, ProvisionLabel, Question, squash
from backend.retrieval.scope import state_code


@dataclass(frozen=True)
class RetrievedChunk:
    """The parts of a retrieved or context chunk the benchmark scores."""
    document_id: str | None  # CorpusDocument.id, None if the source is unknown
    text: str
    header: str = ""

    @property
    def squashed(self) -> str:
        return squash(self.text)


def provision_matches(chunk: RetrievedChunk, provision: ProvisionLabel) -> bool:
    if chunk.document_id != provision.document:
        return False
    text = chunk.squashed
    return all(squash(quote) in text for quote in provision.quotes)


def first_match_rank(chunks: list[RetrievedChunk], provision: ProvisionLabel) -> int | None:
    """1-indexed rank of the first chunk that satisfies the provision."""
    for rank, chunk in enumerate(chunks, start=1):
        if provision_matches(chunk, provision):
            return rank
    return None


def is_wrong_jurisdiction(chunk: RetrievedChunk, question: Question, corpus: Corpus) -> bool:
    if question.jurisdiction is None or chunk.document_id is None:
        return False
    jurisdiction = corpus.by_id()[chunk.document_id].jurisdiction
    question_state = state_code(question.jurisdiction)
    return jurisdiction not in (question.jurisdiction, question_state)


def is_wrong_version(chunk: RetrievedChunk, question: Question, corpus: Corpus) -> bool:
    """Whether the chunk comes from an edition the question does not expect.

    A chunk from the wrong jurisdiction counts only as a jurisdiction miss, so
    each retrieved chunk is attributed to at most one failure mode.
    """
    if chunk.document_id is None or is_wrong_jurisdiction(chunk, question, corpus):
        return False
    doc = corpus.by_id()[chunk.document_id]
    return doc.id not in question.expected_editions(corpus)[doc.series]


@dataclass
class QuestionResult:
    id: str
    category: Category
    question: str
    k: int
    # Fraction of required provisions found in the top k; None for unanswerable.
    recall_at_k: float | None
    provisions_found: list[str]
    provisions_missed: list[str]
    first_relevant_rank: int | None  # within the full ranking, any provision
    # Fraction of required provisions in the context window; None for unanswerable.
    context_recall: float | None
    wrong_jurisdiction_hits: int
    wrong_version_hits: int
    # Fraction of required exceptions present in the context window.
    exception_coverage: float | None
    exceptions_missed: list[str]
    confidence: float
    low_confidence: bool
    # Tokens of context sent to the answer model, and how many of them
    # repeat source text already in the context (overlapping chunks).
    context_tokens: int = 0
    duplicated_tokens: int = 0
    # Wall time of retrieval, including the query embedding request.
    retrieval_ms: float = 0.0
    top_k: list[dict] = field(default_factory=list)
    rerank_probability: float | None = None


def evaluate_question(
    question: Question,
    corpus: Corpus,
    ranked: list[RetrievedChunk],
    context: list[RetrievedChunk],
    confidence: float,
    low_confidence: bool,
    k: int = 5,
    context_tokens: int = 0,
    duplicated_tokens: int = 0,
    retrieval_ms: float = 0.0,
    rerank_probability: float | None = None,
) -> QuestionResult:
    top_k = ranked[:k]

    found: list[str] = []
    missed: list[str] = []
    ranks: list[int] = []
    for provision in question.provisions:
        if any(provision_matches(c, provision) for c in top_k):
            found.append(provision.citation)
        else:
            missed.append(provision.citation)
        rank = first_match_rank(ranked, provision)
        if rank is not None:
            ranks.append(rank)

    recall = len(found) / len(question.provisions) if question.provisions else None
    in_context = sum(any(provision_matches(c, p) for c in context) for p in question.provisions)
    context_recall = in_context / len(question.provisions) if question.provisions else None

    exceptions_missed = [
        e.citation for e in question.exceptions
        if not any(provision_matches(c, e) for c in context)
    ]
    exception_coverage = (
        1 - len(exceptions_missed) / len(question.exceptions)
        if question.exceptions else None
    )

    return QuestionResult(
        id=question.id,
        category=question.category,
        question=question.question,
        k=k,
        recall_at_k=recall,
        provisions_found=found,
        provisions_missed=missed,
        first_relevant_rank=min(ranks) if ranks else None,
        context_recall=context_recall,
        wrong_jurisdiction_hits=sum(is_wrong_jurisdiction(c, question, corpus) for c in top_k),
        wrong_version_hits=sum(is_wrong_version(c, question, corpus) for c in top_k),
        exception_coverage=exception_coverage,
        exceptions_missed=exceptions_missed,
        confidence=confidence,
        low_confidence=low_confidence,
        context_tokens=context_tokens,
        duplicated_tokens=duplicated_tokens,
        retrieval_ms=retrieval_ms,
        rerank_probability=rerank_probability,
        top_k=[
            {
                "rank": rank,
                "document": c.document_id,
                "header": c.header,
                "matches": [p.citation for p in question.provisions if provision_matches(c, p)],
                "wrong_jurisdiction": is_wrong_jurisdiction(c, question, corpus),
                "wrong_version": is_wrong_version(c, question, corpus),
            }
            for rank, c in enumerate(top_k, start=1)
        ],
    )


def _mean(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


@dataclass
class Summary:
    questions: int
    recall_at_k: float | None  # mean over answerable questions
    full_recall_rate: float | None  # share of answerable questions with every provision found
    mrr: float | None  # over answerable questions, 0 when nothing relevant is ranked
    context_recall: float | None  # mean over answerable questions
    wrong_jurisdiction_hits: int
    wrong_jurisdiction_rate: float | None  # share of all top-k slots
    wrong_version_hits: int
    wrong_version_rate: float | None
    exception_coverage: float | None
    full_exception_rate: float | None
    low_confidence_rate: float
    # LOW_CONFIDENCE rates split by whether the corpus answers the question:
    # lower is better for answerable questions, higher for unanswerable ones.
    low_confidence_answerable: float | None
    low_confidence_unanswerable: float | None
    mean_context_tokens: float | None
    max_context_tokens: int
    # Share of all context tokens that repeat text already in the context.
    duplicated_token_share: float | None
    median_retrieval_ms: float | None


def summarize(results: list[QuestionResult]) -> Summary:
    answerable = [r for r in results if r.recall_at_k is not None]
    unanswerable = [r for r in results if r.recall_at_k is None]
    with_exceptions = [r for r in results if r.exception_coverage is not None]
    slots = sum(len(r.top_k) for r in results)
    context_tokens = sum(r.context_tokens for r in results)
    return Summary(
        questions=len(results),
        recall_at_k=_mean([r.recall_at_k for r in answerable]),
        full_recall_rate=_mean([float(r.recall_at_k == 1.0) for r in answerable]),
        mrr=_mean([1 / r.first_relevant_rank if r.first_relevant_rank else 0.0 for r in answerable]),
        context_recall=_mean([r.context_recall for r in answerable]),
        wrong_jurisdiction_hits=sum(r.wrong_jurisdiction_hits for r in results),
        wrong_jurisdiction_rate=(
            sum(r.wrong_jurisdiction_hits for r in results) / slots if slots else None
        ),
        wrong_version_hits=sum(r.wrong_version_hits for r in results),
        wrong_version_rate=(
            sum(r.wrong_version_hits for r in results) / slots if slots else None
        ),
        exception_coverage=_mean([r.exception_coverage for r in with_exceptions]),
        full_exception_rate=_mean([float(r.exception_coverage == 1.0) for r in with_exceptions]),
        low_confidence_rate=_mean([float(r.low_confidence) for r in results]) or 0.0,
        low_confidence_answerable=_mean([float(r.low_confidence) for r in answerable]),
        low_confidence_unanswerable=_mean([float(r.low_confidence) for r in unanswerable]),
        mean_context_tokens=_mean([float(r.context_tokens) for r in results]),
        max_context_tokens=max((r.context_tokens for r in results), default=0),
        duplicated_token_share=(
            sum(r.duplicated_tokens for r in results) / context_tokens if context_tokens else None
        ),
        median_retrieval_ms=statistics.median([r.retrieval_ms for r in results]) if results else None,
    )


def duplicated_chars(spans: list[tuple[str, int, int]]) -> tuple[int, int]:
    """Total and repeated characters across source spans ``(file, start, end)``.

    A character counts as repeated each time after the first that a span
    covers it, so two chunks that overlap by 150 characters repeat 150.
    """
    by_file: dict[str, list[tuple[int, int]]] = {}
    for source, start, end in spans:
        by_file.setdefault(source, []).append((start, end))
    total = covered = 0
    for intervals in by_file.values():
        intervals.sort()
        total += sum(end - start for start, end in intervals)
        reach = None
        for start, end in intervals:
            if reach is None or start >= reach:
                covered += end - start
                reach = end
            elif end > reach:
                covered += end - reach
                reach = end
    return total, total - covered


def provision_chunk_coverage(
    questions: tuple[Question, ...],
    chunks: list[RetrievedChunk],
) -> tuple[int, list[str]]:
    """Count labeled provisions the chunker keeps intact in at least one chunk.

    A provision split across chunks can never be retrieved exactly, so this
    bounds recall for a chunker independently of the retriever.

    Returns the number of distinct provisions and the citations of those
    no chunk contains in full.
    """
    by_document: dict[str | None, list[RetrievedChunk]] = {}
    for chunk in chunks:
        by_document.setdefault(chunk.document_id, []).append(chunk)

    distinct: dict[tuple[str, tuple[str, ...]], ProvisionLabel] = {}
    for q in questions:
        for label in q.labels:
            distinct.setdefault((label.document, label.quotes), label)

    split = [
        p.citation for p in distinct.values()
        if not any(provision_matches(c, p) for c in by_document.get(p.document, []))
    ]
    return len(distinct), split
