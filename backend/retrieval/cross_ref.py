"""Cross-reference detection and citation chain following.

Detects statute and chapter references in chunk text (e.g. "see also
§ 940.01") and fetches the cited chunks. A reference resolves only inside
the scope of the passage that makes it, so "§ 940.01" in a Wisconsin
passage never pulls in another state's section 940.01 or a superseded
edition. It never resolves to an administrative rule either: a rule that
cites the statute reads like the statute's own text, and would be taken for
it when the statute itself is not indexed.
"""

import logging
import re

from backend.retrieval.hybrid_search import CorpusSnapshot, get_corpus_snapshot
from backend.retrieval.scope import RetrievalScope
from backend.sources.models import Collection

logger = logging.getLogger(__name__)

# Regex patterns for cross-reference language
CROSS_REF_PATTERNS: list[re.Pattern] = [
    # "see also § 940.01", "see section 346.63"
    re.compile(
        r"see\s+(?:also\s+)?(?:\u00a7|section|sec\.)\s*(\d{2,4}\.\d{2,4})",
        re.IGNORECASE,
    ),
    # "under § 940.01", "per section 346.63", "pursuant to § 940.01"
    re.compile(
        r"(?:under|per|pursuant\s+to)\s+(?:\u00a7|section|sec\.)\s*(\d{2,4}\.\d{2,4})",
        re.IGNORECASE,
    ),
    # "§ 940.01 applies", "section 346.63 governs"
    re.compile(
        r"(?:\u00a7|section|sec\.)\s*(\d{2,4}\.\d{2,4})\s+(?:applies|governs|provides|requires|prohibits)",
        re.IGNORECASE,
    ),
    # "Chapter 943"
    re.compile(r"Chapter\s+(\d+[A-Z]?)\b", re.IGNORECASE),
]


def detect_cross_references(text: str) -> list[str]:
    """Extract statute/chapter numbers from cross-reference language in text.

    Returns a deduplicated list of statute numbers (e.g. "940.01") or
    chapter numbers (e.g. "943") found in cross-reference phrases.
    """
    refs: list[str] = []
    for pattern in CROSS_REF_PATTERNS:
        matches = pattern.findall(text)
        refs.extend(matches)
    return list(dict.fromkeys(refs))  # deduplicate, preserve order


def _cited_numbers(meta: dict, field: str) -> set[str]:
    """The section or chapter numbers a chunk carries, without pinpoints.

    Statute numbers are stored with subsections, e.g. "940.01(1)(a)", while
    cross-references name the section, e.g. "940.01".
    """
    return {value.split("(")[0].strip() for value in str(meta.get(field, "")).split(",") if value.strip()}


def _heads_section(meta: dict, ref: str) -> bool:
    """Whether the chunk's header names ``ref``, i.e. the chunk is that section's text."""
    return re.search(rf"(?<![\d.]){re.escape(ref)}(?![\d.]?\d)", meta.get("context_header", "")) is not None


def fetch_cross_referenced_chunks(
    references: list[str],
    scope: RetrievalScope,
    snapshot: CorpusSnapshot | None = None,
    max_chunks_per_ref: int = 2,
) -> list[dict]:
    """Look up cross-referenced statutes/chapters within ``scope``.

    Args:
        references: Statute numbers ("940.01") or chapter numbers ("943").
        scope: The scope of the passage that makes the references.
        snapshot: The indexed corpus. If None, uses the cached snapshot.
        max_chunks_per_ref: Maximum chunks to return per reference.

    Returns:
        List of dicts with id, document, metadata.
    """
    if not references:
        return []

    if snapshot is None:
        snapshot = get_corpus_snapshot()

    in_scope = [
        i for i, meta in enumerate(snapshot.metadatas)
        if scope.matches(meta) and meta.get("collection") != Collection.ADMINISTRATIVE_CODE.value
    ]
    results: list[dict] = []
    seen_ids: set[str] = set()

    for ref in references:
        # Determine if this is a statute number (has ".") or chapter number
        field = "statute_numbers" if "." in ref else "chapter_numbers"

        candidates = [i for i in in_scope if ref in _cited_numbers(snapshot.metadatas[i], field)]
        # statute_numbers lists every section a chunk mentions, so the cited
        # section's own text comes before chunks that only refer to it.
        candidates.sort(key=lambda i: not _heads_section(snapshot.metadatas[i], ref))

        added = 0
        for i in candidates:
            doc_id = snapshot.ids[i]
            meta = snapshot.metadatas[i]
            if doc_id in seen_ids:
                continue

            seen_ids.add(doc_id)
            results.append({
                "id": doc_id,
                "document": snapshot.documents[i],
                "metadata": meta,
            })
            added += 1
            if added >= max_chunks_per_ref:
                break

    logger.info(
        f"Cross-ref fetch ({scope.jurisdiction}): {len(references)} refs -> {len(results)} chunks"
    )
    return results
