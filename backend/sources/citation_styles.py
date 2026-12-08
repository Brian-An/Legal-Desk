"""How each jurisdiction cites its statutes, marks pinpoints, and links to them.

A pinpoint is a path of labels below the section, e.g. ("1", "a") for
Wis. Stat. § 346.63(1)(a) or ("1",) for Minn. Stat. § 169A.20, subd. 1.
Each style says how those labels appear in the statute text, so a cited
pinpoint can be located, and how the publisher's site addresses them.

A label belongs to the next level down whose labels look like it: in
Minn. Stat. § 609.52, subd. 2(a)(1), "a" is a paragraph and "1" a clause.
A level cited by name, like Minnesota's "subd.", applies only when the
citation names it.
"""

import re
from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class PinpointLevel:
    """How one pinpoint level is marked at the start of its text."""

    # Regex with "{label}" where the label goes, e.g. r"\({label}\)" for "(1)".
    marker: str
    # Regex for any label at this level, used to find where the level ends.
    any_label: str
    # Cited by name rather than in parentheses, e.g. "subd. 1".
    named: bool = False

    def accepts(self, label: str) -> bool:
        return re.fullmatch(self.any_label, label) is not None

    def pattern(self, label: str | None = None) -> str:
        filled = self.marker.replace("{label}", self.any_label if label is None else _escape(label))
        # Never inside a number or word, and always followed by the text it labels.
        return rf"(?<![\w.]){filled}(?=\s)"


def _escape(label: str) -> str:
    return "".join(f"\\{c}" if not c.isalnum() else c for c in label)


@dataclass(frozen=True)
class CitationStyle:
    jurisdiction: str
    # The citation prefix before the section number, e.g. "Wis. Stat. §".
    prefix: str
    levels: tuple[PinpointLevel, ...]

    def format(self, section: str, pinpoint: tuple[str, ...] = (), named: bool = False) -> str:
        return f"{self.prefix} {section}{self.format_pinpoint(pinpoint, named)}"

    def format_pinpoint(self, pinpoint: tuple[str, ...], named: bool = False) -> str:
        return "".join(f"({label})" for label in pinpoint)

    def publisher_url(self, section: str, pinpoint: tuple[str, ...] = (), named: bool = False) -> str | None:
        return None

    def pinpoint_levels(self, pinpoint: tuple[str, ...], named: bool = False) -> list[PinpointLevel] | None:
        """The level each label marks, or None when a label fits no remaining level.

        ``named`` says the first label was cited by name, e.g. "subd. 1".
        """
        levels: list[PinpointLevel] = []
        position = 0
        for depth, label in enumerate(pinpoint):
            while position < len(self.levels) and not (
                self.levels[position].accepts(label) and self.levels[position].named == (named and depth == 0)
            ):
                position += 1
            if position == len(self.levels):
                return None
            levels.append(self.levels[position])
            position += 1
        return levels


class _Wisconsin(CitationStyle):
    def publisher_url(self, section: str, pinpoint: tuple[str, ...] = (), named: bool = False) -> str | None:
        # The Legislative Reference Bureau serves each pinpoint at its own
        # address, e.g. .../document/statutes/346.63(1)(a).
        return f"https://docs.legis.wisconsin.gov/document/statutes/{quote(section + self.format_pinpoint(pinpoint), safe='.()')}"


class _Minnesota(CitationStyle):
    def format_pinpoint(self, pinpoint: tuple[str, ...], named: bool = False) -> str:
        if not named:
            return super().format_pinpoint(pinpoint)
        subdivision, *rest = pinpoint
        return f", subd. {subdivision}" + "".join(f"({label})" for label in rest)

    def publisher_url(self, section: str, pinpoint: tuple[str, ...] = (), named: bool = False) -> str | None:
        # The Revisor anchors each subdivision as "stat.<section>.<subd>";
        # paragraphs and clauses have no anchor of their own.
        url = f"https://www.revisor.mn.gov/statutes/cite/{quote(section)}"
        return f"{url}#stat.{quote(section)}.{quote(pinpoint[0])}" if named else url


class _Iowa(CitationStyle):
    def publisher_url(self, section: str, pinpoint: tuple[str, ...] = (), named: bool = False) -> str | None:
        # The Legislature publishes one PDF per section, with no pinpoint anchors.
        return f"https://www.legis.iowa.gov/docs/code/{quote(section)}.pdf"


_SUBSECTION = PinpointLevel(r"\({label}\)", r"\d+[a-z]*")
_PARAGRAPH = PinpointLevel(r"\({label}\)", r"[a-z]{1,2}")

STYLES: dict[str, CitationStyle] = {
    "us-wi": _Wisconsin(
        "us-wi", "Wis. Stat. §",
        (_SUBSECTION, _PARAGRAPH, PinpointLevel(r"{label}\.", r"\d+[a-z]*")),
    ),
    "us-mn": _Minnesota(
        "us-mn", "Minn. Stat. §",
        (
            PinpointLevel(r"(?:Subdivision|Subd\.)\s*{label}\.", r"\d+[a-z]*", named=True),
            PinpointLevel(r"\({label}\)", r"[a-z]"),
            PinpointLevel(r"\({label}\)", r"\d+"),
        ),
    ),
    "us-ia": _Iowa(
        "us-ia", "Iowa Code §",
        (PinpointLevel(r"{label}\.", r"\d+"), PinpointLevel(r"{label}\.", r"[a-z]")),
    ),
}

# Jurisdictions without a style of their own: parenthesized pinpoints, no link.
_DEFAULT_LEVELS = (_SUBSECTION, _PARAGRAPH)


def citation_style(jurisdiction: str) -> CitationStyle:
    return STYLES.get(jurisdiction) or CitationStyle(jurisdiction, "§", _DEFAULT_LEVELS)
