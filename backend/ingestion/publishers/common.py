"""What every publisher adapter shares: parsed sections, and their revisions and chunks."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from backend.ingestion.chunking import chunk_document
from backend.ingestion.extract import (
    Extraction,
    IndexedChunk,
    MetadataValue,
    chunk_metadata,
    embedding_text,
)
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.parser import ParsedDocument, ParsedPage
from backend.sources.models import (
    Collection,
    DocumentedUpdate,
    HierarchyLevel,
    PinpointAnchor,
    ProvisionRevision,
    RevisionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    make_provision_id,
)

logger = logging.getLogger(__name__)

# Bump when the output of any adapter's ``extract`` changes, so cached extractions are rebuilt.
PUBLISHER_EXTRACTION_VERSION = 3

# The ``source_type`` chunk metadata of each collection, which tells a reader
# (and the model) whether a passage is a statute or a rule.
SOURCE_TYPES: dict[Collection, str] = {
    Collection.STATUTES: "statute",
    Collection.ADMINISTRATIVE_CODE: "administrative_rule",
}


@dataclass(frozen=True)
class SectionPart:
    """One block of a section's text, such as a subsection, in reading order."""

    text: str
    # The pinpoint as cited, e.g. "(1)(a)", "subd. 2", or "subp. 1, item A";
    # empty for text that is not a pinpoint of its own, such as a section's opening words.
    label: str = ""
    url: str | None = None
    url_fragment: str | None = None


@dataclass(frozen=True)
class ParsedSection:
    """One section or rule part as a publisher page shows it, with the facts the page states."""

    designation: str
    heading: str | None
    parts: tuple[SectionPart, ...]
    publisher_url: str
    status: RevisionStatus = RevisionStatus.ACTIVE
    history_note: str | None = None
    updates: tuple[DocumentedUpdate, ...] = ()
    effective_start: date | None = None
    effective_end: date | None = None
    # The section's own posting date, where the page gives one per section.
    publication_date: date | None = None
    # Extra anchors, such as the archived PDF for material the HTML cannot lay out.
    extra_anchors: tuple[PinpointAnchor, ...] = ()
    # Units between the chapter and the section, such as a group heading.
    hierarchy: tuple[HierarchyLevel, ...] = ()
    cites: tuple[str, ...] = ()
    # False when the publisher shows text whose dates its own notes cannot
    # establish. Such a revision is kept, with no effective dates, but has
    # no chunks, so it never answers as the law in force.
    resolved: bool = True

    @property
    def text(self) -> str:
        return "\n".join(part.text for part in self.parts)


@dataclass(frozen=True)
class ChapterPage:
    """A chapter page's sections and the edition facts it states."""

    sections: list[ParsedSection] = field(default_factory=list)
    edition: str | None = None
    publication_date: date | None = None
    # The units that enclose every section on the page, outermost first.
    hierarchy: tuple[HierarchyLevel, ...] = ()


def clean_text(text: str) -> str:
    """Collapse whitespace and drop the spaces HTML links leave before punctuation."""
    text = " ".join(text.split())
    text = re.sub(r"\s+([,.;:)\]])", r"\1", text)
    return re.sub(r"([(\[])\s+", r"\1", text)


def check_edition(entry: SourceRegistryEntry, stated: str | None, url: str) -> None:
    expected = entry.coverage.edition
    if expected and stated and stated != expected:
        logger.warning(
            f"{entry.source_id}: {url} is the {stated} edition, but the registry coverage says {expected}; "
            "update coverage.edition and coverage.current_through"
        )


def unique(items: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _anchors(section: ParsedSection) -> tuple[PinpointAnchor, ...]:
    anchors = [
        PinpointAnchor(label=part.label, url=part.url, url_fragment=part.url_fragment)
        for part in section.parts
        if part.label and (part.url or part.url_fragment)
    ]
    return (*anchors, *section.extra_anchors)


def build_extraction(
    entry: SourceRegistryEntry,
    document: SourceDocument,
    location: SourceLocation,
    page: ChapterPage,
    citation: Callable[[str], str],
    numbers_in_text: bool = True,
) -> Extraction:
    """Revisions for every parsed section, and index chunks for the active, resolved ones.

    ``citation`` turns a designation into its canonical citation, e.g.
    "346.63" -> "Wis. Stat. § 346.63". A repealed section is kept as a
    revision, so its provision does not look removed, but has no chunks to
    retrieve. ``numbers_in_text`` says whether section numbers in the text
    read as this publisher's statutes; where they do not, as in Illinois,
    where "11-501.2" holds the unrelated number "501.2", a statute's chunks
    list only the statute itself and the statutes it links to.
    """
    revisions: list[ProvisionRevision] = []
    chunks: list[IndexedChunk] = []
    scope = DocumentScope(jurisdiction=entry.jurisdiction, agency=entry.agency or "")
    for section in page.sections:
        provision_id = make_provision_id(entry.jurisdiction, entry.collection, section.designation)
        revision = ProvisionRevision(
            provision_id=provision_id,
            status=section.status,
            text=section.text,
            canonical_citation=citation(section.designation),
            heading=section.heading,
            publisher_url=section.publisher_url,
            source_sha256=document.sha256,
            publication_date=section.publication_date or page.publication_date,
            effective_start=section.effective_start,
            effective_end=section.effective_end,
            history_note=section.history_note,
            updates=section.updates,
            anchors=_anchors(section),
            hierarchy=(*page.hierarchy, *section.hierarchy),
            cites=tuple(cited for cited in section.cites if cited != provision_id),
        )
        revisions.append(revision)
        if revision.status is RevisionStatus.ACTIVE and section.resolved:
            chunks.extend(_section_chunks(entry, revision, location, section, scope, numbers_in_text))
    return Extraction(revisions=tuple(revisions), chunks=tuple(chunks))


def _cited_statute_numbers(revision: ProvisionRevision) -> list[str]:
    """The statute sections a revision links to, as cited, e.g. "169A.75" or "625 ILCS 5/11-501.2"."""
    return [
        cited.split(":", 2)[2].replace("_", " ").upper()
        for cited in revision.cites
        if cited.split(":", 2)[1] == Collection.STATUTES.value
    ]


def _section_chunks(
    entry: SourceRegistryEntry,
    revision: ProvisionRevision,
    location: SourceLocation,
    section: ParsedSection,
    scope: DocumentScope,
    numbers_in_text: bool,
) -> list[IndexedChunk]:
    """Chunk one section with the statute chunker, as if it were its own file.

    The heading line ("346.63 Operating under influence ...") lets the chunker
    find the section, so every chunk's context header names it.
    """
    heading_line = " ".join(filter(None, (section.designation, section.heading)))
    text = f"{heading_line}\n{section.text}"
    parsed = ParsedDocument(
        file_path=revision.revision_id,
        file_name=revision.canonical_citation,
        subfolder="statute",
        pages=[ParsedPage(page_number=1, text=text)],
        full_text=text,
        total_pages=1,
    )
    indexed: list[IndexedChunk] = []
    for ordinal, chunk in enumerate(c for c in chunk_document(parsed, text) if c.text.strip()):
        chunk_id = f"{revision.revision_id}#{ordinal}"
        base: dict[str, MetadataValue] = extract_metadata(chunk, parsed, scope)
        base["source_type"] = SOURCE_TYPES[entry.collection]
        if entry.collection is Collection.ADMINISTRATIVE_CODE:
            # A rule number such as "Trans 311.06" or "7502.0425" reads as a
            # statute number, so a rule lists only the statutes it links to.
            base["statute_numbers"] = ",".join(_cited_statute_numbers(revision))
        else:
            # Official headings can omit the section symbol required by text extraction.
            in_text = str(base["statute_numbers"]).split(",") if numbers_in_text else _cited_statute_numbers(revision)
            base["statute_numbers"] = ",".join(unique([section.designation, *filter(None, in_text)]))
        metadata = chunk_metadata(entry, revision, location, chunk_id, base)
        # Citations name the section and open it, not the chapter page it came from.
        metadata["title"] = revision.canonical_citation
        metadata["source_file"] = str(revision.publisher_url)
        metadata["hierarchy"] = " > ".join(level.describe() for level in revision.hierarchy)
        metadata["cites"] = ",".join(revision.cites)
        indexed.append(IndexedChunk(
            id=chunk_id,
            revision_id=revision.revision_id,
            document=embedding_text(chunk),
            metadata=metadata,
        ))
    return indexed
