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
from dataclasses import dataclass

from dhad.order.detect import is_arabic_letter
from dhad.order.repair import repair_visual_line

__all__ = ["Glyph", "has_columns", "rebuild_lines"]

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
    """Whether most long lines have a gutter: side-by-side columns (or a wide table).

    Rebuilding such a page by baseline would join the columns line by line.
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
    return long_lines > 0 and gutters * 2 > long_lines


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


def rebuild_lines(
    glyphs: tuple[Glyph, ...], spaces: tuple[tuple[float, float], ...]
) -> tuple[list[str], int]:
    """Lines in logical order, top to bottom, and how many were ambiguous.

    ``spaces`` are the ``(x, baseline)`` origins of the text layer's spaces.
    """
    lines = _lines(glyphs)
    if not lines:
        return [], 0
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
    out: list[str] = []
    ambiguous = 0
    for line, n_spaces in zip(lines, space_counts, strict=True):
        items = sorted(line, key=lambda g: (g.left + g.right) / 2)
        gaps = sorted(
            (
                (items[k + 1].ink_left - items[k].ink_right, k)
                for k in range(len(items) - 1)
                if not _in_number(items, k)
            ),
            reverse=True,
        )
        breaks = {k for _, k in _word_gaps(gaps[:n_spaces])}
        visual: list[str] = []
        for k, g in enumerate(items):
            rtl = any(is_arabic_letter(c) for c in g.text)
            visual.append(g.text[::-1] if rtl else g.text)
            if k in breaks:
                visual.append(" ")
        result = repair_visual_line("".join(visual), guess=True)
        safe = repair_visual_line("".join(visual))
        ambiguous += safe.outcome == "ambiguous"
        out.append(result.text)
    return out, ambiguous
