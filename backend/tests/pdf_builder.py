"""A minimal PDF writer for test fixtures: text lines, ruled tables, and scanned-image pages.

Coordinates are in points from the top-left of a US Letter page, the way
pdfplumber reports them.
"""

from dataclasses import dataclass, field

PAGE_WIDTH, PAGE_HEIGHT = 612, 792


@dataclass
class PdfPage:
    # (x, top, font size, text)
    lines: list[tuple[float, float, float, str]] = field(default_factory=list)
    # (x0, top0, x1, top1) ruled line segments
    rules: list[tuple[float, float, float, float]] = field(default_factory=list)
    # A grayscale image covering most of the page, as a scan would: (width, height, pixels).
    scan: tuple[int, int, bytes] | None = None

    def text(self, x: float, top: float, text: str, size: float = 11) -> "PdfPage":
        self.lines.append((x, top, size, text))
        return self

    def table(self, x: float, top: float, widths: list[float], rows: list[list[str]], height: float = 20) -> float:
        """Draw a fully ruled table and return its bottom edge."""
        right = x + sum(widths)
        bottom = top + height * len(rows)
        for r in range(len(rows) + 1):
            self.rules.append((x, top + r * height, right, top + r * height))
        edge = x
        for width in [0, *widths]:
            edge += width
            self.rules.append((edge, top, edge, bottom))
        for r, row in enumerate(rows):
            left = x
            for width, cell in zip(widths, row, strict=True):
                self.text(left + 4, top + r * height + 14, cell, size=9)
                left += width
        return bottom


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _content(page: PdfPage) -> bytes:
    ops: list[str] = []
    if page.scan is not None:
        ops.append(f"q {PAGE_WIDTH - 72} 0 0 {PAGE_HEIGHT - 72} 36 36 cm /Scan Do Q")
    if page.rules:
        ops.append("0.5 w")
        ops += [f"{x0} {PAGE_HEIGHT - t0} m {x1} {PAGE_HEIGHT - t1} l S" for x0, t0, x1, t1 in page.rules]
    for x, top, size, text in page.lines:
        # ``top`` is the top of the line; the baseline sits about one font size lower.
        ops.append(f"BT /F1 {size} Tf {x} {PAGE_HEIGHT - top - size * 0.8:.2f} Td ({_escape(text)}) Tj ET")
    return "\n".join(ops).encode("latin-1")


def build_pdf(pages: list[PdfPage]) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    page_ids: list[int] = []
    add(b"")  # placeholder for the page tree, filled in below
    pages_id = len(objects)
    for page in pages:
        resources = f"/Font << /F1 {font} 0 R >>"
        if page.scan is not None:
            width, height, pixels = page.scan
            image = add(
                f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceGray "
                f"/BitsPerComponent 8 /Length {len(pixels)} >>\nstream\n".encode() + pixels + b"\nendstream"
            )
            resources += f" /XObject << /Scan {image} 0 R >>"
        content = _content(page)
        stream = add(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
        page_ids.append(add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << {resources} >> /Contents {stream} 0 R >>".encode()
        ))
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    catalog = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def blank_scan(width: int = 85, height: int = 110) -> tuple[int, int, bytes]:
    """A light gray image standing in for a scanned page."""
    return width, height, bytes([230]) * (width * height)
