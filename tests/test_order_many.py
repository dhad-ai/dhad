"""fix_order_many / diagnose_order_many: pooled evidence for items of one document."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

import dhad
from dhad.errors import OrderRepairWarning
from dhad.order import bidi
from dhad.order.detect import letter_vote
from order_fixtures import (
    hard_logical_text,
    logical_text,
    reverse_letters_text,
    reverse_words_text,
    to_visual_text,
)

SEEDS = st.integers(min_value=0, max_value=10**6)
LINES = (
    (Path(__file__).parent / "data" / "review" / "regulation_16.txt")
    .read_text(encoding="utf-8")
    .splitlines()
)
VISUAL = [bidi.to_visual(line, "rtl") for line in LINES]


def quiet(items: list[str], **kwargs: object) -> list[str]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", OrderRepairWarning)
        return dhad.fix_order_many(items, **kwargs)  # type: ignore[arg-type]


def test_each_item_alone_is_too_weak_but_pooled_is_enough() -> None:
    assert all(dhad.fix_order(v) == v for v in VISUAL)  # why the pooled API exists
    assert dhad.diagnose_order_many(VISUAL).kind == "reversed_line"
    assert quiet(VISUAL) == LINES


def test_items_whose_own_evidence_is_logical_are_kept() -> None:
    items = VISUAL[:13] + LINES[13:]
    with pytest.warns(OrderRepairWarning, match="3 item"):
        fixed = dhad.fix_order_many(items)
    assert fixed == LINES


def test_a_logical_heading_inside_a_reversed_document_is_kept() -> None:
    items = [LINES[0], *VISUAL[1:]]
    assert quiet(items) == LINES


def test_all_logical_batch_is_unchanged() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert dhad.fix_order_many(LINES) == LINES


def test_items_without_arabic_letters_are_untouched() -> None:
    items = [*VISUAL, "Table 3 (2025)", "", "12/05"]
    assert quiet(items)[-3:] == ["Table 3 (2025)", "", "12/05"]


def test_weak_pooled_evidence_changes_nothing() -> None:
    assert quiet(VISUAL[:1]) == VISUAL[:1]


def test_items_must_be_a_sequence_of_strings() -> None:
    with pytest.raises(TypeError, match="sequence of str"):
        dhad.fix_order_many("one string")
    with pytest.raises(TypeError, match="sequence of str"):
        dhad.fix_order_many(["ok", 3])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="sequence of str"):
        dhad.diagnose_order_many("one string")


def test_multi_line_items_keep_their_line_breaks() -> None:
    items = ["\r\n".join(VISUAL[:8]), "\n".join(VISUAL[8:])]
    assert quiet(items) == ["\r\n".join(LINES[:8]), "\n".join(LINES[8:])]


def test_empty_batch() -> None:
    assert dhad.fix_order_many([]) == []
    assert dhad.diagnose_order_many([]).kind == "unknown"


# ------------------------------------------------------------ generated round trips
def _items_ok(original: list[str], broken: list[str], fixed: list[str]) -> bool:
    """Each item repaired exactly or left exactly as it was."""
    return all(f in (o, b) for o, b, f in zip(original, broken, fixed, strict=True))


@given(SEEDS)
def test_round_trip_visual_items(seed: int) -> None:
    lines = logical_text(seed).split("\n")
    broken = [to_visual_text(line) for line in lines]
    fixed = quiet(broken)
    assert _items_ok(lines, broken, fixed)
    assert sum(f == o for o, f in zip(lines, fixed, strict=True)) >= len(lines) // 2


@given(SEEDS)
def test_round_trip_hard_visual_items(seed: int) -> None:
    lines = hard_logical_text(seed).split("\n")
    broken = [to_visual_text(line) for line in lines]
    assert _items_ok(lines, broken, quiet(broken, kind="reversed_line"))


@given(SEEDS)
def test_round_trip_reversed_letters_items(seed: int) -> None:
    lines = logical_text(seed).split("\n")
    broken = [reverse_letters_text(line) for line in lines]
    assert _items_ok(lines, broken, quiet(broken))


@given(SEEDS)
def test_round_trip_reversed_words_items(seed: int) -> None:
    lines = logical_text(seed, lines=30).split("\n")
    broken = [reverse_words_text(line) for line in lines]
    assert _items_ok(lines, broken, quiet(broken))


@given(SEEDS)
def test_logical_items_never_change(seed: int) -> None:
    lines = logical_text(seed).split("\n")
    assert quiet(lines) == lines
    forced = quiet(lines, kind="reversed_line")
    for line, out in zip(lines, forced, strict=True):  # own evidence protects them
        votes = [letter_vote(w) for w in line.split()]
        if sum(v > 0 for v in votes) > sum(v < 0 for v in votes):
            assert out == line


def test_a_generator_of_items_is_read_once() -> None:
    assert quiet(v for v in VISUAL) == LINES  # type: ignore[arg-type]


def test_a_heading_without_punctuation_survives_a_word_order_document() -> None:
    lines = logical_text(7, lines=30).split("\n")
    heading = "التقرير السنوي للهيئة العامة"
    items = [heading, *(reverse_words_text(line) for line in lines)]
    assert dhad.diagnose_order_many(items).kind == "reversed_words"
    assert quiet(items)[0] == heading
