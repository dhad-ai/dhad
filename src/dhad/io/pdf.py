"""Read PDF pages with pypdfium2 (the ``dhad[pdf]`` extra).

``read_page`` returns plain, JSON-serialisable data so it can run in a separate
process (``dhad.io.worker``) and be turned into a ``RawPage`` by the caller.
"""

from __future__ import annotations

import ctypes
import unicodedata
from typing import Any

from dhad.errors import InputError, MissingExtraError

__all__ = ["open_pdf", "read_page"]


def _pdfium() -> tuple[Any, Any]:
    try:
        import pypdfium2 as pdfium
        import pypdfium2.raw as pdfium_c
    except ImportError as exc:  # pragma: no cover - exercised without the extra
        raise MissingExtraError(
            'PDF support needs the optional extra: pip install "dhad[pdf]"'
        ) from exc
    return pdfium, pdfium_c


def open_pdf(path: str, password: str | None) -> Any:
    """Open a PDF read-only; raise InputError if it cannot be opened."""
    pdfium, _ = _pdfium()
    try:
        return pdfium.PdfDocument(path, password=password)
    except pdfium.PdfiumError as exc:
        raise InputError(f"could not open PDF: {exc}") from exc


def read_page(doc: Any, index: int) -> dict[str, Any]:
    """Text layer, glyph positions and image count of one page (0-based index)."""
    _, pdfium_c = _pdfium()
    page = doc[index]
    textpage = page.get_textpage()
    stored = textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
    glyphs: list[list[Any]] = []
    spaces: list[float] = []
    map_errors = 0
    origin_x, origin_y = ctypes.c_double(), ctypes.c_double()
    for i in range(textpage.count_chars()):
        if pdfium_c.FPDFText_IsGenerated(textpage, i):
            continue
        ch = chr(pdfium_c.FPDFText_GetUnicode(textpage, i))
        if ch in "\r\n":
            continue
        map_errors += bool(pdfium_c.FPDFText_HasUnicodeMapError(textpage, i))
        pdfium_c.FPDFText_GetCharOrigin(textpage, i, origin_x, origin_y)
        size = float(pdfium_c.FPDFText_GetFontSize(textpage, i))
        if ch.isspace():
            spaces.append(origin_y.value)
            continue
        left, _, right, _ = textpage.get_charbox(i, loose=True)
        ink_left, _, ink_right, _ = textpage.get_charbox(i)
        if glyphs:
            prev = glyphs[-1]
            same_box = abs(left - prev[1]) < 0.01 and abs(right - prev[2]) < 0.01
            if unicodedata.category(ch).startswith("M") or same_box:
                prev[0] += ch  # mark or ligature part: stays with its base, in logical order
                prev[3], prev[4] = min(prev[3], ink_left), max(prev[4], ink_right)
                continue
        glyphs.append([ch, left, right, ink_left, ink_right, origin_y.value, size])
    images = sum(1 for _ in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]))
    return {
        "stored_text": stored,
        "glyphs": glyphs,
        "spaces": spaces,
        "image_count": images,
        "map_errors": map_errors,
    }
