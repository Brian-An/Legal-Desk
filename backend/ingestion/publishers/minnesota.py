"""Minnesota Office of the Revisor of Statutes: Minnesota Statutes and Minnesota Rules.

Both collections serve a whole chapter as one HTML page, and each section
or rule part on it becomes one provision revision with its own deep link
and subdivision or subpart anchors.

Statutes show text that takes effect later with a note naming the date:
"The amendment to subdivision 13 by Laws 2026, chapter 121, ... is effective
January 1, 2028." The page does not show the prior text, so only the shown
text is recorded, starting on that date. A note in a form the parser does
not recognize fails the extraction rather than letting not-yet-effective
text pass for current law.

Rule parts end with their statutory authority, a history of the State
Register issues and session laws that changed them ("8 SR 2186; L 2000 c
478 art 2 s 7; 35 SR 2014"), and the date the Revisor posted the part
("Published Electronically: June 29, 2011"). The history names no effective
dates, and the posting date is not one, so a rule part's effective dates
stay unknown. A block the parser does not recognize fails the extraction.
"""

import logging
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from backend.ingestion.adapters import DiscoveredFile, RelatedFiles
from backend.ingestion.extract import Extraction
from backend.ingestion.fetch import Fetcher
from backend.ingestion.publishers.common import (
    PUBLISHER_EXTRACTION_VERSION,
    ChapterPage,
    ParsedSection,
    SectionPart,
    build_extraction,
    check_edition,
    clean_text,
    unique,
)
from backend.sources.models import (
    Collection,
    DocumentedUpdate,
    FileFormat,
    HierarchyLevel,
    RevisionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    make_provision_id,
)

logger = logging.getLogger(__name__)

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
# Links to a statute section or rule part, e.g. "/statutes/cite/169A.52" or "/rules/6700.0700".
_MN_STATUTE_LINK = re.compile(r"^/statutes/cite/(\d+[A-Z]?\.\d+)/?$")
_MN_RULE_LINK = re.compile(r"^/rules/(\d{4}\.\d{4})/?$")


def _mn_date(value: str) -> date:
    return datetime.strptime(value, "%B %d, %Y").date()


def _mn_cites(jurisdiction: str, block: Tag) -> list[str]:
    """Provision IDs of the statute sections and rule parts a block links to, in order."""
    cited: list[str] = []
    for link in block.find_all("a", href=True):
        path = urlsplit(link["href"]).path
        if match := _MN_STATUTE_LINK.match(path):
            cited.append(make_provision_id(jurisdiction, Collection.STATUTES, match.group(1)))
        elif match := _MN_RULE_LINK.match(path):
            cited.append(make_provision_id(jurisdiction, Collection.ADMINISTRATIVE_CODE, match.group(1)))
    return cited


def _drop_permalinks(block: Tag) -> None:
    for permalink in block.find_all("a", class_="permalink"):
        permalink.decompose()


def _url(entry: SourceRegistryEntry, path: str) -> str:
    return urljoin(str(entry.discovery_url).rstrip("/") + "/", path)


# ---------------------------------------------------------------------------
# Statutes
# ---------------------------------------------------------------------------


class MinnesotaStatutesAdapter:
    """Statute chapters from www.revisor.mn.gov.

    ``discovery_url`` is the statutes root, ``https://www.revisor.mn.gov/statutes/``.
    Each covered chapter is read from ``cite/<chapter>/full``, and each
    section links to ``cite/<section>``, with subdivisions as fragments.
    """

    version = f"mn-revisor-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        return f"Minn. Stat. § {designation}"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        return [
            DiscoveredFile(format=FileFormat.HTML, url=_url(entry, f"cite/{chapter}/full"))
            for chapter in entry.coverage.units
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
        page = self.parse(entry, path.read_bytes())
        check_edition(entry, page.edition, str(location.url))
        if not page.sections:
            raise ValueError(f"{location.url} has no statute sections")
        return build_extraction(entry, document, location, page, self.citation)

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
        match = _MN_DESIGNATION.match(clean_text(heading_tag.get_text(" ")) if heading_tag else "")
        if match is None:
            raise ValueError(f"section {block.get('id')!r} has no designation heading")
        designation = match.group(1)
        history_note, notes = self._history_and_notes(block)
        effective_start, effective_end = self._effective_dates(designation, notes)
        cites = unique(_mn_cites(entry.jurisdiction, block))
        return ParsedSection(
            designation=designation,
            heading=match.group(2) or None,
            parts=self._parts(block, heading_tag),
            publisher_url=_url(entry, f"cite/{designation}"),
            history_note=history_note,
            effective_start=effective_start,
            effective_end=effective_end,
            cites=cites,
        )

    def _parts(self, block: Tag, heading_tag: Tag) -> tuple[SectionPart, ...]:
        """The section's subdivisions, or its paragraphs when it has none."""
        parts: list[SectionPart] = []
        for child in block.find_all(recursive=False):
            if "subd" in (child.get("class") or []):
                parts.append(self._subdivision(child))
            elif child.name == "p" and child is not heading_tag:
                parts.append(SectionPart(text=clean_text(child.get_text(" "))))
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
            notes.append(clean_text(paragraph.get_text(" ")))
        history_note = clean_text(history.get_text(" ")).removeprefix("History:").strip() or None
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
        number = _MN_SUBD_NUMBER.match(clean_text(number_tag.get_text(" "))) if number_tag else None
        _drop_permalinks(block)
        lines = [clean_text(number_tag.get_text(" "))] if number_tag else []
        lines += [clean_text(p.get_text(" ")) for p in block.find_all("p")]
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
        _drop_permalinks(block)
        number = block.find(["b", "h1"])
        designation = clean_text(number.get_text(" ")) if number else ""
        if not _MN_DESIGNATION.match(designation):
            raise ValueError(f"repealed section {block.get('id')!r} has no designation")
        text = clean_text(block.get_text(" ")).removeprefix(designation).strip()
        return ParsedSection(
            designation=designation,
            heading=None,
            parts=(SectionPart(text=text or "Repealed."),),
            publisher_url=_url(entry, f"cite/{designation}"),
            status=RevisionStatus.REPEALED,
            history_note=text or None,
        )


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

# "CHAPTER 7502, INTOXICATION TESTING; TRAINING"
_MN_CHAPTER_TITLE = re.compile(r"^CHAPTER (\w+),\s*(.+)$")
_MN_PART_ID = re.compile(r"^rule\.(\d{4}\.\d{4})$")
# The numbered blocks of a rule part, outermost first, with the heading that
# numbers each and how a pinpoint names it: "subp. 1, item A, subitem (1), unit (a)".
_MN_RULE_BLOCKS: dict[str, tuple[str, str]] = {
    "subp": ("subp_no", "subp."),
    "item": ("item_no", "item"),
    "subitem": ("subitem_no", "subitem"),
    "unit": ("unit_no", "unit"),
    "subunit": ("subunit_no", "subunit"),
}
# "Subpart 1." or "Subp. 2a." -> "1", "2a"; "A." -> "A"; "(1)" stays "(1)".
_MN_BLOCK_NUMBER = re.compile(r"^(?:Subpart|Subp\.)\s*(\w+)\.$|^(\w+)\.$|^(\(\w+\))$")
# Blocks that follow a rule part and describe it.
_MN_PART_NOTES = {"stat_auth", "history", "published"}


class _MnPartBuilder:
    """One rule part and the authority, history, and posting date that follow it."""

    def __init__(self, entry: SourceRegistryEntry, block: Tag, group: HierarchyLevel | None):
        self.entry = entry
        self.block = block
        self.group = group
        self.cites = _mn_cites(entry.jurisdiction, block)
        self.history: str | None = None
        self.published: date | None = None

    def read_note(self, kind: str, block: Tag) -> None:
        text = clean_text(block.get_text(" "))
        if kind == "stat_auth":
            self.cites += _mn_cites(self.entry.jurisdiction, block)
        elif kind == "history":
            self.history = text.removeprefix("History:").strip() or None
        elif kind == "published":
            self.published = _mn_date(text.removeprefix("Published Electronically:").strip())

    def section(self) -> ParsedSection:
        designation = _MN_PART_ID.match(self.block["id"]).group(1)
        headnote = self.block.find("h1", class_="headnote", recursive=False)
        if headnote is None:
            raise ValueError(f"part {designation} has no headnote")
        repealed = "repealed" in (headnote.get("class") or [])
        heading = clean_text(headnote.get_text(" ")).removeprefix(designation).strip() or None
        _drop_permalinks(self.block)
        parts = self._parts(self.block, label="")
        if not parts:
            raise ValueError(f"part {designation} has no text")
        history = self.history
        return ParsedSection(
            designation=designation,
            heading=None if repealed else heading,
            parts=tuple(parts),
            publisher_url=_url(self.entry, designation),
            status=RevisionStatus.REPEALED if repealed else RevisionStatus.ACTIVE,
            history_note=history,
            updates=tuple(
                DocumentedUpdate(citation=citation)
                for citation in (item.strip() for item in (history or "").split(";"))
                if citation
            ),
            publication_date=self.published,
            hierarchy=(self.group,) if self.group else (),
            cites=unique(self.cites),
        )

    def _parts(self, block: Tag, label: str) -> list[SectionPart]:
        """``block``'s own words as one part, followed by each numbered block inside it."""
        lines: list[str] = []
        nested: list[SectionPart] = []
        for child in block.find_all(recursive=False):
            classes = child.get("class") or []
            kind = next((name for name in _MN_RULE_BLOCKS if name in classes), None)
            if child.name == "div" and kind is not None:
                nested += self._numbered(child, kind, label)
            elif "headnote" in classes and child.name == "h1":
                continue
            elif any(name.endswith("_no") for name in classes):
                continue
            elif text := clean_text(child.get_text(" ")):
                lines.append(text)
        own = [SectionPart(text=" ".join(lines), label=label, url_fragment=block.get("id") if label else None)] if lines else []
        return own + nested

    def _numbered(self, block: Tag, kind: str, parent: str) -> list[SectionPart]:
        number_class, name = _MN_RULE_BLOCKS[kind]
        number_tag = block.find(class_=number_class, recursive=False)
        shown = clean_text(number_tag.get_text(" ")) if number_tag else ""
        match = _MN_BLOCK_NUMBER.match(shown)
        if match is None:
            raise ValueError(f"{block.get('id')!r} has no {name} number")
        number = next(group for group in match.groups() if group)
        label = f"{parent}, {name} {number}" if parent else f"{name} {number}"
        parts = self._parts(block, label)
        # The number as the page shows it ("Subp. 2a.", "A.") leads the block's own words.
        if parts and parts[0].label == label:
            parts[0] = SectionPart(text=f"{shown} {parts[0].text}", label=label, url_fragment=parts[0].url_fragment)
        else:
            parts.insert(0, SectionPart(text=shown, label=label, url_fragment=block.get("id")))
        return parts


class MinnesotaRulesAdapter:
    """Minnesota Rules chapters from www.revisor.mn.gov.

    ``discovery_url`` is the rules root, ``https://www.revisor.mn.gov/rules/``.
    The numerical catalog links each covered chapter's table of parts, which links the
    full chapter text and the Revisor's authenticated PDF of the chapter,
    whose address changes with each posting. Each part links to
    ``<root><part>``, with subparts and items as fragments.
    """

    version = f"mn-revisor-rules-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        return f"Minn. R. {designation}"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        catalog_url = _url(entry, "numerical/")
        catalog = BeautifulSoup(fetcher.get_bytes(catalog_url), "html.parser")
        files: list[DiscoveredFile] = []
        for chapter in entry.coverage.units:
            link = catalog.find("a", string=chapter, href=True)
            if link is None:
                raise ValueError(f"chapter {chapter} is missing from the numerical catalog")
            table_url = urljoin(catalog_url, link["href"])
            table = BeautifulSoup(fetcher.get_bytes(table_url), "html.parser")
            full = table.find("a", string="Full Chapter Text")
            if full is None:
                raise ValueError(f"the table of parts of chapter {chapter} has no full chapter text")
            files.append(DiscoveredFile(format=FileFormat.HTML, url=urljoin(table_url, full["href"])))
            if FileFormat.PDF in entry.formats:
                pdf = table.find("a", class_="pdf_doc_type_link")
                if pdf is None:
                    raise ValueError(f"the table of parts of chapter {chapter} has no PDF")
                files.append(DiscoveredFile(format=FileFormat.PDF, url=urljoin(table_url, pdf["href"])))
        return files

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
        # The PDF is archived as the official copy, not indexed: its text repeats the HTML.
        if document.format is FileFormat.PDF:
            return Extraction(revisions=(), chunks=())
        page = self.parse(entry, path.read_bytes())
        if not page.sections:
            raise ValueError(f"{location.url} has no rule parts")
        return build_extraction(entry, document, location, page, self.citation)

    def parse(self, entry: SourceRegistryEntry, html: bytes) -> ChapterPage:
        soup = BeautifulSoup(html, "html.parser")
        rule = soup.find("div", id="xtend")
        first = rule.find("div", class_="part") if rule else None
        if first is None:
            raise ValueError("the page has no rule parts")
        hierarchy = self._hierarchy(entry, rule)

        builders: list[_MnPartBuilder] = []
        group: HierarchyLevel | None = None
        for block in first.parent.find_all(recursive=False):
            classes = set(block.get("class") or [])
            if block.name == "h1" and "fgh" in classes:
                group = HierarchyLevel(label=clean_text(block.get_text(" ")))
            elif block.name == "div" and "part" in classes:
                builders.append(_MnPartBuilder(entry, block, group))
            elif kind := next(iter(classes & _MN_PART_NOTES), None):
                if not builders:
                    raise ValueError(f"a {kind} block precedes every rule part")
                builders[-1].read_note(kind, block)
            elif not ({"chapter_no", "agency"} & classes or block.get("id") == "chapter_analysis"):
                raise ValueError(f"unrecognized block {clean_text(block.get_text(' '))[:80]!r}")

        sections = [builder.section() for builder in builders]
        listed = [a.get_text(strip=True) for a in rule.select("#chapter_analysis a[href^='#rule.']")]
        parsed = {section.designation for section in sections}
        if missing := [designation for designation in listed if designation not in parsed]:
            raise ValueError(f"the table of parts lists {', '.join(missing)}, which the page does not show")
        return ChapterPage(sections=sections, hierarchy=hierarchy)

    @staticmethod
    def _hierarchy(entry: SourceRegistryEntry, rule: Tag) -> tuple[HierarchyLevel, ...]:
        """The agency and chapter that the page heads with."""
        title = rule.find("h2", class_="chapter_no")
        match = _MN_CHAPTER_TITLE.match(clean_text(title.get_text(" "))) if title else None
        if match is None:
            raise ValueError("the page has no chapter title")
        chapter = HierarchyLevel(
            label=f"Chapter {match.group(1)}", heading=match.group(2), url=_url(entry, f"{match.group(1)}/"),
        )
        agency = rule.find("h3", class_="agency")
        link = agency.find("a", href=True) if agency else None
        if link is None:
            return (chapter,)
        return (HierarchyLevel(label=clean_text(link.get_text(" ")), url=_url(entry, link["href"])), chapter)
