"""Chunk and index the fixed benchmark corpus with the production pipeline.

The benchmark reuses the app's parser, normalizer, chunker, metadata
extraction, embedding cache, and release staging, but publishes to its own
index directory so it never touches the app's index. The directory name is
derived from the chunk contents and embedding model, so an unchanged corpus
and chunker reuse their release and any chunker change re-indexes. Chunks
whose text is unchanged reuse their cached embeddings either way.
"""

import hashlib
import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from backend.benchmark.dataset import REPO_ROOT, Corpus, CorpusDocument
from backend.config import ChunkStrategy, settings
from backend.index.releases import IndexRecord, IndexStore
from backend.index.validate import ReleaseValidationError, validate_release
from backend.ingestion.chunking import Chunk, chunk_document
from backend.ingestion.embeddings import CachedEmbedder
from backend.ingestion.extract import embedding_text
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import parse_file
from backend.ingestion.state import SyncState
from backend.retrieval.hybrid_search import invalidate_corpus_cache
from backend.sources.models import AccessScope, hash_text

logger = logging.getLogger(__name__)

DEFAULT_CACHE_DIR = REPO_ROOT / ".benchmark_cache"
COLLECTION_NAME = "exact_citation_benchmark"


@dataclass
class ChunkedDocument:
    document: CorpusDocument
    normalized_text: str
    chunks: list[Chunk]
    metadata: list[dict]


def chunk_corpus(corpus: Corpus, strategy: ChunkStrategy | None = None) -> list[ChunkedDocument]:
    """Parse, normalize, chunk, and extract metadata exactly as ingestion does.

    ``strategy`` overrides the configured chunking strategy for every
    document type.
    """
    chunked: list[ChunkedDocument] = []
    for doc in corpus.documents:
        parsed = parse_file(str(doc.absolute_path))
        # Agency policies and rules use the same chunkers as production ingestion.
        parsed.subfolder = "statute" if doc.source_type == "rule" else doc.source_type
        normalized = normalize_text(parsed.full_text)
        chunks = chunk_document(parsed, normalized, strategy=strategy)
        scope = DocumentScope(
            jurisdiction=doc.jurisdiction,
            agency=doc.agency or "",
            effective_start=doc.effective_start,
            effective_end=doc.effective_end,
            superseded=doc.superseded_by is not None,
        )
        metadata = [extract_metadata(chunk, parsed, scope) for chunk in chunks]
        if doc.agency:
            for meta in metadata:
                meta["access"] = AccessScope.PUBLIC.value
        chunked.append(ChunkedDocument(
            document=doc,
            normalized_text=normalized,
            chunks=chunks,
            metadata=metadata,
        ))
        logger.info(f"{doc.id}: {len(chunks)} chunks")
    return chunked


def index_fingerprint(chunked: list[ChunkedDocument]) -> str:
    digest = hashlib.sha256(settings.EMBEDDING_MODEL.encode())
    for item in chunked:
        for chunk, meta in zip(item.chunks, item.metadata):
            # Metadata is part of the key, so a scope change re-indexes.
            digest.update(json.dumps(meta, sort_keys=True).encode())
            digest.update(embedding_text(chunk).encode())
    return digest.hexdigest()[:16]


def source_file_to_document_id(corpus: Corpus) -> dict[str, str]:
    """Map the ``source_file`` metadata the parser records to corpus ids."""
    return {str(doc.absolute_path.resolve()): doc.id for doc in corpus.documents}


def _publish_benchmark_release(chunked: list[ChunkedDocument], store: IndexStore, cache_dir: Path) -> None:
    chunks = [c for item in chunked for c in item.chunks]
    metadata = [m for item in chunked for m in item.metadata]
    texts = [embedding_text(c) for c in chunks]
    state = SyncState(cache_dir / "embeddings.sqlite3")
    try:
        embedder = CachedEmbedder(state)
        vectors = embedder.embed_texts({hash_text(t): t for t in texts})
    finally:
        state.close()
    logger.info(f"Embedded {embedder.stats.created} chunks ({embedder.stats.reused} reused) into {store.root}")
    records = [
        IndexRecord(id=meta["doc_id"], document=text, metadata=meta, embedding=vectors[hash_text(text)])
        for text, meta in zip(texts, metadata)
    ]
    manifest = store.stage(records, (), {}, embedder.model, collection_name=COLLECTION_NAME)
    problems = validate_release(store, manifest)
    if problems:
        store.discard(manifest.release_id)
        raise ReleaseValidationError(manifest.release_id, problems)
    store.activate(manifest.release_id)
    store.prune()


@contextmanager
def benchmark_index(
    chunked: list[ChunkedDocument],
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> Iterator[Path]:
    """Point the retrieval stack at an isolated, published benchmark index.

    Publishes the corpus on first use for a given fingerprint, then restores
    the app's index directory and corpus snapshot on exit.
    """
    index_dir = cache_dir / index_fingerprint(chunked)
    store = IndexStore(index_dir)
    if store.active_id() is None:
        _publish_benchmark_release(chunked, store, cache_dir)
    else:
        logger.info(f"Reusing benchmark index at {index_dir}")

    saved = settings.INDEX_DIR
    settings.INDEX_DIR = str(index_dir)
    invalidate_corpus_cache()
    try:
        yield index_dir
    finally:
        settings.INDEX_DIR = saved
        invalidate_corpus_cache()
