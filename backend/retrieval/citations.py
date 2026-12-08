"""Find statute citations in a query and tell whether the query asks only for their text.

"Wis. Stat. § 346.63(1)", "s. 968.24", "Minn. Stat. § 169A.20, subd. 1",
and "Iowa Code § 321J.2(1)" all parse to a section and a pinpoint path. A
bare section number counts only when it cannot be an ordinary number, so
"0.08" or "$12.50" never becomes a citation.
"""

import re
from dataclasses import dataclass

from backend.retrieval.scope import parse_as_of

_STATE_PREFIXES: tuple[tuple[str, str], ...] = (
    (r"Wis(?:consin|c)?\.?\s*Stat(?:s|utes)?\.?", "us-wi"),
    (r"Minn(?:esota)?\.?\s*Stat(?:s|utes)?\.?", "us-mn"),
    (r"Iowa\s+Code", "us-ia"),
)
_PREFIX = "|".join(f"(?P<p{i}>{pattern})" for i, (pattern, _) in enumerate(_STATE_PREFIXES))

_CITATION = re.compile(
    rf"(?:(?:{_PREFIX})\s*)?"
    r"(?P<sign>(?:§§?|\bss?\.|\bsecs?\.|\bsections?)\s*)?"
    r"(?<![\w.$])(?P<section>\d{1,4}[A-Za-z]?\.\d{1,4})(?![\w.]?\d)"
    r"(?P<parens>(?:\s?\((?:\d{1,3}[a-z]{0,2}|[a-z]{1,2})\))*)"
    r"(?P<subd>,?\s*subd(?:ivision|\.)?\s*(?P<subd_label>\d{1,3}[a-z]?)\b"
    r"(?P<clauses>(?:,?\s*(?:(?:paragraph|para\.|clause)\s*)?\((?:\d{1,3}|[a-z])\))*))?",
    re.IGNORECASE,
)
# Without a state prefix or a section sign, a number reads as a section only
# with at least two digits on both sides of the period, or a letter in the chapter.
_BARE_SECTION = re.compile(r"\d{2,4}\.\d{2,4}|\d{1,4}[A-Za-z]\.\d{1,4}")
_LABEL = re.compile(r"\((\w+)\)")


@dataclass(frozen=True)
class StatuteCitation:
    # As written in the query.
    text: str
    # Uppercase letters, as publishers print them, e.g. "169A.20".
    section: str
    # Labels below the section, e.g. ("1", "a") for "(1)(a)".
    pinpoint: tuple[str, ...]
    # The state the citation form names, e.g. "us-wi" for "Wis. Stat."; None when bare.
    jurisdiction: str | None
    start: int
    end: int
    # The first pinpoint label was cited by name, as in "subd. 1".
    named: bool = False

    @property
    def key(self) -> tuple[str, tuple[str, ...], bool]:
        return self.section, self.pinpoint, self.named


def find_citations(query: str) -> list[StatuteCitation]:
    """Statute citations in the query, in order of appearance."""
    citations = []
    for match in _CITATION.finditer(query):
        jurisdiction = next(
            (code for i, (_, code) in enumerate(_STATE_PREFIXES) if match.group(f"p{i}")), None,
        )
        section = match["section"]
        if jurisdiction is None and not match["sign"] and not _BARE_SECTION.fullmatch(section):
            continue
        pinpoint = tuple(label.lower() for label in _LABEL.findall(match["parens"] or ""))
        if match["subd"]:
            pinpoint = (match["subd_label"].lower(), *(label.lower() for label in _LABEL.findall(match["clauses"] or "")))
        citations.append(StatuteCitation(
            text=match[0].strip(),
            section=section.upper(),
            pinpoint=pinpoint,
            jurisdiction=jurisdiction,
            start=match.start(),
            end=match.end(),
            named=bool(match["subd"]),
        ))
    return citations


def unambiguous_citation(query: str) -> StatuteCitation | None:
    """The query's one cited provision, or None when it cites none or several."""
    citations = find_citations(query)
    keys = {citation.key for citation in citations}
    states = {citation.jurisdiction for citation in citations if citation.jurisdiction}
    if len(keys) != 1 or len(states) > 1:
        return None
    return next((c for c in citations if c.jurisdiction), citations[0])


# Words that ask for a provision without asking anything about it.
_LOOKUP_WORDS = frozenset("""
    a an the of for to me please can could would you i we need want see like
    show display give get pull up look lookup find fetch print quote read copy
    text full exact entire whole verbatim wording language current currently version
    what what's whats does do is says say said
    statute statutes stat stats section sec provision subsection subd subdivision paragraph clause code law
    wis wisc wisconsin minn minnesota iowa
    as of on in force effective today
""".split())
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")


def is_lookup_only(query: str, citation: StatuteCitation) -> bool:
    """Whether the query asks only for the cited provision's text.

    "Wis. Stat. § 346.63(1)" and "What does s. 968.24 say?" ask for text;
    "What does § 346.63(1) prohibit?" asks a question the answer model has
    to answer from that text.
    """
    rest = query[:citation.start] + " " + query[citation.end:]
    parsed = parse_as_of(rest)
    if parsed is not None:
        rest = rest.replace(parsed.text, " ")
    return all(word in _LOOKUP_WORDS for word in _WORD.findall(rest.lower()))
