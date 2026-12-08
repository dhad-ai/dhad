"""Build small PDFs for tests, with an exactly known text layer.

The text of each line is stored in the PDF in the order given here, so a test
can choose what an extractor finds: logical order, visual order (as many PDF
producers store it), letters reversed inside words, garbled text, no text at
all, or only an image. The glyphs are drawn unshaped; only the text layer
matters for these tests.

Font: Noto Naskh Arabic (SIL Open Font License 1.1), tests/data/fonts.
"""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import cast

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

FONT = Path(__file__).parent / "data" / "fonts" / "NotoNaskhArabic-Variable.ttf"
PAGE_W, PAGE_H = 595, 842  # A4 in points
FONT_SIZE = 14.0
LINE_GAP = 26.0
MARGIN = 50.0


def _load_font(doc: pdfium.PdfDocument) -> ctypes.c_void_p:
    data = FONT.read_bytes()
    buffer = (ctypes.c_uint8 * len(data)).from_buffer_copy(data)
    font = pdfium_c.FPDFText_LoadFont(doc, buffer, len(data), pdfium_c.FPDF_FONT_TRUETYPE, True)
    if not font:
        raise RuntimeError("could not load the test font")
    return cast(ctypes.c_void_p, font)


def _wide(text: str) -> ctypes.Array[ctypes.c_char]:
    return ctypes.create_string_buffer((text + "\0").encode("utf-16-le"))


def add_text_page(doc: pdfium.PdfDocument, font: ctypes.c_void_p, lines: list[str]) -> None:
    page = doc.new_page(PAGE_W, PAGE_H)
    for number, line in enumerate(lines):
        obj = pdfium_c.FPDFPageObj_CreateTextObj(doc, font, FONT_SIZE)
        pdfium_c.FPDFText_SetText(obj, ctypes.cast(_wide(line), pdfium_c.FPDF_WIDESTRING))
        y = PAGE_H - MARGIN - number * LINE_GAP
        pdfium_c.FPDFPageObj_Transform(obj, 1, 0, 0, 1, MARGIN, y)
        pdfium_c.FPDFPage_InsertObject(page, obj)
    page.gen_content()


def add_image_page(doc: pdfium.PdfDocument, with_text: list[str] | None = None, font=None) -> None:  # type: ignore[no-untyped-def]
    page = doc.new_page(PAGE_W, PAGE_H)
    bitmap = pdfium.PdfBitmap.new_native(400, 300, pdfium_c.FPDFBitmap_BGR)
    bitmap.fill_rect((200, 200, 200, 255), 0, 0, 400, 300)
    bitmap.fill_rect((0, 0, 0, 255), 20, 20, 360, 20)  # a dark "line of text"
    image = pdfium.PdfImage.new(doc)
    image.set_bitmap(bitmap)
    image.set_matrix(pdfium.PdfMatrix().scale(400, 300).translate(MARGIN, 300))
    page.insert_obj(image)
    if with_text and font is not None:
        for number, line in enumerate(with_text):
            obj = pdfium_c.FPDFPageObj_CreateTextObj(doc, font, FONT_SIZE)
            pdfium_c.FPDFText_SetText(obj, ctypes.cast(_wide(line), pdfium_c.FPDF_WIDESTRING))
            pdfium_c.FPDFPageObj_Transform(obj, 1, 0, 0, 1, MARGIN, 200 - number * LINE_GAP)
            pdfium_c.FPDFPage_InsertObject(page, obj)
    page.gen_content()


def make_pdf(path: Path, pages: list[list[str] | str]) -> Path:
    """Write a PDF. Each page is a list of text lines, "empty" or "image"."""
    doc = pdfium.PdfDocument.new()
    font = _load_font(doc)
    for page in pages:
        if page == "empty":
            doc.new_page(PAGE_W, PAGE_H)
        elif page == "image":
            add_image_page(doc)
        else:
            add_text_page(doc, font, list(page))
    doc.save(str(path))
    return path
