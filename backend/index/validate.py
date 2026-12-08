"""Checks a staged release must pass before it can be activated.

- Counts: the release is not empty, and its vector and keyword indexes hold
  exactly the same chunk IDs.
- Citation links: every chunk cites a revision in the release, every
  revision cites an archived source document whose bytes still match its
  hash, and every publisher link points at a host that document came from.
- Expected sections: each unit a source's coverage lists (e.g. chapter 346)
  has at least one provision, and each court opinion is from a court the
  source covers, filed no earlier than the date its coverage starts.
- No silent loss: every source and provision in the active release is
  still present, so an empty or partial publisher response cannot publish.
  For a source with an approval manifest, every edition is still present,
  so replacing a manual keeps the prior edition's history.
"""

from collections.abc import Iterable
from urllib.parse import urlsplit

from backend.index.releases import IndexStore, KeywordRow, ReleaseManifest
from backend.ingestion.archive import Archive, ArchiveError
from backend.sources.models import (
    ProvisionRevision,
    SourceDocument,
    SourceRegistry,
    normalize_designation,
)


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


def _unit_key(label: str) -> str | None:
    """A hierarchy label in the form coverage units are compared in; None for one that cannot be a unit."""
    try:
        return normalize_designation(label)
    except ValueError:
        return None


def _check_counts(store: IndexStore, manifest: ReleaseManifest, rows: list[KeywordRow]) -> list[str]:
    problems: list[str] = []
    collection = store.open_collection(manifest.release_id)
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
        problems.append(f"vector and keyword indexes disagree: {_examples(vector_ids ^ keyword_ids)}")
    return problems


def _publisher_link_problem(revision: ProvisionRevision, document: SourceDocument) -> str | None:
    if revision.publisher_url is None:
        return None
    hosts = {urlsplit(str(loc.url)).hostname for loc in document.locations if loc.url is not None}
    if revision.publisher_url.host in hosts:
        return None
    return (
        f"{revision.revision_id} links to {revision.publisher_url}, "
        f"which is not on a host its source came from ({_examples(hosts - {None}) or 'local file'})"
    )


def _check_citations(
    manifest: ReleaseManifest,
    rows: list[KeywordRow],
    revisions: list[ProvisionRevision],
    archive: Archive | None,
) -> list[str]:
    problems: list[str] = []
    if len(revisions) != manifest.revision_count:
        problems.append(f"{len(revisions)} revisions stored, manifest lists {manifest.revision_count}")
    revision_ids = {r.revision_id for r in revisions}
    unlinked = {row.id for row in rows if row.metadata.get("revision_id") not in revision_ids}
    if revisions and unlinked:
        problems.append(f"chunks cite no revision in the release: {_examples(unlinked)}")

    documents = {item.document.sha256: item.document for items in manifest.documents.values() for item in items}
    for revision in revisions:
        document = documents.get(revision.source_sha256)
        if document is None:
            problems.append(f"{revision.revision_id} cites unknown source document {revision.source_sha256}")
        elif (problem := _publisher_link_problem(revision, document)) is not None:
            problems.append(problem)
    if archive is not None:
        problems += _check_archive(archive, documents.values())
    return problems


def _check_archive(archive: Archive, documents: Iterable[SourceDocument]) -> list[str]:
    problems: list[str] = []
    for document in documents:
        try:
            archive.verified_path(document.sha256, document.format)
        except ArchiveError as exc:
            problems.append(str(exc))
    return problems


def _covers(designations: set[str], unit: str) -> bool:
    key = normalize_designation(unit)
    return any(d == key or d.startswith(f"{key}.") for d in designations)


def _check_coverage(
    manifest: ReleaseManifest,
    revisions: list[ProvisionRevision],
    registry: SourceRegistry,
) -> list[str]:
    source_of = {
        item.document.sha256: source_id
        for source_id, items in manifest.documents.items()
        for item in items
    }
    # A unit is covered by a provision numbered under it, or by one that the
    # publisher places under it, such as an Illinois section within "625 ILCS 5/Ch. 11 Art. V".
    designations_by_source: dict[str, set[str]] = {}
    for revision in revisions:
        source_id = source_of.get(revision.source_sha256)
        if source_id is not None:
            designations_by_source.setdefault(source_id, set()).update({
                _designation(revision.provision_id),
                *filter(None, (_unit_key(level.label) for level in revision.hierarchy)),
            })
    problems: list[str] = []
    for source_id in manifest.documents:
        found = designations_by_source.get(source_id, set())
        missing = [unit for unit in registry.get(source_id).coverage.units if not _covers(found, unit)]
        if missing:
            problems.append(f"{source_id} has no provisions for covered units {', '.join(missing)}")
    return problems


def _check_opinion_coverage(
    manifest: ReleaseManifest,
    revisions: list[ProvisionRevision],
    registry: SourceRegistry,
) -> list[str]:
    source_of = {
        item.document.sha256: source_id
        for source_id, items in manifest.documents.items()
        for item in items
    }
    outside: dict[str, set[str]] = {}
    for revision in revisions:
        source_id = source_of.get(revision.source_sha256)
        if revision.opinion is None or source_id is None:
            continue
        coverage = registry.get(source_id).coverage
        facts = revision.opinion
        if (coverage.courts and facts.court not in coverage.courts) or (coverage.since and facts.filed < coverage.since):
            outside.setdefault(source_id, set()).add(f"{facts.citation} ({facts.court}, filed {facts.filed})")
    return [
        f"{source_id} has opinions outside its coverage: {_examples(opinions)}"
        for source_id, opinions in sorted(outside.items())
    ]


def _check_no_loss(
    store: IndexStore,
    manifest: ReleaseManifest,
    revisions: list[ProvisionRevision],
    previous: ReleaseManifest,
    allow_removals: bool,
) -> list[str]:
    problems = [
        f"{source_id} has no current documents (the active release has {len(items)})"
        for source_id, items in previous.documents.items()
        if not any(item.current for item in manifest.documents.get(source_id, ()))
    ]
    if allow_removals:
        return problems
    missing = {r.provision_id for r in store.revisions(previous.release_id)} - {r.provision_id for r in revisions}
    if missing:
        problems.append(
            f"provisions in the active release are missing: {_examples(missing)} "
            "(rerun with --allow-removals if the publisher removed them)"
        )
    return problems


def _check_editions_kept(
    manifest: ReleaseManifest,
    previous: ReleaseManifest,
    registry: SourceRegistry,
    allow_removals: bool,
) -> list[str]:
    if allow_removals:
        return []
    problems: list[str] = []
    for source_id, items in previous.documents.items():
        if source_id not in registry.source_ids() or registry.get(source_id).manifest is None:
            continue
        kept = {item.document.sha256 for item in manifest.documents.get(source_id, ())}
        dropped = {item.document.sha256 for item in items} - kept
        if dropped:
            problems.append(
                f"{source_id} editions in the active release are missing: {_examples(dropped)} "
                "(keep a replaced edition's file and manifest entry, or rerun with --allow-removals)"
            )
    return problems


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
    rows = store.keyword_rows(manifest.release_id)
    revisions = store.revisions(manifest.release_id)
    problems = _check_counts(store, manifest, rows)
    problems += _check_citations(manifest, rows, revisions, archive)
    if registry is not None:
        problems += _check_coverage(manifest, revisions, registry)
        problems += _check_opinion_coverage(manifest, revisions, registry)
    if previous is not None:
        problems += _check_no_loss(store, manifest, revisions, previous, allow_removals)
        if registry is not None:
            problems += _check_editions_kept(manifest, previous, registry, allow_removals)
    return problems
