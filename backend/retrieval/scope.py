"""Legal scope for retrieval: which state, agency, and date a query is about.

Every retrieval path (vector search, BM25, and cross-reference lookup)
applies the same ``RetrievalScope``. ``RetrievalScope.matches`` and
``RetrievalScope.chroma_where`` express one rule, so a chunk ChromaDB
returns is always a chunk the in-memory paths would also accept.

Dates follow ``backend.sources.models``: an effective date the source does
not state is unknown. Current queries keep chunks whose start is unknown,
because the newest indexed edition is the best evidence of current law.
Historical queries keep only chunks whose recorded dates cover the date, so
the answer never presents an undated edition as the law on a past date.
"""

import re
from dataclasses import dataclass
from datetime import date

# Chunk metadata keys written by ``backend.ingestion.metadata.extract_metadata``.
STATE_CODE = "state_code"
AGENCY = "agency"
EFFECTIVE_START = "effective_start"
EFFECTIVE_END = "effective_end"
SUPERSEDED = "superseded"

# ChromaDB metadata cannot hold None, so dates are stored as YYYYMMDD
# integers and 0 means unknown (start) or not recorded (end).
UNKNOWN_DATE = 0


def date_key(value: date | None) -> int:
    return value.year * 10000 + value.month * 100 + value.day if value else UNKNOWN_DATE


def state_code(jurisdiction: str) -> str:
    """The state-level code of a jurisdiction: "us-wi-madison" -> "us-wi"."""
    return "-".join(jurisdiction.split("-")[:2])


def _is_superseded(meta: dict) -> bool:
    # Older indexes stored the flag as the string "True".
    return meta.get(SUPERSEDED) in (True, "True")


@dataclass(frozen=True)
class RetrievalScope:
    """One state and date to retrieve evidence for.

    ``historical`` is set when the user asked about a date before today.
    ``agency`` admits that agency's own documents; documents of every other
    agency are excluded, and with no agency only non-agency sources apply.
    """

    jurisdiction: str
    as_of: date
    historical: bool = False
    agency: str | None = None

    def matches(self, meta: dict) -> bool:
        if meta.get(STATE_CODE) != self.jurisdiction:
            return False
        agency = meta.get(AGENCY, "")
        if agency and agency != self.agency:
            return False

        day = date_key(self.as_of)
        start = int(meta.get(EFFECTIVE_START, UNKNOWN_DATE))
        end = int(meta.get(EFFECTIVE_END, UNKNOWN_DATE))
        if end and end <= day:
            return False
        if self.historical:
            # A superseded edition with no recorded end was replaced on a date
            # the index does not know, so it cannot be shown to cover the day.
            return bool(start) and start <= day and (bool(end) or not _is_superseded(meta))
        return not _is_superseded(meta) and start <= day

    def chroma_where(self) -> dict:
        """The ChromaDB ``where`` filter equivalent to ``matches``."""
        day = date_key(self.as_of)
        clauses: list[dict] = [
            {STATE_CODE: self.jurisdiction},
            {AGENCY: {"$in": ["", self.agency]}} if self.agency else {AGENCY: ""},
        ]
        if self.historical:
            clauses += [
                {EFFECTIVE_START: {"$gt": UNKNOWN_DATE}},
                {EFFECTIVE_START: {"$lte": day}},
                {"$or": [
                    {EFFECTIVE_END: {"$gt": day}},
                    {"$and": [{EFFECTIVE_END: UNKNOWN_DATE}, {SUPERSEDED: False}]},
                ]},
            ]
        else:
            clauses += [
                {SUPERSEDED: False},
                {EFFECTIVE_START: {"$lte": day}},
                {"$or": [{EFFECTIVE_END: UNKNOWN_DATE}, {EFFECTIVE_END: {"$gt": day}}]},
            ]
        return {"$and": clauses}

    def describe(self) -> str:
        name = STATE_NAMES.get(self.jurisdiction, self.jurisdiction)
        when = f"as of {self.as_of.isoformat()}" if self.historical else f"in force on {self.as_of.isoformat()}"
        agency = f", {self.agency} policies" if self.agency else ""
        return f"{name} ({self.jurisdiction}) law {when}{agency}"


# ---------------------------------------------------------------------------
# Resolving the scope of a query
# ---------------------------------------------------------------------------

STATE_NAMES: dict[str, str] = {
    "us-al": "Alabama", "us-ak": "Alaska", "us-az": "Arizona", "us-ar": "Arkansas",
    "us-ca": "California", "us-co": "Colorado", "us-ct": "Connecticut", "us-de": "Delaware",
    "us-dc": "District of Columbia", "us-fl": "Florida", "us-ga": "Georgia", "us-hi": "Hawaii",
    "us-id": "Idaho", "us-il": "Illinois", "us-in": "Indiana", "us-ia": "Iowa",
    "us-ks": "Kansas", "us-ky": "Kentucky", "us-la": "Louisiana", "us-me": "Maine",
    "us-md": "Maryland", "us-ma": "Massachusetts", "us-mi": "Michigan", "us-mn": "Minnesota",
    "us-ms": "Mississippi", "us-mo": "Missouri", "us-mt": "Montana", "us-ne": "Nebraska",
    "us-nv": "Nevada", "us-nh": "New Hampshire", "us-nj": "New Jersey", "us-nm": "New Mexico",
    "us-ny": "New York", "us-nc": "North Carolina", "us-nd": "North Dakota", "us-oh": "Ohio",
    "us-ok": "Oklahoma", "us-or": "Oregon", "us-pa": "Pennsylvania", "us-ri": "Rhode Island",
    "us-sc": "South Carolina", "us-sd": "South Dakota", "us-tn": "Tennessee", "us-tx": "Texas",
    "us-ut": "Utah", "us-vt": "Vermont", "us-va": "Virginia", "us-wa": "Washington",
    "us-wv": "West Virginia", "us-wi": "Wisconsin", "us-wy": "Wyoming",
}

# Citation forms that name a state without its full name.
_CITATION_FORMS: dict[str, str] = {
    r"Wisc?\.": "us-wi",
    r"Minn\.": "us-mn",
    r"Ill\.": "us-il",
    r"ILCS": "us-il",
    r"Mich\.": "us-mi",
}

# Two-letter postal codes are matched only in uppercase, and never these,
# which are also common words or abbreviations in police questions
# ("IN custody", "OR", "ID", "MD", "PA", "CO" for carbon monoxide).
_AMBIGUOUS_POSTAL_CODES = {
    "AL", "AS", "CO", "DE", "GA", "HI", "ID", "IN", "LA", "MA", "MD", "ME", "MO", "OH", "OK", "OR", "PA",
}


def _state_pattern() -> tuple[re.Pattern[str], tuple[str, ...]]:
    """One regex over every state form, and the state code of each named group."""
    alternatives: list[tuple[str, str]] = []
    for code, name in STATE_NAMES.items():
        alternatives.append((re.escape(name), code))
        postal = code.removeprefix("us-").upper()
        if postal not in _AMBIGUOUS_POSTAL_CODES:
            alternatives.append((f"(?-i:{postal})", code))
    alternatives += list(_CITATION_FORMS.items())
    # Longest first, so "West Virginia" wins over "Virginia".
    alternatives.sort(key=lambda item: len(item[0]), reverse=True)
    groups = "|".join(f"(?P<g{i}>{pattern})" for i, (pattern, _) in enumerate(alternatives))
    pattern = re.compile(rf"(?<![\w.])(?:{groups})(?!\w)", re.IGNORECASE)
    return pattern, tuple(code for _, code in alternatives)


_STATE_PATTERN, _STATE_GROUP_CODES = _state_pattern()


def mentioned_states(query: str) -> list[str]:
    """State codes the query names, in order of first mention."""
    codes: list[str] = []
    for match in _STATE_PATTERN.finditer(query):
        assert match.lastgroup is not None
        code = _STATE_GROUP_CODES[int(match.lastgroup.removeprefix("g"))]
        if code not in codes:
            codes.append(code)
    return codes


_MONTHS = {
    name: number
    for number, names in enumerate(
        [("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
         ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
         ("september", "sept", "sep"), ("october", "oct"), ("november", "nov"), ("december", "dec")],
        start=1,
    )
    for name in names
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_DAY_YEAR = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.IGNORECASE)
_MONTH_YEAR = re.compile(rf"\b({_MONTH})\.?\s+(\d{{4}})\b", re.IGNORECASE)
# A bare year counts only after a temporal phrase, and not when it begins a
# case citation such as "2023 WI App 45" or a docket number like "2023AP1664".
_YEAR = re.compile(
    r"\b(?:as\s+of|in|during|on|effective)\s+((?:19|20)\d{2})\b(?!\s*(?:WI\b|Wis\b|AP\d|App\b))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedDate:
    value: date
    text: str
    # True when the text names only a month or a year.
    partial: bool


def parse_as_of(query: str) -> ParsedDate | None:
    """The first date the query asks about, if any.

    A month resolves to its first day and a year to January 1, matching how
    the benchmark labels "As of June 2023".
    """
    found: list[tuple[int, ParsedDate]] = []
    for match in _ISO_DATE.finditer(query):
        try:
            value = date(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            continue
        found.append((match.start(), ParsedDate(value, match[0], partial=False)))
    for match in _MONTH_DAY_YEAR.finditer(query):
        try:
            value = date(int(match[3]), _MONTHS[match[1].lower()], int(match[2]))
        except ValueError:
            continue
        found.append((match.start(), ParsedDate(value, match[0], partial=False)))
    for match in _MONTH_YEAR.finditer(query):
        if any(start <= match.start() < start + len(d.text) for start, d in found):
            continue
        value = date(int(match[2]), _MONTHS[match[1].lower()], 1)
        found.append((match.start(), ParsedDate(value, match[0], partial=True)))
    for match in _YEAR.finditer(query):
        start = match.start(1)
        if any(s <= start < s + len(d.text) for s, d in found):
            continue
        found.append((start, ParsedDate(date(int(match[1]), 1, 1), match[1], partial=True)))
    return min(found, key=lambda item: item[0])[1] if found else None


@dataclass(frozen=True)
class ScopeResolution:
    """The scopes to retrieve for a query.

    ``scopes`` holds one entry per state; several entries mean an explicit
    comparison, retrieved separately before the evidence is combined. When
    the state cannot be resolved, ``scopes`` is empty and
    ``jurisdiction_options`` lists the indexed states to ask the user about.
    """

    scopes: tuple[RetrievalScope, ...]
    notes: tuple[str, ...] = ()
    jurisdiction_options: tuple[str, ...] = ()

    @property
    def needs_jurisdiction(self) -> bool:
        return not self.scopes


def resolve_scope(
    query: str,
    *,
    indexed_jurisdictions: set[str],
    jurisdiction: str | None = None,
    as_of: date | None = None,
    agency: str | None = None,
    today: date | None = None,
) -> ScopeResolution:
    """Resolve the states and date a query asks about.

    States named in the query take precedence over the ``jurisdiction`` the
    client sends, so "and in Minnesota?" overrides a Wisconsin default. With
    no state from either, a single-state index answers for that state and a
    multi-state index asks which one applies.
    """
    today = today or date.today()
    notes: list[str] = []

    states = mentioned_states(query)
    if not states and jurisdiction:
        states = [state_code(jurisdiction)]
    if not states:
        indexed_states = sorted({state_code(j) for j in indexed_jurisdictions})
        if len(indexed_states) == 1:
            states = indexed_states
        else:
            return ScopeResolution(scopes=(), jurisdiction_options=tuple(indexed_states))

    if as_of is None:
        parsed = parse_as_of(query)
        if parsed is not None:
            as_of = parsed.value
            if parsed.partial:
                notes.append(f'Read "{parsed.text}" as {as_of.isoformat()}.')
    historical = as_of is not None and as_of < today
    effective_as_of = as_of or today

    for code in states:
        if code not in indexed_jurisdictions:
            notes.append(f"No {STATE_NAMES.get(code, code)} ({code}) sources are indexed.")

    return ScopeResolution(
        scopes=tuple(
            RetrievalScope(jurisdiction=code, as_of=effective_as_of, historical=historical, agency=agency)
            for code in states
        ),
        notes=tuple(notes),
    )
