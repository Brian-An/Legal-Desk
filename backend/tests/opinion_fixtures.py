"""Opinion PDFs laid out like the Supreme Court of Illinois's, for fictional cases.

A slip opinion opens with its citation and caption; the final text opens
with the Illinois Official Reports header. Both continue in numbered
paragraphs across pages that end in a "- N -" page number, with separate
opinions opening on a paragraph such as "¶ 6 JUSTICE ROE, dissenting:".
"""

import textwrap
from dataclasses import dataclass, field
from datetime import date

from backend.tests.pdf_builder import PdfPage, build_pdf

IL = "https://www.illinoiscourts.gov"
FEED_URL = f"{IL}/views/courts/rss/opinions-supreme.aspx"
_LINES_PER_PAGE = 36


@dataclass
class OpinionPdf:
    citation: str
    docket: str
    filed: date
    caption: str
    final: bool = False
    modified: date | None = None
    # Paragraph texts after "¶ N"; numbering runs on through the separate opinions.
    majority: list[str] = field(default_factory=list)
    # (heading, paragraphs): the heading opens the part's first paragraph, e.g. "JUSTICE ROE, dissenting:".
    separate: list[tuple[str, list[str]]] = field(default_factory=list)

    def front_matter(self) -> list[str]:
        filed = self.filed.strftime("%B %-d, %Y")
        if self.final:
            lines = [
                "Illinois Official Reports",
                "Supreme Court",
                f"{self.caption}, {self.citation}",
                f"Docket No. {self.docket}",
                f"Filed {filed}",
            ]
            if self.modified:
                lines += ["Modified upon", f"denial of rehearing {self.modified.strftime('%B %-d, %Y')}"]
            return lines + ["Justices JUSTICE DOE delivered the judgment of the court, with opinion."]
        return [
            self.citation,
            "IN THE",
            "SUPREME COURT",
            "OF",
            "THE STATE OF ILLINOIS",
            f"(Docket No. {self.docket})",
            "THE PEOPLE OF THE STATE OF ILLINOIS, Appellee, v. RICHARD ROE, Appellant.",
            f"Opinion filed {filed}.",
            "JUSTICE DOE delivered the judgment of the court, with opinion.",
        ]

    def lines(self) -> list[str]:
        lines = [*self.front_matter(), "OPINION"]
        number = 0
        for heading, paragraphs in [("", self.majority), *self.separate]:
            for index, text in enumerate(paragraphs):
                number += 1
                body = f"{heading} {text}".strip() if index == 0 and heading else text
                lines += textwrap.wrap(f"¶ {number} {body}", width=88)
        return lines

    def pdf(self) -> bytes:
        lines = self.lines()
        pages = []
        for page_number, start in enumerate(range(0, len(lines), _LINES_PER_PAGE), start=1):
            page = PdfPage()
            for row, line in enumerate(lines[start:start + _LINES_PER_PAGE]):
                page.text(72, 60 + row * 18, line)
            page.text(290, 740, f"- {page_number} -")
            pages.append(page)
        return build_pdf(pages)


def feed_item(
    case_name: str,
    citation: str,
    filed: date,
    status: str,
    pdf_url: str,
    *,
    court: str = "Supreme Court",
    decision_type: str = "Opinion",
    notes: str = "",
) -> str:
    """One item of the court's RSS feed, in the feed's own markup, with its doubly escaped notes."""
    escaped = notes.replace("&", "&amp;amp;").replace("<", "&amp;lt;").replace(">", "&amp;gt;").replace('"', "&amp;quot;")
    return f"""<item>
<guid isPermaLink="false">{citation.split()[-1]}-opinion-www.illinoiscourts.gov</guid>
<category>Opinion</category>
<pubDate>{filed.strftime('%a, %d %b %Y')} 00:00:00 GMT</pubDate>
<title>{case_name}</title>
<link>{pdf_url}</link>
<opinion:casename>{case_name}</opinion:casename>
<opinion:filingdate>{filed.month}/{filed.day}/{filed.year}</opinion:filingdate>
<opinion:type>{decision_type}</opinion:type>
<opinion:citationnum>{citation}</opinion:citationnum>
<opinion:docketstatus>{status}</opinion:docketstatus>
<opinion:court>{court}</opinion:court>
<opinion:notes>{escaped}</opinion:notes>
<opinion:pdf>{pdf_url}</opinion:pdf>
</item>"""


def feed(*items: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:opinion="https://www.illinoiscourts.gov/top-level-opinions/">
<channel>
<title>State of Illinois Office of the Illinois Courts - Opinions (Supreme Court)</title>
<link>https://illinoiscourts.gov</link>
<description></description>
<atom:link href="{FEED_URL}" rel="self" type="application/rss+xml" />
{chr(10).join(items)}
</channel>
</rss>
""".encode()
