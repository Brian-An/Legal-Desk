"""Turn one archived source file into provision revisions and index chunks.

This generic extractor parses, normalizes, and chunks a file exactly as the
app always has, and records the whole file as a single provision revision.
Plain files do not mark section boundaries reliably (multi-column statute
PDFs interleave a chapter's table of contents with its sections), so
section-level provisions, effective dates, and pinpoint anchors come from
publisher-specific adapters instead of being guessed here.
"""

from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from backend.ingestion.chunking import Chunk, chunk_document
from backend.ingestion.metadata import (
    DocumentScope,
    extract_metadata,
    infer_source_type,
)
from backend.ingestion.normalizer import normalize_text
from backend.ingestion.parser import parse_file
from backend.retrieval.scope import date_key, state_code
from backend.sources.models import (
    Collection,
    ProvisionRevision,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    make_provision_id,
)

# Bump when the output of ``extract_document`` changes, so cached extractions are rebuilt.
EXTRACTION_VERSION = 3

MetadataValue = str | int | float | bool

# The chunker picks its hierarchy patterns from a folder name.
CHUNKER_FOLDER: dict[Collection, str] = {
    Collection.STATUTES: "statute",
    Collection.ADMINISTRATIVE_CODE: "statute",
    Collection.MUNICIPAL_CODE: "statute",
    Collection.COURT_OPINIONS: "case_law",
    Collection.AGENCY_POLICY: "policy",
    Collection.TRAINING: "training",
}


class IndexedChunk(BaseModel):
    """One chunk as stored in the index, with the revision it belongs to."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    revision_id: str
    # The stored and embedded text: context header, blank line, chunk text.
    document: str
    metadata: dict[str, MetadataValue]


class Extraction(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    revisions: tuple[ProvisionRevision, ...]
    chunks: tuple[IndexedChunk, ...]


def display_name(location: SourceLocation, document: SourceDocument) -> str:
    """The file name a person would recognize, from its path or URL."""
    if location.local_path:
        return PurePosixPath(location.local_path).name
    if location.url is not None:
        name = PurePosixPath(urlsplit(str(location.url)).path).name
        if name:
            return name
    return document.sha256


def display_location(location: SourceLocation) -> str:
    return str(location.url) if location.url is not None else location.local_path or ""


def embedding_text(chunk: Chunk) -> str:
    return f"{chunk.context_header}\n\n{chunk.text}" if chunk.context_header else chunk.text


def chunk_metadata(
    entry: SourceRegistryEntry,
    revision: ProvisionRevision,
    location: SourceLocation,
    chunk_id: str,
    base: dict[str, MetadataValue],
) -> dict[str, MetadataValue]:
    """Index metadata for a chunk: ``base`` plus its source, scope, and revision facts.

    Scope fields follow ``backend.retrieval.scope``: dates are YYYYMMDD
    integers with 0 for unknown, ``superseded`` defaults to False until
    the sync marks an earlier copy of a changed file, and ``access`` comes
    from the revision, so no chunk is more widely visible than its text.
    """
    return {
        "superseded": False,
        **base,
        "doc_id": chunk_id,
        "source_file": display_location(location),
        "source_id": entry.source_id,
        "jurisdiction_code": entry.jurisdiction,
        "state_code": state_code(entry.jurisdiction),
        "agency": entry.agency or "",
        "access": revision.access.value,
        "collection": entry.collection.value,
        "provision_id": revision.provision_id,
        "revision_id": revision.revision_id,
        "canonical_citation": revision.canonical_citation,
        "publisher_url": str(revision.publisher_url) if revision.publisher_url else "",
        "source_sha256": revision.source_sha256,
        "publication_date": date_key(revision.publication_date),
        "effective_start": date_key(revision.effective_start),
        "effective_end": date_key(revision.effective_end),
        "edition": revision.edition or "",
    }


def extract_document(
    entry: SourceRegistryEntry,
    document: SourceDocument,
    path: Path,
    location: SourceLocation,
) -> Extraction:
    """Extract one whole-file revision and its chunks from the archived file at ``path``."""
    name = display_name(location, document)
    parsed = parse_file(str(path))
    parsed.file_name = name
    parsed.subfolder = CHUNKER_FOLDER[entry.collection]
    text = normalize_text(parsed.full_text)
    chunks = [c for c in chunk_document(parsed, text) if c.text.strip()]
    if not chunks:
        raise ValueError(f"{name} ({document.sha256}) has no extractable text")

    revision = ProvisionRevision(
        provision_id=make_provision_id(entry.jurisdiction, entry.collection, PurePosixPath(name).stem),
        text=text,
        canonical_citation=name,
        publisher_url=location.url,
        source_sha256=document.sha256,
    )
    scope = DocumentScope(jurisdiction=entry.jurisdiction, agency=entry.agency or "")
    source_type = infer_source_type(parsed.subfolder)
    indexed = []
    for ordinal, chunk in enumerate(chunks):
        chunk_id = f"{revision.revision_id}#{ordinal}"
        base = extract_metadata(chunk, parsed, scope)
        base["source_type"] = source_type
        indexed.append(IndexedChunk(
            id=chunk_id,
            revision_id=revision.revision_id,
            document=embedding_text(chunk),
            metadata=chunk_metadata(entry, revision, location, chunk_id, base),
        ))
    return Extraction(revisions=(revision,), chunks=tuple(indexed))
