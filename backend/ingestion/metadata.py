"""Metadata extraction for legal document chunks.

Builds a unified metadata dictionary per chunk using file path info,
folder structure, and regex-based extraction of statute numbers,
case citations, and chapter references.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from backend.retrieval.scope import date_key, state_code

if TYPE_CHECKING:
    from backend.ingestion.chunking import Chunk
    from backend.ingestion.parser import ParsedDocument

# ---------------------------------------------------------------------------
# Source type mapping (subfolder name → canonical type)
# ---------------------------------------------------------------------------


SUBFOLDER_TO_SOURCE_TYPE: dict[str, str] = {
    "statute": "statute",
    "statutes": "statute",
    "case_law": "case_law",
    "training": "training",
    "policy": "policy",
}

# ---------------------------------------------------------------------------
# Jurisdiction keywords
# ---------------------------------------------------------------------------

LOCAL_JURISDICTION_KEYWORDS: list[str] = [
    "madison",
    "milwaukee",
    "dane county",
    "milwaukee county",
    "city of madison",
    "city of milwaukee",
]

# ---------------------------------------------------------------------------
# Regex patterns for optional metadata fields
# ---------------------------------------------------------------------------

# Matches: § 940.01, 346.63(1)(a), § 940.01(2)
STATUTE_NUMBER_PATTERN = re.compile(
    r"(?:\u00a7\s*)?(\d{2,4}\.\d{2,4}(?:\(\d+\)(?:\([a-z]\))?)?)"
)

# Matches: 2023 WI App 45, 2023 WI 12, 2023AP001234, and Illinois public
# domain citations: 2026 IL 132018, 2026 IL App (1st) 250845, 2026 IL App (5th) 250593-U
CASE_CITATION_PATTERN = re.compile(
    r"(\d{4}\s*(?:WI\s*(?:App\s*)?\d+|AP\s*\d+|IL\s+(?:App\s+\((?:1st|2d|3d|4th|5th)\)\s+)?\d+(?:-[UB])?))"
)

# Matches: Chapter 943, Chapter 346A
CHAPTER_PATTERN = re.compile(r"Chapter\s+(\d+[A-Z]?)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Legal scope of a document
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DocumentScope:
    """Where and when a document applies, from its registry entry or manifest.

    Dates the source does not state stay None, as in ``backend.sources.models``.
    """

    # ISO-style code from the source registry, e.g. "us-wi" or "us-wi-madison".
    jurisdiction: str
    # The agency whose own policy the document is; empty for law that binds everyone.
    agency: str = ""
    effective_start: date | None = None
    effective_end: date | None = None
    # A later indexed edition replaces this document.
    superseded: bool = False


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def generate_doc_id(chunk_text: str, source_file: str, chunk_index: int) -> str:
    """Generate a deterministic unique ID for a chunk.

    Uses SHA-256 of (source_file + chunk_index + first 200 chars of text).
    Deterministic so re-running ingestion with the same parameters produces
    the same IDs, making ChromaDB upserts idempotent.
    """
    content = f"{source_file}::{chunk_index}::{chunk_text[:200]}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def parent_id(source_file: str, section_index: int | None) -> str:
    """The id shared by the structural chunks of one section; empty otherwise."""
    if section_index is None:
        return ""
    return hashlib.sha256(f"{source_file}::section::{section_index}".encode("utf-8")).hexdigest()[:32]


def infer_source_type(subfolder: str) -> str:
    """Map a subfolder name to a canonical source type."""
    return SUBFOLDER_TO_SOURCE_TYPE.get(subfolder.lower(), "unknown")


def infer_jurisdiction(text: str, file_name: str) -> str:
    """Determine jurisdiction based on text content and filename.

    Returns "local_department" if Madison/Milwaukee keywords are found,
    otherwise "state".
    """
    search_text = f"{file_name} {text[:2000]}".lower()
    for keyword in LOCAL_JURISDICTION_KEYWORDS:
        if keyword in search_text:
            return "local_department"
    return "state"


def extract_statute_numbers(text: str) -> list[str]:
    """Extract all statute number references from text."""
    matches = STATUTE_NUMBER_PATTERN.findall(text)
    return list(dict.fromkeys(matches))  # deduplicate, preserve order


def extract_case_citations(text: str) -> list[str]:
    """Extract all case citation references from text."""
    matches = CASE_CITATION_PATTERN.findall(text)
    return list(dict.fromkeys(matches))


def extract_chapter_numbers(text: str) -> list[str]:
    """Extract all chapter number references from text."""
    matches = CHAPTER_PATTERN.findall(text)
    return list(dict.fromkeys(matches))


def extract_metadata(chunk: "Chunk", parsed_doc: "ParsedDocument", scope: DocumentScope) -> dict:
    """Build the complete metadata dictionary for a chunk.

    All values are str, int, float, or bool to satisfy ChromaDB constraints.
    Lists are stored as comma-separated strings, and dates as YYYYMMDD
    integers with 0 for unknown (see ``backend.retrieval.scope``).

    ``jurisdiction`` is the legacy state/local_department label that the
    relevance boost and safety flags read; retrieval scoping uses
    ``jurisdiction_code`` and ``state_code``.

    Returns:
        dict with keys: doc_id, source_type, jurisdiction, jurisdiction_code,
        state_code, agency, effective_start, effective_end, superseded,
        title, source_file, chunk_index, start_page, end_page,
        context_header, start_char, end_char, parent_id, statute_numbers,
        case_citations, chapter_numbers, token_count.
    """
    combined_text = f"{chunk.context_header}\n{chunk.text}"
    title = Path(parsed_doc.file_name).stem

    statute_nums = extract_statute_numbers(combined_text)
    case_cites = extract_case_citations(combined_text)
    chapter_nums = extract_chapter_numbers(combined_text)

    return {
        "doc_id": generate_doc_id(chunk.text, parsed_doc.file_path, chunk.chunk_index),
        "source_type": infer_source_type(parsed_doc.subfolder),
        "jurisdiction": infer_jurisdiction(chunk.text, parsed_doc.file_name),
        "jurisdiction_code": scope.jurisdiction,
        "state_code": state_code(scope.jurisdiction),
        "agency": scope.agency,
        "effective_start": date_key(scope.effective_start),
        "effective_end": date_key(scope.effective_end),
        "superseded": scope.superseded,
        "title": title,
        "source_file": parsed_doc.file_path,
        "chunk_index": chunk.chunk_index,
        "start_page": chunk.start_page,
        "end_page": chunk.end_page,
        "context_header": chunk.context_header,
        "start_char": chunk.start_char,
        "end_char": chunk.end_char,
        "parent_id": parent_id(parsed_doc.file_path, chunk.section_index),
        "statute_numbers": ",".join(statute_nums),
        "case_citations": ",".join(case_cites),
        "chapter_numbers": ",".join(chapter_nums),
        "token_count": chunk.token_count,
    }
