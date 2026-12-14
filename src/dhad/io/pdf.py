"""Read PDF pages with pypdfium2 (the ``dhad[pdf]`` extra).

``read_page`` returns plain, JSON-serialisable data so it can run in a separate
process (``dhad.io.worker``) and be turned into a ``RawPage`` by the caller.
"""

from __future__ import annotations

import ctypes
import unicodedata
from collections.abc import Callable
from typing import Any

from dhad.errors import InputError, MissingExtraError

__all__ = [
    "insert_spaces",
    "open_pdf",
    "read_page",
    "space_gaps_of",
    "space_threshold",
]

# Missing spaces. Text layers made by some producers (seen in Word 2016 output)
# omit the space between some words, so extracted words run together. Like
# pdfminer's word_margin, a gap between two neighbouring characters on one
# baseline, wider than a threshold, is treated as a space. Because the right
# threshold differs between files (pdfplumber issue #964), each page learns it
# from its own real spaces: just below the gaps that do have a space character.
#
# The step is only safe where gaps inside words are clearly narrower than gaps
# between words. On public PDFs from other producers (corpus/private, ADR-0026)
# the gap after a non-joining letter was as wide as a word gap, and the page's
# learned threshold came out above SPACE_GAP_MAX on every page: there the page is
# left alone. Pages with too few real spaces to learn from are left alone too.
SPACE_GAP_MIN = 0.12  # learned thresholds below this are raised to it
SPACE_GAP_MAX = 0.35  # a learned threshold above this: gaps are unreliable, no spaces added
MIN_SPACE_SAMPLES = 8  # fewer real spaces than this: no spaces added
SPACE_QUANTILE = 0.1  # the threshold is this quantile of the page's space gaps, times
SPACE_MARGIN = 0.9  # this margin
# Safety net: a page that would get more new spaces than it already has is not
# what lost spaces look like (at most 0.65 per real space on the Word document).
MAX_INSERTED_PER_SPACE = 1.0
# Punctuation after which a missing space is restored, when an Arabic letter
# follows (Arabic and Latin comma, semicolon, full stop, colon, question and
# exclamation marks).
_SPACE_AFTER = frozenset("،؛؟.,;:!?")
# Arabic letters that do not join the following letter (alef forms, dal, thal,
# reh, zain, waw, teh marbuta, alef maqsura, hamza, waw with hamza): the gap after
# them inside a word is wider, so they need NON_JOINING_FACTOR x the threshold.
_NON_JOINING = frozenset("اأإآٱدذرزوةىءؤ")
NON_JOINING_FACTOR = 1.3

#: One extracted character: the character, its ink box ``(left, right, baseline,
#: font size)`` or None (spaces, line breaks), and whether pdfium generated it.
Box = tuple[float, float, float, float]
Item = tuple[str, Box | None, bool]


def _is_arabic(ch: str) -> bool:
    return "\u0600" <= ch <= "ۿ" or "ݐ" <= ch <= "ݿ" or "ﭐ" <= ch <= "ﻼ"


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


def space_threshold(space_gaps: list[float]) -> float | None:
    """Gap (in font sizes) above which two characters are separate words, for one page.

    None when the page gives no reliable threshold (too few real spaces, or word
    gaps so wide that gaps inside words cannot be told apart): add no spaces.
    """
    if len(space_gaps) < MIN_SPACE_SAMPLES:
        return None
    ordered = sorted(space_gaps)
    learned = ordered[int(SPACE_QUANTILE * (len(ordered) - 1))] * SPACE_MARGIN
    if learned > SPACE_GAP_MAX:
        return None
    return max(learned, SPACE_GAP_MIN)


def _gap(a: Box, b: Box) -> float | None:
    """Horizontal gap between two ink boxes in font sizes, or None if not on one baseline."""
    size = max(a[3], b[3], 1.0)
    if abs(a[2] - b[2]) >= 0.6 * size:
        return None
    return max(0.0, max(a[0], b[0]) - min(a[1], b[1])) / size


# Characters that attach to the letter before them like marks, although Unicode
# gives them category Lm: tatweel and the Quranic small waw and small yeh.
_ATTACHED = frozenset("ـۥۦ")


def lone_mark(char: Callable[[int], str], j: int) -> bool:
    """Whether character ``j`` is a mark with a space on both sides (``char`` gives
    the character at an index, ``""`` outside the text)."""
    ch = char(j)
    return ch != "" and _is_mark(ch) and char(j - 1).isspace() and char(j + 1).isspace()


def _is_mark(ch: str) -> bool:
    return ch in _ATTACHED or unicodedata.category(ch).startswith("M")


def _merge(a: Box, b: Box) -> Box:
    """A letter's box extended by its mark's box (marks belong to their letter)."""
    return (min(a[0], b[0]), max(a[1], b[1]), a[2], a[3])


def space_gaps_of(items: list[Item]) -> list[float]:
    """Gaps (in font sizes) that do have a space character: they teach the threshold."""
    gaps: list[float] = []
    last: Box | None = None
    saw_space = False
    for ch, box, generated in items:
        if box is None:
            if generated and ch in "\r\n":
                last, saw_space = None, False
            elif ch.isspace():
                saw_space = True
            continue
        if last is not None and _is_mark(ch) and not saw_space:
            last = _merge(last, box)
            continue
        if last is not None and saw_space:
            gap = _gap(last, box)
            if gap is not None:
                gaps.append(gap)
        last, saw_space = box, False
    return gaps


def insert_spaces(items: list[Item], threshold: float) -> tuple[str, int]:
    """The text with a space inserted at every wide gap that has none, and how many.

    Only between a letter (or a comma, full stop and the like) and a following
    letter, with an Arabic letter on at least one side: digits, brackets and
    Latin text (letter-spaced headings) are never split. Marks extend their
    letter's box, so a vowel mark does not shift where the gap is measured from.
    """
    out: list[str] = []
    inserted = 0
    last: Box | None = None
    last_char = ""
    for ch, box, _ in items:
        if box is None:
            out.append(ch)
            if ch.isspace() or ch in "\r\n":
                last, last_char = None, ""
            continue
        if last is not None and _is_mark(ch):
            out.append(ch)
            last = _merge(last, box)
            continue
        after_punct = last_char in _SPACE_AFTER and _is_arabic(ch)  # not inside URLs, e-mail
        letters = ch.isalpha() and (last_char.isalpha() or after_punct)
        if last is not None and letters and (_is_arabic(ch) or _is_arabic(last_char)):
            gap = _gap(last, box)
            # Letters that do not join the next one leave a wider gap inside words.
            needed = threshold * (NON_JOINING_FACTOR if last_char in _NON_JOINING else 1.0)
            if gap is not None and gap >= needed:
                out.append(" ")
                inserted += 1
        out.append(ch)
        last = box
        if not _is_mark(ch):
            last_char = ch
    return "".join(out).replace("\r\n", "\n").replace("\r", "\n"), inserted


def read_page(
    doc: Any, index: int, *, with_glyphs: bool = False, max_chars: int = 100_000
) -> dict[str, Any]:
    """Text layer, image count and (if asked) glyph positions of one page (0-based).

    Returns ``{"too_large": n}`` without reading further if the page has more
    than ``max_chars`` characters.
    """
    _, pdfium_c = _pdfium()
    page = doc[index]
    textpage = page.get_textpage()
    count = textpage.count_chars()
    if count > max_chars:
        return {"too_large": count}
    stored = textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
    images = sum(1 for _ in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]))

    # One pass over the characters, in text order (the order of ``stored``).
    items: list[Item] = []
    glyphs: list[list[Any]] = []
    spaces: list[tuple[float, float]] = []
    map_errors = 0
    origin_x, origin_y = ctypes.c_double(), ctypes.c_double()

    def char(j: int) -> str:
        return chr(pdfium_c.FPDFText_GetUnicode(textpage, j)) if 0 <= j < count else ""

    for i in range(count):
        ch = chr(pdfium_c.FPDFText_GetUnicode(textpage, i))
        if pdfium_c.FPDFText_IsGenerated(textpage, i) or ch in "\r\n":
            items.append((ch, None, True))
            continue
        map_errors += bool(pdfium_c.FPDFText_HasUnicodeMapError(textpage, i))
        pdfium_c.FPDFText_GetCharOrigin(textpage, i, origin_x, origin_y)
        size = float(pdfium_c.FPDFText_GetFontSize(textpage, i))
        if ch.isspace():
            items.append((ch, None, False))
            # Some producers put spaces around a detached mark ("تعلي \u064f مات"): the
            # two spaces around a mark that stands alone between them are no word
            # spaces, and must not become word breaks in a rebuilt line. A space
            # before a mark that is followed by a letter may be a real one: kept.
            around_mark = lone_mark(char, i + 1) or lone_mark(char, i - 1)
            if not around_mark:
                spaces.append((origin_x.value, origin_y.value))
            continue
        ink_left, _, ink_right, _ = textpage.get_charbox(i)
        items.append((ch, (ink_left, ink_right, origin_y.value, size), False))
        if with_glyphs:
            left, _, right, _ = textpage.get_charbox(i, loose=True)
            if glyphs:
                prev = glyphs[-1]
                same_box = abs(left - prev[1]) < 0.01 and abs(right - prev[2]) < 0.01
                if unicodedata.category(ch).startswith("M") or same_box:
                    prev[0] += ch  # mark or ligature part: stays with its base, logical order
                    prev[3], prev[4] = min(prev[3], ink_left), max(prev[4], ink_right)
                    continue
            glyphs.append([ch, left, right, ink_left, ink_right, origin_y.value, size])

    threshold = space_threshold(space_gaps_of(items))
    spaced_text, inserted = stored, 0
    if threshold is not None:
        spaced_text, inserted = insert_spaces(items, threshold)
    if inserted and (
        spaced_text.replace(" ", "") != stored.replace(" ", "")  # changed more than spaces
        or inserted > MAX_INSERTED_PER_SPACE * stored.count(" ")  # implausibly many
    ):
        spaced_text, inserted = stored, 0

    data: dict[str, Any] = {
        "stored_text": stored,
        "spaced_text": spaced_text if inserted else stored,
        "inserted_spaces": inserted,
        "space_threshold": round(threshold or 0.0, 3),
        "image_count": images,
        "map_errors": map_errors,
    }
    if with_glyphs:
        data["glyphs"], data["spaces"] = glyphs, spaces
    return data


def render_page(doc: Any, index: int, *, dpi: int, max_pixels: int) -> dict[str, Any]:
    """Render a page to 8-bit grayscale for OCR, at ``dpi`` or lower to stay within ``max_pixels``.

    Returns ``{"too_large": pixels}`` if even 72 dpi would exceed ``max_pixels``.
    """
    page = doc[index]
    width_pt, height_pt = page.get_size()
    pixels_at = (width_pt * dpi / 72) * (height_pt * dpi / 72)
    if pixels_at > max_pixels:
        dpi = int(dpi * (max_pixels / pixels_at) ** 0.5)
        if dpi < 72:
            return {"too_large": int((width_pt / 72) * (height_pt / 72) * 72 * 72)}
    bitmap = page.render(scale=dpi / 72, grayscale=True, may_draw_forms=False)
    return {
        "pixels": bytes(bitmap.buffer),
        "width": bitmap.width,
        "height": bitmap.height,
        "bytes_per_line": bitmap.stride,
        "dpi": dpi,
    }
