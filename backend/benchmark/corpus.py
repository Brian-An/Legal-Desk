"""Chunk and index the fixed benchmark corpus with the production pipeline.

The benchmark reuses the app's parser, normalizer, chunker, metadata
extraction, and embedding upsert, but writes to its own ChromaDB directory
so it never touches the app's collection. The directory name is derived
from the chunk contents and embedding model, so an unchanged corpus and
chunker reuse their embeddings and any chunker change re-indexes.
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
from backend.ingestion.chunking import Chunk, chunk_document
from backend.ingestion.ingest import (
    batch_upsert,
    get_chroma_client,
    get_or_create_collection,
)
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import parse_file
from backend.retrieval.hybrid_search import invalidate_corpus_cache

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
        # The chunker picks its hierarchy patterns from the subfolder name,
        # which matches source_type for every corpus folder.
        parsed.subfolder = doc.source_type
        normalized = normalize_text(parsed.full_text)
        chunks = chunk_document(parsed, normalized, strategy=strategy)
        # The manifest records no effective dates, so they stay unknown and
        # an as-of question about a superseded edition cannot be established.
        scope = DocumentScope(jurisdiction=doc.jurisdiction, superseded=doc.superseded_by is not None)
        chunked.append(ChunkedDocument(
            document=doc,
            normalized_text=normalized,
            chunks=chunks,
            metadata=[extract_metadata(c, parsed, scope) for c in chunks],
        ))
        logger.info(f"{doc.id}: {len(chunks)} chunks")
    return chunked


def embedding_text(chunk: Chunk) -> str:
    """The stored document text, matching ``batch_upsert``."""
    return f"{chunk.context_header}\n\n{chunk.text}" if chunk.context_header else chunk.text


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


@contextmanager
def benchmark_index(
    chunked: list[ChunkedDocument],
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> Iterator[Path]:
    """Point the retrieval stack at an isolated, populated benchmark collection.

    Embeds the corpus on first use for a given fingerprint, then restores
    the app's ChromaDB settings and BM25 cache on exit.
    """
    index_dir = cache_dir / index_fingerprint(chunked)
    expected = sum(len(item.chunks) for item in chunked)

    saved = (settings.CHROMA_DB_DIR, settings.CHROMA_COLLECTION_NAME)
    settings.CHROMA_DB_DIR = str(index_dir)
    settings.CHROMA_COLLECTION_NAME = COLLECTION_NAME
    invalidate_corpus_cache()
    try:
        collection = get_or_create_collection(get_chroma_client())
        if collection.count() != expected:
            if collection.count():
                logger.warning(f"Rebuilding partial benchmark index at {index_dir}")
                get_chroma_client().delete_collection(COLLECTION_NAME)
                collection = get_or_create_collection(get_chroma_client())
            logger.info(f"Embedding {expected} chunks into {index_dir}")
            batch_upsert(
                collection,
                [c for item in chunked for c in item.chunks],
                [m for item in chunked for m in item.metadata],
            )
        else:
            logger.info(f"Reusing benchmark index at {index_dir} ({expected} chunks)")
        yield index_dir
    finally:
        settings.CHROMA_DB_DIR, settings.CHROMA_COLLECTION_NAME = saved
        invalidate_corpus_cache()
