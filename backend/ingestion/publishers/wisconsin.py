"""Wisconsin Legislative Reference Bureau: the Statutes and the Administrative Code.

docs.legis.wisconsin.gov lays out statute chapters and Administrative Code
chapters with the same markup: one block per section, subsection, or note,
each tagged with its section. A chapter is read from one page, and each
section on it becomes one provision revision.

Statutes show text that takes effect later with a note naming the date:
"Sub. (1) is shown as amended eff. 1-4-27 by 2025 Wis. Act 196. Prior to
1-4-27 it reads: ..." The shown text starts on that date, and the prior text,
rebuilt from the note, ends on it. A note in a form the parser does not
recognize fails the extraction rather than letting not-yet-effective text
pass for current law.

Administrative Code sections end with a history that lists every change
with the Register that published it and the date it took effect:
"Cr. Register, July, 1985, No. 355, eff. 8-1-85; am. (2) Register July 2023
No. 811, eff. 8-1-23." The shown text took effect on the date of the latest
change. Editorial corrections and emergency rules are recorded but do not
move that date: corrections leave the substance alone, and emergency rules
are published apart from the code. A chapter that an emergency rule in effect
may override carries a warning, and fails the extraction, since the page
alone cannot tell which text is in force.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import partial
from pathlib import Path
from typing import ClassVar
from urllib.parse import quote, unquote, urljoin, urlsplit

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
    PinpointAnchor,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    UpdateKind,
    make_provision_id,
)

logger = logging.getLogger(__name__)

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
_WI_TEXT_BLOCK = re.compile(r"^qsatxt_")
# Links to a section, with or without a pinpoint: "/document/statutes/343.305(6)(b)3."
# or "/document/administrativecode/Trans 311.04".
_WI_STATUTE_LINK = re.compile(r"^/document/statutes/(\d+[A-Za-z]?\.\d+[A-Za-z]?)")
_WI_RULE_LINK = re.compile(r"^/document/administrativecode/([A-Z][A-Za-z -]*? \d+[A-Za-z]?\.\d+[A-Za-z]?)")


def _wi_date(value: str, near_year: int | None = None) -> date:
    """A Wisconsin "M-D-YY" date.

    A two-digit year takes the century that puts it nearest ``near_year``,
    such as the year of the Register that published the change; without one
    it is 20YY.
    """
    month, day, year = (int(n) for n in value.split("-"))
    if year < 100:
        year += 2000
        if near_year is not None and year - near_year > 50:
            year -= 100
    return date(year, month, day)


def _wi_label(target: str) -> str:
    """'Sub. (1) (a)' -> '(1)(a)'."""
    return re.sub(r"^(?:Subs?|Pars?|Subds?)\.\s*", "", target).replace(" ", "")


def _wi_text(div: Tag) -> str:
    """A text block's words without the site's hidden reference labels."""
    for reference in div.select(".reference"):
        reference.decompose()
    return clean_text(div.get_text(" "))


def _wi_banner(soup: BeautifulSoup) -> tuple[str | None, date | None]:
    """The edition and publication date a statute page's banner states."""
    banner = soup.find(string=_WI_BANNER)
    text = clean_text(banner.parent.parent.get_text(" ")) if banner else ""
    edition = _WI_EDITION.search(text)
    published = _WI_PUBLISHED.search(text)
    return (edition.group(1) if edition else None, _wi_date(published.group(1)) if published else None)


def _wi_cite(jurisdiction: str, href: str) -> str | None:
    """The provision ID a link opens, for links to a statute section or code section."""
    path = unquote(urlsplit(href).path)
    if match := _WI_STATUTE_LINK.match(path):
        return make_provision_id(jurisdiction, Collection.STATUTES, match.group(1))
    if match := _WI_RULE_LINK.match(path):
        return make_provision_id(jurisdiction, Collection.ADMINISTRATIVE_CODE, match.group(1))
    return None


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
    # Links in the section's text, in order.
    links: list[str] = field(default_factory=list)
    # (note text, prior text parts) for each effective-date note.
    notes: list[tuple[str, list[str]]] = field(default_factory=list)
    # The note whose prior text the following blocks continue, if any.
    pending_note: tuple[str, list[str]] | None = None

    def read(self, kind: str, div: Tag) -> None:
        """Add one block, by its site class, e.g. "qsatxt_2subsect"."""
        if kind != "qsnote_subsect":
            self.pending_note = None
        if kind == "qsatxt_1sect" or _WI_TEXT_BLOCK.match(kind) or kind == "qsanomaly":
            self.links += [a["href"] for a in div.find_all("a", href=True) if "reference" not in (a.get("class") or [])]
        if kind == "qsatxt_1sect":
            self._read_section(div)
        elif _WI_TEXT_BLOCK.match(kind):
            self._read_text(div)
        elif reader := self._NOTE_READERS.get(kind):
            reader(self, div)

    def _read_section(self, div: Tag) -> None:
        title = div.find(class_="qstitle_sect")
        self.heading = clean_text(title.get_text(" ")) if title else None
        for span in div.select(".qsnum_sect, .qstitle_sect"):
            span.decompose()
        if opening := _wi_text(div):
            self.parts.append(SectionPart(text=opening))

    def _read_text(self, div: Tag) -> None:
        reference = div.find("a", class_="reference")
        pinpoint = clean_text(reference.get_text()) if reference else ""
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

    # Blocks other than text; annotations, cross-references, and editorial notes are not read.
    _NOTE_READERS: ClassVar[dict[str, Callable[["_WiSectionBuilder", Tag], None]]] = {
        "qsanomaly": _read_form,
        "qsnote_history": _read_history,
        "qsnote_note": _read_note,
        "qsnote_subsect": _read_prior_text,
    }


def _wi_read_sections(body: Tag, link: Callable[[str], str]) -> dict[str, _WiSectionBuilder]:
    """Every section's blocks on a chapter page, by designation, in page order."""
    builders: dict[str, _WiSectionBuilder] = {}
    previous: _WiSectionBuilder | None = None
    for div in body.find_all("div", attrs={"data-section": True}):
        classes = div.get("class") or []
        kind = classes[0] if classes else ""
        if kind == "qstoc_entry":
            continue
        designation = div["data-section"]
        builder = builders.setdefault(designation, _WiSectionBuilder(designation, link=link))
        # Prior text follows its note directly, so another section's block ends it.
        if previous is not None and previous is not builder:
            previous.pending_note = None
        builder.read(kind, div)
        previous = builder
    return builders


def _wi_apply_notes(section: ParsedSection, notes: list[tuple[str, list[str]]]) -> list[ParsedSection]:
    """The section as shown, plus the text in force before a stated effective date.

    Supports one effective-date note per section. The shown text starts on
    the note's date. When the note gives the prior text of a subsection, or
    the subsection is newly created, the prior revision is the section with
    that subsection restored or left out, ending on that date. The history
    describes the shown text, so the prior revision has no updates or start.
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
    prior = replace(
        section,
        parts=_wi_prior_parts(section, match, prior_text),
        updates=(),
        effective_start=None,
        effective_end=effective,
    )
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
        replacement = (SectionPart(text=clean_text(" ".join(prior_text)), label=label, url=url),)
    else:
        raise ValueError(f"{section.designation}: effective-date note gives no prior text: {match.string!r}")
    kept = [part for i, part in enumerate(section.parts) if i not in targeted]
    first = targeted[0]
    return (*kept[:first], *replacement, *kept[first:])


def _origin(entry: SourceRegistryEntry) -> str:
    url = urlsplit(str(entry.discovery_url))
    return f"{url.scheme}://{url.netloc}"


# ---------------------------------------------------------------------------
# Statutes
# ---------------------------------------------------------------------------


class WisconsinStatutesAdapter:
    """Statute chapters from docs.legis.wisconsin.gov.

    ``discovery_url`` is the statutes root, e.g.
    ``https://docs.legis.wisconsin.gov/statutes/statutes``. Each covered
    chapter is read from ``<root>/<chapter>?view=section`` (the whole
    chapter, where the plain chapter URL shows only a window of it), and its
    PDF from ``/document/statutes/<chapter>.pdf``. The HTML renders
    statutory forms as loose lines, so sections holding one link to the PDF
    as well.
    """

    version = f"wi-lrb-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        return f"Wis. Stat. § {designation}"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        root = str(entry.discovery_url).rstrip("/")
        files: list[DiscoveredFile] = []
        for chapter in entry.coverage.units:
            files.append(DiscoveredFile(format=FileFormat.HTML, url=f"{root}/{chapter}?view=section"))
            if FileFormat.PDF in entry.formats:
                files.append(DiscoveredFile(format=FileFormat.PDF, url=self._pdf_url(entry, chapter)))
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
        # The PDF is archived for reading, not indexed: its text repeats the HTML.
        if document.format is FileFormat.PDF:
            return Extraction(revisions=(), chunks=())
        page = self.parse(entry, path.read_bytes())
        check_edition(entry, page.edition, str(location.url))
        if not page.sections:
            raise ValueError(f"{location.url} has no statute sections")
        return build_extraction(entry, document, location, page, self.citation)

    def _pdf_url(self, entry: SourceRegistryEntry, chapter: str) -> str:
        return f"{_origin(entry)}/document/statutes/{chapter}.pdf"

    def _section_url(self, entry: SourceRegistryEntry, pinpoint: str) -> str:
        return f"{_origin(entry)}/document/statutes/{pinpoint}"

    def parse(self, entry: SourceRegistryEntry, html: bytes) -> ChapterPage:
        soup = BeautifulSoup(html, "html.parser")
        edition, publication_date = _wi_banner(soup)
        body = soup.find("div", class_="statutes")
        if body is None:
            raise ValueError("the page has no statutes body")
        builders = _wi_read_sections(body, partial(self._section_url, entry))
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
            cites=unique([c for href in builder.links if (c := _wi_cite(entry.jurisdiction, href))]),
        )


# ---------------------------------------------------------------------------
# Administrative Code
# ---------------------------------------------------------------------------

# "Current through Register, November 2026, No. 851"
_WI_CODE_EDITION = re.compile(r"Current through (Register,? .+)")
# "Register, July, 1985, No. 355" or "Register July 2023 No. 811"
_WI_REGISTER_YEAR = re.compile(r"\bRegister,?\s+(?:[A-Z][a-z]+\.?,?\s+)?(\d{4})\b")
_WI_EFFECTIVE = re.compile(r"\beff\.\s*(\d{1,2}-\d{1,2}-\d{2,4})")
_WI_CORRECTION = re.compile(r"\bcorrections?\b", re.IGNORECASE)
_WI_EMERGENCY = re.compile(r"\bemerg\.|^EmR\s*\d", re.IGNORECASE)


def wi_rule_updates(history: str) -> tuple[DocumentedUpdate, ...]:
    """The entries of a code section's history, each with the effective date it states.

    "Cr. Register, July, 1985, No. 355, eff. 8-1-85; am. Register, January,
    1993, No. 445, eff. 2-1-93." gives two changes, effective August 1, 1985
    and February 1, 1993.
    """
    updates: list[DocumentedUpdate] = []
    near_year: int | None = None
    for entry in (part.strip().rstrip(".").strip() for part in history.split(";")):
        if not entry:
            continue
        if register := _WI_REGISTER_YEAR.search(entry):
            near_year = int(register.group(1))
        effective = _WI_EFFECTIVE.search(entry)
        effective_date = _wi_date(effective.group(1), near_year) if effective else None
        if effective_date is not None:
            near_year = effective_date.year
        if _WI_EMERGENCY.search(entry):
            kind = UpdateKind.EMERGENCY
        elif _WI_CORRECTION.search(entry):
            kind = UpdateKind.CORRECTION
        else:
            kind = UpdateKind.CHANGE
        updates.append(DocumentedUpdate(citation=entry, kind=kind, effective_date=effective_date))
    return tuple(updates)


def _wi_current_text_start(updates: tuple[DocumentedUpdate, ...]) -> date | None:
    """When the shown text took effect: the date of the latest change, if the history states it."""
    changes = [update for update in updates if update.kind is UpdateKind.CHANGE]
    return changes[-1].effective_date if changes else None


class WisconsinAdminCodeAdapter:
    """Administrative Code chapters from docs.legis.wisconsin.gov.

    ``discovery_url`` is the code's table of contents,
    ``https://docs.legis.wisconsin.gov/code/admin_code``, which links each
    agency's table of chapters. Coverage units name chapters as the code
    does, e.g. "Trans 311", and each is found in its agency's table, which
    links the chapter's HTML and PDF. The HTML is read whole, with
    ``?view=section``. Sections link to ``/document/administrativecode/Trans 311.06``,
    and subsections to ``.../Trans 311.06(3)(a)``.
    """

    version = f"wi-lrb-code-{PUBLISHER_EXTRACTION_VERSION}"

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    @staticmethod
    def citation(designation: str) -> str:
        """'Trans 311.06' -> 'Wis. Admin. Code Trans § 311.06'."""
        agency, number = designation.rsplit(" ", 1)
        return f"Wis. Admin. Code {agency} § {number}"

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        catalog_url = str(entry.discovery_url)
        catalog = BeautifulSoup(fetcher.get_bytes(catalog_url), "html.parser")
        check_edition(entry, self._edition(catalog), catalog_url)

        tables: dict[str, BeautifulSoup] = {}
        files: list[DiscoveredFile] = []
        for unit in entry.coverage.units:
            agency = unit.rsplit(" ", 1)[0]
            if agency not in tables:
                tables[agency] = BeautifulSoup(fetcher.get_bytes(self._agency_url(catalog, catalog_url, agency)), "html.parser")
            link = tables[agency].find("a", string=f"Chapter {unit}")
            if link is None:
                raise ValueError(f"{unit} is not in the {agency} table of chapters")
            files.append(DiscoveredFile(format=FileFormat.HTML, url=urljoin(catalog_url, link["href"]) + "?view=section"))
            if FileFormat.PDF in entry.formats:
                files.append(DiscoveredFile(format=FileFormat.PDF, url=urljoin(catalog_url, self._pdf_href(link, unit))))
        return files

    @staticmethod
    def _edition(catalog: BeautifulSoup) -> str | None:
        banner = catalog.find(string=_WI_CODE_EDITION)
        match = _WI_CODE_EDITION.search(clean_text(banner)) if banner else None
        return match.group(1) if match else None

    @staticmethod
    def _agency_url(catalog: BeautifulSoup, catalog_url: str, agency: str) -> str:
        # Agencies are listed by name with their code, e.g. "Department of Transportation (Trans)".
        link = catalog.find("a", string=re.compile(rf"\({re.escape(agency)}\)\s*$"))
        if link is None:
            raise ValueError(f"the Administrative Code table of contents lists no agency {agency!r}")
        return urljoin(catalog_url, link["href"])

    @staticmethod
    def _pdf_href(link: Tag, unit: str) -> str:
        entry = link.find_parent(class_="hasPdfLink") or link.parent
        pdf = entry.find("a", href=re.compile(r"\.pdf$")) if entry else None
        if pdf is None:
            raise ValueError(f"the table of chapters has no PDF of {unit}")
        return pdf["href"]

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
        # The PDF is archived for reading, not indexed: its text repeats the HTML.
        if document.format is FileFormat.PDF:
            return Extraction(revisions=(), chunks=())
        page = self.parse(entry, path.read_bytes(), pdf_url=self._pdf_url(entry, location))
        if not page.sections:
            raise ValueError(f"{location.url} has no code sections")
        return build_extraction(entry, document, location, page, self.citation)

    @staticmethod
    def _pdf_url(entry: SourceRegistryEntry, location: SourceLocation) -> str | None:
        """The chapter PDF beside the HTML at ``location``, as the table of chapters links it."""
        if FileFormat.PDF not in entry.formats or location.url is None:
            return None
        return str(location.url).split("?", 1)[0] + ".pdf"

    def _section_url(self, entry: SourceRegistryEntry, pinpoint: str) -> str:
        return f"{_origin(entry)}/document/administrativecode/{quote(pinpoint, safe='()')}"

    def parse(self, entry: SourceRegistryEntry, html: bytes, pdf_url: str | None = None) -> ChapterPage:
        soup = BeautifulSoup(html, "html.parser")
        if warning := soup.find("div", class_="affectedBy"):
            rules = ", ".join(a.get_text(strip=True) for a in warning.find_all("a")) or "an emergency rule"
            raise ValueError(f"the chapter may be affected by {rules}, so its text may not be the rule in force")
        body = soup.find("div", id="document")
        if body is None:
            raise ValueError("the page has no code body")

        builders = _wi_read_sections(body, partial(self._section_url, entry))
        listed = [
            unquote(urlsplit(a["href"]).path).rsplit("/", 1)[-1]
            for a in body.select("div.qstoc_entry a[href]")
        ]
        if missing := [designation for designation in listed if designation not in builders]:
            raise ValueError(f"the table of contents lists {', '.join(missing)}, which the page does not show")
        sections = [
            revision_section
            for builder in builders.values()
            for revision_section in _wi_apply_notes(self._section(entry, builder, pdf_url), builder.notes)
        ]
        return ChapterPage(sections=sections, hierarchy=self._hierarchy(soup, body, entry))

    def _section(self, entry: SourceRegistryEntry, builder: _WiSectionBuilder, pdf_url: str | None) -> ParsedSection:
        updates = wi_rule_updates(builder.history or "")
        extra: tuple[PinpointAnchor, ...] = ()
        if builder.has_form and pdf_url:
            extra = (PinpointAnchor(label="chapter PDF", url=pdf_url),)
        return ParsedSection(
            designation=builder.designation,
            heading=builder.heading,
            parts=tuple(builder.parts),
            publisher_url=self._section_url(entry, builder.designation),
            history_note=builder.history,
            updates=updates,
            effective_start=_wi_current_text_start(updates),
            extra_anchors=extra,
            cites=unique([c for href in builder.links if (c := _wi_cite(entry.jurisdiction, href))]),
        )

    @staticmethod
    def _hierarchy(soup: BeautifulSoup, body: Tag, entry: SourceRegistryEntry) -> tuple[HierarchyLevel, ...]:
        """The agency and chapter, from the page's breadcrumb below "Administrative Code"."""
        breadcrumb = soup.find("ul", class_="breadcrumb")
        links = breadcrumb.find_all("a", href=True) if breadcrumb else []
        hrefs = [urlsplit(a["href"]).path.rstrip("/") for a in links]
        code_root = urlsplit(str(entry.discovery_url)).path.rstrip("/")
        if code_root not in hrefs or hrefs[-1] == code_root:
            raise ValueError("the breadcrumb does not name the chapter's agency and chapter")
        levels = [
            HierarchyLevel(label=clean_text(a.get_text(" ")), url=urljoin(str(entry.discovery_url), a["href"]))
            for a in links[hrefs.index(code_root) + 1:]
        ]
        title = body.find("div", class_="qstitle_chap")
        levels[-1] = levels[-1].model_copy(update={"heading": clean_text(title.get_text(" ")) if title else None})
        return tuple(levels)
