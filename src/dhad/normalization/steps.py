"""Normalization steps: each is a small, pure, idempotent ``str -> str`` function.

Every step also has an *edits* function (in ``EDITS``) that reports, in one
linear pass, which spans of its input it changes; ``explain()`` uses those, so
it costs O(n) like ``normalize()`` (no diffing). Character sets are listed with
their code points; the reasons are in DECISIONS.md (ADR-0011 to ADR-0016) and
docs/normalization.md.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from dhad._unicode.tables import PRESENTATION_FORMS

__all__ = [
    "EDITS",
    "Edit",
    "alef_maqsura_to_yeh",
    "digits_to_ascii",
    "fix_lam_alef_order",
    "map_presentation_forms",
    "separators_to_ascii",
    "strip_bidi_controls",
    "strip_harakat",
    "strip_quranic_pause_marks",
    "strip_quranic_recitation_marks",
    "strip_stray_bidi_controls",
    "strip_tatweel",
    "teh_marbuta_to_heh",
    "unify_alef",
]

Edit = tuple[int, int, str]
"""``(start, end, replacement)``: ``text[start:end]`` of a step's input becomes ``replacement``."""

# --------------------------------------------------------------- bidi controls
LRM, RLM, ALM = "\u200e", "\u200f", "\u061c"  # implicit directional marks
LRE, RLE, LRO, RLO = "\u202a", "\u202b", "\u202d", "\u202e"  # embedding/override initiators
PDF = "\u202c"  # pop directional formatting
LRI, RLI, FSI = "\u2066", "\u2067", "\u2068"  # isolate initiators
PDI = "\u2069"  # pop directional isolate

IMPLICIT_MARKS = frozenset({LRM, RLM, ALM})
EMBEDDING_INITIATORS = frozenset({LRE, RLE, LRO, RLO})
ISOLATE_INITIATORS = frozenset({LRI, RLI, FSI})
BIDI_CONTROLS = IMPLICIT_MARKS | EMBEDDING_INITIATORS | ISOLATE_INITIATORS | {PDF, PDI}

# UAX #9 paragraph separators: exactly the characters of bidi class B.
PARAGRAPH_SEPARATORS = frozenset("\n\r\x1c\x1d\x1e\x85\u2029")

# --------------------------------------------------------------- letters and marks
TATWEEL = "ـ"
# Fathatan, dammatan, kasratan, fatha, damma, kasra, shadda, sukun (U+064B-0652)
# and superscript (dagger) alef U+0670. See ADR-0013 for what is kept.
HARAKAT = frozenset([chr(c) for c in range(0x064B, 0x0653)] + ["\u0670"])
# Quranic (Uthmani) marks attached to letters, approved by the maintainer (ADR-0017).
# Recitation marks: Uthmani sukun, open tanween, small madd letters, silent-letter
# zeros, iqlab meem, small seen/noon. Pause (waqf) marks: U+06D6-06DB, U+06EA-06EC.
# The separate symbols end of ayah U+06DD, rub el hizb U+06DE and sajdah U+06E9
# are not marks and are kept.
QURANIC_RECITATION_MARKS = frozenset(
    chr(c)
    for c in (
        0x06DC, 0x06DF, 0x06E0, 0x06E1, 0x06E2, 0x06E3, 0x06E4, 0x06E5,
        0x06E6, 0x06E7, 0x06E8, 0x06ED, 0x08F0, 0x08F1, 0x08F2, 0x08F3,
    )
)  # fmt: skip
QURANIC_PAUSE_MARKS = frozenset(chr(c) for c in (*range(0x06D6, 0x06DC), 0x06EA, 0x06EB, 0x06EC))

# Maddah above, hamza above, hamza below: removed only by unify_alef, after an alef.
ALEF_COMBINING = frozenset("\u0653\u0654\u0655")

ALEF = "ا"
# An alef or alef variant (alef with hamza above/below, with madda, alef wasla), then
# any harakat and maddah/hamza marks in any order: canonical (NFD) order puts
# harakat before hamza, e.g. alef, fatha, hamza above.
_ALEF_CLUSTER = re.compile("[اأإآٱ][\u064b-\u0652\u0670\u0653-\u0655]*")


# --------------------------------------------------------------- helpers
def _translate_edits(table: Mapping[int, str | None]) -> Callable[[str], list[Edit]]:
    def edits(text: str) -> list[Edit]:
        return [(i, i + 1, table[ord(ch)] or "") for i, ch in enumerate(text) if ord(ch) in table]

    return edits


def _deletions(removed: set[int]) -> list[Edit]:
    return [(i, i + 1, "") for i in sorted(removed)]


# --------------------------------------------------------------- steps
def map_presentation_forms(text: str) -> str:
    """Map Arabic presentation forms (contextual glyph code points) to base letters.

    Uses the pinned table from the UCD. Spacing-mark forms, phrase ligatures such
    as U+FDFA, Quranic stop signs U+FDF0/FDF1 and the rial sign U+FDFC are left
    unchanged (ADR-0012, ADR-0016).
    """
    return text.translate(PRESENTATION_FORMS)


# fix_lam_alef_order (ADR-0024). An alef followed by another alef form and then lam
# never starts a correct Arabic word; PDF producers (seen in Word and macOS Quartz
# output) store the lam-alef ligature alef-first, turning "al-" + hamza-alef into
# that sequence. Only at the start of a word, after an optional one-letter prefix
# (wa, fa, bi, ka), because text layers that lose spaces glue words together. Not
# li-: li- + al- is written lam-lam without the alef (lil-isdar), while the negation
# "la" glued to a word starting with alef + lam (la-ilaha) is correct and must stay.
_ARABIC_WORD_CHAR = "ء-يٮ-ۓەۺ-ۿݐ-ݿࢠ-ࣉﭐ-﷿ﹰ-ﻼ\u064b-\u065f\u0670ـ"
_LAM_ALEF_SWAPPED = re.compile("(?<![" + _ARABIC_WORD_CHAR + "])([وفبك]?)ا([اأإآ])ل")


def _lam_alef_fixed(match: re.Match[str]) -> str:
    return match.group(1) + "ال" + match.group(2)


def fix_lam_alef_order(text: str) -> str:
    """Restore lam-alef ligatures stored alef-first at the start of words.

    For example alef, hamza-below alef, lam (as Word PDFs store "al-isdar") becomes
    alef, lam, hamza-below alef. Not lossy: it restores the intended letters.
    """
    return _LAM_ALEF_SWAPPED.sub(_lam_alef_fixed, text)


def _fix_lam_alef_edits(text: str) -> list[Edit]:
    return [(m.start(), m.end(), _lam_alef_fixed(m)) for m in _LAM_ALEF_SWAPPED.finditer(text)]


_STRIP_BIDI: dict[int, str | None] = {ord(c): None for c in BIDI_CONTROLS}


def strip_bidi_controls(text: str) -> str:
    """Remove all 12 bidi controls: LRM, RLM, ALM, U+202A-202E, U+2066-2069.

    ZWJ (U+200D), ZWNJ (U+200C) and U+FEFF are not bidi controls and are kept.
    """
    return text.translate(_STRIP_BIDI)


def _no_effect_controls(text: str, *, paragraphs: bool) -> set[int]:
    """Indices of bidi controls with no effect, in one linear pass.

    With ``paragraphs=True`` pairing restarts at each paragraph separator, as
    UAX #9 does for plain text. With ``False`` the whole text is one paragraph,
    as when a newline is just whitespace (HTML, Markdown).
    """
    kept: list[int] = []  # indices kept so far, in order
    stack: list[tuple[bool, int]] = []  # open initiators: (is_isolate, position in kept)
    open_isolates = 0
    removed: set[int] = set()
    for i, ch in enumerate(text):
        if paragraphs and ch in PARAGRAPH_SEPARATORS:
            stack.clear()
            open_isolates = 0
        if ch in EMBEDDING_INITIATORS or ch in ISOLATE_INITIATORS:
            is_isolate = ch in ISOLATE_INITIATORS
            open_isolates += is_isolate
            stack.append((is_isolate, len(kept)))
        elif ch == PDF:
            if not stack or stack[-1][0]:  # nothing to close (UAX #9 X7): ignored
                removed.add(i)
                continue
            _, at = stack.pop()
            if at == len(kept) - 1:  # empty embedding: drop the initiator and the PDF
                removed.update((kept.pop(), i))
                continue
        elif ch == PDI and open_isolates:
            # Closes the nearest isolate and, implicitly, embeddings opened inside it.
            while not stack.pop()[0]:
                pass
            open_isolates -= 1
        elif ch in IMPLICIT_MARKS and kept and text[kept[-1]] == ch:
            removed.add(i)  # repeat of the mark just before it
            continue
        kept.append(i)
    return removed


def _stray_indices(text: str) -> set[int]:
    # Remove only what has no effect under both readings of a newline (ADR-0016).
    return _no_effect_controls(text, paragraphs=True) & _no_effect_controls(text, paragraphs=False)


def strip_stray_bidi_controls(text: str) -> str:
    """Remove only bidi controls that provably do not affect display.

    Removed: a PDF with no open embedding to close; an embedding or override
    initiator immediately followed by its PDF; repeats of the same implicit mark
    (LRM LRM -> LRM). A control is removed only if that holds both when newlines
    separate paragraphs (plain text) and when they do not (HTML, Markdown).
    Everything else is kept, including unmatched initiators, unmatched PDIs and
    empty isolates, which can change how text displays.
    """
    removed = _stray_indices(text)
    if not removed:
        return text
    return "".join(ch for i, ch in enumerate(text) if i not in removed)


def strip_tatweel(text: str) -> str:
    """Remove tatweel (kashida) U+0640, a purely visual elongation."""
    return text.replace(TATWEEL, "")


_STRIP_HARAKAT: dict[int, str | None] = {ord(c): None for c in HARAKAT}


def strip_harakat(text: str) -> str:
    """Remove harakat U+064B-0652 and superscript alef U+0670. Lossy.

    Hamza and madda marks (U+0653-0655), other-language marks (U+0656-065F)
    and Quranic annotation marks (U+06D6-06ED) are kept.
    """
    return text.translate(_STRIP_HARAKAT)


_STRIP_RECITATION: dict[int, str | None] = {ord(c): None for c in QURANIC_RECITATION_MARKS}
_STRIP_PAUSE: dict[int, str | None] = {ord(c): None for c in QURANIC_PAUSE_MARKS}


def strip_quranic_recitation_marks(text: str) -> str:
    """Remove Uthmani recitation marks (sukun shape, open tanween, small madd letters, ...). Lossy.

    The 16 code points are listed in ``QURANIC_RECITATION_MARKS`` (ADR-0017).
    """
    return text.translate(_STRIP_RECITATION)


def strip_quranic_pause_marks(text: str) -> str:
    """Remove Quranic pause (waqf) marks U+06D6-06DB and U+06EA-06EC. Lossy."""
    return text.translate(_STRIP_PAUSE)


def _unified(cluster: str) -> str:
    return ALEF + "".join(ch for ch in cluster[1:] if ch not in ALEF_COMBINING)


def unify_alef(text: str) -> str:
    """Map alef variants (أ إ آ ٱ), and alef followed by maddah/hamza marks, to ا. Lossy.

    Harakat after the alef are kept (removing them is ``strip_harakat``'s job), so
    the decomposed spelling alef + fatha + hamza above becomes alef + fatha.
    """
    return _ALEF_CLUSTER.sub(lambda m: _unified(m.group()), text)


def _unify_alef_edits(text: str) -> list[Edit]:
    edits = []
    for m in _ALEF_CLUSTER.finditer(text):
        new = _unified(m.group())
        if new != m.group():
            edits.append((m.start(), m.end(), new))
    return edits


_TEH_MARBUTA: dict[int, str | None] = {0x0629: "ه"}


def teh_marbuta_to_heh(text: str) -> str:
    """Map teh marbuta ة to heh ه. Lossy; off in every built-in profile."""
    return text.translate(_TEH_MARBUTA)


_ALEF_MAQSURA: dict[int, str | None] = {0x0649: "ي"}


def alef_maqsura_to_yeh(text: str) -> str:
    """Map alef maqsura ى to yeh ي. Lossy; off in every built-in profile."""
    return text.translate(_ALEF_MAQSURA)


_ARABIC_DIGITS: dict[int, str | None] = {0x0660 + i: str(i) for i in range(10)}
_ARABIC_DIGITS.update({0x06F0 + i: str(i) for i in range(10)})


def digits_to_ascii(text: str) -> str:
    """Map Arabic-Indic (U+0660-0669) and Extended Arabic-Indic (U+06F0-06F9) digits to 0-9.

    Separators such as the Arabic decimal separator U+066B are left unchanged.
    """
    return text.translate(_ARABIC_DIGITS)


# separators_to_ascii: the Arabic number separators and percent sign, so that
# "15.5%" and "2,000" in a query match "١٥٫٥٪" and "٢٬٠٠٠" in a document.
_ARABIC_SEPARATORS: dict[int, str | None] = {0x066B: ".", 0x066C: ",", 0x066A: "%"}


def separators_to_ascii(text: str) -> str:
    """Map the Arabic decimal separator U+066B to ".", the thousands separator U+066C
    to "," and the Arabic percent sign U+066A to "%".

    The Arabic comma, semicolon and question mark are words' punctuation, not
    number separators, and are left unchanged.
    """
    return text.translate(_ARABIC_SEPARATORS)


_PRESENTATION_FORMS: dict[int, str | None] = dict(PRESENTATION_FORMS)

# Step name -> function reporting the edits that step makes to its input.
EDITS: dict[str, Callable[[str], list[Edit]]] = {
    "map_presentation_forms": _translate_edits(_PRESENTATION_FORMS),
    "fix_lam_alef_order": _fix_lam_alef_edits,
    "strip_tatweel": _translate_edits({ord(TATWEEL): None}),
    "strip_harakat": _translate_edits(_STRIP_HARAKAT),
    "strip_quranic_recitation_marks": _translate_edits(_STRIP_RECITATION),
    "strip_quranic_pause_marks": _translate_edits(_STRIP_PAUSE),
    "strip_bidi_controls": _translate_edits(_STRIP_BIDI),
    "strip_stray_bidi_controls": lambda text: _deletions(_stray_indices(text)),
    "unify_alef": _unify_alef_edits,
    "teh_marbuta_to_heh": _translate_edits(_TEH_MARBUTA),
    "alef_maqsura_to_yeh": _translate_edits(_ALEF_MAQSURA),
    "digits_to_ascii": _translate_edits(_ARABIC_DIGITS),
    "separators_to_ascii": _translate_edits(_ARABIC_SEPARATORS),
}
