"""Adapters for official statute publishers: Wisconsin LRB and the Minnesota Revisor.

Both publishers serve a whole chapter as one HTML page, so a sync downloads
one page per chapter listed in the registry coverage, and each section on
it becomes one provision revision with its own deep link and pinpoint
anchors. The Wisconsin chapter PDF is archived beside its HTML: the HTML
renders statutory forms as loose lines, so sections holding one link to
the PDF as well.

Effective dates are read only where the publisher states them. Both
publishers show text that takes effect later, with a note naming the date:

- Wisconsin: "Sub. (1) is shown as amended eff. 1-4-27 by 2025 Wis. Act 196.
  Prior to 1-4-27 it reads: ..." The shown text starts on that date, and the
  prior text, rebuilt from the note, ends on it.
- Minnesota: "The amendment to subdivision 13 by Laws 2026, chapter 121, ...
  is effective January 1, 2028." The page does not show the prior text, so
  only the shown text is recorded, starting on that date.

A note in a form these parsers do not recognize fails the extraction rather
than letting not-yet-effective text pass for current law.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from functools import partial
from pathlib import Path
from typing import ClassVar
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from backend.ingestion.adapters import DiscoveredFile, SourceAdapter
from backend.ingestion.chunking import chunk_document
from backend.ingestion.extract import (
    Extraction,
    IndexedChunk,
    MetadataValue,
    chunk_metadata,
    embedding_text,
)
from backend.ingestion.fetch import Fetcher
from backend.ingestion.metadata import DocumentScope, extract_metadata, infer_source_type
from backend.ingestion.parser import ParsedDocument, ParsedPage
from backend.sources.models import (
    FileFormat,
    PinpointAnchor,
    ProvisionRevision,
    RevisionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    make_provision_id,
)

logger = logging.getLogger(__name__)

# Bump when the output of either adapter's ``extract`` changes, so cached extractions are rebuilt.
PUBLISHER_EXTRACTION_VERSION = 2


# ---------------------------------------------------------------------------
# Parsed sections and their revisions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SectionPart:
    """One block of a section's text, such as a subsection, in reading order."""

    text: str
    # The pinpoint as cited, e.g. "(1)(a)" or "subd. 2"; empty for text that
    # is not a pinpoint of its own, such as a section's opening words.
    label: str = ""
    url: str | None = None
    url_fragment: str | None = None


@dataclass(frozen=True)
class ParsedSection:
    """One section as a publisher page shows it, with the dates the page states."""

    designation: str
    heading: str | None
    parts: tuple[SectionPart, ...]
    publisher_url: str
    status: RevisionStatus = RevisionStatus.ACTIVE
    history_note: str | None = None
    effective_start: date | None = None
    effective_end: date | None = None
    # Extra anchors, such as the archived PDF for material the HTML cannot lay out.
    extra_anchors: tuple[PinpointAnchor, ...] = ()

    @property
    def text(self) -> str:
        return "\n".join(part.text for part in self.parts)


@dataclass(frozen=True)
class ChapterPage:
    """A chapter page's sections and the edition facts it states."""

    sections: list[ParsedSection] = field(default_factory=list)
    edition: str | None = None
    publication_date: date | None = None


def _clean(text: str) -> str:
    """Collapse whitespace and drop the spaces HTML links leave before punctuation."""
    text = " ".join(text.split())
    text = re.sub(r"\s+([,.;:)\]])", r"\1", text)
    return re.sub(r"([(\[])\s+", r"\1", text)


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
    citation_prefix: str,
) -> Extraction:
    """Revisions for every parsed section, and index chunks for the active ones.

    A repealed section is kept as a revision, so its provision does not look
    removed, but has no chunks to retrieve.
    """
    revisions: list[ProvisionRevision] = []
    chunks: list[IndexedChunk] = []
    scope = DocumentScope(jurisdiction=entry.jurisdiction, agency=entry.agency or "")
    for section in page.sections:
        revision = ProvisionRevision(
            provision_id=make_provision_id(entry.jurisdiction, entry.collection, section.designation),
            status=section.status,
            text=section.text,
            canonical_citation=f"{citation_prefix} {section.designation}",
            heading=section.heading,
            publisher_url=section.publisher_url,
            source_sha256=document.sha256,
            publication_date=page.publication_date,
            effective_start=section.effective_start,
            effective_end=section.effective_end,
            history_note=section.history_note,
            anchors=_anchors(section),
        )
        revisions.append(revision)
        if revision.status is RevisionStatus.ACTIVE:
            chunks.extend(_section_chunks(entry, revision, location, section, scope))
    return Extraction(revisions=tuple(revisions), chunks=tuple(chunks))


def _section_chunks(
    entry: SourceRegistryEntry,
    revision: ProvisionRevision,
    location: SourceLocation,
    section: ParsedSection,
    scope: DocumentScope,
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
        base["source_type"] = infer_source_type(parsed.subfolder)
        metadata = chunk_metadata(entry, revision, location, chunk_id, base)
        # Citations name the section and open it, not the chapter page it came from.
        metadata["title"] = revision.canonical_citation
        metadata["source_file"] = str(revision.publisher_url)
        indexed.append(IndexedChunk(
            id=chunk_id,
            revision_id=revision.revision_id,
            document=embedding_text(chunk),
            metadata=metadata,
        ))
    return indexed


def _check_edition(entry: SourceRegistryEntry, stated: str | None, url: str) -> None:
    expected = entry.coverage.edition
    if expected and stated and stated != expected:
        logger.warning(
            f"{entry.source_id}: {url} is the {stated} edition, but the registry coverage says {expected}; "
            "update coverage.edition and coverage.current_through"
        )


# ---------------------------------------------------------------------------
# Wisconsin Legislative Reference Bureau
# ---------------------------------------------------------------------------

# "2023-24 Wisconsin Statutes updated through ... (Published 12-4-26)"
_WI_BANNER = re.compile(r"Wisconsin Statutes updated")
_WI_EDITION = re.compile(r"(\d{4}-\d{2}) Wisconsin Statutes updated through")
_WI_PUBLISHED = re.compile(r"\(Published (\d{1,2}-\d{1,2}-\d{2,4})\)")
# "Sub. (1) is shown as amended eff. 1-4-27 by 2025 Wis. Act 196. Prior to 1-4-27 it reads:"
_WI_EFFECTIVE_NOTE = re.compile(
    r"^NOTE:\s*(?P<target>(?:Subs?|Pars?|Subds?)\.\s*[^ ].*?|This section|Section [\w.]+)"
    r"\s+is shown as (?P<action>amended|created|repealed and recreated|renumbered and amended)"
    r"\s+eff\.\s*(?P<date>\d{1,2}-\d{1,2}-\d{2,4})\s+by\s+(?P<act>.+?)\.\s*"
    r"(?P<prior>Prior to \S+ it reads:)?\s*$"
)
_WI_STATUTE_TEXT = re.compile(r"^qsatxt_")


def _wi_date(value: str) -> date:
    """A Wisconsin "M-D-YY" date; two-digit years are 20YY."""
    month, day, year = (int(n) for n in value.split("-"))
    return date(year + 2000 if year < 100 else year, month, day)


def _wi_label(target: str) -> str:
    """'Sub. (1) (a)' -> '(1)(a)'."""
    return re.sub(r"^(?:Subs?|Pars?|Subds?)\.\s*", "", target).replace(" ", "")


def _wi_text(div: Tag) -> str:
    """A statute block's text without the site's hidden reference labels."""
    for reference in div.select(".reference"):
        reference.decompose()
    return _clean(div.get_text(" "))


def _wi_banner(soup: BeautifulSoup) -> tuple[str | None, date | None]:
    """The edition and publication date the page's banner states."""
    banner = soup.find(string=_WI_BANNER)
    text = _clean(banner.parent.parent.get_text(" ")) if banner else ""
    edition = _WI_EDITION.search(text)
    published = _WI_PUBLISHED.search(text)
    return (edition.group(1) if edition else None, _wi_date(published.group(1)) if published else None)


@dataclass
class _WiSectionBuilder:
    """Collects one section's blocks as they appear on the chapter page."""

    designation: str
    # Builds the publisher link for a pinpoint such as "346.63(1)(a)".
    link: Callable[[str], str]
    heading: str | None = None
    parts: list[SectionPart] = field(default_factory=list)
    history: str | None = None
    has_form: bool = False
    # (note text, prior text parts) for each effective-date note.
    notes: list[tuple[str, list[str]]] = field(default_factory=list)
    # The note whose prior text the following blocks continue, if any.
    pending_note: tuple[str, list[str]] | None = None

    def read(self, kind: str, div: Tag) -> None:
        """Add one block, by its site class, e.g. "qsatxt_2subsect"."""
        if kind != "qsnote_subsect":
            self.pending_note = None
        if kind == "qsatxt_1sect":
            self._read_section(div)
        elif _WI_STATUTE_TEXT.match(kind):
            self._read_statute_text(div)
        elif reader := self._NOTE_READERS.get(kind):
            reader(self, div)

    def _read_section(self, div: Tag) -> None:
        title = div.find(class_="qstitle_sect")
        self.heading = _clean(title.get_text(" ")) if title else None
        for span in div.select(".qsnum_sect, .qstitle_sect"):
            span.decompose()
        if opening := _wi_text(div):
            self.parts.append(SectionPart(text=opening))

    def _read_statute_text(self, div: Tag) -> None:
        reference = div.find("a", class_="reference")
        pinpoint = _clean(reference.get_text()) if reference else ""
        label = pinpoint.removeprefix(self.designation)
        self.parts.append(SectionPart(text=_wi_text(div), label=label, url=self.link(pinpoint) if label else None))

    def _read_form(self, div: Tag) -> None:
        # Lines of a statutory form, which the HTML cannot lay out.
        self.parts.append(SectionPart(text=_wi_text(div)))
        self.has_form = True

    def _read_history(self, div: Tag) -> None:
        self.history = _wi_text(div).removeprefix("History:").strip() or None

    def _read_note(self, div: Tag) -> None:
        reference = div.find(class_="reference")
        if reference and "Effective date" in reference.get_text():
            self.pending_note = (_wi_text(div), [])
            self.notes.append(self.pending_note)

    def _read_prior_text(self, div: Tag) -> None:
        if self.pending_note is not None:
            self.pending_note[1].append(_wi_text(div))

    # Blocks other than statute text; annotations and cross-references are not read.
    _NOTE_READERS: ClassVar[dict[str, Callable[["_WiSectionBuilder", Tag], None]]] = {
        "qsanomaly": _read_form,
        "qsnote_history": _read_history,
        "qsnote_note": _read_note,
        "qsnote_subsect": _read_prior_text,
    }


class WisconsinStatutesAdapter:
    """Chapters from docs.legis.wisconsin.gov.

    ``discovery_url`` is the statutes root, e.g.
    ``https://docs.legis.wisconsin.gov/statutes/statutes``. Each covered
    chapter is read from ``<root>/<chapter>?view=section`` (the whole
    chapter, where the plain chapter URL shows only a window of it), and its
    PDF from ``/document/statutes/<chapter>.pdf``.
    """

    version = f"wi-lrb-{PUBLISHER_EXTRACTION_VERSION}"
    citation_prefix = "Wis. Stat. §"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        root = str(entry.discovery_url).rstrip("/")
        files: list[DiscoveredFile] = []
        for chapter in entry.coverage.units:
            files.append(DiscoveredFile(format=FileFormat.HTML, url=f"{root}/{chapter}?view=section"))
            if FileFormat.PDF in entry.formats:
                files.append(DiscoveredFile(format=FileFormat.PDF, url=self._pdf_url(entry, chapter)))
        return files

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
    ) -> Extraction:
        # The PDF is archived for reading, not indexed: its text repeats the HTML.
        if document.format is FileFormat.PDF:
            return Extraction(revisions=(), chunks=())
        page = self.parse(entry, path.read_bytes())
        _check_edition(entry, page.edition, str(location.url))
        if not page.sections:
            raise ValueError(f"{location.url} has no statute sections")
        return build_extraction(entry, document, location, page, self.citation_prefix)

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    def _origin(self, entry: SourceRegistryEntry) -> str:
        url = urlsplit(str(entry.discovery_url))
        return f"{url.scheme}://{url.netloc}"

    def _pdf_url(self, entry: SourceRegistryEntry, chapter: str) -> str:
        return f"{self._origin(entry)}/document/statutes/{chapter}.pdf"

    def _section_url(self, entry: SourceRegistryEntry, pinpoint: str) -> str:
        return f"{self._origin(entry)}/document/statutes/{pinpoint}"

    def parse(self, entry: SourceRegistryEntry, html: bytes) -> ChapterPage:
        soup = BeautifulSoup(html, "html.parser")
        edition, publication_date = _wi_banner(soup)
        body = soup.find("div", class_="statutes")
        if body is None:
            raise ValueError("the page has no statutes body")

        builders: dict[str, _WiSectionBuilder] = {}
        previous: _WiSectionBuilder | None = None
        for div in body.find_all("div", attrs={"data-section": True}):
            classes = div.get("class") or []
            kind = classes[0] if classes else ""
            if kind == "qstoc_entry":
                continue
            designation = div["data-section"]
            builder = builders.setdefault(
                designation, _WiSectionBuilder(designation, link=partial(self._section_url, entry)),
            )
            # Prior text follows its note directly, so another section's block ends it.
            if previous is not None and previous is not builder:
                previous.pending_note = None
            builder.read(kind, div)
            previous = builder

        sections = [
            revision_section
            for builder in builders.values()
            for revision_section in _wi_apply_notes(self._section(entry, builder), builder.notes)
        ]
        return ChapterPage(sections=sections, edition=edition, publication_date=publication_date)

    def _section(self, entry: SourceRegistryEntry, builder: _WiSectionBuilder) -> ParsedSection:
        extra: tuple[PinpointAnchor, ...] = ()
        if builder.has_form and FileFormat.PDF in entry.formats:
            chapter = builder.designation.split(".", 1)[0]
            extra = (PinpointAnchor(label="chapter PDF", url=self._pdf_url(entry, chapter)),)
        return ParsedSection(
            designation=builder.designation,
            heading=builder.heading,
            parts=tuple(builder.parts),
            publisher_url=self._section_url(entry, builder.designation),
            history_note=builder.history,
            extra_anchors=extra,
        )


def _wi_apply_notes(section: ParsedSection, notes: list[tuple[str, list[str]]]) -> list[ParsedSection]:
    """The section as shown, plus the text in force before a stated effective date.

    Supports one effective-date note per section. The shown text starts on
    the note's date. When the note gives the prior text of a subsection, or
    the subsection is newly created, the prior revision is the section with
    that subsection restored or left out, ending on that date.
    """
    if not notes:
        return [section]
    if len(notes) > 1:
        raise ValueError(f"{section.designation}: more than one effective-date note")
    note, prior_text = notes[0]
    match = _WI_EFFECTIVE_NOTE.match(note)
    if match is None:
        raise ValueError(f"{section.designation}: unrecognized effective-date note {note!r}")
    effective = _wi_date(match["date"])
    shown = replace(section, effective_start=effective)
    if match["target"].startswith(("This section", "Section")):
        if match["action"] != "created":
            raise ValueError(f"{section.designation}: unsupported effective-date note {note!r}")
        return [shown]
    prior = replace(section, parts=_wi_prior_parts(section, match, prior_text), effective_end=effective)
    return [prior, shown]


def _wi_prior_parts(section: ParsedSection, match: re.Match[str], prior_text: list[str]) -> tuple[SectionPart, ...]:
    """The section's parts before the noted subsection changed: restored, or left out if newly created."""
    target = match["target"]
    label = _wi_label(target)
    targeted = [i for i, part in enumerate(section.parts) if part.label.startswith(label)]
    if not targeted:
        raise ValueError(f"{section.designation}: effective-date note names {target}, which the page does not show")
    if match["action"] == "created":
        replacement: tuple[SectionPart, ...] = ()
    elif match["prior"] and prior_text:
        # The prior text keeps the subsection's own link; the publisher has no
        # separate address for text that is no longer shown.
        url = section.parts[targeted[0]].url
        replacement = (SectionPart(text=_clean(" ".join(prior_text)), label=label, url=url),)
    else:
        raise ValueError(f"{section.designation}: effective-date note gives no prior text: {match.string!r}")
    kept = [part for i, part in enumerate(section.parts) if i not in targeted]
    first = targeted[0]
    return (*kept[:first], *replacement, *kept[first:])


# ---------------------------------------------------------------------------
# Minnesota Office of the Revisor of Statutes
# ---------------------------------------------------------------------------

_MN_EDITION = re.compile(r"^\s*(\d{4}) Minnesota Statutes\s*$")
_MN_DESIGNATION = re.compile(r"^(\d+[A-Z]?\.\d+)\s*(.*)$")
_MN_SUBD_NUMBER = re.compile(r"^(?:Subdivision|Subd\.)\s*(\w+)\.")
# "This section, as added by Laws 2026, chapter 97, ..., is effective January 1, 2028."
# "The amendment to subdivision 13 by Laws 2026, chapter 121, ..., is effective January 1, 2028."
# "This section expires June 30, 2027."
_MN_EFFECTIVE_NOTE = re.compile(
    r"^NOTE:\s*(?:This section|The amendments? to (?P<subject>subdivisions? [\w, ]+?))\b"
    r".*?\bis effective (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4})\b"
)
_MN_EXPIRES_NOTE = re.compile(r"^NOTE:\s*This section expires (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4})\b")


def _mn_date(value: str) -> date:
    return datetime.strptime(value, "%B %d, %Y").date()


class MinnesotaStatutesAdapter:
    """Chapters from www.revisor.mn.gov.

    ``discovery_url`` is the statutes root, ``https://www.revisor.mn.gov/statutes/``.
    Each covered chapter is read from ``cite/<chapter>/full``, and each
    section links to ``cite/<section>``, with subdivisions as fragments.
    """

    version = f"mn-revisor-{PUBLISHER_EXTRACTION_VERSION}"
    citation_prefix = "Minn. Stat. §"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        return [
            DiscoveredFile(format=FileFormat.HTML, url=self._url(entry, f"cite/{chapter}/full"))
            for chapter in entry.coverage.units
        ]

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
    ) -> Extraction:
        page = self.parse(entry, path.read_bytes())
        _check_edition(entry, page.edition, str(location.url))
        if not page.sections:
            raise ValueError(f"{location.url} has no statute sections")
        return build_extraction(entry, document, location, page, self.citation_prefix)

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    def _url(self, entry: SourceRegistryEntry, path: str) -> str:
        return urljoin(str(entry.discovery_url).rstrip("/") + "/", path)

    def parse(self, entry: SourceRegistryEntry, html: bytes) -> ChapterPage:
        soup = BeautifulSoup(html, "html.parser")
        edition = next(
            (m.group(1) for h1 in soup.find_all("h1") if (m := _MN_EDITION.match(h1.get_text()))),
            None,
        )
        sections: list[ParsedSection] = []
        for block in soup.find_all("div", class_=["section", "sr", "sr_by_subd"]):
            classes = block.get("class") or []
            if "section" in classes:
                sections.append(self._section(entry, block))
            else:
                sections.append(self._repealed(entry, block))
        return ChapterPage(sections=sections, edition=edition)

    def _section(self, entry: SourceRegistryEntry, block: Tag) -> ParsedSection:
        heading_tag = block.find("h1", class_="shn")
        match = _MN_DESIGNATION.match(_clean(heading_tag.get_text(" ")) if heading_tag else "")
        if match is None:
            raise ValueError(f"section {block.get('id')!r} has no designation heading")
        designation = match.group(1)
        history_note, notes = self._history_and_notes(block)
        effective_start, effective_end = self._effective_dates(designation, notes)
        return ParsedSection(
            designation=designation,
            heading=match.group(2) or None,
            parts=self._parts(block, heading_tag),
            publisher_url=self._url(entry, f"cite/{designation}"),
            history_note=history_note,
            effective_start=effective_start,
            effective_end=effective_end,
        )

    def _parts(self, block: Tag, heading_tag: Tag) -> tuple[SectionPart, ...]:
        """The section's subdivisions, or its paragraphs when it has none."""
        parts: list[SectionPart] = []
        for child in block.find_all(recursive=False):
            if "subd" in (child.get("class") or []):
                parts.append(self._subdivision(child))
            elif child.name == "p" and child is not heading_tag:
                parts.append(SectionPart(text=_clean(child.get_text(" "))))
        return tuple(part for part in parts if part.text)

    @staticmethod
    def _history_and_notes(block: Tag) -> tuple[str | None, list[str]]:
        """The history that follows a section, and the NOTEs that follow its history."""
        history = block.find_next_sibling()
        if history is None or "history" not in (history.get("class") or []):
            return None, []
        notes: list[str] = []
        for paragraph in history.find_next_siblings():
            if paragraph.name != "p":
                break
            notes.append(_clean(paragraph.get_text(" ")))
        history_note = _clean(history.get_text(" ")).removeprefix("History:").strip() or None
        return history_note, [note for note in notes if note.startswith("NOTE:")]

    def _effective_dates(self, designation: str, notes: list[str]) -> tuple[date | None, date | None]:
        effective_start: date | None = None
        effective_end: date | None = None
        for note in notes:
            start, end = self._note_dates(designation, note)
            effective_start = start or effective_start
            effective_end = end or effective_end
        return effective_start, effective_end

    @staticmethod
    def _subdivision(block: Tag) -> SectionPart:
        number_tag = block.find("h2", class_="subd_no")
        number = _MN_SUBD_NUMBER.match(_clean(number_tag.get_text(" "))) if number_tag else None
        for permalink in block.find_all("a", class_="permalink"):
            permalink.decompose()
        lines = [_clean(number_tag.get_text(" "))] if number_tag else []
        lines += [_clean(p.get_text(" ")) for p in block.find_all("p")]
        return SectionPart(
            text=" ".join(line for line in lines if line),
            label=f"subd. {number.group(1)}" if number else "",
            url_fragment=block.get("id"),
        )

    @staticmethod
    def _note_dates(designation: str, note: str) -> tuple[date | None, date | None]:
        """(effective start, effective end) that a section's NOTE states."""
        if match := _MN_EFFECTIVE_NOTE.match(note):
            if match["subject"]:
                logger.warning(
                    f"{designation}: the amendment to {match['subject']} takes effect {match['date']}; "
                    "the page does not show the text in force until then, so the section is indexed from that date"
                )
            return _mn_date(match["date"]), None
        if match := _MN_EXPIRES_NOTE.match(note):
            return None, _mn_date(match["date"])
        raise ValueError(f"{designation}: unrecognized note {note!r}")

    def _repealed(self, entry: SourceRegistryEntry, block: Tag) -> ParsedSection:
        """A repealed or renumbered section, from its stub or its repealed subdivisions."""
        for permalink in block.find_all("a", class_="permalink"):
            permalink.decompose()
        number = block.find(["b", "h1"])
        designation = _clean(number.get_text(" ")) if number else ""
        if not _MN_DESIGNATION.match(designation):
            raise ValueError(f"repealed section {block.get('id')!r} has no designation")
        text = _clean(block.get_text(" ")).removeprefix(designation).strip()
        return ParsedSection(
            designation=designation,
            heading=None,
            parts=(SectionPart(text=text or "Repealed."),),
            publisher_url=self._url(entry, f"cite/{designation}"),
            status=RevisionStatus.REPEALED,
            history_note=text or None,
        )


# Adapters for the registry's official statute sources, by source_id.
PUBLISHER_ADAPTERS: dict[str, SourceAdapter] = {
    "wi-statutes": WisconsinStatutesAdapter(),
    "mn-statutes": MinnesotaStatutesAdapter(),
}
