"""Versioned index releases: staged together, published atomically, rolled back.

Layout under ``settings.INDEX_DIR``::

    releases/<release_id>/chroma/          vector index (ChromaDB)
    releases/<release_id>/keyword.jsonl    keyword (BM25) corpus: id, document, metadata
    releases/<release_id>/revisions.jsonl  provision revisions the chunks cite
    releases/<release_id>/manifest.json    written last; a release without it is incomplete
    ACTIVE.json                            the release the app serves
    history.jsonl                          every activation, for rollback

The vector and keyword indexes of a release are built from the same
records, and the app reads both from whichever release ``ACTIVE.json``
names. Replacing that one small file is the only step that changes what
the app serves, so a failed sync never affects the active index.
"""

import hashlib
import json
import logging
import os
import shutil
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from backend.config import settings
from backend.sources.models import ProvisionRevision, SourceDocument

logger = logging.getLogger(__name__)

ACTIVE_FILE = "ACTIVE.json"
HISTORY_FILE = "history.jsonl"
MANIFEST_FILE = "manifest.json"
KEYWORD_FILE = "keyword.jsonl"
REVISIONS_FILE = "revisions.jsonl"
CHROMA_DIR = "chroma"

MetadataValue = str | int | float | bool


class IndexNotPublishedError(RuntimeError):
    """No release is active, so there is nothing to search."""


@dataclass(frozen=True)
class IndexRecord:
    id: str
    document: str
    metadata: dict[str, MetadataValue]
    embedding: Sequence[float]


@dataclass(frozen=True)
class KeywordRow:
    id: str
    document: str
    metadata: dict[str, MetadataValue]


class ReleaseDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    document: SourceDocument
    # False for an earlier copy kept so its revisions stay available for as-of queries.
    current: bool


class ReleaseManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    release_id: str
    created_at: AwareDatetime
    # Identifies the release contents; an unchanged sync produces the same value.
    fingerprint: str
    embedding_model: str
    collection_name: str
    record_count: int = Field(ge=0)
    revision_count: int = Field(ge=0)
    # Archived source documents by source_id.
    documents: dict[str, tuple[ReleaseDocument, ...]] = {}


@dataclass(frozen=True)
class ActiveIndex:
    release_id: str
    collection: chromadb.Collection


def release_fingerprint(
    records: Iterable[IndexRecord],
    revisions: Iterable[ProvisionRevision],
    documents: dict[str, tuple[ReleaseDocument, ...]],
    embedding_model: str,
    collection_name: str,
) -> str:
    digest = hashlib.sha256(f"{embedding_model}\n{collection_name}\n".encode())
    for record in sorted(records, key=lambda r: r.id):
        digest.update(record.id.encode())
        digest.update(hashlib.sha256(record.document.encode()).digest())
        digest.update(json.dumps(record.metadata, sort_keys=True).encode())
    for revision in sorted(revisions, key=lambda r: r.revision_id):
        digest.update(revision.model_dump_json().encode())
    for source_id in sorted(documents):
        for item in sorted(documents[source_id], key=lambda d: d.document.sha256):
            digest.update(item.model_dump_json().encode())
    return digest.hexdigest()


def _write_atomic(path: Path, text: str) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def _chroma_client(path: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(path), settings=ChromaSettings(anonymized_telemetry=False))


class IndexStore:
    def __init__(self, root: Path):
        self.root = root
        self.releases_dir = root / "releases"

    # -- Reading ------------------------------------------------------------

    def release_dir(self, release_id: str) -> Path:
        return self.releases_dir / release_id

    def active_id(self) -> str | None:
        path = self.root / ACTIVE_FILE
        if not path.is_file():
            return None
        return json.loads(path.read_text())["release_id"]

    def manifest(self, release_id: str) -> ReleaseManifest:
        return ReleaseManifest.model_validate_json((self.release_dir(release_id) / MANIFEST_FILE).read_bytes())

    def active_manifest(self) -> ReleaseManifest | None:
        release_id = self.active_id()
        return self.manifest(release_id) if release_id else None

    def is_complete(self, release_id: str) -> bool:
        return (self.release_dir(release_id) / MANIFEST_FILE).is_file()

    def revisions(self, release_id: str) -> list[ProvisionRevision]:
        path = self.release_dir(release_id) / REVISIONS_FILE
        with path.open(encoding="utf-8") as handle:
            return [ProvisionRevision.model_validate_json(line) for line in handle if line.strip()]

    def keyword_rows(self, release_id: str) -> list[KeywordRow]:
        path = self.release_dir(release_id) / KEYWORD_FILE
        with path.open(encoding="utf-8") as handle:
            return [KeywordRow(**json.loads(line)) for line in handle if line.strip()]

    def open_collection(self, release_id: str) -> chromadb.Collection:
        manifest = self.manifest(release_id)
        client = _chroma_client(self.release_dir(release_id) / CHROMA_DIR)
        return client.get_collection(manifest.collection_name)

    def require_active_id(self) -> str:
        release_id = self.active_id()
        if release_id is None:
            raise IndexNotPublishedError(
                f"no index release is active in {self.root}; run `python -m backend.ingestion.sync`"
            )
        return release_id

    def open_active(self) -> ActiveIndex:
        release_id = self.require_active_id()
        return ActiveIndex(release_id=release_id, collection=self.open_collection(release_id))

    def history(self) -> list[dict[str, str]]:
        path = self.root / HISTORY_FILE
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    # -- Staging ------------------------------------------------------------

    def stage(
        self,
        records: Sequence[IndexRecord],
        revisions: Sequence[ProvisionRevision],
        documents: dict[str, tuple[ReleaseDocument, ...]],
        embedding_model: str,
        collection_name: str | None = None,
        fingerprint: str | None = None,
    ) -> ReleaseManifest:
        """Write a complete release next to the active one, without activating it."""
        collection_name = collection_name or settings.CHROMA_COLLECTION_NAME
        fingerprint = fingerprint or release_fingerprint(
            records, revisions, documents, embedding_model, collection_name
        )
        created_at = datetime.now(UTC)
        release_id = f"{created_at:%Y%m%dT%H%M%S%fZ}-{fingerprint[:8]}"
        release_dir = self.release_dir(release_id)
        release_dir.mkdir(parents=True)
        logger.info(f"Staging release {release_id} ({len(records)} chunks, {len(revisions)} revisions)")

        client = _chroma_client(release_dir / CHROMA_DIR)
        collection = client.create_collection(name=collection_name, metadata={"hnsw:space": "cosine"})
        batch_size = client.get_max_batch_size()
        for start in range(0, len(records), batch_size):
            batch = records[start:start + batch_size]
            collection.add(
                ids=[r.id for r in batch],
                documents=[r.document for r in batch],
                metadatas=[r.metadata for r in batch],
                embeddings=[list(r.embedding) for r in batch],
            )

        with (release_dir / KEYWORD_FILE).open("w", encoding="utf-8") as handle:
            for r in records:
                handle.write(json.dumps({"id": r.id, "document": r.document, "metadata": r.metadata}) + "\n")
        with (release_dir / REVISIONS_FILE).open("w", encoding="utf-8") as handle:
            for revision in revisions:
                handle.write(revision.model_dump_json() + "\n")

        manifest = ReleaseManifest(
            release_id=release_id,
            created_at=created_at,
            fingerprint=fingerprint,
            embedding_model=embedding_model,
            collection_name=collection_name,
            record_count=len(records),
            revision_count=len(revisions),
            documents=documents,
        )
        _write_atomic(release_dir / MANIFEST_FILE, manifest.model_dump_json(indent=2))
        return manifest

    def discard(self, release_id: str) -> None:
        if release_id == self.active_id():
            raise ValueError(f"refusing to discard the active release {release_id}")
        shutil.rmtree(self.release_dir(release_id), ignore_errors=True)

    # -- Activation ---------------------------------------------------------

    def activate(self, release_id: str, action: str = "publish") -> None:
        """Point the app at ``release_id``. Only complete releases can be activated."""
        if not self.is_complete(release_id):
            raise ValueError(f"release {release_id} is missing or incomplete")
        now = datetime.now(UTC).isoformat()
        _write_atomic(self.root / ACTIVE_FILE, json.dumps({"release_id": release_id, "activated_at": now}))
        with (self.root / HISTORY_FILE).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"release_id": release_id, "activated_at": now, "action": action}) + "\n")
        logger.info(f"Activated release {release_id} ({action})")

    def previous_id(self) -> str | None:
        """The most recently active release other than the current one that is still on disk."""
        current = self.active_id()
        for entry in reversed(self.history()):
            release_id = entry["release_id"]
            if release_id != current and self.is_complete(release_id):
                return release_id
        return None

    def rollback(self, to: str | None = None) -> str:
        target = to or self.previous_id()
        if target is None:
            raise ValueError("no earlier release is available to roll back to")
        self.activate(target, action="rollback")
        return target

    def prune(self, keep: int | None = None) -> list[str]:
        """Delete old and incomplete releases, keeping the active one, the rollback
        target, and the newest others up to ``keep`` in total."""
        keep = keep or settings.INDEX_RELEASES_TO_KEEP
        if not self.releases_dir.is_dir():
            return []
        protected = {self.active_id(), self.previous_id()} - {None}
        complete = sorted(
            (p.name for p in self.releases_dir.iterdir() if p.is_dir() and self.is_complete(p.name)),
            reverse=True,
        )
        kept = set(protected)
        for release_id in complete:
            if len(kept) >= keep:
                break
            kept.add(release_id)
        removed = []
        for path in self.releases_dir.iterdir():
            if path.is_dir() and path.name not in kept:
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path.name)
        if removed:
            logger.info(f"Pruned releases: {', '.join(sorted(removed))}")
        return removed


def get_index_store() -> IndexStore:
    return IndexStore(Path(settings.INDEX_DIR))


def open_active_index() -> ActiveIndex:
    """The collection the app serves, with the id of its release."""
    return get_index_store().open_active()
