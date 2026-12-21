"""Response formatting, confidence scoring, and final assembly.

Computes a confidence score with boolean flags, applies safety
guardrails, and appends the mandatory disclaimer.
"""

import logging
import statistics
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from backend.config import settings
from backend.generation.prompt import passage_excerpts
from backend.generation.safety import build_safety_addendum
from backend.retrieval.rerank import top_rerank_probability

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "Disclaimer: This system provides legal information, not formal legal "
    "advice. Always verify with current statutes."
)


# ---------------------------------------------------------------------------
# Confidence scoring
# ---------------------------------------------------------------------------

def _section(number: str) -> str:
    """A statute number without its pinpoint: "346.63(1)(a)" -> "346.63"."""
    return number.split("(")[0].strip()


# RRF scores with k=60 max around 0.033 (rank 1 in both lists).
_RRF_MAX = 0.033


def _relevance(result: dict) -> float:
    """A result's boosted RRF score over the RRF maximum, which boosts can exceed.

    A reranked result was fused from three rankings rather than two (see
    ``backend.retrieval.rerank``), so its maximum is half as high again.
    """
    lists = 3 if "rerank_score" in result else 2
    return result.get("boosted_score", result.get("rrf_score", 0.0)) / (_RRF_MAX * lists / 2)


def _rrf_confidence(search_results: list[dict], enhanced_query: dict) -> float:
    """Compute the fallback confidence from the fused ranking.

    Confidence components:
        - topic_relevance: query synonyms found in top-3 result text/metadata (+0.25)
        - top_relevance: the top result's relevance (up to +0.30)
        - score_variance: spread between top-1 and top-5 scores (0.0 to +0.10)
        - distinct_sources: unique source files in top 5 (+0.10 each, cap +0.30)
    """
    if not search_results:
        return 0.0

    score = 0.20  # base score

    # 1. Topic relevance — check if query synonyms appear in top-3 results
    synonyms = enhanced_query.get("synonyms", [])
    exact_keywords = set(enhanced_query.get("exact_keywords", []))

    # First try exact statute/citation match (strongest signal). The top
    # result counts when it is the provision the query cites, or when it
    # carries a cited section; "346.63(1)" in the query matches "346.63".
    if search_results[0].get("exact_citation"):
        score += 0.25
    elif exact_keywords:
        top_meta = search_results[0].get("metadata", {})
        top_statutes = {_section(n) for n in top_meta.get("statute_numbers", "").split(",")}
        top_citations = set(top_meta.get("case_citations", "").split(","))
        if {_section(k) for k in exact_keywords} & (top_statutes | top_citations):
            score += 0.25
    elif synonyms:
        # Fall back to synonym matching in top-3 result documents/metadata
        top3_text = " ".join(
            (r.get("document", "") + " " +
             r.get("metadata", {}).get("title", "") + " " +
             r.get("metadata", {}).get("context_header", ""))
            for r in search_results[:3]
        ).lower()
        matched = any(syn.lower() in top3_text for syn in synonyms)
        if matched:
            score += 0.25

    # 2. Top result's relevance
    score += 0.30 * min(_relevance(search_results[0]), 1.0)

    # 3. Score variance between top-1 and top-5 (clamped to non-negative)
    if len(search_results) >= 5:
        variance = statistics.variance(_relevance(r) for r in search_results[:5])
        # High variance means top result is clearly dominant (good). The
        # threshold is a raw two-list RRF variance of 0.0001, rescaled.
        variance_factor = min(variance / (0.0001 / _RRF_MAX**2), 1.0)
        score += 0.10 * variance_factor  # 0.0 to +0.10 (never subtracts)

    # 4. Distinct source files in top 5
    top5 = search_results[:5]
    distinct_files = len({
        r.get("metadata", {}).get("source_file", f"unknown_{i}")
        for i, r in enumerate(top5)
    })
    score += min(distinct_files * 0.10, 0.30)

    return max(0.0, min(1.0, score))


def compute_response_metadata(
    search_results: list[dict],
    final_answer: str,
    enhanced_query: dict,
) -> dict:
    """Use the reranker probability when a cutoff is configured, with RRF as fallback."""
    threshold = settings.rerank_abstention_threshold
    probability = top_rerank_probability(search_results)
    if threshold is not None and probability is not None:
        confidence_score = probability
        low_confidence = probability < threshold
    else:
        confidence = _rrf_confidence(search_results, enhanced_query)
        confidence_score = round(confidence, 3)
        low_confidence = confidence < 0.6

    return {
        "confidence_score": confidence_score,
        "LOW_CONFIDENCE": low_confidence,
        "OUTDATED_POSSIBLE": False,  # set later by safety module
        "JURISDICTION_NOTE": False,  # set later by safety module
        "USE_OF_FORCE_CAUTION": False,  # set later by safety module
    }


class DraftCitation(BaseModel):
    passage: int = Field(gt=0)
    excerpt: int = Field(gt=0)


class DraftParagraph(BaseModel):
    text: str = Field(min_length=1)
    # The prompt asks for one or two, but a paragraph that lists several
    # rules, such as each mitigating circumstance, may cite one excerpt per
    # rule. Every citation is checked against the passages, so a cap would
    # only discard supported answers.
    citations: list[DraftCitation]


class AnswerDraft(BaseModel):
    complete: bool
    paragraphs: list[DraftParagraph] = Field(max_length=4)


NO_EVIDENCE_ANSWER = (
    "I couldn't find a passage that supports an answer in the available sources. "
    "Try a specific statute, case name, or department."
)


def _format_source(passage: dict) -> dict:
    file_name = passage.get("source_file") or ""
    title = passage.get("title") or (Path(file_name).stem if file_name else "Source")
    return {
        "title": title,
        "source_file": file_name,
        "context_header": passage.get("context_header", ""),
        "source_type": passage.get("source_type", ""),
        "document": passage["document"],
        "score": passage.get("score", 0.0),
        "chunk_id": passage["id"],
        "statute_numbers": passage.get("statute_numbers", ""),
        "case_citations": passage.get("case_citations", ""),
        "start_page": passage.get("start_page") or 0,
        "end_page": passage.get("end_page") or 0,
        "citation": passage.get("citation", ""),
        "publisher_url": passage.get("publisher_url", ""),
    }


def _merge_quotes(document: str, first: str, second: str) -> str:
    """Keep both excerpts addressable through one source link."""
    first_start = document.index(first)
    second_start = document.index(second)
    start = min(first_start, second_start)
    end = max(first_start + len(first), second_start + len(second))
    return document[start:end]


def format_provision_response(passage: dict, excerpt: str, quote: str, query: str) -> dict:
    """Answer with a cited provision's verbatim text, without an answer model.

    ``passage`` holds the provision's section, ``excerpt`` is the answer
    text (the pinpoint with its lead-ins), and ``quote`` is the cited
    pinpoint, which must occur in the passage verbatim, as every model
    citation must.
    """
    if not quote.strip() or quote not in passage["document"]:
        raise ValueError(f"the provision text is not a verbatim excerpt of passage {passage['id']}")
    safety = build_safety_addendum(query, excerpt, [passage])
    return {
        "answer": excerpt,
        "answer_paragraphs": [{"text": excerpt, "citations": [{"chunk_id": passage["id"], "quote": quote}]}],
        "evidence_status": "supported",
        "sources": [_format_source(passage)],
        # An exact match in the scoped index, not a retrieval estimate.
        "confidence_score": 1.0,
        "flags": {
            "LOW_CONFIDENCE": False,
            "OUTDATED_POSSIBLE": safety["outdated_possible"],
            "JURISDICTION_NOTE": safety["jurisdiction_note"],
            "USE_OF_FORCE_CAUTION": safety["use_of_force_caution"],
        },
        "disclaimer": DISCLAIMER,
    }


def format_response(
    raw_llm_response: str,
    search_results: list[dict],
    enhanced_query: dict,
    query: str,
    passages: list[dict],
) -> dict:
    """Return only paragraphs that point to a verbatim excerpt in the prompt."""
    try:
        draft = AnswerDraft.model_validate_json(raw_llm_response, strict=True)
    except ValidationError:
        logger.warning("The model returned an invalid answer draft")
        draft = AnswerDraft(complete=False, paragraphs=[])

    paragraphs = []
    cited_passages = {}
    missing_citations = False
    excerpts_by_passage = [passage_excerpts(passage["document"]) for passage in passages]
    for paragraph in draft.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue

        citations = {}
        for citation in paragraph.citations:
            if citation.passage > len(passages):
                missing_citations = True
                continue
            passage = passages[citation.passage - 1]
            excerpts = excerpts_by_passage[citation.passage - 1]
            if citation.excerpt > len(excerpts):
                missing_citations = True
                continue

            chunk_id = passage["id"]
            cited_passages[chunk_id] = passage
            quote = excerpts[citation.excerpt - 1]
            if chunk_id in citations:
                quote = _merge_quotes(passage["document"], citations[chunk_id]["quote"], quote)
            citations[chunk_id] = {"chunk_id": chunk_id, "quote": quote}

        if citations:
            paragraphs.append({"text": text, "citations": list(citations.values())})

    if not paragraphs:
        evidence_status = "insufficient"
    elif draft.complete and not missing_citations and len(paragraphs) == len(draft.paragraphs):
        evidence_status = "supported"
    else:
        evidence_status = "partial"

    answer = "\n\n".join(paragraph["text"] for paragraph in paragraphs) or NO_EVIDENCE_ANSWER
    metadata = compute_response_metadata(search_results, answer, enhanced_query)
    safety = build_safety_addendum(query, answer, list(cited_passages.values()))

    return {
        "answer": answer,
        "answer_paragraphs": paragraphs,
        "evidence_status": evidence_status,
        "sources": [_format_source(passage) for passage in cited_passages.values()],
        "confidence_score": metadata["confidence_score"] if paragraphs else 0.0,
        "flags": {
            "LOW_CONFIDENCE": metadata["LOW_CONFIDENCE"] or evidence_status != "supported",
            "OUTDATED_POSSIBLE": safety["outdated_possible"],
            "JURISDICTION_NOTE": safety["jurisdiction_note"],
            "USE_OF_FORCE_CAUTION": safety["use_of_force_caution"],
        },
        "disclaimer": DISCLAIMER,
    }
