"""Checks a staged release must pass before it can be activated.

- Counts: the release is not empty, and its vector and keyword indexes hold
  exactly the same chunk IDs.
- Citation links: every chunk cites a revision in the release, every
  revision cites an archived source document whose bytes still match its
  hash, and every publisher link points at a host that document came from.
- Expected sections: each unit a source's coverage lists (e.g. chapter 346)
  has at least one provision.
- No silent loss: every source and provision in the active release is
  still present, so an empty or partial publisher response cannot publish.
"""

from urllib.parse import urlsplit

from backend.index.releases import IndexStore, ReleaseManifest
from backend.ingestion.archive import Archive, ArchiveError
from backend.sources.models import SourceRegistry, normalize_designation


class ReleaseValidationError(Exception):
    def __init__(self, release_id: str, problems: list[str]):
        self.release_id = release_id
        self.problems = problems
        listed = "\n".join(f"  - {p}" for p in problems)
        super().__init__(f"release {release_id} failed validation:\n{listed}")


# Long lists in a report are cut to this many examples.
_EXAMPLES = 10


def _examples(items: set[str] | list[str]) -> str:
    ordered = sorted(items)
    shown = ", ".join(ordered[:_EXAMPLES])
    return shown + (f" and {len(ordered) - _EXAMPLES} more" if len(ordered) > _EXAMPLES else "")


def _designation(provision_id: str) -> str:
    return provision_id.split(":", 2)[2]


def validate_release(
    store: IndexStore,
    manifest: ReleaseManifest,
    *,
    previous: ReleaseManifest | None = None,
    registry: SourceRegistry | None = None,
    archive: Archive | None = None,
    allow_removals: bool = False,
) -> list[str]:
    """Problems that block activating ``manifest``'s release; empty when it may publish."""
    problems: list[str] = []
    release_id = manifest.release_id

    # -- Counts -------------------------------------------------------------
    rows = store.keyword_rows(release_id)
    collection = store.open_collection(release_id)
    vector_ids = set(collection.get(include=[])["ids"])
    keyword_ids = {row.id for row in rows}
    if manifest.record_count == 0:
        problems.append("the release has no chunks")
    if len(rows) != manifest.record_count or len(keyword_ids) != len(rows):
        problems.append(
            f"keyword index has {len(rows)} rows ({len(keyword_ids)} unique) for {manifest.record_count} chunks"
        )
    if collection.count() != manifest.record_count:
        problems.append(f"vector index has {collection.count()} chunks, expected {manifest.record_count}")
    if vector_ids != keyword_ids:
        problems.append(
            f"vector and keyword indexes disagree: {_examples(vector_ids ^ keyword_ids)}"
        )

    # -- Citation links -----------------------------------------------------
    revisions = store.revisions(release_id)
    if len(revisions) != manifest.revision_count:
        problems.append(f"{len(revisions)} revisions stored, manifest lists {manifest.revision_count}")
    revision_ids = {r.revision_id for r in revisions}
    if revisions:
        unlinked = {row.id for row in rows if row.metadata.get("revision_id") not in revision_ids}
        if unlinked:
            problems.append(f"chunks cite no revision in the release: {_examples(unlinked)}")

    documents = {
        item.document.sha256: item.document
        for items in manifest.documents.values()
        for item in items
    }
    for revision in revisions:
        document = documents.get(revision.source_sha256)
        if document is None:
            problems.append(f"{revision.revision_id} cites unknown source document {revision.source_sha256}")
            continue
        if revision.publisher_url is not None:
            hosts = {urlsplit(str(loc.url)).hostname for loc in document.locations if loc.url is not None}
            if revision.publisher_url.host not in hosts:
                problems.append(
                    f"{revision.revision_id} links to {revision.publisher_url}, "
                    f"which is not on a host its source came from ({_examples(hosts - {None}) or 'local file'})"
                )
    if archive is not None:
        for document in documents.values():
            try:
                archive.verified_path(document.sha256, document.format)
            except ArchiveError as exc:
                problems.append(str(exc))

    # -- Expected sections --------------------------------------------------
    if registry is not None:
        designations_by_source: dict[str, set[str]] = {}
        source_of = {
            item.document.sha256: source_id
            for source_id, items in manifest.documents.items()
            for item in items
        }
        for revision in revisions:
            source_id = source_of.get(revision.source_sha256)
            if source_id is not None:
                designations_by_source.setdefault(source_id, set()).add(_designation(revision.provision_id))
        for source_id in manifest.documents:
            units = registry.get(source_id).coverage.units
            found = designations_by_source.get(source_id, set())
            missing = [
                unit for unit in units
                if not any(d == (key := normalize_designation(unit)) or d.startswith(f"{key}.") for d in found)
            ]
            if missing:
                problems.append(f"{source_id} has no provisions for covered units {', '.join(missing)}")

    # -- No silent loss -----------------------------------------------------
    if previous is not None:
        for source_id, items in previous.documents.items():
            if not any(item.current for item in manifest.documents.get(source_id, ())):
                problems.append(f"{source_id} has no current documents (the active release has {len(items)})")
        if not allow_removals:
            before = {r.provision_id for r in store.revisions(previous.release_id)}
            after = {r.provision_id for r in revisions}
            if before - after:
                problems.append(
                    f"provisions in the active release are missing: {_examples(before - after)} "
                    "(rerun with --allow-removals if the publisher removed them)"
                )
    return problems
