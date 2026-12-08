"""Loading the source registry and archiving source files."""

import hashlib
from collections.abc import Iterable
from pathlib import Path

from backend.sources.models import LocalManifest, SourceDocument, SourceRegistry, SourceRegistryEntry

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY_PATH = Path(__file__).with_name("registry.json")

_HASH_CHUNK_BYTES = 1 << 20


def load_registry(path: Path = DEFAULT_REGISTRY_PATH) -> SourceRegistry:
    """Read and validate a registry file."""
    return SourceRegistry.model_validate_json(path.read_bytes())


def load_manifest(entry: SourceRegistryEntry, repo_root: Path = REPO_ROOT) -> LocalManifest:
    """Read and validate a local source's approval manifest."""
    if entry.local_path is None or entry.manifest is None:
        raise ValueError(f"{entry.source_id} has no manifest")
    path = repo_root / entry.local_path / entry.manifest
    try:
        return LocalManifest.model_validate_json(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ValueError(f"{entry.source_id}: invalid manifest {path}: {exc}") from exc


def find_local_source(registry: SourceRegistry, file_path: Path) -> SourceRegistryEntry | None:
    """The local source whose folder holds ``file_path``, the deepest when nested."""
    path = file_path.resolve()
    matches = [
        entry for entry in registry.sources
        if entry.local_path and path.is_relative_to((REPO_ROOT / entry.local_path).resolve())
    ]
    return max(matches, key=lambda entry: len(Path(entry.local_path or "").parts), default=None)


def hash_file(path: Path) -> str:
    """SHA-256 of a file's bytes, read in chunks so large PDFs stay out of memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def merge_source_documents(documents: Iterable[SourceDocument]) -> list[SourceDocument]:
    """Collapse byte-identical files into one document per hash.

    Locations from every copy are kept, oldest retrieval first, so a
    duplicate download or a renamed local copy adds a location rather than a
    second document. Identical bytes registered under different sources or
    formats are a registry error.
    """
    merged: dict[str, SourceDocument] = {}
    for document in documents:
        existing = merged.get(document.sha256)
        if existing is None:
            merged[document.sha256] = document
            continue
        if (existing.source_id, existing.format) != (document.source_id, document.format):
            raise ValueError(
                f"file {document.sha256} is registered as {existing.source_id}/{existing.format} "
                f"and {document.source_id}/{document.format}"
            )
        locations = {loc: None for loc in (*existing.locations, *document.locations)}
        merged[document.sha256] = existing.model_copy(
            update={"locations": tuple(sorted(locations, key=lambda loc: loc.retrieved_at))}
        )
    return list(merged.values())
