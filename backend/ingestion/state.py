"""Durable sync state, so an interrupted sync resumes where it stopped.

One SQLite file records the HTTP validators of each downloaded URL, the
archived source documents, the copies of other files each document was
last read with, cached extraction output per document, and embeddings
keyed by text hash and embedding model. Each write commits on
its own, so work finished before a failure is never repeated.
"""

import sqlite3
from array import array
from collections.abc import Iterable, Mapping
from pathlib import Path

from backend.ingestion.fetch import CachedResponse
from backend.sources.models import FileFormat, SourceDocument
from backend.sources.registry import merge_source_documents

_SCHEMA = """
CREATE TABLE IF NOT EXISTS http_cache (
    url TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    etag TEXT,
    last_modified TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    sha256 TEXT PRIMARY KEY,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS related_files (
    sha256 TEXT NOT NULL,
    url TEXT NOT NULL,
    related_sha256 TEXT NOT NULL,
    format TEXT NOT NULL,
    PRIMARY KEY (sha256, url)
);
CREATE TABLE IF NOT EXISTS extractions (
    cache_key TEXT PRIMARY KEY,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS embeddings (
    model TEXT NOT NULL,
    text_sha256 TEXT NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (model, text_sha256)
);
"""

# SQLite caps the number of bound parameters per statement.
_LOOKUP_BATCH = 500


class SyncState:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    # -- HTTP validators ----------------------------------------------------

    def cached_response(self, url: str) -> CachedResponse | None:
        row = self._db.execute(
            "SELECT sha256, etag, last_modified FROM http_cache WHERE url = ?", (url,)
        ).fetchone()
        return CachedResponse(*row) if row else None

    def record_response(self, url: str, response: CachedResponse) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO http_cache (url, sha256, etag, last_modified) VALUES (?, ?, ?, ?)",
                (url, response.sha256, response.etag, response.last_modified),
            )

    # -- Source documents ---------------------------------------------------

    def record_document(self, document: SourceDocument) -> SourceDocument:
        """Store a document, merging its locations into any earlier record of the same bytes.

        A URL or path already recorded for these bytes keeps its first
        retrieval time, so re-syncing an unchanged file changes nothing.
        """
        existing = self.document(document.sha256)
        if existing is not None:
            known = {(loc.url, loc.local_path) for loc in existing.locations}
            new_locations = tuple(loc for loc in document.locations if (loc.url, loc.local_path) not in known)
            if not new_locations:
                merge_source_documents([existing, document])  # still rejects a source or format clash
                return existing
            document = document.model_copy(update={"locations": new_locations})
        merged = merge_source_documents([existing, document] if existing else [document])[0]
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO documents (sha256, record) VALUES (?, ?)",
                (merged.sha256, merged.model_dump_json()),
            )
        return merged

    def document(self, sha256: str) -> SourceDocument | None:
        row = self._db.execute("SELECT record FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        return SourceDocument.model_validate_json(row[0]) if row else None

    # -- Related files ------------------------------------------------------

    def related_files(self, sha256: str) -> dict[str, tuple[str, FileFormat]]:
        """The SHA-256 and format of each file the document was last read with while current, by URL."""
        rows = self._db.execute(
            "SELECT url, related_sha256, format FROM related_files WHERE sha256 = ?", (sha256,)
        )
        return {url: (related_sha256, FileFormat(fmt)) for url, related_sha256, fmt in rows}

    def record_related_files(self, sha256: str, related: Mapping[str, tuple[str, FileFormat]]) -> None:
        with self._db:
            self._db.execute("DELETE FROM related_files WHERE sha256 = ?", (sha256,))
            self._db.executemany(
                "INSERT INTO related_files (sha256, url, related_sha256, format) VALUES (?, ?, ?, ?)",
                ((sha256, url, related_sha256, fmt.value) for url, (related_sha256, fmt) in related.items()),
            )

    # -- Extraction cache ---------------------------------------------------

    def cached_extraction(self, cache_key: str) -> str | None:
        row = self._db.execute(
            "SELECT record FROM extractions WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        return row[0] if row else None

    def record_extraction(self, cache_key: str, record: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO extractions (cache_key, record) VALUES (?, ?)",
                (cache_key, record),
            )

    # -- Embedding cache ----------------------------------------------------

    def cached_embeddings(self, model: str, text_hashes: Iterable[str]) -> dict[str, list[float]]:
        hashes = list(dict.fromkeys(text_hashes))
        found: dict[str, list[float]] = {}
        for start in range(0, len(hashes), _LOOKUP_BATCH):
            batch = hashes[start:start + _LOOKUP_BATCH]
            placeholders = ",".join("?" * len(batch))
            rows = self._db.execute(
                f"SELECT text_sha256, vector FROM embeddings WHERE model = ? AND text_sha256 IN ({placeholders})",
                (model, *batch),
            )
            for text_sha256, blob in rows:
                found[text_sha256] = array("f", blob).tolist()
        return found

    def record_embeddings(self, model: str, vectors: Mapping[str, list[float]]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO embeddings (model, text_sha256, vector) VALUES (?, ?, ?)",
                ((model, text_sha256, array("f", vector).tobytes()) for text_sha256, vector in vectors.items()),
            )
