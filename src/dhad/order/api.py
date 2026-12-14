"""fix_order() and diagnose_order()."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from typing import Literal, get_args

from dhad.errors import OrderRepairWarning
from dhad.order.detect import (
    Kind,
    OrderDiagnosis,
    diagnose,
    is_arabic_letter,
    letter_vote,
    line_votes,
)
from dhad.order.repair import repair_visual_line, reverse_letters_line, reverse_words_line

__all__ = [
    "DEFAULT_MIN_CONFIDENCE",
    "diagnose_order",
    "diagnose_order_many",
    "fix_order",
    "fix_order_many",
]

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
    fixed, skipped = _repair_text(text, kind, guess=on_ambiguous == "guess")
    if any(skipped.values()):
        warnings.warn(
            f"left {sum(skipped.values())} line(s) unchanged: {skipped['ambiguous']} ambiguous "
            f"(for example a number followed by a Latin word), {skipped['unverified']} "
            "could not be verified (see docs/order.md, Limitations)",
            OrderRepairWarning,
            stacklevel=2,
        )
    return fixed


def _repair_text(text: str, kind: str, *, guess: bool) -> tuple[str, dict[str, int]]:
    """Repair every line as ``kind``; also count the lines left unchanged and why."""
    out: list[str] = []
    skipped = {"unverified": 0, "ambiguous": 0}
    for piece in text.splitlines(keepends=True):
        body = piece.rstrip(_LINE_BREAKS)
        ending = piece[len(body) :]  # kept exactly as it was: LF, CRLF, form feed, ...
        if kind == "reversed_line":
            result = repair_visual_line(body, guess=guess)
            body = result.text
            if result.outcome != "repaired":
                skipped[result.outcome] += 1
        elif kind == "reversed_words":
            body = reverse_words_line(body)
        else:
            body = reverse_letters_line(body)
        out.append(body + ending)
    return "".join(out), skipped


def _check_items(items: Sequence[str]) -> list[str]:
    message = "items must be a sequence of str (one item per text element)"
    if isinstance(items, str):
        raise TypeError(message)
    batch = list(items)  # once: a generator can only be read one time
    if not all(isinstance(i, str) for i in batch):
        raise TypeError(message)
    return batch


def diagnose_order_many(items: Sequence[str]) -> OrderDiagnosis:
    """:func:`diagnose_order` over many items of **one** document, pooled.

    Text pipelines often hold a document as many short items (paragraphs,
    elements, chunks); each alone has too little evidence. The items are read
    together as one text. If a minority of the items lean to logical order on
    their own (correct headings in a reversed document), they are left out of
    the pooled reading, and ``reasons`` says how many. Pooling items from
    different documents is wrong: their order problems need not be the same.
    """
    return _pooled(_check_items(items))


def _pooled(batch: list[str]) -> OrderDiagnosis:
    whole = diagnose("\n".join(batch))
    with_letters = [i for i in batch if any(is_arabic_letter(c) for c in i)]
    leaning = {n for n, i in enumerate(batch) if _letters_lean(i) > 0}
    if not leaning or 2 * len(leaning) >= len(with_letters):
        return whole
    rest = diagnose("\n".join(i for n, i in enumerate(batch) if n not in leaning))
    if rest.kind == "logical" or rest.confidence <= whole.confidence:
        return whole
    note = (
        f"{len(leaning)} of {len(with_letters)} items lean to logical order on their own: left out"
    )
    return OrderDiagnosis(rest.kind, rest.confidence, (*rest.reasons, note))


def fix_order_many(
    items: Sequence[str],
    *,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    kind: Kind | None = None,
    on_ambiguous: Literal["keep", "guess"] = "keep",
) -> list[str]:
    """:func:`fix_order` for many items of **one** document, with pooled evidence.

    The kind of reversal is detected once over all items
    (:func:`diagnose_order_many`), unless ``kind`` is given, and each item is
    repaired with it. Same contract as :func:`fix_order`: each item is either
    repaired or returned unchanged, items without Arabic letters are never
    changed, and an ``OrderRepairWarning`` counts what was left unchanged.

    An item whose **own** text does not show the reversal is kept as it is, even
    when the document is reversed (a correct heading or paragraph among reversed
    ones): for letter kinds, its letter order leans logical (more words that
    look logical than reversed); for ``"reversed_words"``, whose letters are
    correct either way, its sentence punctuation does not show reversed word
    order (so items without punctuation are kept). This holds with a forced
    ``kind`` too, unlike :func:`fix_order`, which repairs every line.

    Items must come from one document: pooling across documents is wrong.
    """
    batch = _check_items(items)
    if not 0.0 <= min_confidence <= 1.0:
        raise ValueError(f"min_confidence must be between 0 and 1, not {min_confidence!r}")
    if on_ambiguous not in ("keep", "guess"):
        raise ValueError(f"on_ambiguous must be 'keep' or 'guess', not {on_ambiguous!r}")
    if kind is not None and kind not in get_args(Kind):
        raise ValueError(f"kind must be one of {get_args(Kind)}, not {kind!r}")
    if kind is None:
        diagnosis = _pooled(batch)
        if diagnosis.confidence < min_confidence:
            return batch
        kind = diagnosis.kind
    if kind not in _REPAIRABLE:
        return batch
    out: list[str] = []
    kept_logical = 0
    skipped = {"unverified": 0, "ambiguous": 0}
    for item in batch:
        if not any(is_arabic_letter(c) for c in item):
            out.append(item)
            continue
        if _keep_item(item, kind):
            kept_logical += 1
            out.append(item)
            continue
        fixed, item_skipped = _repair_text(item, kind, guess=on_ambiguous == "guess")
        for reason, n in item_skipped.items():
            skipped[reason] += n
        out.append(fixed)
    if kept_logical or any(skipped.values()):
        warnings.warn(
            f"left {kept_logical} item(s) unchanged because their own text does not show "
            f"the reversal, and {sum(skipped.values())} line(s) unchanged: "
            f"{skipped['ambiguous']} ambiguous (for example a number followed by a Latin "
            f"word), {skipped['unverified']} could not be verified "
            "(see docs/order.md)",
            OrderRepairWarning,
            stacklevel=2,
        )
    return out


def _keep_item(item: str, kind: str) -> bool:
    """Whether the item's own text says it must not be repaired as ``kind``.

    Letter kinds: its letters lean to logical order. Word order: letters are
    correct either way, so only sentence punctuation tells, and an item whose
    punctuation does not show reversed word order is kept (a heading has none).
    """
    if kind == "reversed_words":
        logical = reversed_ = 0
        for line in item.splitlines():
            yes, no = line_votes(line)
            logical, reversed_ = logical + yes, reversed_ + no
        return reversed_ <= logical
    return _letters_lean(item) > 0


def _letters_lean(item: str) -> int:
    """Words that look logical minus words that look reversed."""
    votes = [letter_vote(word) for word in item.split()]
    return sum(v > 0 for v in votes) - sum(v < 0 for v in votes)
