"""Read PDF pages with pypdfium2 (the ``dhad[pdf]`` extra).

``read_page`` returns plain, JSON-serialisable data so it can run in a separate
process (``dhad.io.worker``) and be turned into a ``RawPage`` by the caller.
"""

from __future__ import annotations

import ctypes
import math
import unicodedata
from collections.abc import Callable
from typing import Any

from dhad.errors import InputError, MissingExtraError
from dhad.io.geometry import LINE_GAP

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


# Repeated span text. A producer can draw one cluster with several glyphs (seen
# in LibreOffice 26.8 with Noto Naskh Arabic: damma, dots and body of «ت\u064f», each
# its own text object) and give the cluster's text once, in an ActualText span
# around them (PDF marked content). pdfium 159 gives that text again for some of
# the span's later glyphs, so letters come out doubled («ت\u064fت\u064fطبق»). The objects
# of one marked-content span share one mark handle in pdfium, which tells one
# span with three glyphs from two neighbouring spans with the same text («يي»).
# pdfium gives a span's characters the box of the one object they came from
# (the dots of «ش», say), so they get the box of the whole span: its glyphs
# together are what is drawn for them.

#: Characters left out of the text (repeats), and the ``(left, right)`` extent of
#: the span of each character that lies in an ActualText span.
Spans = tuple[set[int], dict[int, tuple[float, float]]]


MAX_CLUSTER_LETTERS = 2  # a span of at most this many letters (and marks) is one cluster


def _actual_text_span(obj: Any, pdfium_c: Any) -> tuple[int, str] | None:
    """The innermost ActualText span around a text object (the one whose text
    pdfium gives): its mark handle and its text, or None."""
    size = ctypes.c_ulong()
    found = None
    for m in range(pdfium_c.FPDFPageObj_CountMarks(obj)):  # outermost first
        mark = pdfium_c.FPDFPageObj_GetMark(obj, m)
        if mark and pdfium_c.FPDFPageObjMark_GetParamStringValue(
            mark, b"ActualText", None, 0, ctypes.byref(size)
        ):
            found = mark, size.value
    if found is None:
        return None
    mark, length = found
    buffer = (ctypes.c_ushort * (length // 2 + 1))()
    pdfium_c.FPDFPageObjMark_GetParamStringValue(
        mark, b"ActualText", buffer, length, ctypes.byref(size)
    )
    text = bytes(buffer).decode("utf-16-le", errors="replace").rstrip("\0")
    return int(ctypes.cast(mark, ctypes.c_void_p).value or 0), text


def _is_cluster(text: str) -> bool:
    """Whether a span's text is one cluster (a letter, a lam-alef, with marks):
    spans around whole words or headings (tagged PDFs) say nothing about where
    each letter is drawn."""
    return 0 < sum(1 for ch in text if not _is_mark(ch)) <= MAX_CLUSTER_LETTERS


def _span_extents(page: Any, pdfium_c: Any) -> dict[int, tuple[float, float]] | None:
    """The horizontal ink extent of each cluster span on the page; None if the
    page has no ActualText span at all."""
    extents: dict[int, tuple[float, float]] = {}
    any_span = False
    left, bottom, right, top = (ctypes.c_float() for _ in range(4))
    for k in range(pdfium_c.FPDFPage_CountObjects(page)):
        obj = pdfium_c.FPDFPage_GetObject(page, k)
        if pdfium_c.FPDFPageObj_GetType(obj) == pdfium_c.FPDF_PAGEOBJ_FORM:
            any_span = True  # spans inside forms: look at the characters
            continue
        if pdfium_c.FPDFPageObj_GetType(obj) != pdfium_c.FPDF_PAGEOBJ_TEXT:
            continue
        span = _actual_text_span(obj, pdfium_c)
        if span is None:
            continue
        any_span = True
        if not _is_cluster(span[1]) or not pdfium_c.FPDFPageObj_GetBounds(
            obj, ctypes.byref(left), ctypes.byref(bottom), ctypes.byref(right), ctypes.byref(top)
        ):
            continue
        a, b = extents.get(span[0], (left.value, right.value))
        extents[span[0]] = (min(a, left.value), max(b, right.value))
    return extents if any_span else None


def _spans(page: Any, textpage: Any, count: int, pdfium_c: Any) -> Spans:
    """Characters to leave out, and the extent of each character of a cluster span.

    Left out: the characters of a text object of a span that repeat exactly what
    the span's first object gave, and the line break or space pdfium generated
    next to them (it jumped back to draw them).
    """
    text_object = getattr(pdfium_c, "FPDFText_GetTextObject", None)
    if text_object is None:  # pragma: no cover - older pdfium builds
        return set(), {}
    extents = _span_extents(page, pdfium_c)
    if extents is None:
        return set(), {}
    first: dict[int, int] = {}
    pieces: dict[tuple[int, int], list[int]] = {}
    extent_of: dict[int, tuple[float, float]] = {}
    for i in range(count):
        obj = text_object(textpage, i)
        if not obj:
            continue  # generated characters (line breaks, some spaces)
        span = _actual_text_span(obj, pdfium_c)
        if span is None:
            continue
        address = int(ctypes.cast(obj, ctypes.c_void_p).value or 0)
        first.setdefault(span[0], address)
        pieces.setdefault((span[0], address), []).append(i)
        if span[0] in extents:
            extent_of[i] = extents[span[0]]

    def text(indices: list[int]) -> str:
        return "".join(chr(pdfium_c.FPDFText_GetUnicode(textpage, i)) for i in indices)

    repeats: set[int] = set()
    for (span_id, address), indices in pieces.items():
        if address != first[span_id] and text(indices) == text(pieces[span_id, first[span_id]]):
            repeats.update(indices)
    return repeats | _generated_next_to(repeats, textpage, count, pdfium_c), extent_of


def _run(keep: Callable[[int], bool], j: int, step: int) -> list[int]:
    """Up to two consecutive indices from ``j`` in direction ``step`` (a space,
    or a CR LF line break) for which ``keep`` holds."""
    out: list[int] = []
    while len(out) < 2 and keep(j):
        out.append(j)
        j += step
    return out


def _generated_next_to(repeats: set[int], textpage: Any, count: int, pdfium_c: Any) -> set[int]:
    """Generated characters right before each run of repeats (else right after),
    or one of two spaces around a run: what is left when the run is taken out."""

    def space(j: int) -> bool:
        return 0 <= j < count and chr(pdfium_c.FPDFText_GetUnicode(textpage, j)) == " "

    def generated(j: int) -> bool:
        return (
            0 <= j < count and j not in repeats and bool(pdfium_c.FPDFText_IsGenerated(textpage, j))
        )

    out: set[int] = set()
    for start in sorted(i for i in repeats if i - 1 not in repeats):
        end = start
        while end + 1 in repeats:
            end += 1
        side = _run(generated, start - 1, -1) or _run(generated, end + 1, 1)
        if not side and space(start - 1) and space(end + 1):
            side = [end + 1]  # a repeat between two spaces: keep one space
        out.update(side)
    return out


def _text_without(textpage: Any, count: int, skipped: set[int]) -> str:
    """The page's text, leaving out the characters at the ``skipped`` indices."""
    parts: list[str] = []
    start = 0
    for index in [*sorted(skipped), count]:
        if index > start:
            parts.append(textpage.get_text_range(start, index - start))
        start = index + 1
    return "".join(parts)


# Marks in a jumbled text layer. A mark usually follows its base letter in text
# order. Where the layer is jumbled (seen in Chrome output), the character before
# a mark can be another letter: «ي\u064fنشر» would be rebuilt as «ينش\u064fر». A mark drawn
# outside the box of the glyph before it goes to the glyph it is drawn over.
MARK_REACH = 0.15  # times the font size: a mark this far outside a glyph's box is still over it


def _over(glyph: list[Any], x: float) -> bool:
    """Whether ``x`` lies over the advance box of ``glyph``."""
    reach = MARK_REACH * glyph[6]
    return bool(glyph[1] - reach <= x <= glyph[2] + reach)


def _attach_stray_marks(
    glyphs: list[list[Any]], stray: list[tuple[str, float, float, float, int]]
) -> None:
    """Attach each stray mark to the glyph of its line it is drawn over, else to
    the glyph before it in text order."""
    rows: dict[int, list[int]] = {}
    for k, g in enumerate(glyphs):
        rows.setdefault(round(g[5]), []).append(k)
    for ch, ink_left, ink_right, baseline, before in stray:
        x = (ink_left + ink_right) / 2
        reach = math.ceil(LINE_GAP * glyphs[before][6])
        near = [
            k
            for row in range(round(baseline) - reach, round(baseline) + reach + 1)
            for k in rows.get(row, ())
            if abs(glyphs[k][5] - baseline) < LINE_GAP * glyphs[k][6] and _over(glyphs[k], x)
        ]
        base = glyphs[min(near, key=lambda k: abs((glyphs[k][1] + glyphs[k][2]) / 2 - x))
                      if near else before]  # fmt: skip
        base[0] += ch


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
    repeats, extent_of = _spans(page, textpage, count, pdfium_c)
    stored = _text_without(textpage, count, repeats) if repeats else textpage.get_text_range()
    stored = stored.replace("\r\n", "\n").replace("\r", "\n")
    images = sum(1 for _ in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]))

    # One pass over the characters, in text order (the order of ``stored``).
    items: list[Item] = []
    glyphs: list[list[Any]] = []
    spaces: list[tuple[float, float]] = []
    stray: list[tuple[str, float, float, float, int]] = []  # marks not over their base
    map_errors = 0
    origin_x, origin_y = ctypes.c_double(), ctypes.c_double()

    def char(j: int) -> str:
        return chr(pdfium_c.FPDFText_GetUnicode(textpage, j)) if 0 <= j < count else ""

    for i in range(count):
        if i in repeats:
            continue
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
        if i in extent_of:
            ink_left, ink_right = extent_of[i]
        items.append((ch, (ink_left, ink_right, origin_y.value, size), False))
        if with_glyphs:
            left, _, right, _ = textpage.get_charbox(i, loose=True)
            if i in extent_of:
                left, right = extent_of[i]
            if glyphs:
                prev = glyphs[-1]
                same_box = abs(left - prev[1]) < 0.01 and abs(right - prev[2]) < 0.01
                is_mark = unicodedata.category(ch).startswith("M")
                if is_mark and not _over(prev, (ink_left + ink_right) / 2):
                    stray.append((ch, ink_left, ink_right, origin_y.value, len(glyphs) - 1))
                    continue
                if is_mark or same_box:
                    prev[0] += ch  # mark or ligature part: stays with its base, logical order
                    if same_box:  # marks overhang: gaps between words are measured from letters
                        prev[3], prev[4] = min(prev[3], ink_left), max(prev[4], ink_right)
                    continue
            glyphs.append([ch, left, right, ink_left, ink_right, origin_y.value, size])
    if stray:
        _attach_stray_marks(glyphs, stray)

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
