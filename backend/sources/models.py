"""Data contract for legal sources and versioned provisions.

A registry entry describes where a collection comes from (an official
publisher catalog or a locally supplied folder). A provision is a citable
unit, such as a statute section, whose ID stays the same across editions.
Each distinct text of a provision is an immutable revision with its own ID.

Dates follow three rules:
- An effective date that the source does not state stays ``None`` (unknown).
  It is never filled from the publication date or the fetch date.
- ``publication_date`` is when the publisher posted or printed the text.
  The changes that produced the text, with the effective dates the
  publisher's history states, are kept apart from it in ``updates``.
- ``retrieved_at`` only records when a copy was fetched, so it never
  decides which revision is in force.
"""

import hashlib
import re
import unicodedata
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)

SCHEMA_VERSION = 1

# Lowercase slug segments, e.g. "us-wi", "us-wi-madison", "wi-statutes".
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]

# ISO-style jurisdiction codes: country, then state, then optional locality,
# e.g. "us-wi" or "us-wi-madison".
JurisdictionCode = Annotated[
    str, StringConstraints(pattern=r"^[a-z]{2}-[a-z]{2}(?:-[a-z0-9]+)*$")
]

Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class _Contract(BaseModel):
    """Base for contract models: immutable and strict about unknown keys."""

    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------------------------------------------------------------------------
# Source registry
# ---------------------------------------------------------------------------


class Collection(StrEnum):
    """The body of law or guidance a source publishes."""

    STATUTES = "statutes"
    ADMINISTRATIVE_CODE = "administrative_code"
    COURT_OPINIONS = "court_opinions"
    MUNICIPAL_CODE = "municipal_code"
    AGENCY_POLICY = "agency_policy"
    TRAINING = "training"


class FileFormat(StrEnum):
    HTML = "html"
    PDF = "pdf"
    XML = "xml"
    DOCX = "docx"
    TEXT = "text"


class UpdateSignalKind(StrEnum):
    """How a sync can tell that a source has changed."""

    # ETag or Last-Modified on the downloaded files, used for conditional requests.
    HTTP_VALIDATORS = "http_validators"
    # A publisher page that lists changed provisions, e.g. a table of amendments.
    CHANGE_LIST = "change_list"
    # A published edition or update number, e.g. "2023-24 Wis. Stats. updated through Act 272".
    EDITION_NOTICE = "edition_notice"
    # A person replaces the files, as with locally supplied documents.
    MANUAL = "manual"


class UpdateSignal(_Contract):
    kind: UpdateSignalKind
    url: HttpUrl | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _url_matches_kind(self) -> Self:
        if self.kind in (UpdateSignalKind.CHANGE_LIST, UpdateSignalKind.EDITION_NOTICE) and self.url is None:
            raise ValueError(f"a {self.kind} update signal needs a url")
        return self


class Coverage(_Contract):
    """What part of a collection the source covers, as the publisher states it."""

    description: str = Field(min_length=1)
    # Explicit units in scope, e.g. chapter numbers. Empty means the whole collection.
    units: tuple[str, ...] = ()
    # The publisher's edition label, e.g. "2023-24".
    edition: str | None = None
    # The date the publisher says the text is current through, when stated.
    current_through: date | None = None
    # The courts whose opinions a court opinion source covers, as each names itself.
    courts: tuple[str, ...] = ()
    # The earliest filing date a court opinion source covers, including its backfill.
    since: date | None = None


class DiscoveryScope(StrEnum):
    """What a source's discovery lists."""

    # Every file in coverage, so a file that is no longer listed was removed.
    COMPLETE = "complete"
    # Only recent files, as a feed of the latest opinions does, so a file that
    # drops off the listing stays current.
    RECENT = "recent"


class SourceKind(StrEnum):
    OFFICIAL = "official"
    LOCAL = "local"


class AccessScope(StrEnum):
    """Who may retrieve a document."""

    # Anyone, such as a municipal code or a policy manual the agency publishes.
    PUBLIC = "public"
    # Only callers authenticated as members of the document's agency.
    AGENCY = "agency"


# Collections read through an approval manifest when supplied locally.
MANIFEST_COLLECTIONS = frozenset({Collection.MUNICIPAL_CODE, Collection.AGENCY_POLICY})


class SourceRegistryEntry(_Contract):
    """One downloadable or locally supplied collection."""

    source_id: Slug
    kind: SourceKind
    publisher: str = Field(min_length=1)
    jurisdiction: JurisdictionCode
    collection: Collection
    # The agency whose own policy this is, e.g. "madison-pd". Retrieval shows
    # agency documents only to queries scoped to that agency.
    agency: Slug | None = None
    # The catalog page a sync starts from. Required for official sources.
    discovery_url: HttpUrl | None = None
    # A path relative to the repository root. Required for local sources.
    local_path: str | None = None
    # The approval manifest (see ``LocalManifest``), relative to ``local_path``.
    # Required for local municipal codes and agency policies.
    manifest: str | None = None
    # The default for documents whose manifest entry sets no access of its own.
    access: AccessScope = AccessScope.PUBLIC
    formats: tuple[FileFormat, ...] = Field(min_length=1)
    coverage: Coverage
    update_signals: tuple[UpdateSignal, ...] = Field(min_length=1)
    discovery: DiscoveryScope = DiscoveryScope.COMPLETE
    # Verified backfill candidates from a secondary archive (see
    # ``OpinionBackfill``), as a path relative to the repository root.
    backfill: str | None = None

    @model_validator(mode="after")
    def _location_matches_kind(self) -> Self:
        if self.kind is SourceKind.OFFICIAL and self.discovery_url is None:
            raise ValueError(f"official source {self.source_id!r} needs a discovery_url")
        if self.kind is SourceKind.LOCAL and not self.local_path:
            raise ValueError(f"local source {self.source_id!r} needs a local_path")
        return self

    @model_validator(mode="after")
    def _agency_matches_collection(self) -> Self:
        if self.collection is Collection.AGENCY_POLICY and self.agency is None:
            raise ValueError(f"agency policy source {self.source_id!r} needs an agency")
        if self.access is AccessScope.AGENCY and self.agency is None:
            raise ValueError(f"source {self.source_id!r} limits access to its agency but names none")
        return self

    @model_validator(mode="after")
    def _manifest_matches_kind(self) -> Self:
        if self.manifest is not None and self.kind is not SourceKind.LOCAL:
            raise ValueError(f"only a local source can have a manifest, not {self.source_id!r}")
        if self.kind is SourceKind.LOCAL and self.collection in MANIFEST_COLLECTIONS and self.manifest is None:
            raise ValueError(f"local {self.collection} source {self.source_id!r} needs a manifest")
        return self

    @model_validator(mode="after")
    def _backfill_matches_collection(self) -> Self:
        if self.backfill is not None and (self.kind is not SourceKind.OFFICIAL or self.collection is not Collection.COURT_OPINIONS):
            raise ValueError(f"only an official court opinion source can have a backfill, not {self.source_id!r}")
        return self


class SourceRegistry(_Contract):
    schema_version: Literal[1]
    sources: tuple[SourceRegistryEntry, ...]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen: set[str] = set()
        for entry in self.sources:
            if entry.source_id in seen:
                raise ValueError(f"duplicate source_id {entry.source_id!r}")
            seen.add(entry.source_id)
        return self

    def source_ids(self) -> set[str]:
        return {entry.source_id for entry in self.sources}

    def get(self, source_id: str) -> SourceRegistryEntry:
        for entry in self.sources:
            if entry.source_id == source_id:
                return entry
        raise KeyError(source_id)


# ---------------------------------------------------------------------------
# Source documents (archived files)
# ---------------------------------------------------------------------------


class OpinionStatus(StrEnum):
    """Which version of an opinion a text is."""

    # Released on filing and open to change, e.g. on rehearing.
    SLIP = "slip"
    # The court's final, official text, e.g. as published in the Illinois Official Reports.
    FINAL = "final"


class OpinionListing(_Contract):
    """An opinion as a court feed or a secondary archive lists it.

    Extraction checks these facts against the opinion's own text, so a
    listing that points at the wrong file fails instead of mislabeling it.
    """

    # The court as it names itself, e.g. "Supreme Court of Illinois".
    court: str = Field(min_length=1)
    # The public domain citation, e.g. "2026 IL 132018".
    citation: str = Field(min_length=1)
    # The short case name, e.g. "People v. Smith".
    case_name: str = Field(min_length=1)
    docket_number: str | None = None
    filed: date
    # The status the listing gives, which can lag the text it links to.
    status: OpinionStatus | None = None
    # The listing's own notes, e.g. "Modified Upon Denial of Rehearing 09/22/25".
    notes: str = ""
    # Where the listing came from: the court's feed, or the archive's record of the opinion.
    listed_at: HttpUrl


class SourceLocation(_Contract):
    """One place a file was obtained from, and when."""

    url: HttpUrl | None = None
    local_path: str | None = None
    retrieved_at: AwareDatetime
    # What the publisher's listing states about the file at ``url``, where its
    # meaning depends on that listing, as an opinion's short case name does.
    listing: OpinionListing | None = None

    @model_validator(mode="after")
    def _has_location(self) -> Self:
        if self.url is None and not self.local_path:
            raise ValueError("a source location needs a url or a local_path")
        return self


class SourceDocument(_Contract):
    """An archived file, identified by the SHA-256 of its bytes.

    Byte-identical copies from different URLs or paths are one document with
    several locations, so duplicate files never produce duplicate revisions.
    """

    sha256: Sha256Hex
    source_id: Slug
    format: FileFormat
    locations: tuple[SourceLocation, ...] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Approval manifests for local sources
# ---------------------------------------------------------------------------


class VerifiedOcrPage(_Contract):
    """A PDF page with no usable text layer, read by OCR and checked by a person.

    ``text_sha256`` is ``hash_text`` of the OCR output the person compared
    with the page image. An OCR run that reads the page differently, such as
    after an engine upgrade, fails the import instead of indexing unchecked text.
    """

    page: int = Field(ge=1)
    text_sha256: Sha256Hex


class LocalDocument(_Contract):
    """One approved edition of a locally supplied document.

    Listing an edition approves exactly the bytes its ``sha256`` names. A
    replaced edition stays listed (its file can move, e.g. to "superseded/"),
    so its history remains available for as-of questions.
    """

    # Relative to the source's ``local_path``, with forward slashes.
    file: str = Field(min_length=1)
    sha256: Sha256Hex
    # What the document is cited by, the same in every edition,
    # e.g. "General Order 6-200" or "Sec. 24.08".
    designation: str = Field(min_length=1)
    title: str = Field(min_length=1)
    # The kind of document, e.g. "general-order", "procedure-manual", "ordinance".
    document_type: Slug
    # The edition label the document states, e.g. "Rev. 4" or "2024-03".
    version: str = Field(min_length=1)
    # As the agency or city cites it; defaults to the publisher and designation.
    citation: str | None = None
    publication_date: date | None = None
    # None when the document does not state it, as for provision revisions.
    effective_start: date | None = None
    effective_end: date | None = None
    # None uses the registry entry's access.
    access: AccessScope | None = None
    ocr_pages: tuple[VerifiedOcrPage, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        parts = self.file.split("/")
        if self.file.startswith("/") or "\\" in self.file or any(p in ("", ".", "..") for p in parts):
            raise ValueError(f"file {self.file!r} must be a relative path inside the source folder")
        normalize_designation(self.designation)
        if self.effective_start and self.effective_end and self.effective_end <= self.effective_start:
            raise ValueError(f"{self.file}: effective_end must be after effective_start")
        pages = [p.page for p in self.ocr_pages]
        if len(pages) != len(set(pages)):
            raise ValueError(f"{self.file}: an OCR page is listed twice")
        return self


class LocalManifest(_Contract):
    """The approved documents of one local source and the facts each states."""

    schema_version: Literal[1]
    documents: tuple[LocalDocument, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        for field in ("file", "sha256"):
            values = [getattr(d, field) for d in self.documents]
            duplicates = sorted({v for v in values if values.count(v) > 1})
            if duplicates:
                raise ValueError(f"{field} listed more than once: {', '.join(duplicates)}")
        for designation, editions in self.editions().items():
            if len(editions) < 2:
                continue
            starts = [e.effective_start for e in editions]
            if None in starts or len(set(starts)) != len(starts):
                raise ValueError(
                    f"the editions of {designation!r} need distinct effective_start dates "
                    "to tell which one is current"
                )
            for earlier, later in zip(editions, editions[1:]):
                if earlier.effective_end and later.effective_start and earlier.effective_end > later.effective_start:
                    raise ValueError(f"{earlier.file} ends after {later.file}, its replacement, takes effect")
        return self

    def editions(self) -> dict[str, list[LocalDocument]]:
        """Documents by normalized designation, oldest edition first."""
        grouped: dict[str, list[LocalDocument]] = {}
        for document in self.documents:
            grouped.setdefault(normalize_designation(document.designation), []).append(document)
        for editions in grouped.values():
            editions.sort(key=lambda d: d.effective_start or date.min)
        return grouped

    def find(self, sha256: str) -> LocalDocument | None:
        return next((d for d in self.documents if d.sha256 == sha256), None)

    def effective_end(self, document: LocalDocument) -> date | None:
        """The stated end of ``document``, or else the start of the edition that replaces it."""
        if document.effective_end is not None:
            return document.effective_end
        editions = self.editions()[normalize_designation(document.designation)]
        later = editions[editions.index(document) + 1:]
        return later[0].effective_start if later else None


# ---------------------------------------------------------------------------
# Opinion backfill from a secondary archive
# ---------------------------------------------------------------------------


class BackfillCandidate(_Contract):
    """An older opinion a secondary archive lists, with the court's own copy of it."""

    # ``listed_at`` is the archive's record of the opinion.
    listing: OpinionListing
    # The court's own file, never the archive's copy, so the text indexed is the court's.
    url: HttpUrl


class BackfillVerification(_Contract):
    """How the archive's listing compared with the court's own over a window both cover.

    A backfill is published only when the archive listed every opinion the
    court's listing did in that window, each with the same docket and filing
    date, so the archive's coverage of the earlier window can be trusted.
    """

    official_listing: HttpUrl
    start: date
    end: date
    official_opinions: int = Field(ge=1)
    matched: int = Field(ge=0)
    verified_at: AwareDatetime

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if self.end < self.start:
            raise ValueError("the verified window ends before it starts")
        if self.matched != self.official_opinions:
            raise ValueError(
                f"the archive matched {self.matched} of the court's {self.official_opinions} opinions "
                "in the verified window, so its coverage cannot be trusted"
            )
        return self


class OpinionBackfill(_Contract):
    """Verified backfill candidates for one court opinion source."""

    schema_version: Literal[1]
    source_id: Slug
    # The archive, e.g. "CourtListener", and the query its candidates came from.
    archive: str = Field(min_length=1)
    archive_url: HttpUrl
    court: str = Field(min_length=1)
    # The filing dates the archive was asked for, inclusive.
    start: date
    end: date
    verification: BackfillVerification
    candidates: tuple[BackfillCandidate, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.start <= self.verification.start <= self.verification.end <= self.end:
            raise ValueError("the verified window must lie within the backfill window")
        for field, values in (
            ("citation", [c.listing.citation for c in self.candidates]),
            ("url", [str(c.url) for c in self.candidates]),
        ):
            duplicates = sorted({v for v in values if values.count(v) > 1})
            if duplicates:
                raise ValueError(f"backfill {field} listed more than once: {', '.join(duplicates)}")
        outside = [c.listing.citation for c in self.candidates if not self.start <= c.listing.filed <= self.end]
        if outside:
            raise ValueError(f"backfill candidates filed outside {self.start}..{self.end}: {', '.join(outside)}")
        return self


# ---------------------------------------------------------------------------
# Provisions and revisions
# ---------------------------------------------------------------------------


def normalize_designation(designation: str) -> str:
    """Normalize a provision designation for use in a stable ID.

    Drops section signs and the words "section"/"sec.", lowercases, and
    joins words with underscores: "§ 169A.20" -> "169a.20",
    "625 ILCS 5/11-501" -> "625_ilcs_5/11-501".
    """
    text = unicodedata.normalize("NFKC", designation).replace("§", " ")
    text = re.sub(r"^\s*(?:sections?|secs?\.)\s+", "", text, flags=re.IGNORECASE)
    key = "_".join(text.lower().split())
    if not key or ":" in key or "@" in key:
        raise ValueError(f"invalid provision designation {designation!r}")
    return key


def make_provision_id(
    jurisdiction: str,
    collection: Collection,
    designation: str,
    agency: str | None = None,
) -> str:
    """Build the stable provision ID, e.g. "us-wi:statutes:346.63".

    The ID depends only on where the provision sits in the law, not on its
    text or edition, so every revision of a section shares it. A renumbered
    provision gets a new ID. An agency's own document is keyed under the
    agency, e.g. "us-wi-madison:agency_policy:madison-pd/general_order_6-200",
    since two agencies in one city can number their policies alike.
    """
    key = normalize_designation(designation)
    return f"{jurisdiction}:{collection.value}:{f'{agency}/{key}' if agency else key}"


def normalize_text_for_hash(text: str) -> str:
    """Canonical form of provision text for hashing.

    NFC normalization and collapsed whitespace, so reflowed copies of the
    same text from HTML and PDF editions hash the same.
    """
    return " ".join(unicodedata.normalize("NFC", text).split())


def hash_text(text: str) -> str:
    return hashlib.sha256(normalize_text_for_hash(text).encode("utf-8")).hexdigest()


class RevisionStatus(StrEnum):
    # The revision carries operative text.
    ACTIVE = "active"
    # The revision records a repeal; its effective_start is the repeal date.
    REPEALED = "repealed"


def make_revision_id(provision_id: str, status: RevisionStatus, text_sha256: str) -> str:
    """Build the content-addressed revision ID, e.g. "us-wi:statutes:346.63@3f2a...".

    The same text seen in two editions has one revision ID.
    """
    digest = hashlib.sha256(f"{status.value}\n{text_sha256}".encode()).hexdigest()
    return f"{provision_id}@{digest[:16]}"


class PinpointAnchor(_Contract):
    """A pinpoint inside a revision, such as a subsection or a PDF page."""

    # The pinpoint as cited, e.g. "(1)(a)" or "¶ 23".
    label: str = Field(min_length=1)
    # The fragment of the publisher URL that opens the pinpoint, without "#".
    url_fragment: str | None = None
    # A publisher link of its own, for publishers that address pinpoints by
    # path rather than fragment, e.g. ".../document/statutes/346.63(1)(a)".
    url: HttpUrl | None = None
    # 1-indexed page in the archived PDF.
    pdf_page: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _has_locator(self) -> Self:
        if self.url_fragment is None and self.url is None and self.pdf_page is None:
            raise ValueError(f"anchor {self.label!r} needs a url_fragment, a url, or a pdf_page")
        return self


class HierarchyLevel(_Contract):
    """A unit that encloses a provision, such as its agency or chapter."""

    # As the publisher labels it, e.g. "Chapter Trans 311" or "Department of Transportation (Trans)".
    label: str = Field(min_length=1)
    # The unit's title, e.g. "Breath Alcohol Testing, Approval and Permit Program".
    heading: str | None = None
    url: HttpUrl | None = None

    def describe(self) -> str:
        return f"{self.label} {self.heading}" if self.heading else self.label


class UpdateKind(StrEnum):
    # An adoption, amendment, repeal, or renumbering that sets new text in force.
    CHANGE = "change"
    # An editorial correction by the publisher, such as one under Wis. Stat. § 13.92(4)(b),
    # which changes the wording but not when the text took effect.
    CORRECTION = "correction"
    # An emergency rule. It is published apart from the code and expires, so
    # it never changes the code text.
    EMERGENCY = "emergency"


class DocumentedUpdate(_Contract):
    """One change to a provision, as the publisher's history records it.

    Where the publisher keeps a history for a whole chapter or Part rather
    than each provision, an entry may be a change that did not touch the
    provision. Such an entry states no effective date.
    """

    # As the history records it, e.g. "CR 22-048: am. (2) Register July 2023 No. 811, eff. 8-1-23"
    # or "35 SR 2014".
    citation: str = Field(min_length=1)
    kind: UpdateKind = UpdateKind.CHANGE
    # When the change took effect, where the history states it. This is
    # never a posting or publication date.
    effective_date: date | None = None


class OpinionFacts(_Contract):
    """The facts a court opinion's own text states about it."""

    court: str = Field(min_length=1)
    # The public domain citation, e.g. "2026 IL 132018".
    citation: str = Field(min_length=1)
    case_name: str = Field(min_length=1)
    docket_number: str = Field(min_length=1)
    filed: date
    status: OpinionStatus
    # When the court modified the opinion upon denying rehearing, where the text states it.
    modified: date | None = None

    def rank(self) -> tuple[bool, date]:
        """Orders versions of one opinion: final over slip, then the latest modification."""
        return self.status is OpinionStatus.FINAL, self.modified or self.filed


class ProvisionRevision(_Contract):
    """One immutable text of a provision, with the facts its source states.

    ``text_sha256`` and ``revision_id`` are derived from the text. They are
    filled in when omitted and checked when present, so a stored record whose
    text was altered fails to load.
    """

    provision_id: str
    revision_id: str
    status: RevisionStatus = RevisionStatus.ACTIVE
    text: str
    text_sha256: Sha256Hex
    # As the publisher cites it, e.g. "Wis. Stat. § 346.63".
    canonical_citation: str = Field(min_length=1)
    heading: str | None = None
    # A deep link to this provision on the publisher's site.
    publisher_url: HttpUrl | None = None
    # SHA-256 of the archived SourceDocument this text was extracted from.
    source_sha256: Sha256Hex
    publication_date: date | None = None
    # None means the source does not state it. effective_end None means no end is recorded.
    effective_start: date | None = None
    effective_end: date | None = None
    # The enacting or amending instrument, e.g. "2023 Wis. Act 12".
    history_note: str | None = None
    # The history note's entries, oldest first, where the publisher's
    # history can be read entry by entry.
    updates: tuple[DocumentedUpdate, ...] = ()
    # The edition or version label the document states, e.g. "Rev. 4".
    edition: str | None = None
    access: AccessScope = AccessScope.PUBLIC
    anchors: tuple[PinpointAnchor, ...] = ()
    # The units that enclose the provision, outermost first.
    hierarchy: tuple[HierarchyLevel, ...] = ()
    # Provision IDs the text or its statutory authority links to, e.g. the
    # statutes a rule implements, in order of first mention.
    cites: tuple[str, ...] = ()
    # Set on every version of a court opinion.
    opinion: OpinionFacts | None = None

    @model_validator(mode="before")
    @classmethod
    def _derive_ids(cls, data: object) -> object:
        if not isinstance(data, dict) or "text" not in data or "provision_id" not in data:
            return data
        data = dict(data)
        text_sha256 = hash_text(data["text"])
        status = RevisionStatus(data.get("status", RevisionStatus.ACTIVE))
        revision_id = make_revision_id(data["provision_id"], status, text_sha256)
        for key, derived in (("text_sha256", text_sha256), ("revision_id", revision_id)):
            if data.setdefault(key, derived) != derived:
                raise ValueError(f"{key} {data[key]!r} does not match the text (expected {derived!r})")
        return data

    @model_validator(mode="after")
    def _check_dates(self) -> Self:
        if self.effective_start and self.effective_end and self.effective_end <= self.effective_start:
            raise ValueError("effective_end must be after effective_start")
        if self.status is RevisionStatus.REPEALED and self.effective_end is not None:
            raise ValueError("a repeal revision has no effective_end")
        return self

    def in_force_on(self, as_of: date) -> bool | None:
        """Whether this revision's own dates cover ``as_of``; None when unknown.

        This looks at one revision alone. Use ``resolve_as_of`` to account
        for later revisions that replace it.
        """
        if self.effective_end is not None and as_of >= self.effective_end:
            return False
        if self.effective_start is None:
            return None
        return self.effective_start <= as_of


def replacement_date(earlier: ProvisionRevision, later: ProvisionRevision) -> date | None:
    """The date ``earlier``'s text stopped being in force, when ``later``'s history states it.

    ``later``'s history must repeat ``earlier``'s entries and add to them.
    The earlier text then ended when the first added entry that changed the
    text took effect, even if more entries followed. Emergency rules never
    change the code text, so they are passed over. When the first such
    entry is a correction, or states no effective date, the end is unknown.

    Entries are matched by citation, since a later copy can know more about
    an entry than an earlier one: an Illinois rule section's history is its
    Part's list of notices, dated only where the section's own note shows
    the notice changed it.
    """
    if earlier.provision_id != later.provision_id or not earlier.updates:
        return None
    count = len(earlier.updates)
    if [u.citation for u in later.updates[:count]] != [u.citation for u in earlier.updates]:
        return None
    for update in later.updates[count:]:
        if update.kind is UpdateKind.EMERGENCY:
            continue
        ended = update.effective_date if update.kind is UpdateKind.CHANGE else None
        if ended is None or (earlier.effective_start is not None and ended <= earlier.effective_start):
            return None
        return ended
    return None


# ---------------------------------------------------------------------------
# As-of resolution
# ---------------------------------------------------------------------------


class AsOfStatus(StrEnum):
    # An active revision is in force on the date.
    IN_FORCE = "in_force"
    # The provision is repealed as of the date.
    REPEALED = "repealed"
    # Every known revision takes effect after the date.
    NOT_YET_EFFECTIVE = "not_yet_effective"
    # The latest revision has a recorded end, such as a sunset, and nothing replaces it.
    EXPIRED = "expired"
    # The stored dates cannot establish which revision applies.
    UNKNOWN = "unknown"


class AsOfResolution(_Contract):
    status: AsOfStatus
    revision: ProvisionRevision | None = None
    reason: str


def resolve_as_of(revisions: list[ProvisionRevision], as_of: date) -> AsOfResolution:
    """Find the revision of one provision that applies on ``as_of``.

    The latest revision whose effective_start is on or before the date wins.
    A revision with an unknown start that might still apply makes the answer
    UNKNOWN rather than being guessed from its publication or fetch date.
    """
    if not revisions:
        return AsOfResolution(status=AsOfStatus.UNKNOWN, reason="no revisions are indexed")
    provision_ids = {r.provision_id for r in revisions}
    if len(provision_ids) > 1:
        raise ValueError(f"revisions span several provisions: {sorted(provision_ids)}")

    # The same text can arrive from several editions. Those copies collapse to
    # one revision, unless they disagree on dates.
    by_id: dict[str, ProvisionRevision] = {}
    for revision in revisions:
        seen = by_id.setdefault(revision.revision_id, revision)
        if (seen.effective_start, seen.effective_end) != (revision.effective_start, revision.effective_end):
            return AsOfResolution(
                status=AsOfStatus.UNKNOWN,
                reason=f"sources disagree on the effective dates of {revision.revision_id}",
            )
    unique = list(by_id.values())

    undated = [r for r in unique if r.in_force_on(as_of) is None]
    if undated:
        return AsOfResolution(
            status=AsOfStatus.UNKNOWN,
            reason=f"effective date unknown for {', '.join(r.revision_id for r in undated)}",
        )

    started = [r for r in unique if r.effective_start is not None and r.effective_start <= as_of]
    # Undated revisions left at this point all ended on or before as_of.
    ended_undated = [r for r in unique if r.effective_start is None]
    if not started and ended_undated:
        last = max(ended_undated, key=lambda r: r.effective_end or date.min)
        return AsOfResolution(
            status=AsOfStatus.EXPIRED,
            revision=last,
            reason=f"ended {last.effective_end.isoformat() if last.effective_end else 'on an unknown date'}",
        )
    if not started:
        return AsOfResolution(
            status=AsOfStatus.NOT_YET_EFFECTIVE,
            revision=min(unique, key=lambda r: r.effective_start or date.max),
            reason=f"no revision is effective on or before {as_of.isoformat()}",
        )

    latest_start = max(r.effective_start for r in started if r.effective_start)
    latest = [r for r in started if r.effective_start == latest_start]
    if len(latest) > 1:
        return AsOfResolution(
            status=AsOfStatus.UNKNOWN,
            reason=f"conflicting revisions take effect on {latest_start.isoformat()}",
        )

    chosen = latest[0]
    if chosen.status is RevisionStatus.REPEALED:
        return AsOfResolution(
            status=AsOfStatus.REPEALED,
            revision=chosen,
            reason=f"repealed effective {latest_start.isoformat()}",
        )
    if chosen.effective_end is not None and as_of >= chosen.effective_end:
        return AsOfResolution(
            status=AsOfStatus.EXPIRED,
            revision=chosen,
            reason=f"ended {chosen.effective_end.isoformat()} with no later revision indexed",
        )
    return AsOfResolution(
        status=AsOfStatus.IN_FORCE,
        revision=chosen,
        reason=f"effective {latest_start.isoformat()}",
    )

