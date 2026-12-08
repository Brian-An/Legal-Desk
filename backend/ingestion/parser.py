"""Document parsing module for PDF, DOCX, and HTML files.

Extracts raw text with page-level granularity from legal documents
in the data directory hierarchy.
"""

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from pdfplumber.page import Page

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".html", ".htm"}


@dataclass
class ParsedPage:
    """A single page of extracted text."""
    page_number: int  # 1-indexed
    text: str


@dataclass
class ParsedDocument:
    """A fully parsed document with page-level text and source metadata."""
    file_path: str
    file_name: str
    subfolder: str  # e.g., "statues", "case_law", "training"
    pages: list[ParsedPage] = field(default_factory=list)
    full_text: str = ""
    total_pages: int = 0


# A page is two-column when a vertical strip 2 * GUTTER_HALF_WIDTH points
# wide in the middle band of the page is crossed only by full-width lines
# (running headers, footers, and chapter headings) making up at most
# MAX_SPANNING_LINES of the page's lines, with MIN_COLUMN_SHARE of the words
# on each side. The width keeps a river of aligned word spaces in justified
# single-column prose from passing for a gutter.
_GUTTER_BAND = (0.35, 0.65)
_GUTTER_HALF_WIDTH = 4
_MAX_SPANNING_LINES = 0.3
_MIN_COLUMN_SHARE = 0.2


def _find_gutter(page: Page, words: list[dict]) -> float | None:
    """The x position between the two text columns of ``page``, or None."""
    lo, hi = int(page.width * _GUTTER_BAND[0]), int(page.width * _GUTTER_BAND[1])
    h = _GUTTER_HALF_WIDTH
    # A difference array: after the running sum, crossings[i] counts the
    # words that overlap the strip centered on x = lo + i.
    crossings = [0] * (hi - lo + 2)
    for w in words:
        first, last = max(math.floor(w["x0"] - h) + 1, lo), min(math.ceil(w["x1"] + h) - 1, hi)
        if first <= last:
            crossings[first - lo] += 1
            crossings[last - lo + 1] -= 1
    best_x, best_crossings, running = lo, len(words) + 1, 0
    for i in range(hi - lo + 1):
        running += crossings[i]
        if running < best_crossings:
            best_x, best_crossings = lo + i, running

    lines = {round(w["top"]) for w in words}
    spanning = {round(w["top"]) for w in words if w["x0"] - h < best_x < w["x1"] + h}
    if len(spanning) > _MAX_SPANNING_LINES * len(lines):
        return None
    left = sum(1 for w in words if w["x1"] <= best_x)
    right = sum(1 for w in words if w["x0"] >= best_x)
    if min(left, right) < _MIN_COLUMN_SHARE * len(words):
        return None
    return best_x


def _extract_page_text(page: Page) -> str:
    """Extract a page's text in reading order.

    pdfplumber reads each line across the whole page width, so on a
    two-column page (the Wisconsin Statutes layout) it interleaves the
    columns line by line and breaks every subsection apart. On such a page
    the text is read column by column, in bands separated by the lines that
    span the gutter, so a full-width heading stays between the column text
    above and below it.
    """
    words = page.extract_words()
    gutter = _find_gutter(page, words) if words else None
    if gutter is None:
        return page.extract_text() or ""

    # Merge the vertical extents of gutter-spanning words and horizontal
    # rules into bands. A rule separates two column layouts stacked on one
    # page, such as a chapter's two-column table of contents above the
    # first sections, which no line of text crosses between.
    extents = [
        (w["top"], w["bottom"]) for w in words
        if w["x0"] - _GUTTER_HALF_WIDTH < gutter < w["x1"] + _GUTTER_HALF_WIDTH
    ] + [
        (line["top"], line["bottom"]) for line in page.lines
        if line["x0"] < gutter < line["x1"] and line["bottom"] - line["top"] < 2
    ]
    bands: list[list[float]] = []
    for top, bottom in sorted(extents):
        if bands and top <= bands[-1][1]:
            bands[-1][1] = max(bands[-1][1], bottom)
        else:
            bands.append([top, bottom])

    # Every character goes to exactly one region by its midpoint, so
    # characters taller than their line, such as a running header's page
    # number, are neither dropped nor read twice.
    # ``left`` is None for the full page width.
    def extract(top: float, bottom: float, left: bool | None) -> str:
        def in_region(obj: dict) -> bool:
            if "top" not in obj:
                return False
            if not top <= (obj["top"] + obj["bottom"]) / 2 < bottom:
                return False
            return left is None or ((obj["x0"] + obj["x1"]) / 2 < gutter) == left
        return page.filter(in_region).extract_text() or ""

    parts: list[str] = []
    y = float("-inf")
    for top, bottom in bands:
        parts += [extract(y, top, True), extract(y, top, False), extract(top, bottom, None)]
        y = bottom
    parts += [extract(y, float("inf"), True), extract(y, float("inf"), False)]
    return "\n".join(p for p in parts if p.strip())


def parse_pdf(file_path: str) -> ParsedDocument:
    """Parse a PDF file using pdfplumber, extracting text page by page."""
    path = Path(file_path)
    pages: list[ParsedPage] = []

    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            pages.append(ParsedPage(page_number=i + 1, text=_extract_page_text(page)))

    full_text = "\n\n".join(p.text for p in pages)

    return ParsedDocument(
        file_path=str(path.resolve()),
        file_name=path.name,
        subfolder="",  # set by caller
        pages=pages,
        full_text=full_text,
        total_pages=len(pages),
    )


def parse_docx(file_path: str) -> ParsedDocument:
    """Parse a DOCX file using python-docx, extracting paragraph text."""
    path = Path(file_path)
    doc = DocxDocument(file_path)

    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    full_text = "\n\n".join(paragraphs)

    # DOCX has no native page concept; treat as single page
    pages = [ParsedPage(page_number=1, text=full_text)] if full_text else []

    return ParsedDocument(
        file_path=str(path.resolve()),
        file_name=path.name,
        subfolder="",
        pages=pages,
        full_text=full_text,
        total_pages=1,
    )


def parse_html(file_path: str) -> ParsedDocument:
    """Parse an HTML file using BeautifulSoup, preserving header structure."""
    path = Path(file_path)

    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, "html.parser")

    # Read only the page's main content when it marks one, without site
    # navigation, headers, and footers, which would otherwise be indexed as
    # text (the Minnesota Revisor's pages are half navigation).
    root = soup.find("main") or soup
    for tag in root(["script", "style", "nav", "header", "footer", "aside"]):
        tag.decompose()

    full_text = root.get_text(separator="\n")

    # Treat as single page
    pages = [ParsedPage(page_number=1, text=full_text)] if full_text.strip() else []

    return ParsedDocument(
        file_path=str(path.resolve()),
        file_name=path.name,
        subfolder="",
        pages=pages,
        full_text=full_text,
        total_pages=1,
    )


def parse_file(file_path: str) -> ParsedDocument:
    """Dispatch to the appropriate parser based on file extension."""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext == ".pdf":
        return parse_pdf(file_path)
    elif ext == ".docx":
        return parse_docx(file_path)
    elif ext in (".html", ".htm"):
        return parse_html(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext} ({file_path})")


def _resolve_subfolder(file_path: Path, data_dir: Path) -> str:
    """Determine the subfolder name relative to the data directory.

    For data/statues/statute_1.pdf -> "statues"
    For data/case_law/2023AP001664.pdf -> "case_law"
    """
    try:
        relative = file_path.relative_to(data_dir)
        parts = relative.parts
        return parts[0] if len(parts) > 1 else ""
    except ValueError:
        return ""


def parse_directory(data_dir: str) -> list[ParsedDocument]:
    """Walk the data directory recursively and parse all supported files.

    Args:
        data_dir: Path to the root data directory containing subfolders.

    Returns:
        List of ParsedDocument objects, one per successfully parsed file.
    """
    data_path = Path(data_dir).resolve()
    if not data_path.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    files = sorted(
        f for f in data_path.rglob("*")
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    if not files:
        logger.warning(f"No supported files found in {data_dir}")
        return []

    documents: list[ParsedDocument] = []

    for i, file_path in enumerate(files, 1):
        logger.info(f"Parsing {file_path.name} ({i}/{len(files)})")
        try:
            doc = parse_file(str(file_path))
            doc.subfolder = _resolve_subfolder(file_path, data_path)
            documents.append(doc)
        except Exception as e:
            logger.error(f"Failed to parse {file_path}: {e}")
            continue

    logger.info(f"Successfully parsed {len(documents)}/{len(files)} files")
    return documents
