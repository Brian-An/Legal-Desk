"""Context window assembly for the generation pipeline.

Builds a token-budgeted context string from ranked chunks, following
cross-references to pull in cited statutes when space allows.

A structural chunk (see ``backend.ingestion.chunking``) is sent with its
section: the whole section when it is small, otherwise the section's lead-in
and definitions around the hit, so a precise subsection hit brings along the
exception or defined term it depends on. Each chunk is sent at most once.
"""

import logging
import re
from dataclasses import dataclass

from backend.config import settings
from backend.ingestion.chunking import count_tokens
from backend.retrieval.cross_ref import detect_cross_references, fetch_cross_referenced_chunks
from backend.retrieval.hybrid_search import CorpusSnapshot, get_corpus_snapshot
from backend.retrieval.scope import RetrievalScope

logger = logging.getLogger(__name__)


# A part that defines terms for the section or subsection it sits in, e.g.
# "(3) In this section: (a) “Drive” means ..." or "As used in this section, ...".
_DEFINITIONS = re.compile(
    r"^\W*(?:\(\w+\)\s*)*(?:In|As used in) this (?:section|subsection|chapter)\b"
    r"|^\W*(?:\(\w+\)\s*)*[\u201c\"][^\u201d\"]{1,60}[\u201d\"] (?:means|has the meaning|includes)\b",
)
_GAP = "[...]"


@dataclass(frozen=True)
class Passage:
    """One or more chunks of a section, sent to the model as one passage."""
    text: str
    # Chunk ids in the passage, in document order.
    chunk_ids: tuple[str, ...]
    metadatas: tuple[dict, ...]


def _body(document: str, meta: dict) -> str:
    """A stored chunk's text without the context header that prefixes it."""
    header = meta.get("context_header", "")
    prefix = f"{header}\n\n"
    return document[len(prefix):] if header and document.startswith(prefix) else document


def _is_definitions(text: str) -> bool:
    return _DEFINITIONS.search(text[:200]) is not None


def section_passage(
    chunk: dict,
    snapshot: CorpusSnapshot,
    max_tokens: int,
    exclude: frozenset[str] = frozenset(),
) -> Passage | None:
    """The passage to send in place of a structural ``chunk``.

    The whole section when it fits in ``max_tokens``; otherwise the
    section's lead-in, its definition parts, and the hit, in document order,
    with "[...]" where text is left out. Definitions are left out first if
    even that exceeds ``max_tokens``. Chunks in ``exclude`` (already in the
    context) are left out too.

    Returns None for a chunk without a section, or one the snapshot lacks.
    """
    parent = chunk.get("metadata", {}).get("parent_id")
    members = snapshot.sections.get(parent, []) if parent else []
    hit = snapshot.positions.get(chunk["id"])
    if hit is None or hit not in members:
        return None

    def tokens(indices: list[int]) -> int:
        return sum(int(snapshot.metadatas[i].get("token_count", 0)) for i in indices)

    chosen = members
    if tokens(members) > max_tokens:
        lead = {members[0], hit}
        definitions = {i for i in members if _is_definitions(_body(snapshot.documents[i], snapshot.metadatas[i]))}
        chosen = sorted(lead | definitions, key=members.index)
        if tokens(chosen) > max_tokens:
            chosen = sorted(lead, key=members.index)
    chosen = [i for i in chosen if snapshot.ids[i] not in exclude or i == hit]

    pieces: list[str] = []
    previous = -1
    for i in chosen:
        position = members.index(i)
        if position != previous + 1:
            pieces.append(_GAP)
        pieces.append(_body(snapshot.documents[i], snapshot.metadatas[i]))
        previous = position
    if previous != len(members) - 1:
        pieces.append(_GAP)
    header = snapshot.metadatas[members[0]].get("context_header", "")
    body = "\n".join(pieces)
    return Passage(
        text=f"{header}\n\n{body}" if header else body,
        chunk_ids=tuple(snapshot.ids[i] for i in chosen),
        metadatas=tuple(snapshot.metadatas[i] for i in chosen),
    )


def expand_to_section(chunk: dict, snapshot: CorpusSnapshot | None = None) -> dict:
    """``chunk`` with its document replaced by its section passage, if it has one."""
    if not settings.PARENT_CONTEXT or not chunk.get("metadata", {}).get("parent_id"):
        return chunk
    passage = section_passage(chunk, snapshot or get_corpus_snapshot(), settings.PARENT_CONTEXT_MAX_TOKENS)
    return chunk if passage is None else _with_passage(chunk, passage)


def _with_passage(chunk: dict, passage: Passage) -> dict:
    metadata = dict(chunk.get("metadata", {}))
    metadata["start_page"] = min(int(m.get("start_page", 0)) for m in passage.metadatas)
    metadata["end_page"] = max(int(m.get("end_page", 0)) for m in passage.metadatas)
    return {**chunk, "document": passage.text, "metadata": metadata, "chunk_ids": passage.chunk_ids}


def _describe_passage(chunk: dict) -> dict:
    metadata = chunk.get("metadata", {})
    return {
        "id": chunk["id"],
        "document": chunk["document"],
        # Every chunk the passage holds, for a passage built from a section.
        "chunk_ids": list(chunk.get("chunk_ids", [chunk["id"]])),
        "source_file": metadata.get("source_file", ""),
        "context_header": metadata.get("context_header", ""),
        "statute_numbers": metadata.get("statute_numbers", ""),
        "case_citations": metadata.get("case_citations", ""),
        "source_type": metadata.get("source_type", ""),
        "jurisdiction": metadata.get("jurisdiction", ""),
        "jurisdiction_code": metadata.get("jurisdiction_code", ""),
        "start_page": metadata.get("start_page", 0),
        "end_page": metadata.get("end_page", 0),
        "title": metadata.get("title", ""),
        "score": chunk.get("boosted_score", chunk.get("rrf_score", 0.0)),
    }


def build_context_window(
    ranked_chunks: list[dict],
    scope: RetrievalScope,
    token_limit: int = 4000,
) -> dict:
    """Assemble a context string from ranked chunks, following cross-references.

    For each chunk (in rank order):
      1. If adding it would exceed token_limit, stop.
      2. Append the chunk text to the context.
      3. Detect cross-references in the text.
      4. For each unseen cross-reference, fetch the cited chunk within
         ``scope`` and append if still under the token limit.

    Args:
        ranked_chunks: Output of apply_relevance_boost(), sorted by
            boosted_score descending.
        scope: The scope the chunks were retrieved in.
        token_limit: Maximum tokens in the assembled context.

    Returns:
        dict with keys:
            - context_text: the assembled context string
            - sources: metadata for each chunk included
            - cross_refs_followed: statute/chapter numbers looked up
            - total_tokens: final token count
    """
    context_parts: list[str] = []
    sources: list[dict] = []
    seen_ids: set[str] = set()
    cross_refs_followed: list[str] = []
    total_tokens = 0

    use_sections = settings.PARENT_CONTEXT and any(c.get("metadata", {}).get("parent_id") for c in ranked_chunks)
    snapshot = get_corpus_snapshot() if use_sections else None

    for chunk in ranked_chunks:
        doc_id = chunk["id"]
        if doc_id in seen_ids:
            continue

        if snapshot is not None:
            passage = section_passage(chunk, snapshot, settings.PARENT_CONTEXT_MAX_TOKENS, frozenset(seen_ids))
            if passage is not None:
                expanded = _with_passage(chunk, passage)
                # Fall back to the hit alone when its section does not fit.
                if total_tokens + count_tokens(expanded["document"]) <= token_limit:
                    chunk = expanded

        text = chunk["document"]
        chunk_tokens = count_tokens(text)

        if total_tokens + chunk_tokens > token_limit:
            break

        # Add chunk to context
        context_parts.append(text)
        total_tokens += chunk_tokens
        seen_ids.update(chunk.get("chunk_ids", [doc_id]))

        sources.append(_describe_passage(chunk))

        # Detect and follow cross-references
        refs = detect_cross_references(text)
        new_refs = [r for r in refs if r not in cross_refs_followed]

        if new_refs:
            cross_ref_chunks = fetch_cross_referenced_chunks(new_refs, scope)
            cross_refs_followed.extend(new_refs)

            for xref_chunk in cross_ref_chunks:
                xref_id = xref_chunk["id"]
                if xref_id in seen_ids:
                    continue

                xref_text = xref_chunk["document"]
                xref_tokens = count_tokens(xref_text)

                if total_tokens + xref_tokens > token_limit:
                    continue  # skip this cross-ref but try others

                context_parts.append(xref_text)
                total_tokens += xref_tokens
                seen_ids.add(xref_id)

                sources.append(_describe_passage(xref_chunk))

    context_text = "\n\n---\n\n".join(context_parts)

    logger.info(
        f"Context window: {len(sources)} chunks, {total_tokens} tokens, "
        f"{len(cross_refs_followed)} cross-refs followed"
    )

    return {
        "context_text": context_text,
        "sources": sources,
        "cross_refs_followed": cross_refs_followed,
        "total_tokens": total_tokens,
    }
