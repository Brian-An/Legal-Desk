"""Illinois General Assembly: the Illinois Compiled Statutes and the Illinois Administrative Code.

Statutes. The download repository's "Section Sequence.txt" lists every
document of the ILCS in order, with the article headings each section sits
under. A covered unit names one of those headings, e.g. "625 ILCS 5/Ch. 11
Art. V", and each section under it is read from its own page on
www.ilga.gov. A section ends with a source note listing the Public Acts
that changed it and when each took effect: "(Source: P.A. 101-363, eff.
8-9-19; 102-982, eff. 7-1-23.)". The text shown took effect when the last
of them did.

The General Assembly compiles amendments before they take effect, and warns
that "the version of the law that is currently in effect may have already
been removed". So a section whose note lists an Act effective after the
coverage's ``current_through`` date is reconciled with that Act, which
prints the section with removed words struck through and new words
underlined. The Act's new text must match the section, and its old text is
then the prior provision, in force until the Act takes effect. Where the
page itself shows both ("(Text of Section before amendment by P.A.
104-695)" and "after"), the Act must match both. Versions that do not
reconcile, and versions the General Assembly could not combine ("(Text of
Section from P.A. ...)"), are kept without dates or chunks, so they never
answer as current law.

Rules. The Joint Committee on Administrative Rules lists a Part's sections
on one page and serves each section as its own page. A section ends with a
source note naming the Illinois Register notice that last changed it and
when that change took effect: "(Source: Amended at 46 Ill. Reg. 14363,
effective July 28, 2022)". The Part's SOURCE line lists every notice. A
section's note must agree with it, and a section without a note dates from
the notice that adopted the Part. Emergency rules expire on their own and
their pages do not show the text they displace, so a section under one is
kept unresolved, as is one whose note the Part's notices do not list.
"""

import logging
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString, Tag

from backend.ingestion.adapters import DiscoveredFile, RelatedFiles
from backend.ingestion.extract import Extraction
from backend.ingestion.fetch import Fetcher
from backend.ingestion.publishers.common import (
    PUBLISHER_EXTRACTION_VERSION,
    ChapterPage,
    ParsedSection,
    SectionPart,
    build_extraction,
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
    UpdateKind,
    make_provision_id,
)

logger = logging.getLogger(__name__)

ILGA = "https://www.ilga.gov"

# "625 ILCS 5/11-501.2" and "20 Ill. Adm. Code 1286.10", as the text cites them.
_IL_STATUTE_CITE = re.compile(r"\b(\d{1,4}) ILCS (\d+(?:\.\d+)?)/(\d(?:[\w.-]*[A-Za-z0-9])?)")
_IL_RULE_CITE = re.compile(r"\b(\d{1,3}) Ill\. Adm\. Code (\d{1,4})\.(\d+)\b")


def il_cites(jurisdiction: str, text: str) -> list[str]:
    """Provision IDs of the statute sections and rule sections ``text`` cites, in order."""
    found: list[tuple[int, str]] = [
        (m.start(), make_provision_id(jurisdiction, Collection.STATUTES, f"{m[1]} ILCS {m[2]}/{m[3]}"))
        for m in _IL_STATUTE_CITE.finditer(text)
    ]
    found += [
        (m.start(), make_provision_id(jurisdiction, Collection.ADMINISTRATIVE_CODE, f"{m[1]} Ill. Adm. Code {m[2]}.{m[3]}"))
        for m in _IL_RULE_CITE.finditer(text)
    ]
    return [cited for _, cited in sorted(found)]


def _url_name(location: SourceLocation) -> str:
    return unquote(PurePosixPath(urlsplit(str(location.url)).path).name)


# ---------------------------------------------------------------------------
# Statutes
# ---------------------------------------------------------------------------

# A unit as covered, e.g. "625 ILCS 5/Ch. 11 Art. V", or a whole act, "725 ILCS 5/".
_IL_UNIT = re.compile(r"^(?P<chapter>\d{1,4}) ILCS (?P<act>\d+(?:\.\d)?)/(?P<heading>.*)$")
# "(625 ILCS 5/11-501) (from Ch. 95 1/2, par. 11-501)"
_IL_CITATION_LINE = re.compile(r"^\((?P<citation>\d{1,4} ILCS [\d.]+/\S+?)\)(?:\s*\(from (?P<former>[^)]*)\))?$")
_IL_VERSION_MARKER = re.compile(r"^\(Text of Section (?P<what>.+?)\s*\)$")
_IL_AMENDMENT_MARKER = re.compile(r"^(?P<side>before|after) amendment by P\.A\. (?P<act>\d{2,3}-\d{1,4})$")
_IL_SUNSET = re.compile(r"^\(Section scheduled to be repealed on (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4})\)$")
_IL_SEC_LINE = re.compile(r"^Sec\. (?P<number>[\w.-]+)\.\s*(?P<heading>.*)$")
_IL_SOURCE_LINE = re.compile(r"^\(Source: (?P<note>.*)\)$")
# Entries of a statute source note.
_IL_ACT_ENTRY = re.compile(r"^(?:P\.A\.\s*)?(?P<act>\d{2,3}-\d{1,4})(?:,\s*eff\.\s*(?P<date>\d{1,2}-\d{1,2}-\d{2,4}))?$")
_IL_LAWS_ENTRY = re.compile(r"^Laws \d{4}, p\. \d+$")
_IL_REVISED_ENTRY = re.compile(r"^revised \d{1,2}-\d{1,2}-\d{2,4}$")
_IL_REPEAL_ENTRY = re.compile(
    r"^Repealed (?:by P\.A\. (?P<act>\d{2,3}-\d{1,4})|internally),\s*eff\.\s*(?P<date>\d{1,2}-\d{1,2}-\d{2,4})$"
)


def _il_act_year(act: str) -> int:
    """The year the General Assembly that passed ``act`` first met: the 104th met in 2025."""
    return 1817 + 2 * int(act.split("-", 1)[0])


def _il_date(value: str, near_year: int) -> date:
    """An "M-D-YY" date, with a two-digit year in the century nearest ``near_year``."""
    month, day, year = (int(n) for n in value.split("-"))
    if year < 100:
        year += 100 * round((near_year - year) / 100)
    return date(year, month, day)


@dataclass(frozen=True)
class _IlSource:
    """A statute source note, read entry by entry."""

    note: str
    updates: tuple[DocumentedUpdate, ...]
    # Each Public Act that changed the text, with its effective date where stated, in note order.
    acts: tuple[tuple[str, date | None], ...]
    repealed: date | None = None

    @property
    def start(self) -> date | None:
        """When the text took effect: the latest stated date, unless the newest change states none."""
        changes = [
            update for update in self.updates
            if update.kind is UpdateKind.CHANGE and not update.citation.startswith("Repealed")
        ]
        if not changes or changes[-1].effective_date is None:
            return None
        return max(update.effective_date for update in changes if update.effective_date)

    def act_date(self, act: str) -> date | None:
        return next((when for listed, when in self.acts if listed == act), None)


def il_source_note(note: str) -> _IlSource:
    """A statute source note, read entry by entry.

    "P.A. 101-363, eff. 8-9-19; 102-982, eff. 7-1-23." lists two Acts that
    changed the text; "P.A. 83-831. Repealed by P.A. 95-310, eff. 1-1-08."
    ends with the repeal.
    """
    note = note.strip().rstrip(".").strip()
    body, *repeal = re.split(r"\.\s+(?=Repealed\b)", note, maxsplit=1)
    updates: list[DocumentedUpdate] = []
    acts: list[tuple[str, date | None]] = []
    near_year = 1993
    for entry in (part.strip().rstrip(".").strip() for part in body.split(";")):
        if match := _IL_ACT_ENTRY.match(entry):
            near_year = _il_act_year(match["act"])
            when = _il_date(match["date"], near_year) if match["date"] else None
            acts.append((match["act"], when))
            updates.append(DocumentedUpdate(citation=f"P.A. {entry.removeprefix('P.A.').strip()}", effective_date=when))
        elif _IL_LAWS_ENTRY.match(entry):
            updates.append(DocumentedUpdate(citation=entry))
        elif _IL_REVISED_ENTRY.match(entry):
            # The Legislative Reference Bureau's editorial revision, which changes no effective date.
            updates.append(DocumentedUpdate(citation=entry, kind=UpdateKind.CORRECTION))
        else:
            raise ValueError(f"unrecognized source note entry {entry!r}")
    repealed: date | None = None
    if repeal:
        match = _IL_REPEAL_ENTRY.match(repeal[0].strip())
        if match is None:
            raise ValueError(f"unrecognized repeal in source note {note!r}")
        repealed = _il_date(match["date"], _il_act_year(match["act"]) if match["act"] else near_year)
        updates.append(DocumentedUpdate(citation=repeal[0].strip(), effective_date=repealed))
    return _IlSource(note=note, updates=tuple(updates), acts=tuple(acts), repealed=repealed)


def _il_heading_line(segments: list[str]) -> list[str]:
    """A "Sec." line as its heading and, when the text runs on from it, its first paragraph.

    The page prints the number, the catchline, and the text in separate
    elements, with a blank one between: "Sec. 108-11." | | "Disposition of
    things seized." | | "The court before which ...". A section without a
    catchline has a blank in its place: "Sec. 11-505." | | | "No person shall ...".
    """
    number, *rest = segments
    if rest and not rest[0].strip():
        rest = rest[1:]
    catchline = rest[0] if rest and rest[0].strip() else ""
    body = clean_text(" ".join(rest[1:] if catchline else rest))
    heading = clean_text(f"{number} {catchline}")
    return [heading, body] if body else [heading]


def _il_lines(html: bytes) -> list[str]:
    """A section page's paragraphs.

    The page lays out each line as a table row: a new paragraph starts a row
    or follows a <br>, and a row holding a nested table carries on the
    paragraph above it with a hanging indent.
    """
    soup = BeautifulSoup(html, "html.parser")
    outer = soup.find("table")
    if outer is None:
        raise ValueError("the page has no section text")
    lines: list[str] = []
    # The text of each <code> element on the current line.
    segments: list[str] = []

    def flush() -> None:
        filled = [segment for segment in segments if segment.strip()]
        if filled and clean_text(filled[0]).startswith("Sec. "):
            first = next(i for i, segment in enumerate(segments) if segment.strip())
            lines.extend(_il_heading_line(segments[first:]))
        elif text := clean_text(" ".join(segments)):
            lines.append(text)
        segments.clear()

    for row in outer.find_all("tr", recursive=False):
        cell = row.find("td", recursive=False)
        if cell is None:
            continue
        if cell.find("table") is not None:
            if not segments:
                segments.append("")
            segments[-1] += f" {cell.get_text(' ')} "
            continue
        flush()
        for node in cell.descendants:
            if isinstance(node, Tag) and node.name == "br":
                flush()
            elif isinstance(node, Tag) and node.name == "code":
                segments.append("")
            elif isinstance(node, NavigableString):
                if not segments:
                    segments.append("")
                segments[-1] += str(node)
    flush()
    return lines


@dataclass
class _IlVersion:
    """One text of a section as the page shows it."""

    marker: str | None = None
    number: str | None = None
    heading: str | None = None
    lines: list[str] = field(default_factory=list)
    source: _IlSource | None = None
    sunset: date | None = None

    @property
    def repealed(self) -> bool:
        return (self.heading or "").startswith("(Repealed)")

    def comparable(self) -> str:
        """The heading and text with no whitespace, to compare with a Public Act's printing."""
        return "".join(f"Sec. {self.number}. {self.heading or ''} {' '.join(self.lines)}".split())


@dataclass(frozen=True)
class _IlSectionPage:
    designation: str
    versions: tuple[_IlVersion, ...]


def il_section_page(html: bytes) -> _IlSectionPage:
    """A section page's citation and each version of its text."""
    lines = _il_lines(html)
    match = _IL_CITATION_LINE.match(lines[0]) if lines else None
    if match is None:
        raise ValueError(f"the page does not start with a citation: {lines[:1]!r}")
    designation = match["citation"]
    versions: list[_IlVersion] = []
    version = _IlVersion()
    for line in lines[1:]:
        if marker := _IL_VERSION_MARKER.match(line):
            if version.number is not None or version.marker is not None:
                raise ValueError(f"{designation}: a version marker interrupts a version")
            version.marker = marker["what"]
        elif sunset := _IL_SUNSET.match(line):
            version.sunset = datetime.strptime(sunset["date"], "%B %d, %Y").date()
        elif version.number is None and (sec := _IL_SEC_LINE.match(line)):
            version.number, version.heading = sec["number"], sec["heading"] or None
        elif source := _IL_SOURCE_LINE.match(line):
            if version.number is None:
                raise ValueError(f"{designation}: a source note precedes the section heading")
            version.source = il_source_note(source["note"])
            versions.append(version)
            version = _IlVersion()
        elif version.number is None:
            raise ValueError(f"{designation}: unrecognized line before the section heading: {line!r}")
        else:
            version.lines.append(line)
    if version.number is not None or not versions:
        raise ValueError(f"{designation}: a version has no source note")
    section = designation.rsplit("/", 1)[1]
    if any(v.number != section for v in versions):
        raise ValueError(f"{designation}: a version is headed with another section number")
    return _IlSectionPage(designation=designation, versions=tuple(versions))


@dataclass(frozen=True)
class _ActPrinting:
    """A section as a Public Act prints it: the text before and after the Act."""

    old: str
    new: str
    # The paragraphs and source note of the old text; none when the Act creates the section.
    old_heading: str | None
    old_lines: tuple[str, ...]
    old_note: str | None


def _act_renderings(html: bytes) -> tuple[list[str], list[str]]:
    """A Public Act's paragraphs without its insertions (as before), and without its deletions (as after).

    Each printed line is a table cell, and a paragraph starts with an
    indented line. Underlined words are inserted and struck words removed.
    """
    soup = BeautifulSoup(html, "html.parser")
    renderings: tuple[list[str], list[str]] = ([], [])
    for paragraphs, dropped in zip(renderings, ({"u"}, {"strike", "s"})):
        current: list[str] = []
        for cell in soup.find_all("td", class_="xsl"):
            line = "".join(
                str(node) for node in cell.descendants
                if isinstance(node, NavigableString) and not any(parent.name in dropped for parent in node.parents)
            )
            # A source note starts on a line of its own, without an indent.
            starts = line.startswith("\xa0\xa0\xa0\xa0") or line.lstrip().startswith("(Source:")
            if starts and current:
                paragraphs.append(clean_text(" ".join(current)))
                current = []
            if text := " ".join(line.split()):
                # A word broken at a hyphen at the end of a line runs on without a space.
                if current and current[-1].endswith("-") and text[:1].isalnum():
                    current[-1] += text
                else:
                    current.append(text)
        if current:
            paragraphs.append(clean_text(" ".join(current)))
    return renderings


def _act_section(paragraphs: list[str], designation: str) -> tuple[list[str], bool] | None:
    """The paragraphs from ``designation``'s Sec. line through its source note, and whether the Act creates it.

    None unless the Act prints the section exactly once.
    """
    heads = [
        i for i, paragraph in enumerate(paragraphs)
        if re.match(rf"^\({re.escape(designation)}( new)?\)(?:\s*\(from [^)]*\))?$", paragraph)
    ]
    if len(heads) != 1:
        return None
    start = heads[0]
    created = paragraphs[start].startswith(f"({designation} new)")
    end = next((i for i in range(start + 1, len(paragraphs)) if paragraphs[i].startswith("(Source:")), None)
    if end is None:
        return None
    return paragraphs[start + 1:end + 1], created


def act_printing(html: bytes, designation: str) -> _ActPrinting | None:
    """How a Public Act prints ``designation``, or None when it does not print it exactly once."""
    old_paragraphs, new_paragraphs = _act_renderings(html)
    old, new = _act_section(old_paragraphs, designation), _act_section(new_paragraphs, designation)
    if old is None or new is None:
        return None

    def comparable(body: list[str]) -> str:
        return "".join(" ".join(p for p in body if not p.startswith("(Source:")).split())

    (old_body, created), (new_body, _) = old, new
    if created:
        return _ActPrinting(old="", new=comparable(new_body), old_heading=None, old_lines=(), old_note=None)
    sec = _IL_SEC_LINE.match(old_body[0]) if old_body else None
    note = _IL_SOURCE_LINE.match(old_body[-1]) if old_body else None
    if sec is None or note is None:
        return None
    return _ActPrinting(
        old=comparable(old_body),
        new=comparable(new_body),
        old_heading=sec["heading"] or None,
        old_lines=tuple(old_body[1:-1]),
        old_note=note["note"],
    )


def _public_act_url(act: str) -> str | None:
    """The download repository's copy of a Public Act; it holds the 93rd General Assembly's on."""
    assembly, number = act.split("-", 1)
    if int(assembly) < 93:
        return None
    return f"https://ftp.ilga.gov/Public%20Acts/{assembly}/{assembly}-{int(number):04d}.htm"


def _amendment_pair(versions: tuple[_IlVersion, ...]) -> str | None:
    """The Act a page's two versions fall either side of, for "before/after amendment by P.A. X"."""
    if len(versions) != 2:
        return None
    matches = [_IL_AMENDMENT_MARKER.match(v.marker or "") for v in versions]
    if any(m is None for m in matches):
        return None
    if [m["side"] for m in matches] != ["before", "after"] or matches[0]["act"] != matches[1]["act"]:
        return None
    return matches[0]["act"]


def _pending_acts(version: _IlVersion, horizon: date) -> list[str]:
    assert version.source is not None
    return [act for act, when in version.source.acts if when is not None and when > horizon]


def _acts_to_reconcile(page: _IlSectionPage, horizon: date) -> list[str]:
    """The Public Acts a section page has to be reconciled with."""
    if (act := _amendment_pair(page.versions)) is not None:
        return [act]
    if len(page.versions) == 1 and not page.versions[0].repealed:
        pending = _pending_acts(page.versions[0], horizon)
        if len(pending) == 1:
            return pending
    return []


@dataclass(frozen=True)
class _IlSequence:
    """The ILCS document order, from "Section Sequence.txt"."""

    names: tuple[str, ...]

    @classmethod
    def parse(cls, text: str) -> "_IlSequence":
        # Document names are "ccccaaaaats": chapter, act, type, then the section or heading.
        names = tuple(line.strip() for line in text.splitlines() if re.match(r"^\d{9}[A-Z]", line.strip()))
        if not names:
            raise ValueError("the section sequence lists no documents")
        return cls(names)

    def sections_under(self, prefix: str, heading: str) -> list[str]:
        """The section documents under ``heading`` of the act ``prefix``, or the whole act for an empty heading."""
        if heading:
            try:
                start = self.names.index(f"{prefix}H{heading}") + 1
            except ValueError:
                raise ValueError(f"the section sequence has no heading {heading!r} in act {prefix}") from None
        else:
            try:
                start = self.names.index(f"{prefix}F") + 1
            except ValueError:
                raise ValueError(f"the section sequence has no act {prefix}") from None
        found: list[str] = []
        for name in self.names[start:]:
            if not name.startswith(prefix) or name[9] in "AF":
                break
            if name[9] == "H" and heading and not name[10:].startswith(f"{heading} "):
                break
            if name[9] == "K":
                found.append(name)
        return found

    def headings_over(self, name: str) -> list[str]:
        """The headings that enclose a section document, outermost first, as far as their labels show.

        "Ch. 11" encloses "Ch. 11 Art. V" by its label, but the order alone
        does not say whether "Tit. II" encloses the "Art. 107" after it, so a
        title is left out.
        """
        try:
            index = self.names.index(name)
        except ValueError:
            raise ValueError(f"the section sequence does not list {name}") from None
        prefix = name[:9]
        headings: list[str] = []
        for earlier in reversed(self.names[:index]):
            if not earlier.startswith(prefix) or earlier[9] in "AF":
                break
            if earlier[9] == "H" and (not headings or headings[-1].startswith(f"{earlier[10:]} ")):
                headings.append(earlier[10:])
        return list(reversed(headings))


def _il_prefix(chapter: str, act: str) -> str:
    """The document-name prefix of an act: chapter 625, act 5 -> "062500050"; act 5.5 -> "062500055"."""
    whole, _, tenth = act.partition(".")
    return f"{int(chapter):04d}{int(whole):04d}{tenth or '0'}"


def _il_act_citation(prefix: str) -> str:
    """'062500050' -> '625 ILCS 5/'."""
    act = str(int(prefix[4:8])) + (f".{prefix[8]}" if prefix[8] != "0" else "")
    return f"{int(prefix[:4])} ILCS {act}/"


class IllinoisStatutesAdapter:
    """Illinois Compiled Statutes sections from www.ilga.gov.

    ``discovery_url`` is the download repository's ILCS folder,
    ``https://ftp.ilga.gov/ILCS/``, whose ``aReadMe/Section Sequence.txt``
    places each section under its headings. Each section is read from
    ``https://www.ilga.gov/Documents/legislation/ilcs/documents/<name>.htm``,
    its deep link, which the General Assembly updates as Acts change it.
    ``coverage.current_through`` is the date the text is compiled through:
    an Act listed in a source note that takes effect after it may have
    replaced text that is still in force, so the section is reconciled with
    the Act.
    """

    version = f"il-ilga-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        return designation

    @staticmethod
    def _sequence_url(entry: SourceRegistryEntry) -> str:
        return urljoin(str(entry.discovery_url), "aReadMe/Section%20Sequence.txt")

    @staticmethod
    def _section_url(name: str) -> str:
        return f"{ILGA}/Documents/legislation/ilcs/documents/{quote(name)}.htm"

    @staticmethod
    def _horizon(entry: SourceRegistryEntry) -> date:
        if entry.coverage.current_through is None:
            raise ValueError(f"{entry.source_id} needs coverage.current_through, the date its text is compiled through")
        return entry.coverage.current_through

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        self._horizon(entry)
        sequence = _IlSequence.parse(fetcher.get_bytes(self._sequence_url(entry)).decode("latin-1"))
        files: list[DiscoveredFile] = []
        for unit in entry.coverage.units:
            match = _IL_UNIT.match(unit)
            if match is None:
                raise ValueError(f"coverage unit {unit!r} is not an ILCS act or heading, e.g. '625 ILCS 5/Ch. 11 Art. V'")
            names = sequence.sections_under(_il_prefix(match["chapter"], match["act"]), match["heading"].strip())
            if not names:
                raise ValueError(f"the section sequence lists no sections under {unit}")
            files += [DiscoveredFile(format=FileFormat.HTML, url=self._section_url(name)) for name in names]
        return files

    def _is_section(self, document: SourceDocument) -> bool:
        return document.format is FileFormat.HTML and any(
            str(location.url).startswith(f"{ILGA}/Documents/legislation/ilcs/documents/")
            for location in document.locations
        )

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        if not self._is_section(document):
            return []
        files = [DiscoveredFile(format=FileFormat.TEXT, url=self._sequence_url(entry))]
        try:
            page = il_section_page(path.read_bytes())
        except ValueError:
            # Extraction reports the page as it fails.
            return files
        for act in _acts_to_reconcile(page, self._horizon(entry)):
            if (url := _public_act_url(act)) is not None:
                files.append(DiscoveredFile(format=FileFormat.HTML, url=url))
        return files

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        # The section sequence and Public Acts are read with the sections that need them.
        if not self._is_section(document):
            return Extraction(revisions=(), chunks=())
        name = _url_name(location).removesuffix(".htm")
        sequence = _IlSequence.parse(related[self._sequence_url(entry)].read_text(encoding="latin-1"))
        page = il_section_page(path.read_bytes())
        act = _il_act_citation(name[:9])
        if name[9:10] != "K" or page.designation != f"{act}{name[10:]}":
            raise ValueError(f"{location.url} shows {page.designation}, not the section its name gives")
        hierarchy = (
            HierarchyLevel(label=act),
            *(HierarchyLevel(label=f"{act}{heading}") for heading in sequence.headings_over(name)),
        )
        sections = self.sections(entry, page, str(location.url), related)
        return build_extraction(
            entry, document, location, ChapterPage(sections=sections, hierarchy=hierarchy),
            self.citation, numbers_in_text=False,
        )

    def sections(
        self,
        entry: SourceRegistryEntry,
        page: _IlSectionPage,
        url: str,
        related: RelatedFiles,
    ) -> list[ParsedSection]:
        """The page's versions, with the dates their notes and Public Acts establish."""
        reconciler = _IlReconciler(self, entry, page, url, related)
        if (act := _amendment_pair(page.versions)) is not None:
            return reconciler.amendment_pair(act)
        if len(page.versions) > 1:
            markers = "; ".join(v.marker or "unmarked" for v in page.versions)
            return reconciler.unresolved(f"the page shows {len(page.versions)} versions ({markers})")
        (version,) = page.versions
        if version.marker is not None:
            return reconciler.unresolved(f"the only version is marked {version.marker!r}")
        return reconciler.compiled_ahead(version, self._horizon(entry))

    def _section(
        self,
        entry: SourceRegistryEntry,
        designation: str,
        url: str,
        version: _IlVersion,
        end: date | None = None,
    ) -> ParsedSection:
        assert version.source is not None
        source = version.source
        repealed = version.repealed
        text = clean_text(" ".join(version.lines))
        return ParsedSection(
            designation=designation,
            heading=None if repealed else version.heading,
            parts=tuple(SectionPart(text=line) for line in version.lines) or (SectionPart(text="Repealed."),),
            publisher_url=url,
            status=RevisionStatus.REPEALED if repealed else RevisionStatus.ACTIVE,
            history_note=source.note,
            updates=source.updates,
            effective_start=source.repealed if repealed else source.start,
            effective_end=None if repealed else (end or version.sunset),
            cites=unique(il_cites(entry.jurisdiction, text)),
        )


@dataclass(frozen=True)
class _IlReconciler:
    """Dates a section page's versions against the Public Acts its source notes list."""

    adapter: IllinoisStatutesAdapter
    entry: SourceRegistryEntry
    page: _IlSectionPage
    url: str
    related: RelatedFiles

    def printing(self, act: str) -> _ActPrinting | None:
        act_url = _public_act_url(act)
        if act_url is None or act_url not in self.related:
            return None
        return act_printing(self.related[act_url].read_bytes(), self.page.designation)

    def section(self, version: _IlVersion, end: date | None = None) -> ParsedSection:
        return self.adapter._section(self.entry, self.page.designation, self.url, version, end=end)

    def unresolved(self, why: str) -> list[ParsedSection]:
        logger.warning(f"{self.page.designation}: {why}; its versions are kept out of current law")
        return [
            replace(self.section(v), resolved=False, effective_start=None, effective_end=None)
            for v in self.page.versions
        ]

    def amendment_pair(self, act: str) -> list[ParsedSection]:
        """The versions before and after ``act``, which the Act must print as the page shows them."""
        before, after = self.page.versions
        effective = after.source.act_date(act)
        if effective is None or before.source.act_date(act) is not None:
            return self.unresolved(f"the source notes do not date P.A. {act} on the amended version alone")
        if before.source.start is not None and before.source.start >= effective:
            return self.unresolved(f"the version before P.A. {act} took effect after it")
        printed = self.printing(act)
        if printed is None or (printed.old, printed.new) != (before.comparable(), after.comparable()):
            return self.unresolved(f"P.A. {act} does not print the versions before and after it")
        return [self.section(before, end=effective), self.section(after)]

    def compiled_ahead(self, version: _IlVersion, horizon: date) -> list[ParsedSection]:
        """The only version, and the text it replaced when it is compiled ahead of an Act after ``horizon``."""
        shown = self.section(version)
        pending = [] if version.repealed else _pending_acts(version, horizon)
        if not pending:
            return [shown]
        if len(pending) > 1:
            return self._without_prior(shown, f"P.A. {', '.join(pending)} all take effect after {horizon}")
        (act,) = pending
        printed = self.printing(act)
        if printed is None or printed.new != version.comparable():
            return self._without_prior(shown, f"P.A. {act} does not print the section as shown")
        if not printed.old_note:
            # The Act creates the section, so no text precedes it.
            return [shown]
        try:
            prior_source = il_source_note(printed.old_note)
        except ValueError as exc:
            return self._without_prior(shown, f"P.A. {act} prints an unreadable prior source note ({exc})")
        effective = version.source.act_date(act)
        if prior_source.start is not None and prior_source.start >= effective:
            return self._without_prior(shown, f"P.A. {act}'s prior text took effect after the Act")
        prior = _IlVersion(
            number=version.number, heading=printed.old_heading, lines=list(printed.old_lines), source=prior_source,
        )
        return [self.section(prior, end=effective), shown]

    def _without_prior(self, shown: ParsedSection, why: str) -> list[ParsedSection]:
        logger.warning(f"{self.page.designation}: {why}; the text in force before it is not indexed")
        return [shown]


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

# "20 Ill. Adm. Code 1286"
_IL_PART_UNIT = re.compile(r"^(?P<title>\d{1,3}) Ill\. Adm\. Code (?P<part>\d{1,4})$")
# "Section 1286.10  Definitions", "Section 1720.APPENDIX A  Physical Fitness Standards"
_IL_RULE_HEADING = re.compile(
    r"^Section (?P<part>\d{1,4})\.(?P<number>\d+|(?:APPENDIX|TABLE|EXHIBIT|ILLUSTRATION) [A-Z]+)\s*(?P<heading>.*)$"
)
# "(Source: Amended at 46 Ill. Reg. 14363, effective July 28, 2022)"
_IL_RULE_NOTE = re.compile(
    r"^\(Source:\s*(?P<action>[A-Za-z ,]+?) at (?P<register>\d+ Ill\. Reg\. \d+),\s*"
    r"effective (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4})(?P<rest>[^)]*)\)$"
)
_IL_RULE_CHANGES = {"Added", "Adopted", "Amended", "Peremptory amendment", "Recodified"}
# A Part's SOURCE entry: "amended at 28 Ill. Reg. 10017, effective June 30, 2004".
_IL_PART_NOTICE = re.compile(
    r"(?P<action>[A-Za-z ]+?) at (?P<register>\d+ Ill\. Reg\. \d+),\s*effective (?P<date>[A-Z][a-z]+ \d{1,2}, \d{4})"
)


def _rule_date(value: str) -> date:
    return datetime.strptime(value, "%B %d, %Y").date()


def _rule_number(number: str) -> str:
    """'10' -> '10'; 'APPENDIX A' -> 'Appendix A'."""
    return number if number.isdigit() else number.title()


@dataclass(frozen=True)
class _IlNotice:
    """An Illinois Register notice as a Part's SOURCE line lists it."""

    # As listed, e.g. "amended at 28 Ill. Reg. 10017, effective June 30, 2004".
    citation: str
    action: str
    register: str
    effective: date

    @property
    def emergency(self) -> bool:
        return "emergency" in self.citation.lower()


@dataclass(frozen=True)
class _IlPart:
    """A Part as its whole-Part page states it: headings, authority, and the notices that changed it."""

    title: HierarchyLevel
    agency: HierarchyLevel
    part: HierarchyLevel
    # The subpart heading of each numbered section, e.g. "10".
    subparts: dict[str, HierarchyLevel]
    authority: str
    # Every notice the SOURCE line lists, oldest first.
    notices: tuple[_IlNotice, ...]

    def adoption(self) -> _IlNotice | None:
        """The notice that adopted the Part's current text, other than by emergency rulemaking."""
        adopted = [n for n in self.notices if n.action.lower().startswith("adopted") and not n.emergency]
        return adopted[-1] if adopted else None

    def lists(self, register: str, effective: date) -> bool:
        return any(n.register == register and n.effective == effective for n in self.notices)

    def history(self, own: str | None) -> tuple[DocumentedUpdate, ...]:
        """A section's history: the Part's notices, dated where ``own`` names the section's own notice.

        The other notices changed the Part, perhaps not this section, so they
        state no date. An earlier copy of the section repeats the notices
        listed when it was current; the first notice a later copy adds that
        dates the section is when the earlier text stopped being in force.
        """
        return tuple(
            DocumentedUpdate(
                citation=n.citation,
                kind=UpdateKind.EMERGENCY if n.emergency else UpdateKind.CHANGE,
                effective_date=n.effective if n.emergency or n.register == own else None,
            )
            for n in self.notices
        )


def il_part_page(html: bytes, part_url: str) -> _IlPart:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("p", class_="jcarheading")
    if heading is None:
        raise ValueError("the Part page has no heading")
    rows = [clean_text(text) for text in heading.stripped_strings]
    levels: list[HierarchyLevel] = []
    for row, kind in zip(rows, ("TITLE", "CHAPTER", "PART")):
        match = re.match(rf"^{kind} ([\w.]+):?\s*(.*)$", row)
        if match is None:
            raise ValueError(f"the Part heading has no {kind.lower()}: {rows!r}")
        levels.append(HierarchyLevel(label=f"{kind.title()} {match[1]}", heading=match[2] or None))
    if len(levels) != 3:
        raise ValueError(f"the Part heading names no title, chapter, and part: {rows!r}")
    levels[2] = HierarchyLevel(label=levels[2].label, heading=levels[2].heading, url=part_url)

    subparts: dict[str, HierarchyLevel] = {}
    subpart: HierarchyLevel | None = None
    for p in soup.find_all("p", class_=["subheading", "content"]):
        text = clean_text(p.get_text(" "))
        if "subheading" in (p.get("class") or []):
            match = re.match(r"^SUBPART ([A-Z]+):\s*(.*)$", text)
            subpart = HierarchyLevel(label=f"Subpart {match[1]}", heading=match[2]) if match else None
        elif (match := _IL_RULE_HEADING.match(text)) and subpart is not None and match["number"].isdigit():
            # Appendices follow the last subpart without a heading of their own, outside every subpart.
            subparts[match["number"]] = subpart

    text = clean_text(soup.get_text(" "))
    authority = re.search(r"\bAUTHORITY:\s*(.*?)\s*SOURCE:", text)
    # The SOURCE line ends the Part's preamble; the sections' text follows it.
    source = re.search(r"\bSOURCE:\s*(.*?\.)(?=\s+(?:Section \d|SUBPART)|\s*$)", text)
    if source is None:
        raise ValueError("the Part page has no SOURCE line")
    notices = tuple(
        _IlNotice(citation=entry, action=m["action"].strip(), register=m["register"], effective=_rule_date(m["date"]))
        for entry in (part.strip().rstrip(".") for part in source[1].split(";"))
        if (m := _IL_PART_NOTICE.search(entry))
    )
    return _IlPart(
        title=levels[0], agency=levels[1], part=levels[2], subparts=subparts,
        authority=authority[1] if authority else "", notices=notices,
    )


class IllinoisAdminCodeAdapter:
    """Illinois Administrative Code sections from www.ilga.gov.

    ``discovery_url`` is JCAR's code root, ``https://www.ilga.gov/agencies/JCAR/``.
    Coverage units name Parts as cited, e.g. "20 Ill. Adm. Code 1286". Each
    Part's sections are listed at ``Sections?PartID=<title><part>``, linking
    each section page, its deep link, and the whole Part, with its headings,
    authority, and SOURCE notices, is at ``EntirePart?titlepart=<title><part>``.
    """

    version = f"il-jcar-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        return designation

    @staticmethod
    def _part_id(title: str, part: str) -> str:
        return f"{int(title):03d}{int(part):05d}"

    def _part_url(self, entry: SourceRegistryEntry, part_id: str) -> str:
        return urljoin(str(entry.discovery_url), f"EntirePart?titlepart={part_id}")

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        files: list[DiscoveredFile] = []
        for unit in entry.coverage.units:
            match = _IL_PART_UNIT.match(unit)
            if match is None:
                raise ValueError(f"coverage unit {unit!r} is not a Part, e.g. '20 Ill. Adm. Code 1286'")
            part_id = self._part_id(match["title"], match["part"])
            listing_url = urljoin(str(entry.discovery_url), f"Sections?PartID={part_id}")
            listing = BeautifulSoup(fetcher.get_bytes(listing_url), "html.parser")
            links = [
                urljoin(listing_url, a["href"])
                for a in listing.find_all("a", href=True)
                if _IL_RULE_HEADING.match(clean_text(a.get_text(" ")))
                and PurePosixPath(urlsplit(a["href"]).path).name.startswith(part_id)
            ]
            if not links:
                raise ValueError(f"the section list of {unit} links no sections")
            files += [DiscoveredFile(format=FileFormat.HTML, url=link) for link in unique(links)]
        return files

    def _part_of(self, entry: SourceRegistryEntry, document: SourceDocument) -> str | None:
        """The Part ID of a section page, from the name it was downloaded under; None for other pages."""
        for location in document.locations:
            name = _url_name(location)
            if re.match(r"^\d{8}.*R\.html$", name):
                return name[:8]
        return None

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        part_id = self._part_of(entry, document)
        return [] if part_id is None else [DiscoveredFile(format=FileFormat.HTML, url=self._part_url(entry, part_id))]

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        part_id = self._part_of(entry, document)
        # The whole-Part page is read with each of its sections.
        if part_id is None:
            return Extraction(revisions=(), chunks=())
        part_url = self._part_url(entry, part_id)
        part = il_part_page(related[part_url].read_bytes(), part_url)
        section = self.section(entry, path.read_bytes(), str(location.url), part, title=str(int(part_id[:3])))
        hierarchy = (part.title, part.agency, part.part)
        return build_extraction(
            entry, document, location, ChapterPage(sections=[section], hierarchy=hierarchy), self.citation,
        )

    def section(self, entry: SourceRegistryEntry, html: bytes, url: str, part: _IlPart, title: str) -> ParsedSection:
        """A section page's text, dated by its source note and the Part's notices."""
        soup = BeautifulSoup(html, "html.parser")
        rule = soup.find("hr")
        body = rule.find_next("div") if rule else None
        if body is None:
            raise ValueError(f"{url} has no section text")
        heading: re.Match[str] | None = None
        lines: list[str] = []
        notes: list[str] = []
        for block in body.find_all(["p", "table"], recursive=False):
            if block.name == "table":
                lines += [clean_text(row.get_text(" ")) for row in block.find_all("tr")]
                continue
            text = clean_text(block.get_text(" "))
            if not text:
                continue
            # JCAR's source note style also turns up on ordinary paragraphs, so only the words tell.
            if text.startswith("(Source:"):
                notes.append(text)
            elif heading is None:
                heading = _IL_RULE_HEADING.match(text)
                if heading is None:
                    raise ValueError(f"{url} does not start with a section heading: {text[:80]!r}")
            else:
                lines.append(text)
        if heading is None:
            raise ValueError(f"{url} has no section heading")
        lines = [line for line in lines if line]

        number = _rule_number(heading["number"])
        designation = f"{title} Ill. Adm. Code {heading['part']}.{number}"
        caption = heading["heading"].strip() or None
        repealed = bool(caption and caption.endswith("(Repealed)"))
        text = " ".join(lines)
        cites = unique([*il_cites(entry.jurisdiction, text), *il_cites(entry.jurisdiction, part.authority)])
        base = ParsedSection(
            designation=designation,
            heading=None if repealed else caption,
            parts=tuple(SectionPart(text=line) for line in lines) or (SectionPart(text="Repealed."),),
            publisher_url=url,
            hierarchy=(part.subparts[number],) if number in part.subparts else (),
            cites=cites,
        )
        return self._dated(base, notes, part, repealed)

    @staticmethod
    def _dated(base: ParsedSection, notes: list[str], part: _IlPart, repealed: bool) -> ParsedSection:
        """``base`` with the history and dates its source note and the Part's notices establish."""

        def unresolved(why: str, note: str | None) -> ParsedSection:
            logger.warning(f"{base.designation}: {why}; it is kept out of current law")
            return replace(base, history_note=note, updates=part.history(None), resolved=False)

        if len(notes) > 1:
            return unresolved(f"the page shows {len(notes)} source notes", "; ".join(notes))
        if not notes:
            # A section unchanged since the Part was adopted has no note of its own.
            adoption = part.adoption()
            if adoption is None:
                return replace(base, updates=part.history(None))
            return replace(
                base, history_note=adoption.citation, updates=part.history(adoption.register),
                effective_start=adoption.effective,
            )

        (note,) = notes
        match = _IL_RULE_NOTE.match(note)
        if match is None:
            raise ValueError(f"{base.designation}: unrecognized source note {note!r}")
        action, effective = match["action"].strip(), _rule_date(match["date"])
        citation = note.removeprefix("(Source:").removesuffix(")").strip()
        if "emergency" in action.lower() or "emergency" in match["rest"].lower():
            return unresolved("an emergency rule displaces its text", citation)
        if not part.lists(match["register"], effective):
            return unresolved(f"the Part's notices do not list {match['register']} effective {effective}", citation)
        dated = replace(
            base, history_note=citation, updates=part.history(match["register"]), effective_start=effective,
        )
        if action == "Repealed":
            if not repealed:
                raise ValueError(f"{base.designation}: a repeal note on a section not headed as repealed")
            return replace(dated, status=RevisionStatus.REPEALED)
        if action not in _IL_RULE_CHANGES:
            raise ValueError(f"{base.designation}: unrecognized source note action {action!r}")
        return dated
