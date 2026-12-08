"""Court opinions as provision revisions: one revision per version, chunked by part and paragraph.

A court adapter parses an opinion's file into its facts (court, citation,
docket, filing date, slip or final status) and its parts: the majority
opinion and each concurrence or dissent, as numbered paragraphs with the
PDF pages they fall on. This module turns that into a revision and its
index chunks.

Every version of an opinion is a revision of one provision, keyed by its
public domain citation, e.g. "us-il:court_opinions:2026_il_132018". Each
version starts on the filing date, the day the decision binds, and the
sync keeps only the preferred version current (see
``backend.ingestion.sync``), so a slip opinion stays in the release as
history once the final text arrives.

Chunks hold whole consecutive paragraphs of one part, so a chunk never
mixes the majority's reasoning with a dissent's, and every chunk can be
cited by its paragraphs: "People v. Smith, 2026 IL 132018, ¶¶ 3-7". A
paragraph too long for one chunk is split at sentence ends, and each
piece still cites that paragraph.
"""

from dataclasses import dataclass
from enum import StrEnum

from backend.config import settings
from backend.ingestion.chunking import Chunk, chunk_strategy, count_tokens, split_at_sentences
from backend.ingestion.extract import (
    Extraction,
    IndexedChunk,
    MetadataValue,
    chunk_metadata,
    embedding_text,
)
from backend.ingestion.metadata import DocumentScope, extract_metadata
from backend.ingestion.parser import ParsedDocument, ParsedPage
from backend.retrieval.scope import date_key
from backend.sources.models import (
    Collection,
    HierarchyLevel,
    OpinionFacts,
    OpinionStatus,
    PinpointAnchor,
    ProvisionRevision,
    SourceDocument,
    SourceLocation,
    SourceRegistryEntry,
    make_provision_id,
)

# The chunker's document type for court opinions, as ``CHUNK_STRATEGIES`` names it.
_DOC_TYPE = "case_law"


class OpinionRole(StrEnum):
    MAJORITY = "majority"
    CONCURRENCE = "concurrence"
    DISSENT = "dissent"
    CONCURRENCE_AND_DISSENT = "concurrence_and_dissent"


@dataclass(frozen=True)
class OpinionParagraph:
    number: int
    # The paragraph as printed, starting with its number, e.g. "¶ 3 On February 16, 2018, ...".
    text: str
    start_page: int
    end_page: int


@dataclass(frozen=True)
class OpinionPart:
    """The majority opinion, or one justice's separate opinion."""

    role: OpinionRole
    # As the opinion heads it, e.g. "Opinion of the Court" or "JUSTICE HOLDER WHITE, specially concurring".
    label: str
    paragraphs: tuple[OpinionParagraph, ...]
    # The writing justice's surname, e.g. "Holder White"; None for the majority.
    author: str | None = None


@dataclass(frozen=True)
class ParsedOpinion:
    facts: OpinionFacts
    # Everything before the opinion's first paragraph: caption, counsel, and the justices' votes.
    front_matter: str
    parts: tuple[OpinionPart, ...]

    @property
    def text(self) -> str:
        paragraphs = [p.text for part in self.parts for p in part.paragraphs]
        return "\n".join([self.front_matter, *paragraphs])


def paragraph_pinpoint(first: int, last: int) -> str:
    return f"¶ {first}" if first == last else f"¶¶ {first}-{last}"


def case_citation(facts: OpinionFacts) -> str:
    """The opinion as cited, e.g. "People v. Smith, 2026 IL 132018"."""
    return f"{facts.case_name}, {facts.citation}"


def _edition(facts: OpinionFacts) -> str:
    if facts.status is OpinionStatus.SLIP:
        return "Slip opinion"
    if facts.modified is not None:
        return f"Final, modified upon denial of rehearing {facts.modified.isoformat()}"
    return "Final"


def _is_heading(paragraph: OpinionParagraph) -> bool:
    """A numbered heading such as "¶ 2 BACKGROUND" or "¶ 22 A. Standard of Review"."""
    body = paragraph.text.split(maxsplit=2)[-1]
    return len(body) <= 60 and not body.rstrip().endswith((".", ":", ";", ",")) and body[:1].isupper()


@dataclass(frozen=True)
class _Span:
    """The text of one chunk: whole paragraphs, or a piece of one long paragraph."""

    part: OpinionPart
    paragraphs: tuple[OpinionParagraph, ...]
    text: str
    heading: str | None


def _spans(part: OpinionPart, target_tokens: int) -> list[_Span]:
    """Pack the part's paragraphs into spans of at most ``target_tokens``, in order."""
    spans: list[_Span] = []
    pending: list[OpinionParagraph] = []
    pending_tokens = 0
    heading: str | None = None
    pending_heading: str | None = None

    def flush() -> None:
        nonlocal pending, pending_tokens
        if pending:
            spans.append(_Span(part, tuple(pending), "\n".join(p.text for p in pending), pending_heading))
        pending, pending_tokens = [], 0

    for paragraph in part.paragraphs:
        if part.role is OpinionRole.MAJORITY and _is_heading(paragraph):
            # A heading opens the next span, so it travels with the text it heads.
            flush()
            heading = paragraph.text.split(maxsplit=2)[-1]
        tokens = count_tokens(paragraph.text)
        if tokens > target_tokens:
            flush()
            spans += [
                _Span(part, (paragraph,), piece, heading)
                for piece in split_at_sentences(paragraph.text, target_tokens)
            ]
            continue
        if pending and pending_tokens + tokens > target_tokens:
            flush()
        if not pending:
            pending_heading = heading
        pending.append(paragraph)
        pending_tokens += tokens
    flush()
    return spans


def _anchors(opinion: ParsedOpinion) -> tuple[PinpointAnchor, ...]:
    """A pinpoint per paragraph, opening the PDF at the page the paragraph starts on."""
    return tuple(
        PinpointAnchor(label=f"¶ {p.number}", pdf_page=p.start_page, url_fragment=f"page={p.start_page}")
        for part in opinion.parts
        for p in part.paragraphs
    )


def opinion_extraction(
    entry: SourceRegistryEntry,
    document: SourceDocument,
    location: SourceLocation,
    opinion: ParsedOpinion,
    publisher_url: str,
) -> Extraction:
    """The opinion's revision and its chunks.

    ``publisher_url`` is the court's own link to the file, which every
    pinpoint opens at its page.
    """
    facts = opinion.facts
    cited_as = case_citation(facts)
    revision = ProvisionRevision(
        provision_id=make_provision_id(entry.jurisdiction, Collection.COURT_OPINIONS, facts.citation),
        text=opinion.text,
        canonical_citation=cited_as,
        heading=facts.case_name,
        publisher_url=publisher_url,
        source_sha256=document.sha256,
        publication_date=facts.filed,
        effective_start=facts.filed,
        history_note=(
            f"Modified upon denial of rehearing {facts.modified.isoformat()}" if facts.modified else None
        ),
        edition=_edition(facts),
        anchors=_anchors(opinion),
        hierarchy=(HierarchyLevel(label=facts.court),),
        opinion=facts,
    )

    structural = chunk_strategy(_DOC_TYPE) == "structural"
    target_tokens = settings.CHUNK_PART_TARGET_TOKENS if structural else settings.CHUNK_TARGET_TOKENS
    spans = [span for part in opinion.parts for span in _spans(part, target_tokens)]
    parsed = ParsedDocument(
        file_path=revision.revision_id,
        file_name=cited_as,
        subfolder=_DOC_TYPE,
        pages=[ParsedPage(page_number=1, text=opinion.text)],
        full_text=opinion.text,
        total_pages=1,
    )
    scope = DocumentScope(jurisdiction=entry.jurisdiction)
    chunks: list[IndexedChunk] = []
    for ordinal, span in enumerate(spans):
        first, last = span.paragraphs[0], span.paragraphs[-1]
        pinpoint = paragraph_pinpoint(first.number, last.number)
        header = " > ".join(filter(None, (cited_as, span.part.label, span.heading)))
        chunk = Chunk(
            text=span.text,
            context_header=header,
            chunk_index=ordinal,
            start_page=first.start_page,
            end_page=last.end_page,
            token_count=count_tokens(span.text),
            source_file=publisher_url,
        )
        chunk_id = f"{revision.revision_id}#{ordinal}"
        base: dict[str, MetadataValue] = extract_metadata(chunk, parsed, scope)
        base["source_type"] = "case_law"
        base["case_citations"] = ",".join(dict.fromkeys(
            [facts.citation, *filter(None, str(base["case_citations"]).split(","))]
        ))
        metadata = chunk_metadata(entry, revision, location, chunk_id, base)
        metadata.update({
            "title": cited_as,
            "source_file": publisher_url,
            "citation": f"{cited_as}, {pinpoint}",
            "publisher_url": f"{publisher_url}#page={first.start_page}",
            "hierarchy": facts.court,
            "court": facts.court,
            "case_name": facts.case_name,
            "docket_number": facts.docket_number,
            "filed": date_key(facts.filed),
            "opinion_status": facts.status.value,
            "opinion_role": span.part.role.value,
            "opinion_author": span.part.author or "",
            "paragraph_start": first.number,
            "paragraph_end": last.number,
        })
        chunks.append(IndexedChunk(
            id=chunk_id,
            revision_id=revision.revision_id,
            document=embedding_text(chunk),
            metadata=metadata,
        ))
    return Extraction(revisions=(revision,), chunks=tuple(chunks))
