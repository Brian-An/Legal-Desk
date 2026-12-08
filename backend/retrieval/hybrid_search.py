"""Hybrid search combining semantic (ChromaDB vector) and BM25 keyword search.

Results are merged using Reciprocal Rank Fusion (RRF) with k=60.
"""

import logging
from dataclasses import dataclass
from functools import cached_property

from rank_bm25 import BM25Okapi

from backend.ingestion.ingest import (
    get_chroma_client,
    get_or_create_collection,
    generate_embeddings,
)
from backend.retrieval.scope import STATE_CODE, RetrievalScope

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Corpus snapshot (built lazily on first query)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CorpusSnapshot:
    """Every indexed chunk in memory, for BM25 and cross-reference lookup."""

    ids: list[str]
    documents: list[str]
    metadatas: list[dict]
    # None for an empty corpus, since BM25Okapi divides by the corpus size.
    bm25: BM25Okapi | None

    @property
    def jurisdictions(self) -> set[str]:
        return {meta[STATE_CODE] for meta in self.metadatas if meta.get(STATE_CODE)}

    @cached_property
    def positions(self) -> dict[str, int]:
        """Snapshot index of each chunk id."""
        return {chunk_id: i for i, chunk_id in enumerate(self.ids)}

    @cached_property
    def sections(self) -> dict[str, list[int]]:
        """Snapshot indices of each section's structural chunks, in document order."""
        members: dict[str, list[int]] = {}
        for i, meta in enumerate(self.metadatas):
            if meta.get("parent_id"):
                members.setdefault(meta["parent_id"], []).append(i)
        for indices in members.values():
            indices.sort(key=lambda i: self.metadatas[i].get("start_char", 0))
        return members


_snapshot: CorpusSnapshot | None = None


def get_corpus_snapshot(collection=None) -> CorpusSnapshot:
    """Build or return the cached snapshot of the ChromaDB collection."""
    global _snapshot

    if _snapshot is not None:
        return _snapshot

    if collection is None:
        collection = get_or_create_collection(get_chroma_client())
    logger.info("Building corpus snapshot and BM25 index from ChromaDB collection...")
    all_data = collection.get(include=["documents", "metadatas"])
    documents = all_data["documents"]

    bm25 = None
    if documents:
        # Tokenize: lowercase + whitespace split
        bm25 = BM25Okapi([doc.lower().split() for doc in documents])
    else:
        logger.warning("BM25 index: empty corpus, no documents in collection")

    _snapshot = CorpusSnapshot(all_data["ids"], documents, all_data["metadatas"], bm25)
    logger.info(f"Corpus snapshot built with {len(_snapshot.ids)} documents")
    return _snapshot


def invalidate_corpus_cache() -> None:
    """Clear the corpus snapshot. Call after re-ingestion."""
    global _snapshot
    _snapshot = None
    logger.info("Corpus snapshot invalidated")


def indexed_jurisdictions() -> set[str]:
    """State codes with at least one indexed chunk."""
    return get_corpus_snapshot().jurisdictions


def embed_query(enhanced_query: dict) -> list[float]:
    return generate_embeddings([enhanced_query["semantic_query"]])[0]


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
    scope: RetrievalScope,
    n_results: int = 20,
    query_embedding: list[float] | None = None,
) -> list[dict]:
    """Run semantic + BM25 search within one scope and merge with Reciprocal Rank Fusion.

    Both searches see only chunks inside ``scope``, so an out-of-scope chunk
    never takes a top slot that an in-scope chunk would otherwise fill.

    Args:
        enhanced_query: Output of enhance_query() with keys
            semantic_query, corrected_text, exact_keywords, chapter_hints.
        scope: The jurisdiction, agency, and date to search within.
        n_results: Number of results to return.
        query_embedding: The embedded semantic query, when the caller already
            has it, such as for the second scope of a comparison.

    Returns:
        List of dicts with keys: id, document, metadata, rrf_score.
        Sorted by rrf_score descending.
    """
    client = get_chroma_client()
    collection = get_or_create_collection(client)

    # --- Semantic search ---
    if query_embedding is None:
        query_embedding = embed_query(enhanced_query)
    semantic_results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        where=scope.chroma_where(),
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
    snapshot = get_corpus_snapshot(collection)

    bm25_ranking_ids: list[str] = []
    if snapshot.bm25 is not None:
        tokenized_query = enhanced_query["corrected_text"].lower().split()
        bm25_scores = snapshot.bm25.get_scores(tokenized_query)

        # Get top n_results by BM25 score among in-scope chunks
        in_scope = [i for i, meta in enumerate(snapshot.metadatas) if scope.matches(meta)]
        scored_indices = sorted(in_scope, key=lambda i: bm25_scores[i], reverse=True)[:n_results]

        for idx in scored_indices:
            if bm25_scores[idx] > 0:
                doc_id = snapshot.ids[idx]
                bm25_ranking_ids.append(doc_id)
                if doc_id not in doc_lookup:
                    doc_lookup[doc_id] = {
                        "id": doc_id,
                        "document": snapshot.documents[idx],
                        "metadata": snapshot.metadatas[idx],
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
        f"Hybrid search ({scope.jurisdiction}, as of {scope.as_of}): {len(semantic_ids)} semantic + "
        f"{len(bm25_ranking_ids)} BM25 -> {len(results)} fused results"
    )
    return results
