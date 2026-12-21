"""Scoped retrieval: enhance the query, then search, boost, and assemble per scope.

A comparison across states runs each scope separately, with an equal share
of the context budget, before the evidence is combined. Retrieving the
states together would let whichever state ranks higher crowd the other out.

A provision the query cites by number is looked up directly and placed
ahead of the search results, so the cited text reaches the model even when
search ranks a chunk that only mentions it higher.

Within a scope, a cross-encoder can rank a wider candidate pool into the
fused scores before the relevance boost (settings.RERANK_MODEL), and maximal
marginal relevance can then reorder the top results so near-duplicates do
not crowd out other passages (settings.MMR_LAMBDA).
"""

import heapq
import logging
from dataclasses import dataclass

from backend.config import settings
from backend.retrieval.citations import StatuteCitation, find_citations
from backend.retrieval.context import build_context_window
from backend.retrieval.hybrid_search import chunk_embeddings, embed_query, execute_hybrid_search
from backend.retrieval.mmr import mmr_order
from backend.retrieval.provisions import ProvisionLookup, resolve_provision
from backend.retrieval.query_expand import enhance_query
from backend.retrieval.relevnace_boost import apply_relevance_boost
from backend.retrieval.rerank import rerank, top_rerank_probability
from backend.retrieval.scope import RetrievalScope

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScopedEvidence:
    scope: RetrievalScope
    # Output of rank(), with the cited provisions first.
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
        """Ranked chunks from every scope, best first.

        Scopes are merged by score, keeping each scope's own order, which
        MMR may have changed from score order.
        """
        return list(heapq.merge(*(item.ranked for item in self.evidence), key=_score, reverse=True))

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


def _score(result: dict) -> float:
    return result.get("boosted_score", result.get("rrf_score", 0.0))


def _pin(ranked: list[dict], lookups: tuple[ProvisionLookup, ...]) -> list[dict]:
    """Put the resolved provisions first, scored as high as the top search result."""
    top = max((_score(r) for r in ranked), default=0.0)
    # A pinned provision shares the top result's scale, which the confidence
    # score reads from whether the results were reranked.
    probability = top_rerank_probability(ranked)
    relevance = {"rerank_score": probability} if probability is not None else {}
    pinned = [
        lookup.provision.as_ranked_chunk(top, settings.PARENT_CONTEXT_MAX_TOKENS) | relevance
        for lookup in lookups if lookup.provision
    ]
    pinned_ids = {chunk["id"] for chunk in pinned}
    return pinned + [r for r in ranked if r["id"] not in pinned_ids]


def rank(results: list[dict], enhanced: dict, n_results: int) -> list[dict]:
    """Rerank, boost, and diversify one scope's search results, keeping ``n_results``."""
    if settings.RERANK_MODEL:
        results = rerank(enhanced["corrected_text"], results, settings.RERANK_MODEL)
    ranked = apply_relevance_boost(results, enhanced)[:n_results]
    if settings.MMR_LAMBDA < 1.0:
        ranked = mmr_order(ranked, chunk_embeddings([r["id"] for r in ranked]), settings.MMR_LAMBDA)
    return ranked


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
    candidates = max(n_results, settings.RERANK_CANDIDATES) if settings.RERANK_MODEL else n_results

    evidence = []
    for scope in scopes:
        results = execute_hybrid_search(enhanced, scope, candidates, query_embedding=embedding)
        lookups = lookup_citations(citations, scope)
        ranked = _pin(rank(results, enhanced, n_results), lookups)
        evidence.append(ScopedEvidence(scope, ranked, build_context_window(ranked, scope, budget), lookups))

    logger.info(
        "Retrieved %s",
        ", ".join(f"{e.scope.jurisdiction}: {len(e.context['sources'])} passages" for e in evidence),
    )
    return RetrievalResult(enhanced, tuple(evidence))
