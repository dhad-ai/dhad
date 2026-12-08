"""Unicode Bidirectional Algorithm (UAX #9) for text without explicit formatting.

Implements, for a single paragraph: P2-P3 (paragraph direction), X9 (removal
of BN characters), X10 (one isolating run sequence), W1-W7, N0 (paired
brackets), N1-N2, I1-I2, L1 and L2 (reordering), plus L4 mirroring in
``to_visual``. Explicit embedding, override and isolate characters
(U+202A-202E, U+2066-2069) are NOT supported: they are rejected, because dhad
uses this module on text from PDFs and other extractors, which do not contain
them after ``strip_bidi_controls``.

Checked against every line of the official BidiCharacterTest.txt (UCD 18.0.0)
that has no explicit formatting characters (tests/test_bidi_conformance.py).
Written from the specification (https://www.unicode.org/reports/tr9/).
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from typing import Literal

from dhad._unicode.bidi_tables import BIDI_BRACKETS, BIDI_CLASS_RANGES, BIDI_MIRRORING
from dhad.errors import OrderRepairError

__all__ = ["BidiResult", "Direction", "bidi_class", "resolve", "to_visual"]

Direction = Literal["ltr", "rtl", "auto"]

_STARTS = [start for start, _ in BIDI_CLASS_RANGES]
_EXPLICIT = frozenset({"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"})
_NEUTRAL = frozenset({"B", "S", "WS", "ON"})  # NI in UAX #9 (no isolates here)
_MAX_BRACKET_DEPTH = 63  # BD16
# BD16 compares brackets under canonical equivalence: U+2329/232A ~ U+3008/3009.
_CANONICAL_BRACKET = {0x2329: 0x3008, 0x232A: 0x3009}


def bidi_class(ch: str) -> str:
    """Bidi_Class of a character (UCD 18.0.0)."""
    return BIDI_CLASS_RANGES[bisect.bisect_right(_STARTS, ord(ch)) - 1][1]


@dataclass(frozen=True, slots=True)
class BidiResult:
    """Resolved embedding levels of one paragraph (one line)."""

    text: str
    paragraph_level: int
    levels: tuple[int | None, ...]  # None for characters removed by X9 (class BN)

    def visual_order(self, *, keep_removed: bool = False) -> list[int]:
        """Indices in display order (rule L2).

        Removed (BN) characters are left out, as in the conformance tests, unless
        ``keep_removed`` is true; then each takes the level of the character before
        it (UAX #9, section 5.2), or the paragraph level at the start.
        """
        levels: list[int] = []
        indices: list[int] = []
        previous = self.paragraph_level
        for i, level in enumerate(self.levels):
            if level is None:
                if not keep_removed:
                    continue
                level = previous
            levels.append(level)
            indices.append(i)
            previous = level
        if not levels:
            return []
        lowest_odd = min(lv for lv in levels if lv % 2) if any(lv % 2 for lv in levels) else None
        if lowest_odd is None:
            return indices
        for level in range(max(levels), lowest_odd - 1, -1):
            i = 0
            while i < len(levels):
                if levels[i] >= level:
                    j = i
                    while j < len(levels) and levels[j] >= level:
                        j += 1
                    indices[i:j] = indices[i:j][::-1]
                    levels[i:j] = levels[i:j][::-1]
                    i = j
                else:
                    i += 1
        return indices


def _paragraph_level(classes: list[str], direction: Direction) -> int:
    if direction == "ltr":
        return 0
    if direction == "rtl":
        return 1
    for cls in classes:  # P2-P3: first strong character
        if cls == "L":
            return 0
        if cls in ("R", "AL"):
            return 1
    return 0


def _bracket_pairs(text: str, seq: list[int], types: list[str]) -> list[tuple[int, int]]:
    """BD16: paired brackets, as positions in ``seq``, sorted by opening position."""
    stack: list[tuple[int, int]] = []  # (expected closing bracket, position)
    pairs: list[tuple[int, int]] = []
    for pos, idx in enumerate(seq):
        if types[pos] != "ON":
            continue
        cp = _CANONICAL_BRACKET.get(ord(text[idx]), ord(text[idx]))
        bracket = BIDI_BRACKETS.get(cp) or BIDI_BRACKETS.get(ord(text[idx]))
        if bracket is None:
            continue
        pair, kind = bracket
        if kind == "o":
            if len(stack) == _MAX_BRACKET_DEPTH:
                break
            stack.append((_CANONICAL_BRACKET.get(pair, pair), pos))
        else:
            for depth in range(len(stack) - 1, -1, -1):
                if stack[depth][0] == cp:
                    pairs.append((stack[depth][1], pos))
                    del stack[depth:]
                    break
    return sorted(pairs)


def _strong(cls: str) -> str | None:
    """Strong direction for N0/N1: EN and AN count as R."""
    if cls == "L":
        return "L"
    if cls in ("R", "AL", "EN", "AN"):
        return "R"
    return None


def resolve(text: str, direction: Direction = "auto") -> BidiResult:
    """Resolve embedding levels for ``text`` as one paragraph.

    Raises:
        OrderRepairError: the text contains explicit embedding, override or
            isolate characters, which this implementation does not support.
    """
    original = [bidi_class(ch) for ch in text]
    if any(cls in _EXPLICIT for cls in original):
        raise OrderRepairError(
            "explicit bidi embedding/isolate characters are not supported; "
            "remove them first (dhad.normalize(text, 'quran-safe') does)"
        )
    para = _paragraph_level(original, direction)
    seq = [i for i, cls in enumerate(original) if cls != "BN"]  # X9
    types = [original[i] for i in seq]
    sos = "R" if para % 2 else "L"  # X10: sos and eos for the single run sequence
    n = len(types)

    # W1: NSM takes the type of the previous character (sos at the start).
    for k in range(n):
        if types[k] == "NSM":
            types[k] = types[k - 1] if k else sos
    # W2: EN after AL (searching back to the first strong type) becomes AN.
    last_strong = sos
    for k in range(n):
        if types[k] in ("L", "R", "AL"):
            last_strong = types[k]
        elif types[k] == "EN" and last_strong == "AL":
            types[k] = "AN"
    # W3: AL becomes R.
    types = ["R" if t == "AL" else t for t in types]
    # W4: a single ES between EN and EN, or a single CS between two numbers of the same type.
    for k in range(1, n - 1):
        before, after = types[k - 1], types[k + 1]
        if types[k] == "ES" and before == after == "EN":
            types[k] = "EN"
        elif types[k] == "CS" and before == after and before in ("EN", "AN"):
            types[k] = before
    # W5: a sequence of ET next to EN becomes EN.
    k = 0
    while k < n:
        if types[k] == "ET":
            end = k
            while end < n and types[end] == "ET":
                end += 1
            if (k > 0 and types[k - 1] == "EN") or (end < n and types[end] == "EN"):
                types[k:end] = ["EN"] * (end - k)
            k = end
        else:
            k += 1
    # W6: remaining separators and terminators become ON.
    types = ["ON" if t in ("ES", "ET", "CS") else t for t in types]
    # W7: EN after L (searching back to the first strong type) becomes L.
    last_strong = sos
    for k in range(n):
        if types[k] in ("L", "R"):
            last_strong = types[k]
        elif types[k] == "EN" and last_strong == "L":
            types[k] = "L"

    embedding = "R" if para % 2 else "L"
    # N0: paired brackets. Pairs are handled in order of their opening bracket, so
    # an earlier pair is either outside a later one or entirely to its left: N0
    # never changes a type inside a pair before that pair is handled. The strong
    # types inside each pair can therefore come from prefix counts (linear time).
    count_l, count_r = [0], [0]
    for t in types:
        strong = _strong(t)
        count_l.append(count_l[-1] + (strong == "L"))
        count_r.append(count_r[-1] + (strong == "R"))
    for open_pos, close_pos in _bracket_pairs(text, seq, types):
        inside = set()
        if count_l[close_pos] - count_l[open_pos + 1]:
            inside.add("L")
        if count_r[close_pos] - count_r[open_pos + 1]:
            inside.add("R")
        if embedding in inside:
            new = embedding
        elif inside:
            context = sos
            for k in range(open_pos - 1, -1, -1):
                found = _strong(types[k])
                if found:
                    context = found
                    break
            # N0 c: only the opposite direction inside. c.1: context also opposite ->
            # opposite; c.2: otherwise the embedding direction. Either way: the context.
            new = context
        else:
            continue
        for pos in (open_pos, close_pos):
            types[pos] = new
            k = pos + 1  # NSMs (by original type) right after the bracket follow it
            while k < n and original[seq[k]] == "NSM":
                types[k] = new
                k += 1
    # N1/N2: neutrals between two strong types of the same direction take it;
    # otherwise the embedding direction.
    k = 0
    while k < n:
        if types[k] in _NEUTRAL:
            end = k
            while end < n and types[end] in _NEUTRAL:
                end += 1
            # After W1-W7 every non-neutral type is L, R, EN or AN, so _strong is set.
            before = (_strong(types[k - 1]) or embedding) if k > 0 else sos
            after = (_strong(types[end]) or embedding) if end < n else sos
            fill = before if before == after else embedding
            types[k:end] = [fill] * (end - k)
            k = end
        else:
            k += 1

    # I1/I2: implicit levels.
    levels: list[int | None] = [None] * len(text)
    for pos, idx in enumerate(seq):
        t = types[pos]
        if para % 2 == 0:
            levels[idx] = para + (1 if t == "R" else 2 if t in ("AN", "EN") else 0)
        else:
            levels[idx] = para + (1 if t in ("L", "EN", "AN") else 0)

    # L1: separators, and whitespace before them or at the end of the line, go
    # back to the paragraph level. BN characters are transparent here.
    trailing = True
    for idx in range(len(text) - 1, -1, -1):
        cls = original[idx]
        if cls in ("S", "B"):
            levels[idx] = para
            trailing = True
        elif cls == "WS" and trailing:
            levels[idx] = para
        elif cls != "BN":
            trailing = False
    return BidiResult(text, para, tuple(levels))


def to_visual(text: str, direction: Direction = "rtl") -> str:
    """Render one line in display order, as a PDF stores it (rules L2 and L4).

    Characters at right-to-left levels that have a mirrored glyph (brackets,
    guillemets, ...) are replaced by it, as their glyphs are drawn mirrored.
    BN characters (e.g. ZWNJ) are kept next to the character before them.
    """
    result = resolve(text, direction)
    out = []
    for idx in result.visual_order(keep_removed=True):
        ch = text[idx]
        level = result.levels[idx]
        if level is not None and level % 2 and ord(ch) in BIDI_MIRRORING:
            ch = chr(BIDI_MIRRORING[ord(ch)])
        out.append(ch)
    return "".join(out)
