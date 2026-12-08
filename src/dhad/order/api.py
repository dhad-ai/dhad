"""fix_order() and diagnose_order()."""

from __future__ import annotations

from typing import get_args

from dhad.order.detect import Kind, OrderDiagnosis, diagnose
from dhad.order.repair import reverse_letters_line, reverse_words_line, unvisual_line

__all__ = ["DEFAULT_MIN_CONFIDENCE", "diagnose_order", "fix_order"]

DEFAULT_MIN_CONFIDENCE = 0.8
_REPAIRABLE = ("reversed_line", "reversed_words", "reversed_letters")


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
) -> str:
    """Repair Arabic text that another tool emitted in reversed order.

    Detects the kind of reversal with :func:`diagnose_order` and repairs it
    line by line, only if the confidence is at least ``min_confidence``.
    Otherwise the text is returned unchanged: weak evidence never triggers a
    repair. Pass ``kind`` to skip detection when you know what happened.

    Lines without Arabic letters are never changed. Left-to-right runs (Latin
    words, numbers, dates) keep their order, and mirrored brackets are
    restored.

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
    if kind is not None and kind not in get_args(Kind):
        raise ValueError(f"kind must be one of {get_args(Kind)}, not {kind!r}")
    if kind is None:
        diagnosis = diagnose(text)
        if diagnosis.confidence < min_confidence:
            return text
        kind = diagnosis.kind
    if kind not in _REPAIRABLE:
        return text
    lines = text.split("\n")
    if kind == "reversed_line":
        repaired = [unvisual_line(line)[0] for line in lines]
    elif kind == "reversed_words":
        repaired = [reverse_words_line(line) for line in lines]
    else:
        repaired = [reverse_letters_line(line) for line in lines]
    return "\n".join(repaired)
