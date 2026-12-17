"""Hybrid search combining semantic (ChromaDB vector) and BM25 keyword search.

Results are merged using Reciprocal Rank Fusion (RRF) with k=60.
"""

import logging
from dataclasses import dataclass
from functools import cached_property

from rank_bm25 import BM25Okapi

from backend.index.releases import get_index_store, open_active_index
from backend.ingestion.embeddings import generate_embeddings
from backend.retrieval.scope import STATE_CODE, RetrievalScope

logger = logging.getLogger(__name__)

# The RRF rank offset, which damps the weight of top ranks.
RRF_K = 60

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

    def body(self, i: int) -> str:
        """Chunk ``i``'s text without the context header that prefixes it."""
        document = self.documents[i]
        header = self.metadatas[i].get("context_header", "")
        prefix = f"{header}\n\n"
        return document[len(prefix):] if header and document.startswith(prefix) else document

    @cached_property
    def files(self) -> dict[str, list[int]]:
        """Snapshot indices of each source text's chunks, by start offset.

        Chunk offsets count from the start of the text they were cut from:
        a whole file, or one revision of a section for publisher pages (see
        ``backend.ingestion.publishers``), whose revisions share a URL.
        """
        members: dict[str, list[int]] = {}
        for i, meta in enumerate(self.metadatas):
            members.setdefault(source_key(meta), []).append(i)
        for indices in members.values():
            indices.sort(key=lambda i: (self.metadatas[i].get("start_char", 0), self.metadatas[i].get("end_char", 0)))
        return members

    @cached_property
    def _source_texts(self) -> dict[str, str | None]:
        return {}

    def source_text(self, source_file: str) -> str | None:
        """A source text (see ``files``), rebuilt from its chunks' character spans.

        Text between chunks is whitespace the chunker trimmed, so it is
        filled with a line break and spaces to keep every offset in place.
        Returns None when the chunks lack spans or their texts disagree.
        """
        if source_file not in self._source_texts:
            self._source_texts[source_file] = self._rebuild(source_file)
        return self._source_texts[source_file]

    def _rebuild(self, source_file: str) -> str | None:
        text = ""
        for i in self.files.get(source_file, []):
            meta = self.metadatas[i]
            start, end = int(meta.get("start_char", -1)), int(meta.get("end_char", -1))
            body = self.body(i)
            if start < 0 or end - start != len(body):
                logger.warning(f"Chunk {self.ids[i]} has no usable span; cannot rebuild {source_file}")
                return None
            if start > len(text):
                text += "\n" + " " * (start - len(text) - 1)
            elif text[start:start + len(body)] != body[:len(text) - start]:
                logger.warning(f"Overlapping chunks of {source_file} disagree at offset {start}")
                return None
            text += body[len(text) - start:]
        return text or None


def source_key(meta: dict) -> str:
    """The source text a chunk's offsets refer to: its revision, else its file."""
    return str(meta.get("revision_id") or meta.get("source_file", ""))


# The snapshot of one release, with that release's ID.
_snapshot: tuple[str, CorpusSnapshot] | None = None


def get_corpus_snapshot(release_id: str | None = None) -> CorpusSnapshot:
    """Build or return the cached snapshot of a release's keyword corpus.

    Defaults to the active release. The cache follows the active release, so
    publishing or rolling back swaps the keyword index together with the
    vector index.
    """
    global _snapshot

    if release_id is None:
        release_id = get_index_store().require_active_id()
    if _snapshot is not None and _snapshot[0] == release_id:
        return _snapshot[1]

    logger.info(f"Building corpus snapshot and BM25 index for release {release_id}...")
    rows = get_index_store().keyword_rows(release_id)
    documents = [row.document for row in rows]

    bm25 = None
    if documents:
        # Tokenize: lowercase + whitespace split
        bm25 = BM25Okapi([doc.lower().split() for doc in documents])
    else:
        logger.warning("BM25 index: empty corpus, no documents in release")

    snapshot = CorpusSnapshot([row.id for row in rows], documents, [row.metadata for row in rows], bm25)
    _snapshot = (release_id, snapshot)
    logger.info(f"Corpus snapshot built with {len(snapshot.ids)} documents")
    return snapshot


def invalidate_corpus_cache() -> None:
    """Clear the corpus snapshot."""
    global _snapshot
    _snapshot = None
    logger.info("Corpus snapshot invalidated")


def indexed_jurisdictions() -> set[str]:
    """State codes with at least one indexed chunk."""
    return get_corpus_snapshot().jurisdictions


def embed_query(enhanced_query: dict) -> list[float]:
    return generate_embeddings([enhanced_query["semantic_query"]])[0]


def chunk_embeddings(ids: list[str]) -> dict[str, list[float]]:
    """The stored embedding of each chunk in ``ids`` that the active index holds."""
    if not ids:
        return {}
    rows = open_active_index().collection.get(ids=ids, include=["embeddings"])
    return {chunk_id: list(vector) for chunk_id, vector in zip(rows["ids"], rows["embeddings"])}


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
    active = open_active_index()
    collection = active.collection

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
    snapshot = get_corpus_snapshot(active.release_id)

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
    rrf_scores = _reciprocal_rank_fusion(semantic_ids, bm25_ranking_ids, k=RRF_K)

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
