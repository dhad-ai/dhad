"""Order detection and repair: unit tests and generated round trips."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

import dhad
import dhad.order.api
from dhad.errors import OrderRepairError
from order_fixtures import (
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
    assert d_visual.kind in ("reversed_line", "reversed_letters")
    assert any("presentation" in r for r in d_visual.reasons)


# ------------------------------------------------------------ repair
def test_fix_order_leaves_logical_text_unchanged() -> None:
    text = logical_text(5)
    assert dhad.fix_order(text) == text


def test_fix_order_repairs_visual_text() -> None:
    text = logical_text(6)
    assert dhad.fix_order(to_visual_text(text)) == text


def test_fix_order_repairs_reversed_words() -> None:
    text = logical_text(7)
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
    text = logical_text(9) + "\nAn English line, 2026."
    visual = to_visual_text(logical_text(9)) + "\nAn English line, 2026."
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
def _repaired_or_left_alone(broken: str, original: str) -> None:
    """The contract: a correct repair, or (only with weak evidence) no change at all."""
    fixed = dhad.fix_order(broken)
    if fixed != original:
        assert fixed == broken, "a repair happened but it is wrong"
        assert dhad.diagnose_order(broken).confidence < dhad.order.api.DEFAULT_MIN_CONFIDENCE


@given(SEEDS)
def test_round_trip_visual(seed: int) -> None:
    text = logical_text(seed)
    _repaired_or_left_alone(to_visual_text(text), text)


@given(SEEDS)
def test_round_trip_reversed_words(seed: int) -> None:
    text = logical_text(seed)
    _repaired_or_left_alone(reverse_words_text(text), text)


@given(SEEDS)
def test_round_trip_reversed_letters(seed: int) -> None:
    text = logical_text(seed)
    _repaired_or_left_alone(reverse_letters_text(text), text)


@pytest.mark.parametrize(
    ("breaker", "minimum"),
    [(to_visual_text, 0.95), (reverse_words_text, 0.95), (reverse_letters_text, 0.95)],
)
def test_repair_rate_on_200_generated_texts(breaker: object, minimum: float) -> None:
    """Leaving text alone is allowed, but must stay rare on 16-line texts."""
    seeds = range(1000, 1200)
    repaired = sum(
        dhad.fix_order(breaker(logical_text(s))) == logical_text(s)  # type: ignore[operator]
        for s in seeds
    )
    assert repaired / len(seeds) >= minimum


@given(SEEDS)
def test_no_false_positives_on_logical_text(seed: int) -> None:
    text = logical_text(seed)
    assert dhad.fix_order(text) == text


@given(SEEDS)
def test_fix_order_is_idempotent(seed: int) -> None:
    once = dhad.fix_order(to_visual_text(logical_text(seed)))
    assert dhad.fix_order(once) == once


def test_known_ambiguity_number_then_latin() -> None:
    """Documented limitation: "3.5 RAG" and "RAG 3.5" look the same in visual order.

    dhad prefers the "Latin, then number" reading, which is the more common one
    (ISO 27001, Python 3.12).
    """
    line = "قرأ 3.5 RAG اليوم"
    visual = to_visual_text(line)
    assert to_visual_text(line.replace("3.5 RAG", "RAG 3.5")) == visual
    assert dhad.fix_order(visual, kind="reversed_line") == line.replace("3.5 RAG", "RAG 3.5")
    ok = "قرأ ISO 27001 اليوم"
    assert dhad.fix_order(to_visual_text(ok), kind="reversed_line") == ok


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
