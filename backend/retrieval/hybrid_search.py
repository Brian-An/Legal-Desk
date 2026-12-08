"""Hybrid search combining semantic (ChromaDB vector) and BM25 keyword search.

Results are merged using Reciprocal Rank Fusion (RRF) with k=60.
"""

import logging
from dataclasses import dataclass
from typing import Optional

from rank_bm25 import BM25Okapi

from backend.index.releases import get_index_store, open_active_index
from backend.ingestion.embeddings import generate_embeddings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# BM25 index cache (built lazily from the active release's keyword corpus)
# ---------------------------------------------------------------------------


@dataclass
class _KeywordIndex:
    release_id: str
    index: Optional[BM25Okapi]
    doc_ids: list[str]
    documents: list[str]
    metadatas: list[dict]


_bm25_cache: Optional[_KeywordIndex] = None


def _get_bm25_index(release_id: str) -> tuple[Optional[BM25Okapi], list[str], list[str], list[dict]]:
    """Build or return the cached BM25 index for a release.

    The cache follows the active release, so publishing or rolling back
    swaps the keyword index together with the vector index.
    """
    global _bm25_cache

    if _bm25_cache is None or _bm25_cache.release_id != release_id:
        logger.info(f"Building BM25 index for release {release_id}...")
        rows = get_index_store().keyword_rows(release_id)
        documents = [row.document for row in rows]
        # Guard: empty corpus — BM25Okapi divides by corpus_size internally
        if not documents:
            logger.warning("BM25 index: empty corpus, no documents in release")
        index = BM25Okapi([doc.lower().split() for doc in documents]) if documents else None
        _bm25_cache = _KeywordIndex(
            release_id=release_id,
            index=index,
            doc_ids=[row.id for row in rows],
            documents=documents,
            metadatas=[row.metadata for row in rows],
        )
        logger.info(f"BM25 index built with {len(rows)} documents")

    cache = _bm25_cache
    return cache.index, cache.doc_ids, cache.documents, cache.metadatas


def invalidate_bm25_cache() -> None:
    """Clear the BM25 cache."""
    global _bm25_cache
    _bm25_cache = None
    logger.info("BM25 cache invalidated")


def _reciprocal_rank_fusion(
    semantic_ranking: list[str],
    bm25_ranking: list[str],
    k: int = 60,
) -> dict[str, float]:
    """Merge two ranked lists using RRF.

    For each document, score = sum of 1/(k + rank) across all lists
    where the document appears. Rank is 1-indexed.
    """
    scores: dict[str, float] = {}

    for rank, doc_id in enumerate(semantic_ranking, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    for rank, doc_id in enumerate(bm25_ranking, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    return scores


def execute_hybrid_search(
    enhanced_query: dict,
    n_results: int = 20,
) -> list[dict]:
    """Run semantic + BM25 search and merge with Reciprocal Rank Fusion.

    Args:
        enhanced_query: Output of enhance_query() with keys
            semantic_query, corrected_text, exact_keywords, chapter_hints.
        n_results: Number of results to return.

    Returns:
        List of dicts with keys: id, document, metadata, rrf_score.
        Sorted by rrf_score descending.
    """
    active = open_active_index()
    collection = active.collection

    # --- Semantic search ---
    query_embedding = generate_embeddings([enhanced_query["semantic_query"]])[0]
    semantic_results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    semantic_ids = semantic_results["ids"][0]
    semantic_docs = semantic_results["documents"][0]
    semantic_metas = semantic_results["metadatas"][0]

    # Build lookup for document data
    doc_lookup: dict[str, dict] = {}
    for i, doc_id in enumerate(semantic_ids):
        doc_lookup[doc_id] = {
            "id": doc_id,
            "document": semantic_docs[i],
            "metadata": semantic_metas[i],
        }

    # --- BM25 search ---
    bm25_index, bm25_ids, bm25_docs, bm25_metas = _get_bm25_index(active.release_id)

    bm25_ranking_ids: list[str] = []
    if bm25_index is not None:
        tokenized_query = enhanced_query["corrected_text"].lower().split()
        bm25_scores = bm25_index.get_scores(tokenized_query)

        # Get top n_results by BM25 score
        scored_indices = sorted(
            range(len(bm25_scores)),
            key=lambda i: bm25_scores[i],
            reverse=True,
        )[:n_results]

        for idx in scored_indices:
            if bm25_scores[idx] > 0:
                doc_id = bm25_ids[idx]
                bm25_ranking_ids.append(doc_id)
                if doc_id not in doc_lookup:
                    doc_lookup[doc_id] = {
                        "id": doc_id,
                        "document": bm25_docs[idx],
                        "metadata": bm25_metas[idx],
                    }

    # --- RRF merge ---
    rrf_scores = _reciprocal_rank_fusion(semantic_ids, bm25_ranking_ids, k=60)

    # Build final results sorted by RRF score
    results = []
    for doc_id, score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
        if doc_id in doc_lookup:
            entry = doc_lookup[doc_id].copy()
            entry["rrf_score"] = score
            results.append(entry)

    results = results[:n_results]

    logger.info(
        f"Hybrid search: {len(semantic_ids)} semantic + "
        f"{len(bm25_ranking_ids)} BM25 -> {len(results)} fused results"
    )
    return results
