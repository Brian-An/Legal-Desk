"""Source adapters: how a sync finds a source's files and reads them.

A local source needs only a folder walk, or for a source with an approval
manifest, the manifest (``backend.ingestion.local_sources``). An official
source needs an adapter that knows its publisher's catalog, registered in
``backend.ingestion.publishers.PUBLISHER_ADAPTERS`` under the registry
``source_id``.

Most files are read on their own. A file whose meaning depends on another
publication, such as a statute section shown as amended by an act that is
not yet in force, names that publication in ``requirements``: the sync
downloads it beside the file and hands it to ``extract`` in ``related``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from backend.ingestion.extract import EXTRACTION_VERSION, Extraction, extract_document
from backend.ingestion.fetch import Fetcher
from backend.sources.models import (
    FileFormat,
    OpinionListing,
    SourceDocument,
    SourceKind,
    SourceLocation,
    SourceRegistry,
    SourceRegistryEntry,
)
from backend.sources.registry import REPO_ROOT

FORMAT_BY_SUFFIX: dict[str, FileFormat] = {
    ".html": FileFormat.HTML,
    ".htm": FileFormat.HTML,
    ".pdf": FileFormat.PDF,
    ".xml": FileFormat.XML,
    ".docx": FileFormat.DOCX,
    ".txt": FileFormat.TEXT,
}


@dataclass(frozen=True)
class DiscoveredFile:
    """One file a source currently publishes: a URL to download or a local file."""

    format: FileFormat
    url: str | None = None
    path: Path | None = None
    # What the publisher's listing states about the file, recorded with its location.
    listing: OpinionListing | None = None

    def __post_init__(self) -> None:
        if (self.url is None) == (self.path is None):
            raise ValueError("a discovered file needs exactly one of url or path")


# Archived files that an extraction reads besides its own, by the URL each was downloaded from.
RelatedFiles = Mapping[str, Path]


class SourceAdapter(Protocol):
    # Part of the extraction cache key: change it when ``extract`` output changes.
    version: str

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        """Every file the source currently publishes within its coverage."""
        ...

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        """Other published files that ``extract`` reads for the archived file at ``path``.

        Derived from the file's own content, so a sync can recompute them
        for any archived copy. Empty when the file is read on its own.
        """
        ...

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        """Revisions and index chunks from the archived file at ``path``.

        ``related`` holds the archived copy of each of the file's ``requirements``.
        """
        ...

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        """What ``extract`` reads besides the file and ``entry``, for the extraction cache key.

        Empty when it reads nothing else.
        """
        ...


class LocalFolderAdapter:
    """Every file with a registered format under the source's ``local_path``."""

    version = f"local-{EXTRACTION_VERSION}"

    def __init__(self, repo_root: Path = REPO_ROOT):
        self.repo_root = repo_root

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        if entry.local_path is None:
            raise ValueError(f"{entry.source_id} has no local_path")
        folder = self.repo_root / entry.local_path
        if not folder.is_dir():
            raise FileNotFoundError(f"{entry.source_id}: {folder} does not exist")
        formats = set(entry.formats)
        return [
            DiscoveredFile(format=FORMAT_BY_SUFFIX[path.suffix.lower()], path=path)
            for path in sorted(folder.rglob("*"))
            if path.is_file() and FORMAT_BY_SUFFIX.get(path.suffix.lower()) in formats
        ]

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        return []

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        return extract_document(entry, document, path, location)

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""


def default_adapters(registry: SourceRegistry) -> dict[str, SourceAdapter]:
    """The adapter for each registered source that has one."""
    # Imported here because these adapters build on this module.
    from backend.ingestion.local_sources import ManifestAdapter
    from backend.ingestion.publishers import PUBLISHER_ADAPTERS

    local = LocalFolderAdapter()
    approved = ManifestAdapter()
    adapters: dict[str, SourceAdapter] = {}
    for entry in registry.sources:
        if entry.kind is SourceKind.LOCAL:
            adapters[entry.source_id] = approved if entry.manifest is not None else local
        elif entry.source_id in PUBLISHER_ADAPTERS:
            adapters[entry.source_id] = PUBLISHER_ADAPTERS[entry.source_id]
    return adapters
