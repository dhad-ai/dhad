"""Rebuild lines of text from glyph positions (used when the text layer is jumbled).

1. Glyphs are grouped into lines by baseline. Naskh and other Arabic fonts raise
   some glyphs for cursive joining, so a line is a run of baselines separated by
   less than ``LINE_GAP`` x the font size from the next one.
2. Within a line, glyphs are put in left-to-right (display) order.
3. Word boundaries: the line's space characters say how many there are, but not
   reliably where (seen in Chrome output), so the largest gaps between the ink
   of neighbouring glyphs are taken, as many as there are spaces. Only spaces
   inside the line's horizontal extent count: text layers often keep the space
   before a line break, which is no gap between glyphs. A gap inside a number
   (a digit on one side, a digit or a separator ``. , / : - ٫ ٬`` between digits
   on the other) is never taken: ``4.2.2`` and ``1446/01/05`` stay whole.
4. The display-order line is turned into logical order with the order repair
   (``repair_visual_line``); ambiguous lines use the "Latin, then number"
   reading and are counted.

Marks and ligature parts that share their base glyph's box stay attached to it
in the order the extractor gave them (logical), and are reversed with it.
"""

from __future__ import annotations

import bisect
import itertools
import math
from dataclasses import dataclass

from dhad.order.detect import is_arabic_letter
from dhad.order.repair import repair_visual_line

__all__ = ["Glyph", "has_columns", "pair_brackets", "rebuild_lines", "rebuild_lines_detail"]

LINE_GAP = 0.6  # times the font size; larger vertical gaps start a new line
_NUMBER_SEPARATORS = frozenset(".,/:-٫٬")  # Arabic decimal and thousands separators


def _in_number(items: list[Glyph], k: int) -> bool:
    """Whether the gap after ``items[k]`` lies inside a number (display order)."""

    # A stray mark can be attached to a digit's glyph ("5" + kasra): look at the base.
    def digit(j: int) -> bool:
        return 0 <= j < len(items) and items[j].text[:1].isdecimal()

    def sep(j: int) -> bool:
        return 0 <= j < len(items) and items[j].text[:1] in _NUMBER_SEPARATORS

    a, b = k, k + 1
    return (
        (digit(a) and digit(b))
        or (digit(a) and sep(b) and digit(b + 1))
        or (sep(a) and digit(b) and digit(a - 1))
    )


@dataclass(frozen=True, slots=True)
class Glyph:
    """One glyph (or a base with its marks), in page coordinates (y grows upwards)."""

    text: str
    left: float  # advance box
    right: float
    ink_left: float  # drawn extent, used for gaps between words
    ink_right: float
    baseline: float
    size: float


def _lines(glyphs: tuple[Glyph, ...]) -> list[list[Glyph]]:
    ordered = sorted(glyphs, key=lambda g: -g.baseline)
    lines: list[list[Glyph]] = []
    last = None
    for g in ordered:
        if lines and last is not None and last - g.baseline < LINE_GAP * max(g.size, 1.0):
            lines[-1].append(g)
        else:
            lines.append([g])
        last = g.baseline
    return lines


COLUMN_GAP = 3.0  # times the median glyph advance: a wider gap inside a line is a gutter


def has_columns(glyphs: tuple[Glyph, ...]) -> bool:
    """Whether the page looks set in columns (or as a wide table).

    Rebuilding such a page by baseline would join or interleave the columns. Two
    signs, either is enough: most long lines have a gutter (a gap wider than
    ``COLUMN_GAP`` glyph advances), or an x-range that wide is empty on the whole
    page with at least a tenth of the glyphs on each side (columns whose
    baselines do not line up).
    """
    if not glyphs:
        return False
    advances = sorted(g.right - g.left for g in glyphs)
    gutter = COLUMN_GAP * max(advances[len(advances) // 2], 0.1)
    long_lines = gutters = 0
    for line in _lines(glyphs):
        if len(line) < 8:
            continue
        long_lines += 1
        items = sorted(line, key=lambda g: (g.left + g.right) / 2)
        gutters += any(b.ink_left - a.ink_right > gutter for a, b in itertools.pairwise(items))
    if long_lines > 0 and gutters * 2 > long_lines:
        return True
    spans = sorted((g.ink_left, g.ink_right) for g in glyphs)
    reach, seen = spans[0][1], 0
    for left, right in spans:
        if left - reach > gutter and min(seen, len(spans) - seen) * 10 >= len(spans):
            return True
        reach, seen = max(reach, right), seen + 1
    return False


GAP_DROP = 2.0  # a gap this many times smaller than the one before it is inside a word


def _word_gaps(widest: list[tuple[float, int]]) -> list[tuple[float, int]]:
    """The widest gaps (widest first), cut where they fall sharply.

    A line can hold more space characters than word gaps (spaces around detached
    marks, doubled spaces). Word gaps are of similar width; past a drop to less
    than 1/``GAP_DROP`` of the previous gap, the rest are gaps inside words. The
    cut keeps at least half, so one very wide gap (a tab) does not hide the others.
    """
    best, cut = GAP_DROP, len(widest)
    for i in range(max(1, (len(widest) + 1) // 2), len(widest)):
        above, below = widest[i - 1][0], widest[i][0]
        ratio = above / below if below > 0 else float("inf")
        if ratio >= best:
            best, cut = ratio, i
    return widest[:cut]


_PAIRS = (("(", ")"), ("[", "]"), ("{", "}"))


def pair_brackets(line: str) -> str:
    """Pair two brackets of the same direction around one stretch of text.

    Some producers (seen in Chrome output) map the two bracket glyphs around a
    left-to-right run inconsistently, so a rebuilt line reads ``)PORTAL)``. When
    a line has exactly two brackets of a kind, both the same, the first followed
    by text and the second preceded by text, they are made a pair. List
    markers (``1)``, a bracket followed by a space) are left alone.
    """
    for opener, closer in _PAIRS:
        positions = [i for i, c in enumerate(line) if c in (opener, closer)]
        if len(positions) != 2 or line[positions[0]] != line[positions[1]]:
            continue
        first, second = positions
        starts_word = not line[first + 1 : first + 2].isspace()
        ends_word = not line[second - 1].isspace()
        if starts_word and ends_word and second - first > 1:
            line = line[:first] + opener + line[first + 1 : second] + closer + line[second + 1 :]
    return line


NUMBER_GAP = 0.75  # a gap inside a number is a break only if this wide, x the line's word gaps

# Word gaps for the whole page. Producers (Chrome, LibreOffice) put the text
# layer's spaces on the wrong line or leave some out, so the count per line is
# often wrong, while the count for the page is close. Gaps between words and
# gaps inside words are two separate groups on such pages: the
# page's gaps, widest first, fall by a clear step where the word gaps end. That
# step is looked for near the page's count of spaces; the line's gaps at or
# above it are its word breaks. With no clear step, each line takes its count.
# Gaps are measured in the line's typical glyph advance (its median), which
# scales with the type size even where pdfium reports a font size of 1.
PAGE_GAP_STEP = 1.3  # the widest gap inside words is at least this much narrower than word gaps
SPACE_COUNT_SLACK = 0.25  # the step lies within this share of the page's count of spaces
_GAP_FLOOR = 0.05  # advances; narrower gaps (joined letters, kerning) count as this: no false step


def _advance(items: list[Glyph]) -> float:
    """The line's median glyph advance, the unit of its gaps."""
    widths = sorted(g.right - g.left for g in items)
    return max(widths[len(widths) // 2], 0.01) if widths else 1.0


def _gaps(items: list[Glyph]) -> list[tuple[float, int]]:
    """``(gap, k)`` for the gap after each ``items[k]`` that is not inside a number."""
    return [
        (items[k + 1].ink_left - items[k].ink_right, k)
        for k in range(len(items) - 1)
        if not _in_number(items, k)
    ]


def page_word_gap(lines: list[list[Glyph]], n_spaces: int) -> float | None:
    """The narrowest word gap (in glyph advances) on the page, or None if unclear."""
    widths = sorted(
        (max(gap / _advance(items), _GAP_FLOOR) for items in lines for gap, _ in _gaps(items)),
        reverse=True,
    )
    low = max(1, int((1 - SPACE_COUNT_SLACK) * n_spaces))
    high = min(len(widths) - 1, math.ceil((1 + SPACE_COUNT_SLACK) * n_spaces))
    best, cut = PAGE_GAP_STEP, None
    for c in range(low, high + 1):  # c word gaps: widths[:c]
        step = widths[c - 1] / widths[c]
        if step >= best:
            best, cut = step, c
    return None if cut is None else widths[cut - 1]


def _breaks(items: list[Glyph], n_spaces: int, word_gap: float | None = None) -> set[int]:
    """Indexes ``k`` of the gaps after ``items[k]`` that are word breaks.

    ``word_gap`` (glyph advances), if given, is the page's narrowest word gap:
    every gap that wide is a break, whatever ``n_spaces`` says.
    """
    gaps = [(items[k + 1].ink_left - items[k].ink_right, k) for k in range(len(items) - 1)]
    words = sorted(_gaps(items), reverse=True)
    if word_gap is not None:
        unit = _advance(items)
        chosen = [g for g in words if g[0] / unit >= word_gap]
    else:
        chosen = _word_gaps(words[:n_spaces])
    if chosen:
        # Numbers separated by real spaces ("100 200", "1, 2", "5 - 6"): a gap inside
        # a number as wide as the line's word gaps is a word gap too.
        typical = chosen[len(chosen) // 2][0]
        # Measured between advance boxes: a digit's ink ("1") is narrower than its
        # box, so ink gaps inside a number look wide; digits' boxes touch.
        numbers = [
            g
            for g in gaps
            if _in_number(items, g[1])
            and items[g[1] + 1].left - items[g[1]].right >= NUMBER_GAP * typical
        ]
        if numbers and word_gap is not None:
            chosen = chosen + numbers
        elif numbers:
            chosen = _word_gaps(sorted(words + numbers, reverse=True)[:n_spaces])
    return {k for _, k in chosen}


def rebuild_lines(
    glyphs: tuple[Glyph, ...], spaces: tuple[tuple[float, float], ...]
) -> tuple[list[str], int]:
    """Lines in logical order, top to bottom, and how many were ambiguous.

    ``spaces`` are the ``(x, baseline)`` origins of the text layer's spaces.
    """
    lines, ambiguous = rebuild_lines_detail(glyphs, spaces)
    return lines, len(ambiguous)


def rebuild_lines_detail(
    glyphs: tuple[Glyph, ...], spaces: tuple[tuple[float, float], ...]
) -> tuple[list[str], list[int]]:
    """Like :func:`rebuild_lines`, with the indexes of the ambiguous lines.

    An ambiguous line (a Latin word next to a number) has more than one logical
    reading; it gets the "Latin, then number" one.
    """
    lines = _lines(glyphs)
    if not lines:
        return [], []
    means = [sum(g.baseline for g in line) / len(line) for line in lines]
    # Lines run top to bottom, so their mean baselines decrease: search the negated
    # list (increasing) for the nearest line of each space (n log n, not n x m).
    keys = [-m for m in means]
    extents = [(min(g.left for g in line), max(g.right for g in line)) for line in lines]
    space_counts = [0] * len(lines)
    for x, y in spaces:
        j = bisect.bisect_left(keys, -y)
        nearest = min((k for k in (j - 1, j) if 0 <= k < len(keys)), key=lambda k: abs(keys[k] + y))
        left, right = extents[nearest]
        space_counts[nearest] += left < x < right
    rows = [sorted(line, key=lambda g: (g.left + g.right) / 2) for line in lines]
    word_gap = page_word_gap(rows, sum(space_counts))
    out: list[str] = []
    ambiguous: list[int] = []
    for number, (items, n_spaces) in enumerate(zip(rows, space_counts, strict=True)):
        breaks = _breaks(items, n_spaces, word_gap)
        visual: list[str] = []
        for k, g in enumerate(items):
            rtl = any(is_arabic_letter(c) for c in g.text)
            visual.append(g.text[::-1] if rtl else g.text)
            if k in breaks:
                visual.append(" ")
        result = repair_visual_line("".join(visual), guess=True)
        if repair_visual_line("".join(visual)).outcome == "ambiguous":
            ambiguous.append(number)
        out.append(pair_brackets(result.text))
    return out, ambiguous
