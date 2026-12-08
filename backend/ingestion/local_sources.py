"""Approved local sources: municipal codes and agency policies read through a manifest.

A local municipal code or agency policy source keeps an approval manifest
(``backend.sources.models.LocalManifest``) beside its files. The manifest
lists each approved edition by SHA-256 with the facts a person confirmed:
designation, title, document type, version, effective dates, and access.
A sync reads only listed files, and fails on a listed file whose bytes
changed since approval.

Reading keeps what an officer relies on in a procedure:

- Numbered and lettered steps keep their numbers, including HTML ``<ol>``
  items and Word list numbering, which plain text extraction drops.
- Every table row is written with its column headers ("Offense: Speeding;
  Fine: $30"), so a row split from its header by chunking, or carried onto
  the next PDF page without a repeated header row, still reads correctly.
- Chunks keep the PDF pages they came from, and each revision has an
  anchor per page.

A PDF page with no usable text layer (a scan, or text in fonts that do not
map to characters) is read by OCR only when the manifest lists it as
verified, and only when the OCR output still hashes to the verified text.
``python -m backend.ingestion.local_sources check SOURCE_ID`` finds such
pages and prints their OCR text and hash for a person to verify.

    python -m backend.ingestion.local_sources check SOURCE_ID
"""

import argparse
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pdfplumber
from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import PreformattedString
from docx import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph
from pdfplumber.page import Page

from backend.config import settings
from backend.ingestion.adapters import FORMAT_BY_SUFFIX, DiscoveredFile, RelatedFiles
from backend.ingestion.chunking import chunk_document
from backend.ingestion.extract import (
    CHUNKER_FOLDER,
    EXTRACTION_VERSION,
    Extraction,
    IndexedChunk,
    MetadataValue,
    chunk_metadata,
    embedding_text,
)
from backend.ingestion.fetch import Fetcher
from backend.ingestion.metadata import DocumentScope, extract_metadata, extract_statute_numbers
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import ParsedDocument, ParsedPage, extract_page_text
from backend.sources.models import (
    AccessScope,
    Collection,
    FileFormat,
    LocalDocument,
    LocalManifest,
    PinpointAnchor,
    ProvisionRevision,
    SourceDocument,
    SourceLocation,
    SourceRegistry,
    SourceRegistryEntry,
    hash_text,
    make_provision_id,
)
from backend.sources.registry import REPO_ROOT, hash_file, load_manifest, load_registry

logger = logging.getLogger(__name__)

# Bump when the output of ``extract_approved`` changes, so cached extractions are rebuilt.
LOCAL_SOURCE_EXTRACTION_VERSION = 1

# What a reader sees as the kind of source, in prompts and citations.
SOURCE_TYPES: dict[Collection, str] = {
    Collection.MUNICIPAL_CODE: "ordinance",
    Collection.AGENCY_POLICY: "policy",
}

# Reads one PDF page image and returns its text.
OcrFunction = Callable[[Page], str]


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _cell(value: str | None) -> str:
    return " ".join((value or "").split())


def render_table(header: Sequence[str | None], rows: Sequence[Sequence[str | None]]) -> str:
    """A table as one line of column names, then one self-describing line per row."""
    names = [_cell(name) or f"Column {i}" for i, name in enumerate(header, 1)]
    lines = [f"Table: {' | '.join(names)}"]
    for row in rows:
        cells = [_cell(value) for value in row]
        pairs = [f"{name}: {value}" for name, value in zip(names, cells, strict=False) if value]
        pairs += [value for value in cells[len(names):] if value]
        if pairs:
            lines.append("; ".join(pairs))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# PDF pages
# ---------------------------------------------------------------------------

# A page needs OCR when fewer than this many letters survive extraction on
# a page that carries an image (a scan), or when more than this share of
# its visible characters are unmapped glyphs ("(cid:12)", U+FFFD, or the
# private use area some fonts map their glyphs to).
_MIN_LETTERS = 25
_MAX_UNMAPPED_SHARE = 0.1
_UNMAPPED = re.compile(r"\(cid:\d+\)|[�-]")
# A table that starts a page continues the previous page's table when the
# text above it is no more than a running header: this many short lines.
_RUNNING_HEADER_LINES = 2
_RUNNING_HEADER_CHARS = 80


def text_layer_unusable(text: str, has_images: bool) -> bool:
    """Whether a PDF page's extracted text cannot stand for what the page shows."""
    visible = re.sub(r"\s", "", text)
    unmapped = sum(len(m) for m in _UNMAPPED.findall(visible))
    if visible and unmapped / len(visible) > _MAX_UNMAPPED_SHARE:
        return True
    letters = sum(ch.isalpha() for ch in _UNMAPPED.sub("", visible))
    return has_images and letters < _MIN_LETTERS


@dataclass(frozen=True)
class _OpenTable:
    """The table a page ends on, which the next page's first table may continue."""

    header: tuple[str | None, ...]


def _is_running_header(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    return len(lines) <= _RUNNING_HEADER_LINES and all(len(line) <= _RUNNING_HEADER_CHARS for line in lines)


def _pdf_page_text(page: Page, carried: _OpenTable | None) -> tuple[str, _OpenTable | None]:
    """A page's text in reading order with its tables rendered, and the table it ends on."""
    tables = sorted(page.find_tables(), key=lambda t: t.bbox[1])
    if not tables:
        return extract_page_text(page), None

    boxes = [t.bbox for t in tables]

    def outside_tables(obj: dict) -> bool:
        x, y = (obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2
        return not any(x0 <= x < x1 and top <= y < bottom for x0, top, x1, bottom in boxes)

    def text_between(top: float, bottom: float) -> str:
        def keep(obj: dict) -> bool:
            return "top" in obj and top <= (obj["top"] + obj["bottom"]) / 2 < bottom and outside_tables(obj)
        return page.filter(keep).extract_text() or ""

    parts: list[str] = []
    y = float("-inf")
    open_table: _OpenTable | None = None
    for index, table in enumerate(tables):
        above = text_between(y, table.bbox[1])
        rows = table.extract()
        if not rows:
            continue
        header, body = tuple(rows[0]), rows[1:]
        continues = (
            index == 0 and carried is not None and _is_running_header(above)
            and len(header) == len(carried.header) and header != carried.header
        )
        if continues:
            assert carried is not None
            header, body = carried.header, rows
        parts += [above, render_table(header, body)]
        open_table = _OpenTable(header)
        y = table.bbox[3]
    below = text_between(y, float("inf"))
    parts.append(below)
    # Only a table that closes the page can continue onto the next one.
    ends_on_table = open_table if not below.strip() or _is_running_header(below) else None
    return "\n".join(p for p in parts if p.strip()), ends_on_table


def tesseract_ocr(page: Page) -> str:
    """OCR a PDF page with the Tesseract command line tool."""
    command = shutil.which(settings.OCR_COMMAND)
    if command is None:
        raise RuntimeError(f"OCR needs {settings.OCR_COMMAND!r} (Tesseract) on the PATH")
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / "page.png"
        page.to_image(resolution=settings.OCR_RESOLUTION).original.save(image)
        result = subprocess.run(
            [command, str(image), "stdout"], capture_output=True, text=True, check=False
        )
    if result.returncode != 0:
        raise RuntimeError(f"OCR of page {page.page_number} failed: {result.stderr.strip()}")
    return result.stdout


@dataclass(frozen=True)
class PdfPageReading:
    page_number: int
    text: str
    # True when the text layer was unusable and ``text`` is unverified until checked.
    needs_ocr: bool


def read_pdf_pages(path: Path, ocr_pages: set[int], ocr: OcrFunction) -> list[PdfPageReading]:
    """Each page's text: its text layer, or OCR for pages listed in ``ocr_pages``.

    A page with an unusable text layer that is not listed is returned with
    ``needs_ocr`` set and its unusable text, for the caller to report.
    """
    readings: list[PdfPageReading] = []
    carried: _OpenTable | None = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text, carried = _pdf_page_text(page, carried)
            unusable = text_layer_unusable(text, bool(page.images))
            if unusable and page.page_number in ocr_pages:
                text, carried = ocr(page), None
            readings.append(PdfPageReading(page.page_number, text, unusable))
    return readings


# ---------------------------------------------------------------------------
# HTML and Word documents
# ---------------------------------------------------------------------------

_HTML_BLOCKS = {
    "address", "article", "blockquote", "br", "dd", "div", "dl", "dt", "figcaption", "figure",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "li", "ol", "p", "pre", "section", "td", "th", "tr", "ul",
}


def _list_label(style: str, number: int) -> str:
    if style in ("a", "lowerLetter"):
        return f"{_letters(number)}."
    if style in ("A", "upperLetter"):
        return f"{_letters(number).upper()}."
    if style in ("i", "lowerRoman"):
        return f"{_roman(number).lower()}."
    if style in ("I", "upperRoman"):
        return f"{_roman(number)}."
    if style in ("bullet", "none"):
        return "•" if style == "bullet" else ""
    return f"{number}."


def _letters(number: int) -> str:
    label = ""
    while number > 0:
        number, rest = divmod(number - 1, 26)
        label = chr(ord("a") + rest) + label
    return label


def _roman(number: int) -> str:
    numerals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    label = ""
    for value, numeral in numerals:
        count, number = divmod(number, value)
        label += numeral * count
    return label


def _html_text(node: Tag) -> str:
    """Text with a line per block element and inline elements joined into their line."""
    out: list[str] = []

    def walk(element: Tag) -> None:
        for child in element.children:
            if isinstance(child, PreformattedString):
                continue  # comments, doctypes, and other markup that is not text
            if isinstance(child, NavigableString):
                out.append(re.sub(r"\s+", " ", child))
            elif isinstance(child, Tag):
                block = child.name in _HTML_BLOCKS
                if block:
                    out.append("\n")
                walk(child)
                if block:
                    out.append("\n")

    walk(node)
    lines = (" ".join(line.split()) for line in "".join(out).split("\n"))
    return "\n".join(line for line in lines if line)


def _html_table(table: Tag) -> str:
    rows = [
        [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"], recursive=False)]
        for tr in table.find_all("tr")
        if tr.find_parent("table") is table
    ]
    rows = [row for row in rows if any(row)]
    return render_table(rows[0], rows[1:]) if rows else ""


def read_html(path: Path) -> str:
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    root = soup.find("main") or soup.body or soup
    for tag in root(["script", "style", "nav", "header", "footer", "aside"]):
        tag.decompose()
    # Innermost tables first, so a nested table is rendered into its cell.
    for table in reversed(root.find_all("table")):
        rendered = soup.new_tag("div")
        for line in _html_table(table).splitlines():
            row = soup.new_tag("p")
            row.string = line
            rendered.append(row)
        table.replace_with(rendered)
    for ol in root.find_all("ol"):
        number = int(ol.get("start", 1))
        for li in ol.find_all("li", recursive=False):
            li.insert(0, NavigableString(f"{_list_label(ol.get('type', '1'), number)} "))
            number += 1
    return _html_text(root)


def _docx_list_formats(document) -> dict[tuple[str, int], tuple[str, int]]:
    """(numId, level) -> (number format, start) from the document's numbering part."""
    try:
        numbering = document.part.numbering_part.element
    except (KeyError, NotImplementedError):
        return {}
    abstract: dict[str, dict[int, tuple[str, int]]] = {}
    for definition in numbering.findall(qn("w:abstractNum")):
        levels: dict[int, tuple[str, int]] = {}
        for level in definition.findall(qn("w:lvl")):
            fmt, start = level.find(qn("w:numFmt")), level.find(qn("w:start"))
            levels[int(level.get(qn("w:ilvl")))] = (
                fmt.get(qn("w:val")) if fmt is not None else "decimal",
                int(start.get(qn("w:val"))) if start is not None else 1,
            )
        abstract[definition.get(qn("w:abstractNumId"))] = levels
    formats: dict[tuple[str, int], tuple[str, int]] = {}
    for num in numbering.findall(qn("w:num")):
        reference = num.find(qn("w:abstractNumId"))
        if reference is None:
            continue
        for level, value in abstract.get(reference.get(qn("w:val")), {}).items():
            formats[(num.get(qn("w:numId")), level)] = value
    return formats


def _docx_numbering(paragraph: DocxParagraph) -> tuple[str, int] | None:
    """The paragraph's (numId, level), set on the paragraph or by its style."""
    for element in (paragraph._p, paragraph.style.element if paragraph.style is not None else None):
        num_pr = element.find(f"{qn('w:pPr')}/{qn('w:numPr')}") if element is not None else None
        if num_pr is None:
            continue
        num_id, level = num_pr.find(qn("w:numId")), num_pr.find(qn("w:ilvl"))
        if num_id is not None and num_id.get(qn("w:val")) != "0":
            return num_id.get(qn("w:val")), int(level.get(qn("w:val"))) if level is not None else 0
    return None


def read_docx(path: Path) -> str:
    """Paragraphs and tables in document order, with list numbers written out."""
    document = DocxDocument(str(path))
    formats = _docx_list_formats(document)
    counters: dict[str, list[int]] = {}
    lines: list[str] = []
    for block in document.iter_inner_content():
        if isinstance(block, DocxTable):
            rows = [[cell.text for cell in row.cells] for row in block.rows]
            if rows:
                lines.append(render_table(rows[0], rows[1:]))
            continue
        text = block.text.strip()
        numbering = _docx_numbering(block)
        if numbering is not None and text:
            num_id, level = numbering
            style, start = formats.get((num_id, level), ("decimal", 1))
            counts = counters.setdefault(num_id, [])
            counts[level + 1:] = []
            counts += [0] * (level + 1 - len(counts))
            counts[level] = counts[level] + 1 if counts[level] else start
            label = _list_label(style, counts[level])
            text = f"{label} {text}" if label else text
        if text:
            lines.append(text)
    return "\n\n".join(lines)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


def read_pages(
    path: Path,
    file_format: FileFormat,
    document: LocalDocument,
    ocr: OcrFunction,
) -> list[ParsedPage]:
    """The document's pages, normalized, with OCR checked against the manifest."""
    if file_format is not FileFormat.PDF:
        if document.ocr_pages:
            raise ValueError(f"{document.file}: ocr_pages apply only to PDF files")
        readers = {FileFormat.HTML: read_html, FileFormat.DOCX: read_docx, FileFormat.TEXT: _read_text}
        if file_format not in readers:
            raise ValueError(f"{document.file}: {file_format} files are not supported for approved sources")
        return [ParsedPage(page_number=1, text=normalize_text(readers[file_format](path)))]

    verified = {p.page: p.text_sha256 for p in document.ocr_pages}
    readings = read_pdf_pages(path, set(verified), ocr)
    problems: list[str] = []
    unlisted = [r.page_number for r in readings if r.needs_ocr and r.page_number not in verified]
    if unlisted:
        problems.append(
            f"pages {', '.join(map(str, unlisted))} have no usable text layer; run the local_sources check "
            "command to OCR them, verify the text against each page, and list them under ocr_pages"
        )
    for reading in readings:
        expected = verified.get(reading.page_number)
        if expected is None:
            continue
        if not reading.needs_ocr:
            problems.append(f"page {reading.page_number} has a usable text layer; remove it from ocr_pages")
        elif (actual := hash_text(reading.text)) != expected:
            problems.append(
                f"OCR of page {reading.page_number} reads differently from the verified text "
                f"(text_sha256 {actual}); verify it again before updating ocr_pages"
            )
    missing = sorted(set(verified) - {r.page_number for r in readings})
    if missing:
        problems.append(f"ocr_pages lists pages {', '.join(map(str, missing))}, which the PDF does not have")
    if problems:
        raise ValueError(f"{document.file}: " + "; ".join(problems))
    return [ParsedPage(page_number=r.page_number, text=normalize_text(r.text)) for r in readings]


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def citation_for(entry: SourceRegistryEntry, document: LocalDocument) -> str:
    return document.citation or f"{entry.publisher} {document.designation}"


def display_title(entry: SourceRegistryEntry, document: LocalDocument) -> str:
    """How passages and citations name the document, e.g. "Madison PD General Order 6-200, Vehicle Pursuits (Rev. 4)"."""
    return f"{citation_for(entry, document)}, {document.title} ({document.version})"


def access_for(entry: SourceRegistryEntry, document: LocalDocument) -> AccessScope:
    access = document.access or entry.access
    if access is AccessScope.AGENCY and entry.agency is None:
        raise ValueError(f"{document.file} limits access to an agency, but {entry.source_id} names none")
    return access


def extract_approved(
    entry: SourceRegistryEntry,
    manifest: LocalManifest,
    approved: LocalDocument,
    document: SourceDocument,
    path: Path,
    location: SourceLocation,
    ocr: OcrFunction,
) -> Extraction:
    """One revision for an approved edition, and its chunks with page references."""
    pages = read_pages(path, document.format, approved, ocr)
    # The page texts are joined exactly as the chunker maps offsets to pages.
    text = "\n\n".join(page.text for page in pages)
    if not text.strip():
        raise ValueError(f"{approved.file} ({document.sha256}) has no extractable text")

    revision = ProvisionRevision(
        provision_id=make_provision_id(entry.jurisdiction, entry.collection, approved.designation, entry.agency),
        text=text,
        canonical_citation=citation_for(entry, approved),
        heading=approved.title,
        source_sha256=document.sha256,
        publication_date=approved.publication_date,
        effective_start=approved.effective_start,
        effective_end=manifest.effective_end(approved),
        edition=approved.version,
        access=access_for(entry, approved),
        anchors=tuple(
            PinpointAnchor(label=f"p. {page.page_number}", pdf_page=page.page_number)
            for page in pages
            if document.format is FileFormat.PDF and page.text
        ),
    )
    title = display_title(entry, approved)
    parsed = ParsedDocument(
        file_path=revision.revision_id,
        # The chunker titles chunks with the file name minus its extension.
        file_name=f"{title}{PurePosixPath(approved.file).suffix}",
        subfolder=CHUNKER_FOLDER[entry.collection],
        pages=pages,
        full_text=text,
        total_pages=len(pages),
    )
    scope = DocumentScope(jurisdiction=entry.jurisdiction, agency=entry.agency or "")
    # An ordinance's own number looks like a statute number ("Sec. 24.08"), and
    # would otherwise make it the cross-reference target for that statute.
    own_numbers = set(extract_statute_numbers(approved.designation)) \
        if entry.collection is Collection.MUNICIPAL_CODE else set()
    indexed: list[IndexedChunk] = []
    for ordinal, chunk in enumerate(c for c in chunk_document(parsed, text) if c.text.strip()):
        # Every chunk names its document, so the agency and designation are
        # embedded and searchable with the text.
        if chunk.context_header != title:
            chunk.context_header = f"{title} > {chunk.context_header}" if chunk.context_header else title
        chunk_id = f"{revision.revision_id}#{ordinal}"
        base: dict[str, MetadataValue] = extract_metadata(chunk, parsed, scope)
        base["statute_numbers"] = ",".join(
            n for n in str(base["statute_numbers"]).split(",") if n and n not in own_numbers
        )
        base["source_type"] = SOURCE_TYPES.get(entry.collection, base["source_type"])
        # The legacy label the relevance boost and safety notes read.
        base["jurisdiction"] = "local_department"
        metadata = chunk_metadata(entry, revision, location, chunk_id, base)
        metadata["title"] = title
        metadata["document_type"] = approved.document_type
        indexed.append(IndexedChunk(
            id=chunk_id,
            revision_id=revision.revision_id,
            document=embedding_text(chunk),
            metadata=metadata,
        ))
    return Extraction(revisions=(revision,), chunks=tuple(indexed))


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------


def _source_folder(entry: SourceRegistryEntry, repo_root: Path) -> Path:
    if entry.local_path is None:
        raise ValueError(f"{entry.source_id} has no local_path")
    return repo_root / entry.local_path


def _unlisted_files(entry: SourceRegistryEntry, manifest: LocalManifest, folder: Path) -> Iterator[Path]:
    listed = {document.file for document in manifest.documents}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if path.is_file() and path.suffix.lower() in FORMAT_BY_SUFFIX and relative not in listed \
                and relative != entry.manifest:
            yield path


class ManifestAdapter:
    """The editions an approval manifest lists, read with tables, steps, pages, and verified OCR."""

    version = f"manifest-{LOCAL_SOURCE_EXTRACTION_VERSION}-{EXTRACTION_VERSION}"

    def __init__(self, repo_root: Path = REPO_ROOT, ocr: OcrFunction = tesseract_ocr):
        self.repo_root = repo_root
        self.ocr = ocr

    def discover(self, entry: SourceRegistryEntry, fetcher: Fetcher) -> list[DiscoveredFile]:
        folder = _source_folder(entry, self.repo_root)
        manifest = load_manifest(entry, self.repo_root)
        files: list[DiscoveredFile] = []
        for approved in manifest.documents:
            path = folder / approved.file
            file_format = FORMAT_BY_SUFFIX.get(path.suffix.lower())
            if file_format is None or file_format not in entry.formats:
                raise ValueError(f"{entry.source_id}: {approved.file} is not one of the formats {entry.formats}")
            if not path.is_file():
                raise FileNotFoundError(f"{entry.source_id}: approved file {path} is missing")
            if (actual := hash_file(path)) != approved.sha256:
                raise ValueError(
                    f"{entry.source_id}: {approved.file} changed since it was approved "
                    f"(sha256 {actual}); list a new edition for the new bytes"
                )
            files.append(DiscoveredFile(format=file_format, path=path))
        for path in _unlisted_files(entry, manifest, folder):
            logger.warning(f"{entry.source_id}: {path} is not in the manifest and is not indexed")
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
        manifest = load_manifest(entry, self.repo_root)
        approved = manifest.find(document.sha256)
        if approved is None:
            raise ValueError(
                f"the manifest no longer lists {document.sha256}, an edition in the active release; "
                "keep a replaced edition's file and manifest entry so its history stays available"
            )
        return extract_approved(entry, manifest, approved, document, path, location, self.ocr)

    def extraction_inputs(self, entry: SourceRegistryEntry, document: SourceDocument) -> str:
        manifest = load_manifest(entry, self.repo_root)
        approved = manifest.find(document.sha256)
        if approved is None:
            return ""
        # A later edition sets this one's end date, so it is an input too.
        end = manifest.effective_end(approved)
        return json.dumps([approved.model_dump(mode="json"), end.isoformat() if end else None])


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def check_source(
    entry: SourceRegistryEntry,
    repo_root: Path = REPO_ROOT,
    ocr: OcrFunction = tesseract_ocr,
) -> tuple[list[str], bool]:
    """A report on a source's manifest and files, and whether the source is ready to sync."""
    report: list[str] = []
    ready = True
    folder = _source_folder(entry, repo_root)
    try:
        manifest = load_manifest(entry, repo_root)
    except ValueError as exc:
        return [str(exc)], False

    for approved in manifest.documents:
        path = folder / approved.file
        try:
            access = access_for(entry, approved).value
        except ValueError as exc:
            report.append(f"{approved.file}: {exc}")
            ready = False
            continue
        report.append(f"{approved.file}: {display_title(entry, approved)} [{access}]")
        if not path.is_file():
            report.append("  MISSING: the file does not exist")
            ready = False
            continue
        if (actual := hash_file(path)) != approved.sha256:
            report.append(f"  CHANGED: the file hashes to {actual}, not the approved sha256")
            ready = False
            continue
        if path.suffix.lower() != ".pdf":
            continue
        verified = {p.page: p.text_sha256 for p in approved.ocr_pages}
        with pdfplumber.open(path) as pdf:
            carried: _OpenTable | None = None
            for page in pdf.pages:
                text, carried = _pdf_page_text(page, carried)
                if not text_layer_unusable(text, bool(page.images)):
                    if page.page_number in verified:
                        report.append(f"  page {page.page_number}: has a usable text layer; remove it from ocr_pages")
                        ready = False
                    continue
                ocr_text = ocr(page)
                digest = hash_text(ocr_text)
                status = "verified" if verified.get(page.page_number) == digest else "NEEDS VERIFICATION"
                ready = ready and status == "verified"
                report.append(f"  page {page.page_number}: no usable text layer, OCR {status}")
                report.append(f'    {{"page": {page.page_number}, "text_sha256": "{digest}"}}')
                report += [f"    | {line}" for line in ocr_text.strip().splitlines()]
    for path in _unlisted_files(entry, manifest, folder):
        report.append(f"{path.relative_to(folder).as_posix()}: NOT APPROVED (sha256 {hash_file(path)})")
    return report, ready


def main(argv: Sequence[str] | None = None, registry: SourceRegistry | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m backend.ingestion.local_sources", description=__doc__.split("\n\n")[0],
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check a source's manifest and OCR the pages that need it")
    check.add_argument("source_id", metavar="SOURCE_ID")
    args = parser.parse_args(argv)

    registry = registry or load_registry()
    entry = registry.get(args.source_id)
    if entry.manifest is None:
        print(f"{entry.source_id} has no approval manifest", file=sys.stderr)
        return 2
    report, ready = check_source(entry)
    print("\n".join(report))
    print("Ready to sync." if ready else "Not ready to sync; fix the entries marked above.")
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
