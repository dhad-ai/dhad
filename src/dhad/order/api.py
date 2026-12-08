"""fix_order() and diagnose_order()."""

from __future__ import annotations

import warnings
from typing import Literal, get_args

from dhad.errors import OrderRepairWarning
from dhad.order.detect import Kind, OrderDiagnosis, diagnose
from dhad.order.repair import repair_visual_line, reverse_letters_line, reverse_words_line

__all__ = ["DEFAULT_MIN_CONFIDENCE", "diagnose_order", "fix_order"]

DEFAULT_MIN_CONFIDENCE = 0.8
_REPAIRABLE = ("reversed_line", "reversed_words", "reversed_letters")
# The characters str.splitlines() treats as line boundaries.
_LINE_BREAKS = "".join(map(chr, (0x0A, 0x0B, 0x0C, 0x0D, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)))


def diagnose_order(text: str) -> OrderDiagnosis:
    """Report whether ``text`` is in logical or reversed order, how sure, and why.

    Never changes the text. ``kind`` is one of ``"logical"``, ``"reversed_line"``
    (visual order, as naive PDF extraction produces), ``"reversed_words"`` (word
    order reversed, letters correct), ``"reversed_letters"`` (letters reversed
    inside words, word order correct) or ``"unknown"``.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, not {type(text).__name__}")
    return diagnose(text)


def fix_order(
    text: str,
    *,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    kind: Kind | None = None,
    on_ambiguous: Literal["keep", "guess"] = "keep",
) -> str:
    """Repair Arabic text that another tool emitted in reversed order.

    Detects the kind of reversal with :func:`diagnose_order` and repairs it
    line by line, only if the confidence is at least ``min_confidence``.
    Otherwise the text is returned unchanged: weak evidence never triggers a
    repair. Pass ``kind`` to skip detection when you know what happened.

    Lines without Arabic letters are never changed. Left-to-right runs (Latin
    words, numbers, dates) keep their order, and mirrored brackets are
    restored. A visual line where a Latin word and a number are neighbours has
    more than one possible logical order; with ``on_ambiguous="keep"``
    (default) it is left unchanged and an ``OrderRepairWarning`` says how many
    such lines there were; with ``"guess"`` the "Latin, then number" reading is
    used (known units such as ``20 MB`` are always read number first).

    Raises:
        ValueError: ``min_confidence`` is not between 0 and 1, or ``kind`` is
            not a known kind.
        OrderRepairError: a line to be repaired as ``"reversed_line"``
            contains explicit bidi embedding or isolate characters.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, not {type(text).__name__}")
    if not 0.0 <= min_confidence <= 1.0:
        raise ValueError(f"min_confidence must be between 0 and 1, not {min_confidence!r}")
    if on_ambiguous not in ("keep", "guess"):
        raise ValueError(f"on_ambiguous must be 'keep' or 'guess', not {on_ambiguous!r}")
    if kind is not None and kind not in get_args(Kind):
        raise ValueError(f"kind must be one of {get_args(Kind)}, not {kind!r}")
    if kind is None:
        diagnosis = diagnose(text)
        if diagnosis.confidence < min_confidence:
            return text
        kind = diagnosis.kind
    if kind not in _REPAIRABLE:
        return text
    out: list[str] = []
    skipped = {"unverified": 0, "ambiguous": 0}
    for piece in text.splitlines(keepends=True):
        body = piece.rstrip(_LINE_BREAKS)
        ending = piece[len(body) :]  # kept exactly as it was: LF, CRLF, form feed, ...
        if kind == "reversed_line":
            result = repair_visual_line(body, guess=on_ambiguous == "guess")
            body = result.text
            if result.outcome != "repaired":
                skipped[result.outcome] += 1
        elif kind == "reversed_words":
            body = reverse_words_line(body)
        else:
            body = reverse_letters_line(body)
        out.append(body + ending)
    if any(skipped.values()):
        warnings.warn(
            f"left {sum(skipped.values())} line(s) unchanged: {skipped['ambiguous']} ambiguous "
            f"(for example a number followed by a Latin word), {skipped['unverified']} "
            "could not be verified (see docs/order.md, Limitations)",
            OrderRepairWarning,
            stacklevel=2,
        )
    return "".join(out)
