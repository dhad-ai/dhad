"""Order detection and repair: unit tests and generated round trips."""

from __future__ import annotations

import time
import warnings

import pytest
from hypothesis import given
from hypothesis import strategies as st

import dhad
from dhad.errors import OrderRepairError, OrderRepairWarning
from dhad.order.api import DEFAULT_MIN_CONFIDENCE
from order_fixtures import (
    hard_logical_text,
    logical_text,
    reverse_letters_text,
    reverse_words_text,
    to_visual_text,
)

SEEDS = st.integers(min_value=0, max_value=10**6)


# ------------------------------------------------------------ diagnosis
def test_logical_text_is_logical() -> None:
    d = dhad.diagnose_order(logical_text(1))
    assert d.kind == "logical"
    assert d.confidence >= 0.8
    assert d.reasons


def test_visual_text_is_reversed_line() -> None:
    d = dhad.diagnose_order(to_visual_text(logical_text(2)))
    assert d.kind == "reversed_line"
    assert d.confidence >= 0.8


def test_reversed_words_detected() -> None:
    d = dhad.diagnose_order(reverse_words_text(logical_text(3)))
    assert d.kind == "reversed_words"


def test_reversed_letters_detected() -> None:
    d = dhad.diagnose_order(reverse_letters_text(logical_text(4)))
    assert d.kind == "reversed_letters"


def test_no_arabic_is_unknown_with_zero_confidence() -> None:
    d = dhad.diagnose_order("Plain English text, 2026.")
    assert d.kind == "unknown"
    assert d.confidence == 0.0


def test_short_text_has_low_confidence_and_is_left_alone() -> None:
    visual = to_visual_text("ذهب الطالب إلى المدرسة.")
    assert dhad.diagnose_order(visual).confidence < 0.8
    assert dhad.fix_order(visual) == visual  # never silently "fixes" weak evidence


def test_presentation_forms_in_impossible_positions() -> None:
    # "العربية" in presentation forms, logical then visual (reversed code points)
    logical = "ﺍﻟﻋﺮﺑﻴﺔ"
    d_logical = dhad.diagnose_order(" ".join([logical] * 12))
    d_visual = dhad.diagnose_order(" ".join([logical[::-1]] * 12))
    assert d_logical.kind == "logical"
    # Letters are clearly reversed, but without punctuation "whole line" and "letters
    # only" cannot be told apart: unknown, with the reason (reviewer finding S3).
    assert d_visual.kind == "unknown"
    assert any("presentation" in r for r in d_visual.reasons)
    assert any("letters are reversed" in r for r in d_visual.reasons)


# ------------------------------------------------------------ repair
def test_fix_order_leaves_logical_text_unchanged() -> None:
    text = logical_text(5)
    assert dhad.fix_order(text) == text


def test_fix_order_repairs_visual_text() -> None:
    text = HARD_PARAGRAPH
    assert dhad.fix_order(to_visual_text(text), kind="reversed_line") == text


def test_fix_order_repairs_reversed_words() -> None:
    text = logical_text(7, lines=30)  # word order needs about 30 lines of evidence
    assert dhad.fix_order(reverse_words_text(text)) == text


def test_fix_order_repairs_reversed_letters() -> None:
    text = logical_text(8)
    assert dhad.fix_order(reverse_letters_text(text)) == text


def test_forced_kind_skips_detection() -> None:
    visual = to_visual_text("ذهب الطالب إلى المدرسة.")
    assert dhad.fix_order(visual, kind="reversed_line") == "ذهب الطالب إلى المدرسة."


def test_ltr_runs_and_brackets_survive_a_round_trip() -> None:
    line = "النسبة 25% في (التقرير) بتاريخ 1446/05/12 عبر Python API."
    assert dhad.fix_order(bidi_visual(line), kind="reversed_line") == line


def bidi_visual(line: str) -> str:
    return to_visual_text(line)


def test_lines_without_arabic_are_untouched() -> None:
    text = HARD_PARAGRAPH + "An English line, 2026."
    visual = to_visual_text(HARD_PARAGRAPH) + "An English line, 2026."
    assert dhad.fix_order(visual) == text


def test_explicit_bidi_controls_are_rejected_for_line_repair() -> None:
    with pytest.raises(OrderRepairError):
        dhad.fix_order("\u202bنص\u202c", kind="reversed_line")


def test_min_confidence_validation() -> None:
    with pytest.raises(ValueError, match="min_confidence"):
        dhad.fix_order("نص", min_confidence=1.5)


def test_unknown_kind_rejected() -> None:
    with pytest.raises(ValueError, match="kind"):
        dhad.fix_order("نص", kind="sideways")  # type: ignore[arg-type]


# ------------------------------------------------------------ generated round trips
def _quiet_fix(text: str, **kwargs: object) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", OrderRepairWarning)
        return dhad.fix_order(text, **kwargs)  # type: ignore[arg-type]


def _wrong_lines(original: str, broken: str, fixed: str) -> int:
    """Lines that are neither the original nor left as they were (the contract)."""
    return sum(
        f not in (o, b)
        for o, b, f in zip(original.split("\n"), broken.split("\n"), fixed.split("\n"), strict=True)
    )


@given(SEEDS)
def test_round_trip_visual(seed: int) -> None:
    text = logical_text(seed)
    broken = to_visual_text(text)
    assert _wrong_lines(text, broken, _quiet_fix(broken)) == 0


@given(SEEDS)
def test_round_trip_visual_hard_tokens(seed: int) -> None:
    text = hard_logical_text(seed)
    broken = to_visual_text(text)
    assert _wrong_lines(text, broken, _quiet_fix(broken, kind="reversed_line")) == 0


@given(SEEDS)
def test_round_trip_reversed_words(seed: int) -> None:
    text = logical_text(seed)
    broken = reverse_words_text(text)
    fixed = _quiet_fix(broken)
    assert fixed in (text, broken)
    if fixed == broken:
        assert dhad.diagnose_order(broken).confidence < DEFAULT_MIN_CONFIDENCE


@given(SEEDS)
def test_round_trip_reversed_letters(seed: int) -> None:
    text = logical_text(seed)
    broken = reverse_letters_text(text)
    fixed = _quiet_fix(broken)
    assert fixed in (text, broken)
    if fixed == broken:
        assert dhad.diagnose_order(broken).confidence < DEFAULT_MIN_CONFIDENCE


def test_line_repair_rate_on_200_generated_texts() -> None:
    """Visual lines: no wrong line; most lines repaired (ambiguous ones are kept)."""
    correct = total = 0
    for seed in range(1000, 1200):
        text = logical_text(seed)
        broken = to_visual_text(text)
        fixed = _quiet_fix(broken)
        assert _wrong_lines(text, broken, fixed) == 0
        pairs = list(zip(text.split("\n"), fixed.split("\n"), strict=True))
        correct += sum(o == f for o, f in pairs)
        total += len(pairs)
    assert correct / total >= 0.8


@pytest.mark.parametrize("breaker", [reverse_words_text, reverse_letters_text])
def test_text_repair_rate_on_200_generated_texts(breaker: object) -> None:
    seeds = range(1000, 1200)
    repaired = sum(
        _quiet_fix(breaker(logical_text(s, lines=30))) == logical_text(s, lines=30)  # type: ignore[operator]
        for s in seeds
    )
    assert repaired / len(seeds) >= 0.95


@given(SEEDS)
def test_no_false_positives_on_logical_text(seed: int) -> None:
    text = logical_text(seed)
    assert dhad.fix_order(text) == text


@given(SEEDS)
def test_fix_order_is_idempotent(seed: int) -> None:
    once = _quiet_fix(to_visual_text(logical_text(seed)))
    assert _quiet_fix(once) == once


# ------------------------------------------------------------ ambiguity
AR1 = "".join(map(chr, (0x0642, 0x0631, 0x0623)))  # a short Arabic word
AR2 = "".join(map(chr, (0x0627, 0x0644, 0x064A, 0x0648, 0x0645)))  # another


def test_ambiguous_line_is_kept_and_reported() -> None:
    """ "3.5 RAG" and "RAG 3.5" have the same visual order: keep, warn, never guess silently."""
    line = f"{AR1} 3.5 RAG {AR2}"
    visual = to_visual_text(line)
    assert to_visual_text(f"{AR1} RAG 3.5 {AR2}") == visual
    with pytest.warns(OrderRepairWarning, match="1 ambiguous"):
        assert dhad.fix_order(visual, kind="reversed_line") == visual


def test_guess_reads_latin_then_number() -> None:
    for logical in (f"{AR1} ISO 27001 {AR2}", f"{AR1} Python 3.12 {AR2}"):
        visual = to_visual_text(logical)
        assert dhad.fix_order(visual, kind="reversed_line", on_ambiguous="guess") == logical
    wrong_guess = f"{AR1} 3.5 RAG {AR2}"  # documented: the guess can be wrong
    fixed = dhad.fix_order(to_visual_text(wrong_guess), kind="reversed_line", on_ambiguous="guess")
    assert fixed == f"{AR1} RAG 3.5 {AR2}"


@pytest.mark.parametrize("unit", ["MB", "kg", "GHz"])
def test_known_units_read_number_first(unit: str) -> None:
    line = f"{AR1} 20 {unit} {AR2}"
    assert dhad.fix_order(to_visual_text(line), kind="reversed_line") == line


def test_on_ambiguous_validation() -> None:
    with pytest.raises(ValueError, match="on_ambiguous"):
        dhad.fix_order("x", on_ambiguous="maybe")  # type: ignore[arg-type]


def test_review_example_bracketed_latin_and_percent() -> None:
    """Reviewer finding B2: never a wrong line, even when the repair cannot be verified."""
    line = (
        "".join(map(chr, (0x0627, 0x0644, 0x0630, 0x0643, 0x0627, 0x0621)))
        + " (AI) 50% "
        + AR2
        + "."
    )
    visual = to_visual_text(line)
    assert _quiet_fix(visual, kind="reversed_line") in (line, visual)


# ------------------------------------------------------------ line endings
def test_crlf_and_form_feed_stay_in_place() -> None:
    text = HARD_PARAGRAPH.rstrip("\n")  # no Latin or numbers: no ambiguous line
    crlf = to_visual_text(text).replace("\n", "\r\n") + "\r\n"
    assert _quiet_fix(crlf) == text.replace("\n", "\r\n") + "\r\n"
    page_breaks = "\n\f".join(to_visual_text(text).split("\n"))
    assert _quiet_fix(page_breaks) == "\n\f".join(text.split("\n"))


# ------------------------------------------------------------ reviewer finding B1, S3, S4
OUTLINE = "\n".join(
    f"{n}. " + " ".join([AR2, "".join(map(chr, (0x0627, 0x0644, 0x0628, 0x062D, 0x062B)))])
    for n in range(1, 15)
)
QA = "\n".join(
    chr(0x0633) + ": " + " ".join([AR1, AR2, "".join(map(chr, (0x0627, 0x0644, 0x0630, 0x0643)))])
    for _ in range(14)
)
LABELS = "\n".join(
    "".join(map(chr, (0x0645, 0x0644, 0x0627, 0x062D, 0x0638, 0x0629))) + ": " + AR2 + " " + AR1
    for _ in range(14)
)


@pytest.mark.parametrize("text", [OUTLINE, QA, LABELS], ids=["outline", "qa", "labels"])
def test_outlines_and_labels_are_not_reversed_words(text: str) -> None:
    assert dhad.diagnose_order(text).kind != "reversed_words"
    assert dhad.fix_order(text) == text


def test_no_evidence_means_unknown_not_reversed() -> None:
    word_list = " ".join(["".join(map(chr, (0x0645, 0x062B, 0x0644, 0x0627)))] * 6)
    d = dhad.diagnose_order((word_list + "\n") * 3)
    assert d.kind == "unknown" or d.confidence > 0
    assert dhad.fix_order((word_list + "\n") * 3, min_confidence=0.0) == (word_list + "\n") * 3


def test_long_line_is_bounded_in_time() -> None:
    line = " ".join([AR1, "AI", "2026", AR2, "(RAG)", "25%"] * 600)  # about 15,000 characters
    visual = to_visual_text(line)
    start = time.perf_counter()
    _quiet_fix(visual, kind="reversed_line")
    assert time.perf_counter() - start < 20.0


# Original sentences written for dhad, dense in logical words ending in "لا"
# (such as مثلا), which look like a reversed article to the letter signal.
HARD_PARAGRAPH = """قال المعلم أولا إن الدرس طويل قليلا، ولكنه مفيد فعلا.
لم يأت أحد إلا الطالب الذي كان مثلا في الاجتهاد.
كلا، لن نؤجل العمل أصلا، بل سنبدأ فورا.
جلس قليلا ثم قرأ كتابا جميلا وطويلا.
هل رأيت رجلا يحمل جبلا؟ لا، لم أر شيئا مثل هذا.
كان التقرير شاملا ومفصلا، وقد قدمه الموظف كاملا.
نريد حلا عمليا وسهلا يناسب الجميع.
عمل الفريق ليلا ونهارا حتى أنهى المشروع.
ذهبنا إلى السوق صباحا واشترينا فاكهة وخبزا.
تحدث المدير مطولا عن خطة الشركة للعام القادم.
"""


def test_hard_paragraph_logical_is_left_alone() -> None:
    d = dhad.diagnose_order(HARD_PARAGRAPH)
    assert d.kind == "logical"
    assert any("inconclusive" in r for r in d.reasons)
    assert dhad.fix_order(HARD_PARAGRAPH) == HARD_PARAGRAPH


def test_hard_paragraph_visual_is_repaired() -> None:
    assert dhad.fix_order(to_visual_text(HARD_PARAGRAPH)) == HARD_PARAGRAPH


def test_a_unit_between_two_numbers_is_ambiguous() -> None:
    line = "الجدول PDF صفحة 20 MB 12:30 ١٢٣ 3.5 2026 حتى على Unicode"
    broken = dhad.order.bidi.to_visual(line, "rtl")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fixed = dhad.fix_order(broken, kind="reversed_line")
    assert fixed in (line, broken)
