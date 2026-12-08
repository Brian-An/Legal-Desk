"""Scoped retrieval: enhance the query, then search, boost, and assemble per scope.

A comparison across states runs each scope separately, with an equal share
of the context budget, before the evidence is combined. Retrieving the
states together would let whichever state ranks higher crowd the other out.

A provision the query cites by number is looked up directly and placed
ahead of the search results, so the cited text reaches the model even when
search ranks a chunk that only mentions it higher.
"""

import logging
from dataclasses import dataclass

from backend.config import settings
from backend.retrieval.citations import StatuteCitation, find_citations
from backend.retrieval.context import build_context_window
from backend.retrieval.hybrid_search import embed_query, execute_hybrid_search
from backend.retrieval.provisions import ProvisionLookup, resolve_provision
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
    # Lookups of the provisions the query cites, in citation order.
    lookups: tuple[ProvisionLookup, ...] = ()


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

    @property
    def lookups(self) -> list[ProvisionLookup]:
        return [lookup for item in self.evidence for lookup in item.lookups]


def lookup_citations(citations: list[StatuteCitation], scope: RetrievalScope) -> tuple[ProvisionLookup, ...]:
    """Look up each distinct provision cited for ``scope``'s state, or cited without a state."""
    lookups: dict[tuple[str, tuple[str, ...], bool], ProvisionLookup] = {}
    for citation in citations:
        if citation.key not in lookups and citation.jurisdiction in (None, scope.jurisdiction):
            lookups[citation.key] = resolve_provision(citation, scope)
    return tuple(lookups.values())


def _pin(ranked: list[dict], lookups: tuple[ProvisionLookup, ...]) -> list[dict]:
    """Put the resolved provisions first, scored as high as the top search result."""
    top = max((r.get("boosted_score", r.get("rrf_score", 0.0)) for r in ranked), default=0.0)
    pinned = [
        lookup.provision.as_ranked_chunk(top, settings.PARENT_CONTEXT_MAX_TOKENS)
        for lookup in lookups if lookup.provision
    ]
    pinned_ids = {chunk["id"] for chunk in pinned}
    return pinned + [r for r in ranked if r["id"] not in pinned_ids]


def retrieve(
    query: str,
    scopes: tuple[RetrievalScope, ...],
    n_results: int = 20,
    token_limit: int = 4000,
) -> RetrievalResult:
    if not scopes:
        raise ValueError("retrieval needs at least one scope")
    enhanced = enhance_query(query)
    citations = find_citations(query)
    embedding = embed_query(enhanced)
    budget = token_limit // len(scopes)

    evidence = []
    for scope in scopes:
        results = execute_hybrid_search(enhanced, scope, n_results, query_embedding=embedding)
        lookups = lookup_citations(citations, scope)
        ranked = _pin(apply_relevance_boost(results, enhanced), lookups)
        evidence.append(ScopedEvidence(scope, ranked, build_context_window(ranked, scope, budget), lookups))

    logger.info(
        "Retrieved %s",
        ", ".join(f"{e.scope.jurisdiction}: {len(e.context['sources'])} passages" for e in evidence),
    )
    return RetrievalResult(enhanced, tuple(evidence))
