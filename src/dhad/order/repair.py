"""Repairs for the three kinds of reversed Arabic, line by line.

Lines without Arabic letters are never changed.
"""

from __future__ import annotations

from dhad._unicode.bidi_tables import BIDI_MIRRORING
from dhad.order import bidi
from dhad.order.detect import is_arabic_letter

__all__ = ["reverse_letters_line", "reverse_words_line", "unvisual_line"]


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
    and the first one that renders back to exactly ``line`` is returned with
    ``True``. If neither does, the first candidate is returned with ``False``.

    Raises:
        OrderRepairError: the line contains explicit bidi embedding or isolate
            characters.
    """
    if not _has_arabic(line):
        return line, True
    first = _candidate_from_visual_runs(line)
    second = _candidate_from_logical_runs(line)
    # Both candidates put every Arabic letter in the same place; they differ only
    # in the stretches between Arabic letters (numbers, Latin, punctuation). Start
    # from the first candidate and switch single stretches to the second one while
    # that brings the rendering closer to the input line.
    chars = list(first)
    segments = _segments(first)
    best = _mismatch(chars, line)
    improved = True
    while best and improved:
        improved = False
        for start, end in segments:
            if chars[start:end] == list(second[start:end]):
                continue
            trial = chars[:start] + list(second[start:end]) + chars[end:]
            score = _mismatch(trial, line)
            if score < best:
                chars, best, improved = trial, score, True
    return "".join(chars), best == 0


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
