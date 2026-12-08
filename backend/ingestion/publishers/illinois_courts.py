"""Supreme Court of Illinois opinions from the Illinois Courts website.

The court's RSS feed lists its latest opinions, each with its public domain
citation, filing date, slip or final status, notes such as "Modified Upon
Denial of Rehearing 09/22/25", and a link to the PDF. The feed lists only
the latest opinions, so the registry marks its discovery ``recent``, and
older opinions come from a verified backfill (see
``backend.ingestion.backfill``) whose files are still the court's own.

The court replaces an opinion's PDF in place when the final text is
published in the Illinois Official Reports, so a sync sees the slip
opinion's file change and keeps it as an earlier version.

The feed links each PDF by a resource ID and the file's name, e.g.
".../resources/1e8e280d-.../People v. Smith 2026 IL 132018.pdf", but the
court's server refuses names holding "&" ("Mercado v. S&C Electric Co.")
however they are encoded. Every opinion is downloaded from its resource's
own address, ".../resources/1e8e280d-.../file", which serves the same file
and is the address secondary archives record.

Facts come from the PDF itself and are checked against the listing:

- A final opinion opens with "Illinois Official Reports"; a slip opinion
  opens with its citation.
- Both state the docket ("Docket No. 131420" or "(Docket No. 132018)") and
  filing date ("Filed November 20, 2025" or "Opinion filed December 3,
  2026."), and a final opinion states any modification ("Modified upon
  denial of rehearing September 22, 2025").
- The opinion begins after an "OPINION" line, in paragraphs numbered "¶ 1",
  "¶ 2", ..., continuing through any separate opinions, which open with a
  paragraph such as "¶ 52 JUSTICE HOLDER WHITE, specially concurring:".

The slip opinion's caption names the parties in full, so the short case
name ("People v. Smith") comes from the listing. A PDF in a form the
parser does not recognize, or whose facts disagree with its listing, fails
the extraction rather than indexing a mislabeled opinion.
"""

import html
import logging
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

from backend.ingestion.adapters import DiscoveredFile, RelatedFiles
from backend.ingestion.extract import Extraction
from backend.ingestion.fetch import Fetcher
from backend.ingestion.opinions import (
    OpinionParagraph,
    OpinionPart,
    OpinionRole,
    ParsedOpinion,
    opinion_extraction,
)
from backend.ingestion.parser import parse_pdf
from backend.ingestion.publishers.common import PUBLISHER_EXTRACTION_VERSION
from backend.sources.models import (
    FileFormat,
    OpinionBackfill,
    OpinionFacts,
    OpinionListing,
    OpinionStatus,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
)
from backend.sources.registry import REPO_ROOT

logger = logging.getLogger(__name__)

COURT = "Supreme Court of Illinois"
# The feed's own name for the court, and the decision type that is a published opinion.
_FEED_COURT = "Supreme Court"
_FEED_TYPE = "Opinion"
_FEED_STATUSES = {"Slip": OpinionStatus.SLIP, "Final": OpinionStatus.FINAL}
_FEED_NAMESPACE = "https://www.illinoiscourts.gov/top-level-opinions/"

_OFFICIAL_REPORTS = "Illinois Official Reports"
_CITATION = re.compile(r"\b(\d{4} IL (?:App \((?:1st|2d|3d|4th|5th)\) )?\d+(?:-[UB])?)\b")
_DOCKET = re.compile(r"Docket Nos?\.\s*(\d+(?:\s*(?:,|&|and)\s*\d+)*)")
_FILED = re.compile(r"\b[Ff]iled ([A-Z][a-z]+ \d{1,2}, \d{4})")
_MODIFIED = re.compile(r"Modified upon denial of rehearing ([A-Z][a-z]+ \d{1,2}, \d{4})", re.IGNORECASE)
_OPINION_START = re.compile(r"^(?:PER CURIAM )?OPINION$")
_PAGE_NUMBER = re.compile(r"^-\s*\d+\s*-$")
_PARAGRAPH = re.compile(r"^¶\s*(\d+)\b\s*(.*)$")
_RESOURCE = re.compile(r"^/resources/([0-9a-fA-F-]+)/")
# "JUSTICE HOLDER WHITE, specially concurring:", "CHIEF JUSTICE THEIS, dissenting:",
# "JUSTICE OVERSTREET, concurring in part and dissenting in part:".
_SEPARATE_OPINION = re.compile(
    r"^(?P<label>(?:CHIEF )?JUSTICE (?P<author>[A-Z][A-Z’'.\- ]*?),"
    r"\s+(?P<role>(?:specially )?(?:concurring|dissenting)(?: in part)?(?: and (?:concurring|dissenting) in part)?)"
    r"[^:]{0,80}):"
)


def _long_date(value: str) -> date:
    return datetime.strptime(value, "%B %d, %Y").date()


def _role(text: str) -> OpinionRole:
    if "concurring" in text and "dissenting" in text:
        return OpinionRole.CONCURRENCE_AND_DISSENT
    return OpinionRole.DISSENT if "dissenting" in text else OpinionRole.CONCURRENCE


def _surname(author: str) -> str:
    """'HOLDER WHITE' -> 'Holder White', 'O’BRIEN' -> 'O’Brien'."""
    return " ".join(word.capitalize() if "’" not in word and "'" not in word else word.title() for word in author.split())


def normalize_url(url: str) -> str:
    """A URL as requests send it, e.g. with spaces percent-encoded, so it names one location."""
    return str(httpx.URL(url.strip()))


def court_file_url(url: str) -> str:
    """The court resource's own address for a link to its file, by name or otherwise."""
    parsed = httpx.URL(url.strip())
    if match := _RESOURCE.match(parsed.path):
        return str(parsed.copy_with(path=f"/resources/{match.group(1)}/file", query=None, fragment=None))
    return normalize_url(url)


# ---------------------------------------------------------------------------
# The opinion PDF
# ---------------------------------------------------------------------------


def parse_opinion(pages: list[str], listing: OpinionListing) -> ParsedOpinion:
    """The opinion in ``pages`` (one text per PDF page), with facts checked against ``listing``."""
    lines = [
        (number, line.strip())
        for number, text in enumerate(pages, start=1)
        for line in text.splitlines()
        if line.strip() and not _PAGE_NUMBER.match(line.strip())
    ]
    if not lines:
        raise ValueError("the PDF has no text")
    start = next((i for i, (_, line) in enumerate(lines) if _OPINION_START.match(line)), None)
    if start is None:
        raise ValueError("no OPINION line marks where the opinion begins")
    front_matter = "\n".join(line for _, line in lines[:start + 1])
    facts = _facts(front_matter, listing)
    parts = _parts(lines[start + 1:])
    return ParsedOpinion(facts=facts, front_matter=front_matter, parts=parts)


def _facts(front_matter: str, listing: OpinionListing) -> OpinionFacts:
    flat = " ".join(front_matter.split())
    status = OpinionStatus.FINAL if front_matter.startswith(_OFFICIAL_REPORTS) else OpinionStatus.SLIP
    citation = _CITATION.search(flat)
    docket = _DOCKET.search(flat)
    filed = _FILED.search(flat)
    if citation is None or docket is None or filed is None:
        missing = [name for name, found in (("citation", citation), ("docket", docket), ("filing date", filed)) if not found]
        raise ValueError(f"the caption states no {', '.join(missing)}")
    modified = _MODIFIED.search(flat)
    facts = OpinionFacts(
        court=COURT,
        citation=citation.group(1),
        case_name=listing.case_name,
        docket_number=" ".join(docket.group(1).split()),
        filed=_long_date(filed.group(1)),
        status=status,
        modified=_long_date(modified.group(1)) if modified else None,
    )
    problems = []
    if listing.court != facts.court:
        problems.append(f"court {facts.court!r}, listed as {listing.court!r}")
    if listing.citation != facts.citation:
        problems.append(f"citation {facts.citation!r}, listed as {listing.citation!r}")
    if listing.filed != facts.filed:
        problems.append(f"filing date {facts.filed}, listed as {listing.filed}")
    # A consolidated case states several dockets, which a listing can give in part or in full.
    if listing.docket_number and not set(re.findall(r"\d+", listing.docket_number)) & set(re.findall(r"\d+", facts.docket_number)):
        problems.append(f"docket {facts.docket_number!r}, listed as {listing.docket_number!r}")
    if problems:
        raise ValueError(f"the opinion disagrees with its listing at {listing.listed_at}: {'; '.join(problems)}")
    if listing.status is not None and listing.status is not facts.status:
        # The feed's status can change before the court replaces the file, or after.
        logger.warning(f"{facts.citation} is listed as {listing.status} but its text is the {facts.status} opinion")
    return facts


def _parts(lines: list[tuple[int, str]]) -> tuple[OpinionPart, ...]:
    """Split the numbered paragraphs into the majority and each separate opinion.

    A line opens paragraph N only when N follows the last paragraph, so a
    wrapped citation such as "121939, ¶ 57." at a line start stays text.
    """
    paragraphs: list[tuple[int, list[str], int, int]] = []
    for page, line in lines:
        match = _PARAGRAPH.match(line)
        expected = paragraphs[-1][0] + 1 if paragraphs else 1
        if match and int(match.group(1)) == expected:
            paragraphs.append((expected, [line], page, page))
        elif paragraphs:
            number, text, first_page, _ = paragraphs[-1]
            text.append(line)
            paragraphs[-1] = (number, text, first_page, page)
        else:
            raise ValueError(f"text before ¶ 1: {line[:80]!r}")
    if not paragraphs:
        raise ValueError("the opinion has no numbered paragraphs")

    parts: list[OpinionPart] = [OpinionPart(role=OpinionRole.MAJORITY, label="Opinion of the Court", paragraphs=())]
    for number, text, first_page, last_page in paragraphs:
        paragraph = OpinionParagraph(number, " ".join(text), first_page, last_page)
        body = _PARAGRAPH.match(paragraph.text).group(2)  # type: ignore[union-attr]
        if separate := _SEPARATE_OPINION.match(body):
            parts.append(OpinionPart(
                role=_role(separate.group("role")),
                label=separate.group("label"),
                author=_surname(separate.group("author")),
                paragraphs=(),
            ))
        part = parts[-1]
        parts[-1] = OpinionPart(part.role, part.label, (*part.paragraphs, paragraph), part.author)
    return tuple(part for part in parts if part.paragraphs)


# ---------------------------------------------------------------------------
# The feed and the backfill
# ---------------------------------------------------------------------------


def _feed_text(item: BeautifulSoup, name: str) -> str:
    element = item.find(f"opinion:{name}") or item.find(name)
    return element.get_text(strip=True) if element is not None else ""


def parse_feed(xml: bytes, feed_url: str) -> list[tuple[str, OpinionListing]]:
    """The court's published opinions in the feed, as (PDF URL, listing) pairs, newest first.

    Appellate courts and Rule 23 orders share the court's feeds but are not
    this court's published opinions, so they are skipped.
    """
    soup = BeautifulSoup(xml, "xml")
    if soup.find("channel") is None:
        raise ValueError(f"{feed_url} is not an RSS feed")
    listed: list[tuple[str, OpinionListing]] = []
    for item in soup.find_all("item"):
        if _feed_text(item, "court") != _FEED_COURT or _feed_text(item, "type") != _FEED_TYPE:
            continue
        pdf = _feed_text(item, "pdf") or _feed_text(item, "link")
        if not pdf:
            raise ValueError(f"{feed_url}: {_feed_text(item, 'citationnum')} links no PDF")
        # The notes hold escaped HTML, such as a link to the court's summary.
        notes = BeautifulSoup(html.unescape(html.unescape(_feed_text(item, "notes"))), "html.parser")
        listed.append((court_file_url(pdf), OpinionListing(
            court=COURT,
            citation=_feed_text(item, "citationnum"),
            case_name=_feed_text(item, "casename") or _feed_text(item, "title"),
            filed=datetime.strptime(_feed_text(item, "filingdate"), "%m/%d/%Y").date(),
            status=_FEED_STATUSES.get(_feed_text(item, "docketstatus")),
            notes=notes.get_text(" ", strip=True),
            listed_at=feed_url,
        )))
    return listed


def load_backfill(entry: SourceRegistryEntry, repo_root: Path = REPO_ROOT) -> OpinionBackfill | None:
    """The source's verified backfill, checked to name the court's own files."""
    if entry.backfill is None:
        return None
    path = repo_root / entry.backfill
    try:
        backfill = OpinionBackfill.model_validate_json(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ValueError(f"{entry.source_id}: invalid backfill {path}: {exc}") from exc
    if backfill.source_id != entry.source_id:
        raise ValueError(f"{path} is the backfill of {backfill.source_id}, not {entry.source_id}")
    host = urlsplit(str(entry.discovery_url)).hostname
    foreign = [str(c.url) for c in backfill.candidates if c.url.host != host]
    if foreign:
        raise ValueError(f"{path}: backfill files must be the court's own, on {host}: {', '.join(foreign[:5])}")
    return backfill


class IllinoisSupremeCourtAdapter:
    """Supreme Court of Illinois opinions from www.illinoiscourts.gov.

    ``discovery_url`` is the court's opinion feed,
    ``https://www.illinoiscourts.gov/views/courts/rss/opinions-supreme.aspx``.
    """

    version = f"il-courts-{PUBLISHER_EXTRACTION_VERSION}"

    def __init__(self, repo_root: Path = REPO_ROOT):
        self.repo_root = repo_root

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        return ""

    def requirements(self, entry: SourceRegistryEntry, document: SourceDocument, path: Path) -> list[DiscoveredFile]:
        return []

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        """The feed's opinions, then backfill opinions the feed does not list.

        An opinion listed twice (in the feed and the backfill, or at two
        addresses) is downloaded once, from the feed's address.
        """
        feed_url = str(entry.discovery_url)
        listed = parse_feed(fetcher.get_bytes(feed_url), feed_url)
        if not listed:
            raise ValueError(f"{feed_url} lists no {COURT} opinions")
        backfill = load_backfill(entry, self.repo_root)
        if backfill is not None:
            listed += [(court_file_url(str(c.url)), c.listing) for c in backfill.candidates]
        files: list[DiscoveredFile] = []
        seen: set[str] = set()
        for url, listing in listed:
            if listing.citation in seen or url in seen:
                continue
            seen.update((listing.citation, url))
            files.append(DiscoveredFile(format=FileFormat.PDF, url=url, listing=listing))
        return files

    def extract(
        self,
        entry: SourceRegistryEntry,
        document: SourceDocument,
        path: Path,
        location: SourceLocation,
        related: RelatedFiles,
    ) -> Extraction:
        if location.listing is None or location.url is None:
            raise ValueError(f"{location.url or location.local_path} was not found through the court's listing")
        parsed = parse_pdf(str(path))
        opinion = parse_opinion([page.text for page in parsed.pages], location.listing)
        return opinion_extraction(entry, document, location, opinion, str(location.url))
