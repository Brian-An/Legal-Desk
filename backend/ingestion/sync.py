"""Sync registered sources into a validated, versioned index release.

    python -m backend.ingestion.sync [run] [--source ID ...] [--allow-removals]
    python -m backend.ingestion.sync status
    python -m backend.ingestion.sync rollback [--to RELEASE_ID]

A run discovers each source's files, downloads or copies them into the
archive (conditionally, when the publisher sends validators), extracts
revisions and chunks from files it has not seen before, embeds only text
it has not embedded before, then stages a complete release and activates
it only if it passes validation. Rerunning after a failure resumes from
the archive, extraction cache, and embedding cache, and a run that changes
nothing keeps the active release.

A file whose meaning depends on another publication, such as a statute
compiled ahead of the Public Act that amends it, names that publication
through its adapter's ``requirements``. The sync archives it with the
source and reads each copy of the file with the publication as it was
while that copy was current.

When a file at a known URL or path changes, the earlier copy stays in the
release as a non-current document, so its revisions remain available for
as-of queries. Its chunks are marked ``superseded``. When a later
revision's history states the date it replaced an earlier one (see
``replacement_date``), the earlier revision records that end date, so
historical queries can still use it.

A source whose discovery lists only recent files, such as a court's feed of
its latest opinions, keeps the files that drop off the listing as current.
Versions of one court opinion are ranked instead of dated: the final text
is current and earlier versions are kept, marked ``superseded``.
"""

import argparse
import fcntl
import hashlib
import json
import logging
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from backend.config import settings
from backend.index.releases import (
    IndexRecord,
    IndexStore,
    ReleaseDocument,
    ReleaseManifest,
    release_fingerprint,
)
from backend.index.validate import ReleaseValidationError, validate_release
from backend.ingestion.adapters import DiscoveredFile, SourceAdapter, default_adapters
from backend.ingestion.archive import Archive
from backend.ingestion.embeddings import (
    CachedEmbedder,
    EmbedFunction,
    generate_embeddings,
)
from backend.ingestion.extract import Extraction, IndexedChunk
from backend.ingestion.fetch import CachedResponse, Fetcher
from backend.ingestion.state import SyncState
from backend.retrieval.scope import date_key
from backend.sources.models import (
    DiscoveryScope,
    FileFormat,
    ProvisionRevision,
    RevisionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistry,
    SourceRegistryEntry,
    hash_text,
    replacement_date,
)
from backend.sources.registry import REPO_ROOT, load_registry

logger = logging.getLogger(__name__)


class SyncError(Exception):
    """The sync stopped before publishing; the active release is unchanged."""


@dataclass
class SyncSummary:
    release_id: str | None = None
    published: bool = False
    sources: tuple[str, ...] = ()
    files_downloaded: int = 0
    files_not_modified: int = 0
    files_local: int = 0
    extractions_built: int = 0
    extractions_reused: int = 0
    documents: int = 0
    revisions: int = 0
    chunks: int = 0
    embeddings_created: int = 0
    embeddings_reused: int = 0


def _location_key(location: SourceLocation) -> str:
    return str(location.url) if location.url is not None else f"file:{location.local_path}"


def _latest_location(document: SourceDocument) -> SourceLocation:
    return max(document.locations, key=lambda loc: loc.retrieved_at)


def _current_first(documents: Mapping[str, Sequence[ReleaseDocument]]) -> list[tuple[str, ReleaseDocument]]:
    """Every (source_id, document) pair, current documents before earlier copies."""
    return [
        (source_id, item)
        for current in (True, False)
        for source_id, items in documents.items()
        for item in items
        if item.current is current
    ]


def _prefer_final_versions(
    revisions: dict[str, ProvisionRevision],
    chunks: list[IndexedChunk],
    current: set[str],
) -> list[IndexedChunk]:
    """Mark every version of a court opinion but the preferred one ``superseded``.

    The final text wins over a slip opinion, and a later modification over
    an earlier text. Between equal versions, the one in a current document
    wins, as when a court replaces its file in place; ``current`` holds the
    IDs of revisions found in current documents.
    """
    by_provision: dict[str, list[ProvisionRevision]] = {}
    for revision in revisions.values():
        if revision.opinion is not None:
            by_provision.setdefault(revision.provision_id, []).append(revision)

    def rank(revision: ProvisionRevision) -> tuple[tuple[bool, date], bool]:
        assert revision.opinion is not None
        return revision.opinion.rank(), revision.revision_id in current

    superseded: set[str] = set()
    for provision_id, group in by_provision.items():
        best = max(rank(r) for r in group)
        preferred = [r for r in group if rank(r) == best]
        if len(preferred) > 1:
            raise SyncError(
                f"{provision_id} has {len(preferred)} current versions that state the same status and dates: "
                f"{', '.join(sorted(r.revision_id for r in preferred))}"
            )
        superseded.update(r.revision_id for r in group if r is not preferred[0])
    return [
        chunk.model_copy(update={"metadata": {**chunk.metadata, "superseded": True}})
        if chunk.revision_id in superseded else chunk
        for chunk in chunks
    ]


def _record_replacements(
    revisions: dict[str, ProvisionRevision],
    chunks: list[IndexedChunk],
) -> list[IndexedChunk]:
    """Give each revision that a later one's history says it replaced that end date.

    ``revisions`` is updated in place; the chunks are returned with the same
    end in their metadata. When several later revisions date the
    replacement, the earliest date is the one the text stopped being in force.
    """
    by_provision: dict[str, list[ProvisionRevision]] = {}
    for revision in revisions.values():
        by_provision.setdefault(revision.provision_id, []).append(revision)
    ended: dict[str, date] = {}
    for group in by_provision.values():
        for earlier in group:
            if earlier.effective_end is not None or earlier.status is not RevisionStatus.ACTIVE:
                continue
            dates = [end for later in group if later is not earlier and (end := replacement_date(earlier, later))]
            if dates:
                ended[earlier.revision_id] = min(dates)
    for revision_id, end in ended.items():
        revisions[revision_id] = ProvisionRevision.model_validate(
            {**revisions[revision_id].model_dump(), "effective_end": end}
        )
    return [
        chunk.model_copy(update={"metadata": {**chunk.metadata, "effective_end": date_key(ended[chunk.revision_id])}})
        if chunk.revision_id in ended else chunk
        for chunk in chunks
    ]


@contextmanager
def _sync_lock(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    with (root / "sync.lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SyncError(f"another sync is running against {root}") from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class Syncer:
    def __init__(
        self,
        registry: SourceRegistry,
        root: Path,
        fetcher: Fetcher,
        state: SyncState,
        *,
        adapters: Mapping[str, SourceAdapter] | None = None,
        embed: EmbedFunction = generate_embeddings,
        repo_root: Path = REPO_ROOT,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.registry = registry
        self.root = root
        self.store = IndexStore(root)
        self.archive = fetcher.archive
        self.fetcher = fetcher
        self.state = state
        self.adapters = dict(adapters) if adapters is not None else default_adapters(registry)
        self.embed = embed
        self.repo_root = repo_root
        self.clock = clock

    def run(self, source_ids: Sequence[str] | None = None, *, allow_removals: bool = False) -> SyncSummary:
        with _sync_lock(self.root):
            return self._run(source_ids, allow_removals)

    def _run(self, source_ids: Sequence[str] | None, allow_removals: bool) -> SyncSummary:
        previous = self.store.active_manifest()
        selected = self._select(source_ids)
        summary = SyncSummary(sources=tuple(selected))

        documents: dict[str, tuple[ReleaseDocument, ...]] = {}
        for entry in self.registry.sources:
            if entry.source_id in selected:
                documents[entry.source_id] = self._collect(entry, previous, summary)
            elif previous is not None and entry.source_id in previous.documents:
                documents[entry.source_id] = previous.documents[entry.source_id]

        revisions, chunks, documents = self._build(documents, summary)
        summary.documents = sum(len(items) for items in documents.values())
        if not chunks:
            raise SyncError("no chunks were extracted; the active release is unchanged")

        embedder = CachedEmbedder(self.state, self.embed)
        vectors = embedder.embed_texts({hash_text(c.document): c.document for c in chunks})
        summary.embeddings_created = embedder.stats.created
        summary.embeddings_reused = embedder.stats.reused
        records = [
            IndexRecord(id=c.id, document=c.document, metadata=c.metadata, embedding=vectors[hash_text(c.document)])
            for c in chunks
        ]

        fingerprint = release_fingerprint(
            records, revisions, documents, embedder.model, settings.CHROMA_COLLECTION_NAME
        )
        if previous is not None and previous.fingerprint == fingerprint:
            logger.info(f"Sources unchanged; release {previous.release_id} stays active")
            summary.release_id = previous.release_id
            return summary

        manifest = self.store.stage(records, revisions, documents, embedder.model, fingerprint=fingerprint)
        problems = validate_release(
            self.store,
            manifest,
            previous=previous,
            registry=self.registry,
            archive=self.archive,
            allow_removals=allow_removals,
        )
        if problems:
            self.store.discard(manifest.release_id)
            raise ReleaseValidationError(manifest.release_id, problems)
        self.store.activate(manifest.release_id)
        self.store.prune()
        summary.release_id = manifest.release_id
        summary.published = True
        return summary

    def _select(self, source_ids: Sequence[str] | None) -> list[str]:
        if source_ids is None:
            skipped = [s.source_id for s in self.registry.sources if s.source_id not in self.adapters]
            if skipped:
                logger.warning(f"No adapter for {', '.join(skipped)}; keeping their indexed documents as they are")
            return [s.source_id for s in self.registry.sources if s.source_id in self.adapters]
        for source_id in source_ids:
            self.registry.get(source_id)
            if source_id not in self.adapters:
                raise SyncError(f"no adapter is registered for {source_id}")
        return list(dict.fromkeys(source_ids))

    # -- Discovery and download --------------------------------------------

    def _collect(
        self,
        entry: SourceRegistryEntry,
        previous: ReleaseManifest | None,
        summary: SyncSummary,
    ) -> tuple[ReleaseDocument, ...]:
        """The source's current documents, plus earlier copies of files that changed."""
        files = self.adapters[entry.source_id].discover(entry, self.fetcher)
        if not files:
            raise SyncError(f"{entry.source_id}: discovery found no files; the active release is unchanged")
        logger.info(f"{entry.source_id}: {len(files)} files")

        current: dict[str, SourceDocument] = {}
        seen_locations: set[str] = set()
        # Opinions listed this run, so an earlier file of one that moved to a new address is replaced.
        listed = {file.listing.citation for file in files if file.listing is not None}
        # Files the discovered ones require are part of the source too, so a
        # release keeps the exact bytes each extraction read.
        pending = list(files)
        while pending:
            file = pending.pop(0)
            if self._file_key(file) in seen_locations:
                continue
            document = self._obtain(entry, file, summary)
            current[document.sha256] = document
            seen_locations.add(_location_key(self._location_for(file, document)))
            path = self.archive.verified_path(document.sha256, document.format)
            pending += self.adapters[entry.source_id].requirements(entry, document, path)

        kept: dict[str, ReleaseDocument] = {
            sha256: ReleaseDocument(document=document, current=True) for sha256, document in current.items()
        }
        earlier = previous.documents.get(entry.source_id, ()) if previous is not None else ()
        for item in earlier:
            sha256 = item.document.sha256
            if sha256 in kept:
                continue
            if any(
                _location_key(loc) in seen_locations or (loc.listing is not None and loc.listing.citation in listed)
                for loc in item.document.locations
            ):
                kept[sha256] = ReleaseDocument(document=item.document, current=False)
            elif entry.discovery is DiscoveryScope.RECENT:
                # No longer listed, but a recent-only listing never lists it again.
                kept[sha256] = item
        return tuple(kept.values())

    def _obtain(self, entry: SourceRegistryEntry, file: DiscoveredFile, summary: SyncSummary) -> SourceDocument:
        now = self.clock()
        if file.url is not None:
            cached = self.state.cached_response(file.url)
            download = self.fetcher.download(file.url, file.format, cached)
            self.state.record_response(
                file.url, CachedResponse(download.sha256, download.etag, download.last_modified)
            )
            if download.downloaded:
                summary.files_downloaded += 1
            else:
                summary.files_not_modified += 1
            sha256 = download.sha256
            location = SourceLocation(url=file.url, retrieved_at=now, listing=file.listing)
        else:
            assert file.path is not None
            sha256 = self.archive.store_file(file.path, file.format)
            summary.files_local += 1
            location = SourceLocation(local_path=self._relative(file.path), retrieved_at=now)
        return self.state.record_document(SourceDocument(
            sha256=sha256,
            source_id=entry.source_id,
            format=file.format,
            locations=(location,),
        ))

    def _relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repo_root.resolve()).as_posix()
        except ValueError:
            return path.resolve().as_posix()

    def _file_key(self, file: DiscoveredFile) -> str:
        return file.url if file.url is not None else f"file:{self._relative(file.path)}"

    def _location_for(self, file: DiscoveredFile, document: SourceDocument) -> SourceLocation:
        """The recorded location of ``document`` that ``file`` was obtained from."""
        key = self._file_key(file)
        return next(loc for loc in document.locations if _location_key(loc) == key)

    def _related(
        self,
        entry: SourceRegistryEntry,
        adapter: SourceAdapter,
        document: SourceDocument,
        path: Path,
        current: bool,
    ) -> dict[str, tuple[str, FileFormat]]:
        """The SHA-256 and format of the archived copy of each file ``document`` requires, by URL.

        A current document is read with the copies last downloaded, and they
        are recorded. An earlier copy of a changed file is read with the copies
        it was last read with while current, so it keeps saying what it said
        then: a rule section's earlier copy keeps the Part's notices as they
        stood before the notice that replaced it.
        """
        name = _location_key(_latest_location(document))
        pinned = {} if current else self.state.related_files(document.sha256)
        related: dict[str, tuple[str, FileFormat]] = {}
        for file in adapter.requirements(entry, document, path):
            if file.url is None:
                raise SyncError(f"{entry.source_id}: {name} requires a local file, which only discovery may name")
            if file.url in pinned and self.archive.contains(*pinned[file.url]):
                related[file.url] = pinned[file.url]
                continue
            cached = self.state.cached_response(file.url)
            if cached is None or not self.archive.contains(cached.sha256, file.format):
                raise SyncError(f"{entry.source_id}: {name} requires {file.url}, which has not been downloaded")
            related[file.url] = (cached.sha256, file.format)
        if current:
            self.state.record_related_files(document.sha256, related)
        return related

    # -- Extraction ---------------------------------------------------------

    def _build(
        self,
        documents: dict[str, tuple[ReleaseDocument, ...]],
        summary: SyncSummary,
    ) -> tuple[list[ProvisionRevision], list[IndexedChunk], dict[str, tuple[ReleaseDocument, ...]]]:
        """Revisions and chunks for the release, one copy per revision, and the documents to keep.

        Current documents come first, so a revision found in both a current
        and an earlier copy is indexed as current. An earlier copy that holds
        no revision of its own is dropped: a publisher page whose banner date
        changed while its text did not would otherwise pile up a copy per
        publication.
        """
        revisions: dict[str, ProvisionRevision] = {}
        chunks: list[IndexedChunk] = []
        redundant: set[str] = set()
        current_revisions: set[str] = set()
        for source_id, item in _current_first(documents):
            extraction = self._extraction(self.registry.get(source_id), item.document, item.current, summary)
            new = {r.revision_id: r for r in extraction.revisions if r.revision_id not in revisions}
            if not new and not item.current:
                redundant.add(item.document.sha256)
                continue
            revisions.update(new)
            if item.current:
                current_revisions.update(new)
            chunks += [
                chunk.model_copy(update={"metadata": {**chunk.metadata, "superseded": not item.current}})
                for chunk in extraction.chunks
                if chunk.revision_id in new
            ]
        chunks = _record_replacements(revisions, chunks)
        chunks = _prefer_final_versions(revisions, chunks, current_revisions)
        summary.revisions = len(revisions)
        summary.chunks = len(chunks)
        kept = {
            source_id: tuple(item for item in items if item.document.sha256 not in redundant)
            for source_id, items in documents.items()
        }
        return list(revisions.values()), chunks, kept

    def _extraction(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        current: bool,
        summary: SyncSummary,
    ) -> Extraction:
        adapter = self.adapters.get(entry.source_id)
        if adapter is None:
            raise SyncError(f"{entry.source_id} has indexed documents but no adapter to read them")
        location = _latest_location(document)
        path = self.archive.verified_path(document.sha256, document.format)
        related = self._related(entry, adapter, document, path, current)
        inputs: list[object] = [
            adapter.version,
            # Unset registry fields are left out, so adding a field keeps every other source's cache.
            entry.model_dump(mode="json", exclude_defaults=True),
            adapter.extraction_inputs(entry, document),
            document.sha256,
            _location_key(location),
            {url: sha256 for url, (sha256, _) in related.items()},
            settings.CHUNK_TARGET_TOKENS,
            settings.CHUNK_OVERLAP_FRACTION,
        ]
        if location.listing is not None:
            inputs.append(location.listing.model_dump(mode="json"))
        cache_key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        cached = self.state.cached_extraction(cache_key)
        if cached is not None:
            summary.extractions_reused += 1
            return Extraction.model_validate_json(cached)

        related_paths = {url: self.archive.verified_path(sha256, fmt) for url, (sha256, fmt) in related.items()}
        try:
            extraction = adapter.extract(entry, document, path, location, related_paths)
        except Exception as exc:
            raise SyncError(f"{entry.source_id}: could not extract {_location_key(location)}: {exc}") from exc
        self.state.record_extraction(cache_key, extraction.model_dump_json())
        summary.extractions_built += 1
        return extraction


@contextmanager
def open_syncer(registry: SourceRegistry | None = None, root: Path | None = None, **kwargs) -> Iterator[Syncer]:
    root = root or Path(settings.INDEX_DIR)
    state = SyncState(root / "state.sqlite3")
    fetcher = Fetcher.create(Archive(root / "archive"))
    try:
        yield Syncer(registry or load_registry(), root, fetcher, state, **kwargs)
    finally:
        fetcher.close()
        state.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def opinion_coverage(manifest: ReleaseManifest, revisions: Sequence[ProvisionRevision]) -> dict[str, dict]:
    """The courts and filing dates each court opinion source's release holds."""
    source_of = {item.document.sha256: source_id for source_id, items in manifest.documents.items() for item in items}
    opinions: dict[str, dict[str, ProvisionRevision]] = {}
    for revision in revisions:
        source_id = source_of.get(revision.source_sha256)
        if revision.opinion is not None and source_id is not None:
            # One entry per opinion; any version states the same court and filing date.
            opinions.setdefault(source_id, {})[revision.provision_id] = revision
    coverage: dict[str, dict] = {}
    for source_id, by_provision in opinions.items():
        facts = [r.opinion for r in by_provision.values() if r.opinion is not None]
        coverage[source_id] = {
            "courts": sorted({f.court for f in facts}),
            "opinions": len(facts),
            "first_filed": min(f.filed for f in facts).isoformat(),
            "last_filed": max(f.filed for f in facts).isoformat(),
        }
    return coverage


def _status(store: IndexStore) -> dict:
    manifest = store.active_manifest()
    if manifest is None:
        return {"active_release": None, "index_dir": str(store.root)}
    opinions = opinion_coverage(manifest, store.revisions(manifest.release_id))
    return {
        "active_release": manifest.release_id,
        "created_at": manifest.created_at.isoformat(),
        "chunks": manifest.record_count,
        "revisions": manifest.revision_count,
        "sources": {
            source_id: {
                "current_documents": sum(item.current for item in items),
                "earlier_documents": sum(not item.current for item in items),
                **({"opinion_coverage": opinions[source_id]} if source_id in opinions else {}),
            }
            for source_id, items in manifest.documents.items()
        },
        "rollback_target": store.previous_id(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.ingestion.sync", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("run", help="sync sources and publish a release (default)")
    run.add_argument("--source", action="append", dest="sources", metavar="SOURCE_ID",
                     help="sync only this source; repeat for several (default: every source with an adapter)")
    run.add_argument("--allow-removals", action="store_true",
                     help="publish even if provisions in the active release are gone")
    commands.add_parser("status", help="show the active release")
    rollback = commands.add_parser("rollback", help="reactivate the previous release")
    rollback.add_argument("--to", metavar="RELEASE_ID", help="reactivate this release instead")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    store = IndexStore(Path(settings.INDEX_DIR))
    if args.command == "status":
        print(json.dumps(_status(store), indent=2))
        return 0
    if args.command == "rollback":
        with _sync_lock(store.root):
            print(f"Active release: {store.rollback(args.to)}")
        return 0

    try:
        with open_syncer() as syncer:
            summary = syncer.run(
                getattr(args, "sources", None),
                allow_removals=getattr(args, "allow_removals", False),
            )
    except (SyncError, ReleaseValidationError) as exc:
        logger.error(str(exc))
        return 1
    print(json.dumps(asdict(summary), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
