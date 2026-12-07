"""Normalization steps: each is a small, pure, idempotent ``str -> str`` function.

Character sets are listed explicitly with their code points. The rationale for
each set is in DECISIONS.md (ADR-0011 to ADR-0013) and docs/normalization.md.
"""

from __future__ import annotations

import re

from dhad._unicode.tables import PRESENTATION_FORMS

__all__ = [
    "alef_maqsura_to_yeh",
    "digits_to_ascii",
    "map_presentation_forms",
    "strip_bidi_controls",
    "strip_harakat",
    "strip_stray_bidi_controls",
    "strip_tatweel",
    "teh_marbuta_to_heh",
    "unify_alef",
]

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

# UAX #9 paragraph separators (bidi class B): pairing of controls resets at each.
_PARAGRAPH_SPLIT = re.compile("([\n\r\x1c\x1d\x1e\x85\u2029])")
_REPEATED_MARK = re.compile("([\u200e\u200f\u061c])\\1+")

_STRIP_BIDI = {ord(c): None for c in BIDI_CONTROLS}

# --------------------------------------------------------------- letters and marks
TATWEEL = "ـ"
# Fathatan, dammatan, kasratan, fatha, damma, kasra, shadda, sukun (U+064B-0652)
# and superscript (dagger) alef U+0670. See ADR-0013 for what i"\u0670"ept.
HARAKAT = frozenset([chr(c) for c in range(0x064B, 0x0653)] + ["\u0670"])
_STRIP_HARAKAT = {ord(c): None for c in HARAKAT}

ALEF = "ا"
# أ إ آ ٱ: alef with hamza above, hamza below, madda above; alef wasla.
_ALEF_VARIANTS = {ord(c): ALEF for c in "أإآٱ"}
# Decomposed spellings: alef follo"ا[\u0653\u0654\u0655]+"ddah above / hamza above / hamza below.
_ALEF_WITH_COMBINING = re.compile("ا[\u0653\u0654\u0655]+")

_ARABIC_DIGITS = {0x0660 + i: str(i) for i in range(10)} | {0x06F0 + i: str(i) for i in range(10)}


def map_presentation_forms(text: str) -> str:
    """Map Arabic presentation forms (contextual glyph code points) to base letters.

    Uses the pinned table from the UCD (714 code points). Spacing-mark forms,
    phrase ligatures such as U+FDFA and the rial sign U+FDFC are left unchanged.
    """
    return text.translate(PRESENTATION_FORMS)


def strip_bidi_controls(text: str) -> str:
    """Remove all 12 bidi controls: LRM, RLM, ALM, U+202A-202E, U+2066-2069.

    ZWJ (U+200D), ZWNJ (U+200C) and U+FEFF are not bidi controls and are kept.
    """
    return text.translate(_STRIP_BIDI)


def _stray_indices(paragraph: str) -> set[int]:
    """Indices of controls that have no effect under UAX #9 (see ADR-0011)."""
    remove: set[int] = set()
    stack: list[tuple[bool, int]] = []  # (is_isolate, index) of open initiators
    for i, ch in enumerate(paragraph):
        if ch in EMBEDDING_INITIATORS:
            stack.append((False, i))
        elif ch in ISOLATE_INITIATORS:
            stack.append((True, i))
        elif ch == PDF:
            if stack and not stack[-1][0]:
                _, opener = stack.pop()
                if opener == i - 1:  # empty embedding: initiator immediately closed
                    remove.update((opener, i))
            else:  # no embedding to close (X7): the PDF is ignored
                remove.add(i)
        elif ch == PDI and any(is_isolate for is_isolate, _ in stack):
            # Closes the nearest isolate and, implicitly, embeddings opened inside it.
            while stack:
                is_isolate, _ = stack.pop()
                if is_isolate:
                    break
    return remove


def _strip_stray_once(text: str) -> str:
    parts = _PARAGRAPH_SPLIT.split(text)
    out = []
    for part in parts:
        drop = _stray_indices(part)
        out.append("".join(ch for i, ch in enumerate(part) if i not in drop) if drop else part)
    return _REPEATED_MARK.sub(r"\1", "".join(out))


def strip_stray_bidi_controls(text: str) -> str:
    """Remove only bidi controls that provably do not affect display.

    Removed: a PDF with no open embedding to close; an embedding or override
    initiator immediately followed by its PDF; repeats of the same implicit mark
    (LRM LRM -> LRM). Everything else is kept, including unmatched initiators,
    unmatched PDIs and empty isolates, which can change how text displays.
    """
    while True:
        result = _strip_stray_once(text)
        if result == text:
            return result
        text = result


def strip_tatweel(text: str) -> str:
    """Remove tatweel (kashida) U+0640, a purely visual elongation."""
    return text.replace(TATWEEL, "")


def strip_harakat(text: str) -> str:
    """Remove harakat U+064B-0652 and superscript alef U+0670. Lossy.

    Hamza and madda marks (U+0653-0655), other-language marks (U+0656-065F)
    and Quranic annotation marks (U+06D6-06ED) are kept.
    """
    return text.translate(_STRIP_HARAKAT)


def unify_alef(text: str) -> str:
    """Map أ إ آ ٱ (and their decomposed spellings) to bare alef ا. Lossy."""
    return _ALEF_WITH_COMBINING.sub(ALEF, text.translate(_ALEF_VARIANTS))


def teh_marbuta_to_heh(text: str) -> str:
    """Map teh marbuta ة to heh ه. Lossy; off in every built-in profile."""
    return text.replace("ة", "ه")


def alef_maqsura_to_yeh(text: str) -> str:
    """Map alef maqsura ى to yeh ي. Lossy; off in every built-in profile."""
    return text.replace("ى", "ي")


def digits_to_ascii(text: str) -> str:
    """Map Arabic-Indic (U+0660-0669) and Extended Arabic-Indic (U+06F0-06F9) digits to 0-9.

    Separators such as the Arabic decimal separator U+066B are left unchanged.
    """
    return text.translate(_ARABIC_DIGITS)
