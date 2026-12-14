"""Repairs for the three kinds of reversed Arabic, line by line.

Lines without Arabic letters are never changed.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from typing import Literal

from dhad._unicode.bidi_tables import BIDI_MIRRORING
from dhad.order import bidi
from dhad.order.detect import is_arabic_letter

__all__ = [
    "LineRepair",
    "repair_visual_line",
    "reverse_letters_line",
    "reverse_words_line",
    "unvisual_line",
]


def _has_arabic(line: str) -> bool:
    return any(is_arabic_letter(c) for c in line)


def _rebuild(units: list[str]) -> str:
    return "".join(reversed(units))


def _candidate_from_visual_runs(line: str) -> str:
    """Keep the left-to-right runs found in the visual line, reverse everything else."""
    result = bidi.resolve(line, "rtl")
    units: list[str] = []
    i = 0
    while i < len(line):
        level = result.levels[i]
        if level is not None and level >= 2:
            j = i
            while j < len(line) and (result.levels[j] is None or (result.levels[j] or 0) >= 2):
                j += 1
            units.append(line[i:j])
            i = j
            continue
        ch = line[i]
        if level is not None and level % 2 and ord(ch) in BIDI_MIRRORING:
            ch = chr(BIDI_MIRRORING[ord(ch)])
        units.append(ch)
        i += 1
    return _rebuild(units)


def _candidate_from_logical_runs(line: str) -> str:
    """Reverse the whole line, then restore left-to-right runs found in that guess."""
    guess = line[::-1]
    result = bidi.resolve(guess, "rtl")
    chars = list(guess)
    i = 0
    while i < len(chars):
        level = result.levels[i]
        if level is not None and level >= 2:
            j = i
            while j < len(chars) and (result.levels[j] is None or (result.levels[j] or 0) >= 2):
                j += 1
            chars[i:j] = chars[i:j][::-1]
            i = j
            continue
        if level is not None and level % 2 and ord(chars[i]) in BIDI_MIRRORING:
            chars[i] = chr(BIDI_MIRRORING[ord(chars[i])])
        i += 1
    return "".join(chars)


def unvisual_line(line: str) -> tuple[str, bool]:
    """Recover logical order from a line in visual order (right-to-left paragraph).

    The inverse of the bidi algorithm is not unique, so two candidates are built
    and combined until the result renders back to exactly ``line``. Returns
    ``(repaired, True)`` when that succeeds and ``(line, False)`` (the input,
    unchanged) when it does not: an unverified repair is never returned.

    Raises:
        OrderRepairError: the line contains explicit bidi embedding or isolate
            characters.
    """
    status = repair_visual_line(line)
    return status.text, status.outcome == "repaired"


@dataclass(frozen=True, slots=True)
class LineRepair:
    """Result of repairing one visual line."""

    text: str  # the repaired line, or the input line when not "repaired"
    outcome: Literal["repaired", "unverified", "ambiguous"]


def repair_visual_line(line: str, *, guess: bool = False) -> LineRepair:
    """Like ``unvisual_line``, but tells unverifiable and ambiguous lines apart.

    A line is ambiguous when a token with Latin letters sits next to a token with
    digits with no Arabic letter between them (``AI 2026``, ``3.5 RAG``,
    ``OCR +966``): several logical orders render to the same visual line. Such a
    line is kept unchanged unless the Latin token is a known unit (``20 MB``,
    read number first) or ``guess`` is true (then the reading that keeps
    left-to-right runs together, "Latin then number", is used).
    """
    if not _has_arabic(line):
        return LineRepair(line, "repaired")
    ambiguous = _has_ambiguous_neighbours(line)
    if ambiguous == "other" and not guess:
        return LineRepair(line, "ambiguous")  # kept anyway: no need to search
    first = _candidate_from_visual_runs(line)
    second = _candidate_from_logical_runs(line)
    from_first = _search(first, second, line)
    readings = {r for r in (from_first, _search(second, first, line)) if r}
    if not readings:
        return LineRepair(line, "unverified")
    if not ambiguous and len(readings) == 1:
        return LineRepair(readings.pop(), "repaired")
    if ambiguous == "units":
        unit_first = {_prefer_number_then_unit(r, line) for r in readings}
        if len(unit_first) == 1:
            return LineRepair(unit_first.pop(), "repaired")
    if guess:
        chosen = from_first if from_first is not None else sorted(readings)[0]
        return LineRepair(_prefer_number_then_unit(chosen, line), "repaired")
    return LineRepair(line, "ambiguous")


_DIGITS = frozenset(
    "0123456789"
    + "".join(map(chr, range(0x0660, 0x066A)))
    + "".join(map(chr, range(0x06F0, 0x06FA)))
)


def _has_ambiguous_neighbours(line: str) -> Literal["", "units", "other"]:
    """Whether a Latin token and a digit token are neighbours with no Arabic letter between.

    Returns "units" if every such pair involves a known unit, "other" if any does
    not, and "" if there is none.
    """
    found: Literal["", "units", "other"] = ""
    for start, end in _segments(line):
        tokens = line[start:end].split()
        # A unit with a number on each side ("20 MB 12:30") could belong to either.
        for before, unit, after in zip(tokens, tokens[1:], tokens[2:], strict=False):
            if unit in UNITS and _NUMBER.fullmatch(before) and _NUMBER.fullmatch(after):
                return "other"
        for a, b in itertools.pairwise(tokens):
            if not (_is_ltr(a) and _is_ltr(b)):
                continue
            # Plain words next to plain words, and numbers next to numbers, form one
            # unambiguous run; every other pair of left-to-right tokens does not.
            if (
                _PLAIN_WORD.fullmatch(a.strip(_TRAIL)) and _PLAIN_WORD.fullmatch(b.strip(_TRAIL))
            ) or (_NUMBER.fullmatch(a) and _NUMBER.fullmatch(b)):
                continue
            pair = {a, b}
            units = {t for t in pair if t in UNITS}
            if units and len(units) == 1 and any(_NUMBER.fullmatch(t) for t in pair - units):
                found = found or "units"
                continue
            return "other"
    return found


_PLAIN_WORD = re.compile("[A-Za-z]+")
_TRAIL = ".,:;!?" + "".join(map(chr, (0x060C, 0x061B, 0x061F)))  # trailing punctuation
_NUMBER = re.compile("[0-9" + "".join(map(chr, range(0x0660, 0x066A))) + "]+([.,:/][0-9]+)*")


def _is_ltr(token: str) -> bool:
    """Whether a token has left-to-right content: Latin letters or digits."""
    return any((c.isascii() and c.isalpha()) or c in _DIGITS for c in token)


def _search(start: str, other: str, line: str) -> str | None:
    """Switch stretches of ``start`` to ``other`` until the rendering equals ``line``.

    Both candidates put every Arabic letter in the same place; they differ only
    in the stretches between Arabic letters (numbers, Latin, punctuation).
    Stretches are tried first, then their space-separated pieces. The number of
    trial renderings is capped (long lines). Returns None if no exact match.
    """
    chars = list(start)
    best = _mismatch(chars, line)
    trials = 0
    for segments in (_segments(start), _pieces(start)):
        improved = True
        while best and improved and trials < MAX_TRIALS:
            improved = False
            for begin, end in segments:
                if trials >= MAX_TRIALS:
                    break
                if chars[begin:end] == list(other[begin:end]):
                    continue
                trial = chars[:begin] + list(other[begin:end]) + chars[end:]
                trials += 1
                score = _mismatch(trial, line)
                if score < best:
                    chars, best, improved = trial, score, True
    return None if best else "".join(chars)


# Trial renderings per line before giving up (each costs one pass over the line).
MAX_TRIALS = 64

# Units written after a number ("20 MB"). "20 MB" and "MB 20" look the same in
# visual order; for these units the number-first reading is chosen.
UNITS = frozenset(
    [
        "B",
        "KB",
        "MB",
        "GB",
        "TB",
        "PB",
        "kB",
        "Kbps",
        "Mbps",
        "Gbps",
        "Hz",
        "kHz",
        "MHz",
        "GHz",
        "mg",
        "g",
        "kg",
        "t",
        "mm",
        "cm",
        "m",
        "km",
        "ms",
        "s",
        "min",
        "h",
        "px",
        "pt",
        "dpi",
        "mAh",
        "W",
        "kW",
        "MW",
        "V",
        "A",
        "mL",
        "L",
        "USD",
        "EUR",
        "GBP",
        "SAR",
        "AED",
        "KWD",
        "QAR",
        "BHD",
        "OMR",
        "EGP",
        "JOD",
    ]
)
_UNIT_FIRST = re.compile(r"(?<![\w.])([A-Za-z]+) (\d+(?:[.,]\d+)*)(?![\w.])")


def _prefer_number_then_unit(candidate: str, visual: str) -> str:
    """Swap "MB 20" to "20 MB" when the unit is known and the rendering still matches."""

    def swap(match: re.Match[str]) -> str:
        unit, number = match.group(1), match.group(2)
        return f"{number} {unit}" if unit in UNITS else match.group(0)

    swapped = _UNIT_FIRST.sub(swap, candidate)
    if swapped != candidate and bidi.to_visual(swapped, "rtl") == visual:
        return swapped
    return candidate


def _pieces(text: str) -> list[tuple[int, int]]:
    """Space-separated pieces of the stretches between Arabic letters."""
    spans: list[tuple[int, int]] = []
    for start, end in _segments(text):
        i = start
        while i < end:
            if text[i] == " ":
                i += 1
                continue
            j = i
            while j < end and text[j] != " ":
                j += 1
            spans.append((i, j))
            i = j
    return spans


def _segments(text: str) -> list[tuple[int, int]]:
    """Maximal stretches of characters that are not Arabic letters."""
    spans: list[tuple[int, int]] = []
    start: int | None = None
    for i, ch in enumerate(text):
        if is_arabic_letter(ch):
            if start is not None:
                spans.append((start, i))
                start = None
        elif start is None:
            start = i
    if start is not None:
        spans.append((start, len(text)))
    return spans


def _mismatch(chars: list[str], visual: str) -> int:
    rendered = bidi.to_visual("".join(chars), "rtl")
    return sum(a != b for a, b in zip(rendered, visual, strict=True))


def reverse_letters_line(line: str) -> str:
    """Reverse the code points of each run of Arabic letters and marks; keep word order."""
    out: list[str] = []
    run: list[str] = []
    for ch in line:
        if is_arabic_letter(ch) or (run and _is_mark(ch)):
            run.append(ch)
            continue
        out.extend(reversed(run))
        run = []
        out.append(ch)
    out.extend(reversed(run))
    return "".join(out)


def _is_mark(ch: str) -> bool:
    return bidi.bidi_class(ch) == "NSM" or ch == "ـ"


def reverse_words_line(line: str) -> str:
    """Reverse the order of space-separated tokens; keep each token as it is.

    Consecutive tokens without Arabic letters (Latin words, numbers) are kept
    together in their own order, because they are displayed left to right.
    """
    if not _has_arabic(line):
        return line
    groups: list[list[str]] = []
    for token in line.split(" "):
        latin = not _has_arabic(token)
        if latin and groups and not _has_arabic(" ".join(groups[-1])):
            groups[-1].append(token)
        else:
            groups.append([token])
    return " ".join(" ".join(group) for group in reversed(groups))
