"""Resolve a statute citation to the provision text in force within a scope.

The lookup reads the keyword snapshot only, so it needs neither a query
embedding nor a model call. It rebuilds each candidate file's text from its
indexed chunks, finds the section's heading, cuts the section at the next
section or its history note, and then walks the pinpoint path ("(1)", then
"(a)") using the jurisdiction's markers. Every text it returns is a slice of
the indexed text, so it can be quoted verbatim.

A reference such as "sub. (1)" or "par. (a), (am), or (b)" is not a
pinpoint marker: a marker starts a line, follows the sentence that ends a
caption ("... other drug. (1) No person"), follows another marker that does
("(2) (a) It is unlawful"), or ends the item before it in a list that runs
on in one line ("... alcohol; (2) the person").
"""

import logging
import re
from dataclasses import dataclass, field
from enum import StrEnum

from backend.ingestion.chunking import continues_reference, count_tokens
from backend.retrieval.citations import StatuteCitation
from backend.retrieval.hybrid_search import CorpusSnapshot, get_corpus_snapshot, source_key
from backend.retrieval.scope import EFFECTIVE_START, RetrievalScope
from backend.sources.citation_styles import CitationStyle, PinpointLevel, citation_style
from backend.sources.models import Collection, make_provision_id, normalize_text_for_hash

logger = logging.getLogger(__name__)

_GAP = "[...]"
# Whitespace, and the "§" glyphs Minnesota pages print before each subdivision.
_TRAILING = " \t\n§"
# Any section heading: the number, then its caption on the same line.
_ANY_HEADING = re.compile(r"(?m)^[ \t]*(?:§[ \t]*)?\d{1,4}[A-Z]?\.\d{1,4}[ \t]+(?=[A-Z])")
# Statutory text ends at the history note; annotations follow it.
_HISTORY = re.compile(r"(?m)^[ \t]*(?:Section\s+)?History:")
# A period that ends a citation abbreviation, not a sentence.
_ABBREVIATION = re.compile(
    r"\b(?:sub|subs|par|pars|subd|subds|cl|s|ss|ch|chs|art|sec|secs|no|v|stat|stats|wis|minn)\.\s*$",
    re.IGNORECASE,
)


# The end of the previous item in a run-on list, as in "...alcohol; (2) the
# person" or "...or more; or (8)", where publisher HTML collapses line breaks.
_LIST_ITEM = re.compile(r";(?:\s*(?:or|and))?$")


class LookupStatus(StrEnum):
    RESOLVED = "resolved"
    # No in-scope document contains the section.
    NOT_FOUND = "not_found"
    # The section is indexed, but the pinpoint is not marked in its text.
    PINPOINT_NOT_FOUND = "pinpoint_not_found"
    # In-scope documents disagree on the provision's text.
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class ResolvedProvision:
    citation: str
    provision_id: str
    section: str
    pinpoint: tuple[str, ...]
    # The section's caption, e.g. "346.63 Operating under influence of intoxicant or other drug."
    heading: str
    # The cited pinpoint's text, or the whole section without a pinpoint.
    text: str
    # The pinpoint with the lead-ins it reads from: the section heading and
    # each enclosing level's text before its first child, e.g. "(1) No person
    # may drive or operate a motor vehicle while:" above "(a)".
    excerpt: str
    # The whole section, from its heading to its history note.
    section_text: str
    publisher_url: str | None
    source_file: str
    # Indexed chunks the excerpt's text comes from, in document order.
    chunk_ids: tuple[str, ...]
    metadata: dict = field(repr=False)

    def as_ranked_chunk(self, score: float, max_tokens: int | None = None, whole_section: bool = False) -> dict:
        """The provision as a retrieval hit, ahead of the hybrid search results.

        The document is the excerpt, marked "[...]" where the section goes
        on, or the whole section with ``whole_section``.
        """
        document = self.section_text if whole_section else self.excerpt
        if not whole_section and not self.section_text.endswith(self.text):
            document = f"{document}\n{_GAP}"
        if max_tokens is not None and count_tokens(document) > max_tokens:
            document = _truncate(document, max_tokens)
        return {
            "id": self.chunk_ids[0],
            "document": document,
            "metadata": self.metadata,
            "chunk_ids": self.chunk_ids,
            "rrf_score": score,
            "boosted_score": score,
            "exact_citation": True,
        }


@dataclass(frozen=True)
class ProvisionLookup:
    status: LookupStatus
    citation: str
    scope: RetrievalScope
    provision: ResolvedProvision | None = None

    def describe_miss(self) -> str:
        """Why the citation did not resolve, for the user."""
        where = self.scope.describe()
        if self.status is LookupStatus.PINPOINT_NOT_FOUND:
            return f"{self.citation} could not be located in the indexed text of its section ({where})."
        if self.status is LookupStatus.AMBIGUOUS:
            return (
                f"{self.citation} appears with different text in several indexed documents for {where}, "
                "so the sources cannot establish which text applies."
            )
        return f"{self.citation} is not in the indexed sources for {where}."


@dataclass(frozen=True)
class _Located:
    # The source text's key (see ``CorpusSnapshot.files``).
    key: str
    section: tuple[int, int]
    # The section's lead-in, each enclosing level's lead-in, and the pinpoint
    # last; the whole section alone without a pinpoint.
    spans: tuple[tuple[int, int], ...]
    # Whether the whole pinpoint path was found.
    complete: bool

    @property
    def start(self) -> int:
        return self.spans[-1][0]

    @property
    def end(self) -> int:
        return self.spans[-1][1]


def resolve_provision(
    citation: StatuteCitation,
    scope: RetrievalScope,
    snapshot: CorpusSnapshot | None = None,
) -> ProvisionLookup:
    """Find the in-scope text of ``citation``.

    Several in-scope documents may hold the section, such as a publisher's
    HTML and a supplied PDF of the same edition. They resolve when their
    texts agree, ignoring line breaks and end-of-line hyphenation, and the
    lookup is ambiguous otherwise.
    """
    style = citation_style(scope.jurisdiction)
    label = style.format(citation.section, citation.pinpoint, citation.named)
    if citation.jurisdiction and citation.jurisdiction != scope.jurisdiction:
        return ProvisionLookup(LookupStatus.NOT_FOUND, label, scope)

    snapshot = snapshot or get_corpus_snapshot()
    keys = sorted({
        source_key(meta)
        for i, meta in enumerate(snapshot.metadatas)
        if meta.get("source_type") == "statute" and scope.matches(meta) and citation.section in snapshot.documents[i]
    })

    located: list[_Located] = []
    for key in keys:
        text = snapshot.source_text(key)
        if text is None:
            continue
        section = _find_section(text, citation.section)
        if section is None:
            continue
        levels = style.pinpoint_levels(citation.pinpoint, citation.named)
        spans, complete = _find_pinpoint(text, section, levels, citation.pinpoint)
        located.append(_Located(key, section, spans, complete))

    if not located:
        return ProvisionLookup(LookupStatus.NOT_FOUND, label, scope)
    found = [item for item in located if item.complete]
    if not found:
        return ProvisionLookup(LookupStatus.PINPOINT_NOT_FOUND, label, scope)

    texts = {_comparable(snapshot.source_text(item.key)[item.start:item.end]) for item in found}
    if len(texts) > 1:
        logger.info(f"{label}: {len(found)} in-scope documents disagree on the text")
        return ProvisionLookup(LookupStatus.AMBIGUOUS, label, scope)

    # The same text in several documents: cite the most recent edition.
    chosen = max(found, key=lambda item: (_effective_start(snapshot, item.key), item.key))
    return ProvisionLookup(
        LookupStatus.RESOLVED, label, scope, _build(snapshot, chosen, citation, style, scope, label),
    )


def _comparable(text: str) -> str:
    return normalize_text_for_hash(re.sub(r"-\n", "", text))


def _effective_start(snapshot: CorpusSnapshot, key: str) -> int:
    return int(snapshot.metadatas[snapshot.files[key][0]].get(EFFECTIVE_START, 0))


def _find_section(text: str, section: str) -> tuple[int, int] | None:
    """The span of the section's text, from its heading to its history note or the next section.

    A chapter's table of contents lists the same heading on a line of its
    own, so the longest candidate is the section itself.
    """
    heading = re.compile(rf"(?m)^[ \t]*(?:§[ \t]*)?{re.escape(section)}[ \t]+(?=[A-Z])")
    spans = []
    for match in heading.finditer(text):
        start = match.start() + len(match[0]) - len(match[0].lstrip())
        end = len(text)
        for pattern in (_ANY_HEADING, _HISTORY):
            following = pattern.search(text, match.end())
            if following:
                end = min(end, following.start())
        spans.append((start, _trimmed_end(text, start, end)))
    return max(spans, key=lambda span: span[1] - span[0], default=None)


def _trimmed_end(text: str, start: int, end: int) -> int:
    """``end`` moved back past trailing whitespace and "§" glyphs."""
    return start + len(text[start:end].rstrip(_TRAILING))


def _is_marker(text: str, start: int, floor: int) -> bool:
    """Whether the label at ``start`` begins a pinpoint, rather than citing one."""
    line_start = text.rfind("\n", 0, start) + 1
    if line_start >= floor and not text[line_start:start].strip():
        return not continues_reference(text, line_start)
    before = text[max(line_start, floor):start].rstrip()
    if not before:
        return True
    if before.endswith(")"):
        opening = before.rfind("(")
        # A marker right after another marker, as in "(2) (a)".
        return opening >= 0 and _is_marker(text, max(line_start, floor) + opening, floor)
    if _LIST_ITEM.search(before):
        return True
    return before.endswith((".", ":")) and not _ABBREVIATION.search(before)


def _markers(text: str, span: tuple[int, int], level: PinpointLevel, label: str | None = None) -> list[int]:
    pattern = re.compile(level.pattern(label))
    return [m.start() for m in pattern.finditer(text, span[0], span[1]) if _is_marker(text, m.start(), span[0])]


def _find_pinpoint(
    text: str,
    section: tuple[int, int],
    levels: list[PinpointLevel] | None,
    pinpoint: tuple[str, ...],
) -> tuple[tuple[tuple[int, int], ...], bool]:
    """The lead-ins and span of the pinpoint (see ``_Located.spans``), and whether every level was found."""
    if not pinpoint:
        return (section,), True
    if levels is None:
        return (section,), False
    span = section
    spans = []
    for level, label in zip(levels, pinpoint):
        # The enclosing span's lead-in runs to its first child at this level.
        first_child = _markers(text, span, level)
        starts = _markers(text, span, level, label)
        if not starts:
            return (section,), False
        spans.append((span[0], _trimmed_end(text, span[0], first_child[0])))
        start = starts[0]
        following = _markers(text, (start + 1, span[1]), level)
        end = following[0] if following else span[1]
        span = (start, _trimmed_end(text, start, end))
    return (*spans, span), True


def _excerpt_pieces(text: str, spans: tuple[tuple[int, int], ...]) -> list[tuple[int, int]]:
    """``spans`` with adjoining ones merged, so each piece is one slice of ``text``."""
    pieces: list[tuple[int, int]] = []
    for start, end in spans:
        if end <= start:
            continue
        if pieces and not text[pieces[-1][1]:start].strip(_TRAILING):
            pieces[-1] = (pieces[-1][0], end)
        else:
            pieces.append((start, end))
    return pieces


def _heading(text: str, section: tuple[int, int]) -> str:
    caption = " ".join(text[section[0]:min(section[1], section[0] + 400)].split())
    match = re.match(r".*?\.(?=\s|$)", caption)
    return match[0] if match else caption[:200]


def _build(
    snapshot: CorpusSnapshot,
    located: _Located,
    citation: StatuteCitation,
    style: CitationStyle,
    scope: RetrievalScope,
    label: str,
) -> ResolvedProvision:
    text = snapshot.source_text(located.key) or ""
    pieces = _excerpt_pieces(text, located.spans)
    covered = [
        i for i in snapshot.files[located.key]
        if any(
            int(snapshot.metadatas[i]["start_char"]) < end and int(snapshot.metadatas[i]["end_char"]) > start
            for start, end in pieces
        )
    ]
    first = snapshot.metadatas[covered[0]]
    url = style.publisher_url(citation.section, citation.pinpoint, citation.named)
    metadata = {
        **first,
        "context_header": label,
        "parent_id": "",
        "start_page": min(int(snapshot.metadatas[i].get("start_page", 0)) for i in covered),
        "end_page": max(int(snapshot.metadatas[i].get("end_page", 0)) for i in covered),
        "citation": label,
        "publisher_url": url or "",
    }
    return ResolvedProvision(
        citation=label,
        provision_id=make_provision_id(scope.jurisdiction, Collection.STATUTES, citation.section),
        section=citation.section,
        pinpoint=citation.pinpoint,
        heading=_heading(text, located.section),
        text=text[located.start:located.end],
        excerpt=f"\n{_GAP}\n".join(text[start:end] for start, end in pieces),
        section_text=text[located.section[0]:located.section[1]],
        publisher_url=url,
        source_file=str(first.get("source_file", "")),
        chunk_ids=tuple(snapshot.ids[i] for i in covered),
        metadata=metadata,
    )


def _truncate(document: str, max_tokens: int) -> str:
    """The whole lines of ``document`` that fit in ``max_tokens``, then "[...]"."""
    kept: list[str] = []
    budget = max_tokens - count_tokens(_GAP)
    for line in document.split("\n"):
        budget -= count_tokens(line + "\n")
        if budget < 0:
            break
        kept.append(line)
    return "\n".join([*kept, _GAP])
