"""Explainable, rule-based detection of visual-order (reversed) Arabic.

Three independent questions, each answered by counting simple, documented
signals and turning the counts into a confidence with a Wilson lower bound:

1. Are letters reversed inside words? Per Arabic word: the article (ال, with
   an optional و ف ب ك prefix) starts words in logical text and ends them
   (لا) in reversed text; teh marbuta ة and alef maqsura ى only end words;
   presentation forms have a fixed position (an initial form cannot end a
   word).
2. Does punctuation come before words (character-level visual order)? A
   comma or full stop attached to the start of an Arabic word.
3. Is the word order of lines reversed? Lines end with sentence punctuation in
   logical text; in reversed text it appears at the start.

The thresholds are in this module as named constants; every count that
contributes appears in ``OrderDiagnosis.reasons``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

from dhad._unicode.tables import PRESENTATION_FORM_POSITION, PRESENTATION_FORMS

__all__ = [
    "Kind",
    "OrderDiagnosis",
    "diagnose",
    "is_arabic_letter",
    "letter_vote",
    "line_votes",
    "wilson_lower_bound",
]

Kind = Literal["logical", "reversed_line", "reversed_words", "reversed_letters", "unknown"]

# One-sided 95% normal quantile for the Wilson lower bound: with z = 1.645, a
# unanimous vote needs about 11 voters to exceed 0.8 and 25 to exceed 0.9.
Z = 1.645
MIN_WORD_LETTERS = 3  # shorter words give no letter-order vote
# Below this confidence the letter-order signal is treated as silent (for example
# text dense in words ending in "لا", such as مثلا), and the decision
# rests on punctuation.
LETTER_MIN = 0.5

_LETTER_RANGES = (
    (0x0621, 0x064A),
    (0x066E, 0x06D3),
    (0x06D5, 0x06D5),
    (0x06EE, 0x06EF),
    (0x06FA, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08C9),
    (0xFB50, 0xFD3D),
    (0xFD40, 0xFDFF),
    (0xFE70, 0xFEFC),
)
_MARK_RANGES = ((0x0640, 0x0640), (0x064B, 0x065F), (0x0670, 0x0670), (0x06D6, 0x06ED))
_LETTERS = frozenset(chr(c) for a, b in _LETTER_RANGES for c in range(a, b + 1))
_MARKS = frozenset(chr(c) for a, b in _MARK_RANGES for c in range(a, b + 1))
_WORD = re.compile("[" + "".join(re.escape(c) for c in sorted(_LETTERS | _MARKS)) + "]+")

_ARTICLE_START = re.compile("^[" + "وفبك" + "]?ال")
_ARTICLE_END = re.compile("لا[" + "وفبك" + "]?$")
_FINAL_ONLY = "ةى"  # teh marbuta, alef maqsura
# Alef with hamza below and alef with madda start words (after an optional
# prefix) and essentially never end them.
_INITIAL_ONLY_START = re.compile("^[وفب]?[إآ]")
_INITIAL_ONLY_END = re.compile("[إآ][وفب]?$")
# Punctuation that attaches to the word before it in logical text.
ATTACHED_PUNCT = frozenset(".,:;!?،؛؟…")
SENTENCE_END = frozenset(".!?:؟…")
WORD_ORDER_END = frozenset(".!?؟")  # sentence ends that do not start labels


def is_arabic_letter(ch: str) -> bool:
    return ch in _LETTERS


def wilson_lower_bound(successes: int, total: int, z: float = Z) -> float:
    """Lower bound of the Wilson score interval for a proportion (0 if total is 0)."""
    if total == 0:
        return 0.0
    p = successes / total
    z2 = z * z
    centre = p + z2 / (2 * total)
    spread = z * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    return max(0.0, (centre - spread) / (1 + z2 / total))


@dataclass(frozen=True, slots=True)
class OrderDiagnosis:
    """What ``diagnose_order`` concluded, how sure it is, and why."""

    kind: Kind
    confidence: float  # 0..1; 0 when there is not enough evidence
    reasons: tuple[str, ...]


def _skeleton(word: str) -> str:
    """Letters only (marks and tatweel removed), presentation forms mapped."""
    return "".join(c for c in word if c in _LETTERS).translate(PRESENTATION_FORMS)


def letter_vote(word: str) -> int:
    """+1 if the word looks logical, -1 if reversed, 0 if no evidence."""
    letters = [c for c in word if c in _LETTERS]
    if len(letters) < 2:
        return 0
    score = 0
    first = PRESENTATION_FORM_POSITION.get(ord(letters[0]))
    last = PRESENTATION_FORM_POSITION.get(ord(letters[-1]))
    if first in ("final", "medial") or last in ("initial", "medial"):
        score -= 2
    elif first == "initial" or last == "final":
        score += 2
    skeleton = _skeleton(word)
    if len(skeleton) >= MIN_WORD_LETTERS:
        score += bool(_ARTICLE_START.search(skeleton)) - bool(_ARTICLE_END.search(skeleton))
    if skeleton[-1] in _FINAL_ONLY:
        score += 1
    if skeleton[0] in _FINAL_ONLY:
        score -= 1
    score += bool(_INITIAL_ONLY_START.search(skeleton)) - bool(_INITIAL_ONLY_END.search(skeleton))
    return (score > 0) - (score < 0)


def _tokens(line: str) -> list[str]:
    return [t for t in line.split() if t]


def _punct_votes(line: str) -> tuple[int, int]:
    """(after-word, before-word) counts of punctuation attached to Arabic words."""
    after = before = 0
    for token in _tokens(line):
        letters = [i for i, c in enumerate(token) if c in _LETTERS]
        if not letters:
            continue
        if any(c in ATTACHED_PUNCT for c in token[letters[-1] + 1 :]):
            after += 1
        if any(c in ATTACHED_PUNCT for c in token[: letters[0]]):
            before += 1
    return after, before


def line_votes(line: str) -> tuple[int, int]:
    """(logical, reversed) word-order votes from where sentence punctuation sits."""
    tokens = _tokens(line)
    if len(tokens) < 2 or not any(c in _LETTERS for c in line):
        return 0, 0
    first, last = tokens[0], tokens[-1]
    if last[-1] in SENTENCE_END:
        return 1, 0
    if first[0] in SENTENCE_END:  # visual order: punctuation drawn at the line start
        return 0, 1
    # Word order reversed: the sentence-final word, with its full stop or question
    # mark, comes first. Not ":" (labels, Q&A: "س: ..."), and the token must be a
    # real word (at least 2 Arabic letters), not a list marker ("1.", "أ.").
    if first[-1] in WORD_ORDER_END and sum(c in _LETTERS for c in first) >= 2:
        return 0, 1
    return 0, 0


def _verdict(yes: int, no: int) -> tuple[bool | None, float]:
    """Majority (True if ``yes`` wins) and its Wilson lower bound; None on a tie."""
    if yes == no:
        return None, 0.0
    return yes > no, wilson_lower_bound(max(yes, no), yes + no)


def diagnose(text: str) -> OrderDiagnosis:
    """Classify the order of ``text``; see the module docstring for the signals."""
    logical_words = reversed_words = 0
    pres_forms = 0
    for word in _WORD.findall(text):
        vote = letter_vote(word)
        logical_words += vote > 0
        reversed_words += vote < 0
        pres_forms += any(ord(c) in PRESENTATION_FORM_POSITION for c in word)
    letters_reversed, letter_conf = _verdict(reversed_words, logical_words)
    reasons = [
        f"letter order: {logical_words} words look logical, {reversed_words} look reversed"
        + (f" ({pres_forms} contain presentation forms)" if pres_forms else "")
        + f"; confidence {letter_conf:.2f}"
    ]
    lines = [line for line in text.splitlines() if any(c in _LETTERS for c in line)]
    after = before = line_ok = line_rev = 0
    for line in lines:
        a, b = _punct_votes(line)
        after, before = after + a, before + b
        ok, rev = line_votes(line)
        line_ok, line_rev = line_ok + ok, line_rev + rev
    reasons.append(
        f"punctuation: {after} after words, {before} before words; "
        f"lines: {line_ok} end with sentence punctuation, {line_rev} start with it"
    )
    if not lines:
        reasons.append("no Arabic text")
        return OrderDiagnosis("unknown", 0.0, tuple(reasons))

    if letters_reversed is not None and letter_conf < LETTER_MIN:
        reasons.append(f"letter order is inconclusive (below {LETTER_MIN}); using punctuation")
        letters_reversed = None

    if letters_reversed is None:
        # Only punctuation decides. Punctuation glued to the start of words occurs in
        # visual order, and not in logical text.
        visual, order_conf = _verdict(before + line_rev, after + line_ok)
        if visual and before > after:
            reasons.append(f"punctuation shows visual order: {order_conf:.2f}")
            return OrderDiagnosis("reversed_line", round(order_conf, 4), tuple(reasons))
        if visual is False and after > before:
            reasons.append(f"punctuation shows logical order: {order_conf:.2f}")
            return OrderDiagnosis("logical", round(order_conf, 4), tuple(reasons))
        reasons.append("not enough evidence to decide the order")
        return OrderDiagnosis("unknown", 0.0, tuple(reasons))

    if letters_reversed:
        # (a) whole line reversed vs (c) only letters reversed: punctuation placement.
        visual, order_conf = _verdict(before + line_rev, after + line_ok)
        if visual is None:
            reasons.append(
                "letters are reversed but word order cannot be determined; "
                "pass kind='reversed_line' or kind='reversed_letters'"
            )
            return OrderDiagnosis("unknown", 0.0, tuple(reasons))
        kind: Kind = "reversed_line" if visual else "reversed_letters"
        reasons.append(f"word order {'reversed' if visual else 'logical'}: {order_conf:.2f}")
        return OrderDiagnosis(kind, round(min(letter_conf, order_conf), 4), tuple(reasons))

    if before > after:
        reasons.append("letters look logical but punctuation looks visual: contradictory")
        return OrderDiagnosis("unknown", 0.0, tuple(reasons))
    words_reversed, order_conf = _verdict(line_rev, line_ok)
    if words_reversed:
        reasons.append(f"word order reversed: {order_conf:.2f}")
        return OrderDiagnosis(
            "reversed_words", round(min(letter_conf, order_conf), 4), tuple(reasons)
        )
    return OrderDiagnosis("logical", round(letter_conf, 4), tuple(reasons))
