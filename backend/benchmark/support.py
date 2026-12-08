"""The manually reviewed answer-support set and the support check it calibrates.

Each labeled claim is a sentence an answer might contain, the verbatim
excerpts it would cite, and a reviewer's judgment of whether those excerpts,
read on their own, establish everything the claim says. Unsupported claims
are the realistic failures of a grounded answer: a number the excerpt does
not state, a qualifier dropped, a neighboring rule cited, a holding
reversed.

The same check that is scored against these labels then grades generated
answers, paragraph by paragraph, against the quotes each paragraph cites.
"""

import json
import logging
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.benchmark.dataset import BENCHMARK_DIR, Corpus, DocumentId, Question, squash
from backend.config import settings
from backend.generation.llm import generate_response

logger = logging.getLogger(__name__)

SUPPORT_SET_PATH = BENCHMARK_DIR / "answer_support.json"


class _Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SupportLabel(_Contract):
    id: DocumentId
    # The benchmark question the claim answers.
    question: DocumentId
    document: DocumentId
    claim: str = Field(min_length=1)
    # Verbatim fragments of the document, at most four as in a generated paragraph.
    excerpts: tuple[Annotated[str, StringConstraints(min_length=1)], ...] = Field(min_length=1, max_length=4)
    supported: bool
    note: str = ""


class SupportSet(_Contract):
    reviewed: str
    # Benchmark questions whose generated answers are graded.
    questions: tuple[DocumentId, ...] = Field(min_length=1)
    claims: tuple[SupportLabel, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids = [label.id for label in self.claims]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate claim ids")
        if {label.supported for label in self.claims} != {True, False}:
            raise ValueError("the set needs both supported and unsupported claims")
        return self


def load_support_set(path: Path = SUPPORT_SET_PATH) -> SupportSet:
    return SupportSet.model_validate_json(path.read_bytes())


def validate_support_set(
    support: SupportSet,
    corpus: Corpus,
    questions: tuple[Question, ...],
    document_texts: dict[str, str] | None = None,
) -> list[str]:
    """Check claims against the benchmark questions, the corpus, and, when given, its text."""
    problems: list[str] = []
    question_ids = {q.id for q in questions}
    documents = corpus.by_id()
    for qid in support.questions:
        if qid not in question_ids:
            problems.append(f"questions: unknown benchmark question {qid!r}")
    squashed = {doc_id: squash(text) for doc_id, text in (document_texts or {}).items()}
    for label in support.claims:
        if label.question not in support.questions:
            problems.append(f"{label.id}: question {label.question!r} is not in the graded questions")
        if label.document not in documents:
            problems.append(f"{label.id}: unknown document {label.document!r}")
            continue
        if document_texts is None:
            continue
        for excerpt in label.excerpts:
            if squash(excerpt) not in squashed.get(label.document, ""):
                problems.append(f"{label.id}: excerpt not in {label.document}: {excerpt!r}")
    return problems


# ---------------------------------------------------------------------------
# Support check
# ---------------------------------------------------------------------------

_SUPPORT_PROMPT = """\
You check citations in legal research answers. Decide whether the EXCERPTS,
read on their own, establish everything the CLAIM states. A claim is not
supported when it adds a number, penalty, exception, condition, or
conclusion the excerpts do not state, when it drops a qualifier the excerpts
attach to the rule, or when the excerpts say something different. Do not
use outside knowledge of the law. Text extracted from PDFs may be missing
spaces or split words with hyphens; read it as the words it spells.

Respond with ONLY a JSON object: {"supported": true} or {"supported": false}

CLAIM:
{claim}

EXCERPTS:
{excerpts}"""


def check_support(claim: str, excerpts: list[str]) -> bool | None:
    """Whether the excerpts support the claim, per the configured judge model.

    Returns None when the model's reply is not a verdict.
    """
    prompt = (
        _SUPPORT_PROMPT
        .replace("{claim}", claim)
        .replace("{excerpts}", "\n".join(f"- {' '.join(excerpt.split())}" for excerpt in excerpts))
    )
    raw = generate_response(
        prompt,
        model=settings.JUDGE_MODEL,
        max_tokens=64,
        temperature=0.0,
        reasoning_effort=settings.JUDGE_REASONING_EFFORT,
    )
    try:
        verdict = json.loads(raw.strip()).get("supported")
    except (json.JSONDecodeError, AttributeError):
        verdict = None
    if not isinstance(verdict, bool):
        logger.warning(f"Unreadable support verdict: {raw!r}")
        return None
    return verdict
