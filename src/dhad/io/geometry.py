"""Rebuild lines of text from glyph positions (used when the text layer is jumbled).

1. Glyphs are grouped into lines by baseline. Naskh and other Arabic fonts raise
   some glyphs for cursive joining, so a line is a run of baselines separated by
   less than ``LINE_GAP`` x the font size from the next one.
2. Within a line, glyphs are put in left-to-right (display) order.
3. Word boundaries: the line's space characters say how many there are, but not
   reliably where (seen in Chrome output), so the largest gaps between the ink
   of neighbouring glyphs are taken, as many as there are spaces.
4. The display-order line is turned into logical order with the order repair
   (``repair_visual_line``); ambiguous lines use the "Latin, then number"
   reading and are counted.

Marks and ligature parts that share their base glyph's box stay attached to it
in the order the extractor gave them (logical), and are reversed with it.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

from dhad.order.detect import is_arabic_letter
from dhad.order.repair import repair_visual_line

__all__ = ["Glyph", "rebuild_lines"]

LINE_GAP = 0.6  # times the font size; larger vertical gaps start a new line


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


def rebuild_lines(glyphs: tuple[Glyph, ...], spaces: tuple[float, ...]) -> tuple[list[str], int]:
    """Lines in logical order, top to bottom, and how many were ambiguous."""
    lines = _lines(glyphs)
    if not lines:
        return [], 0
    means = [sum(g.baseline for g in line) / len(line) for line in lines]
    # Lines run top to bottom, so their mean baselines decrease: search the negated
    # list (increasing) for the nearest line of each space (n log n, not n x m).
    keys = [-m for m in means]
    space_counts = [0] * len(lines)
    for y in spaces:
        j = bisect.bisect_left(keys, -y)
        nearest = min((k for k in (j - 1, j) if 0 <= k < len(keys)), key=lambda k: abs(keys[k] + y))
        space_counts[nearest] += 1
    out: list[str] = []
    ambiguous = 0
    for line, n_spaces in zip(lines, space_counts, strict=True):
        items = sorted(line, key=lambda g: (g.left + g.right) / 2)
        gaps = sorted(
            ((items[k + 1].ink_left - items[k].ink_right, k) for k in range(len(items) - 1)),
            reverse=True,
        )
        breaks = {k for _, k in gaps[:n_spaces]}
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
