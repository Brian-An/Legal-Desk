"""Scoped retrieval: enhance the query, then search, boost, and assemble per scope.

A comparison across states runs each scope separately, with an equal share
of the context budget, before the evidence is combined. Retrieving the
states together would let whichever state ranks higher crowd the other out.
"""

import logging
from dataclasses import dataclass

from backend.retrieval.context import build_context_window
from backend.retrieval.hybrid_search import embed_query, execute_hybrid_search
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.relevnace_boost import apply_relevance_boost
from backend.retrieval.scope import RetrievalScope

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScopedEvidence:
    scope: RetrievalScope
    # Output of apply_relevance_boost(), best first.
    ranked: list[dict]
    # Output of build_context_window().
    context: dict


@dataclass(frozen=True)
class RetrievalResult:
    enhanced: dict
    evidence: tuple[ScopedEvidence, ...]

    @property
    def passages(self) -> list[dict]:
        """Context passages, grouped by scope in the order the scopes were given."""
        return [source for item in self.evidence for source in item.context["sources"]]

    @property
    def ranked(self) -> list[dict]:
        """Ranked chunks from every scope, best first."""
        merged = [chunk for item in self.evidence for chunk in item.ranked]
        return sorted(merged, key=lambda r: r.get("boosted_score", r.get("rrf_score", 0.0)), reverse=True)


def retrieve(
    query: str,
    scopes: tuple[RetrievalScope, ...],
    n_results: int = 20,
    token_limit: int = 4000,
) -> RetrievalResult:
    if not scopes:
        raise ValueError("retrieval needs at least one scope")
    enhanced = enhance_query(query)
    embedding = embed_query(enhanced)
    budget = token_limit // len(scopes)

    evidence = []
    for scope in scopes:
        results = execute_hybrid_search(enhanced, scope, n_results, query_embedding=embedding)
        ranked = apply_relevance_boost(results, enhanced)
        evidence.append(ScopedEvidence(scope, ranked, build_context_window(ranked, scope, budget)))

    logger.info(
        "Retrieved %s",
        ", ".join(f"{e.scope.jurisdiction}: {len(e.context['sources'])} passages" for e in evidence),
    )
    return RetrievalResult(enhanced, tuple(evidence))
