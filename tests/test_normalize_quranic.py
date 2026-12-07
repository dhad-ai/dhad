"""Quranic (Uthmani) recitation and pause marks: the lists the maintainer approved (ADR-0017)."""

from __future__ import annotations

import pytest

import dhad
from dhad.normalization import steps as s

RECITATION = [
    0x06DC,  # small high seen
    0x06DF,  # small high rounded zero
    0x06E0,  # small high upright rectangular zero
    0x06E1,  # small high dotless head of khah (Uthmani sukun)
    0x06E2,  # small high meem isolated form (iqlab)
    0x06E3,  # small low seen
    0x06E4,  # small high madda
    0x06E5,  # small waw
    0x06E6,  # small yeh
    0x06E7,  # small high yeh
    0x06E8,  # small high noon
    0x06ED,  # small low meem (iqlab)
    0x08F0,  # open fathatan
    0x08F1,  # open dammatan
    0x08F2,  # open kasratan
    0x08F3,  # small high waw
]
PAUSE = [*range(0x06D6, 0x06DC), 0x06EA, 0x06EB, 0x06EC]
KEPT = [0x06DD, 0x06DE, 0x06E9, 0x08E2, 0x08CA, 0x08E4, 0x08F4, 0x08FF, 0x0670]

BEH = chr(0x0628)


def test_recitation_marks_removed() -> None:
    for cp in RECITATION:
        assert s.strip_quranic_recitation_marks(BEH + chr(cp) + BEH) == BEH + BEH, hex(cp)


def test_pause_marks_removed() -> None:
    for cp in PAUSE:
        assert s.strip_quranic_pause_marks(BEH + chr(cp) + BEH) == BEH + BEH, hex(cp)


@pytest.mark.parametrize("cp", KEPT)
def test_other_marks_and_symbols_kept(cp: int) -> None:
    text = BEH + chr(cp) + BEH
    assert s.strip_quranic_recitation_marks(text) == text
    assert s.strip_quranic_pause_marks(text) == text


def test_the_two_lists_do_not_overlap_harakat() -> None:
    assert not {chr(c) for c in RECITATION + PAUSE} & s.HARAKAT


def test_search_profile_includes_both_and_they_are_lossy() -> None:
    search = dhad.profiles()["search"]
    assert "strip_quranic_recitation_marks" in search
    assert "strip_quranic_pause_marks" in search
    info = {st.name: st for st in dhad.steps()}
    assert info["strip_quranic_recitation_marks"].lossy
    assert info["strip_quranic_pause_marks"].lossy


def test_uthmani_word_matches_plain_spelling_under_search() -> None:
    # innahu with a small waw (Uthmani) -> same as the plain spelling without it
    uthmani = chr(0x0625) + chr(0x0646) + chr(0x0651) + chr(0x0647) + chr(0x064F) + chr(0x06E5)
    plain = chr(0x0627) + chr(0x0646) + chr(0x0647)
    assert dhad.normalize(uthmani, "search") == plain


def test_quran_safe_keeps_all_of_them() -> None:
    text = "".join(BEH + chr(cp) for cp in RECITATION + PAUSE)
    assert dhad.normalize(text, "quran-safe") == text


def test_each_can_be_disabled() -> None:
    text = BEH + chr(0x06E1) + chr(0x06D6)
    assert dhad.normalize(text, "search", disable=["strip_quranic_pause_marks"]) == (
        BEH + chr(0x06D6)
    )
    assert dhad.normalize(text, "search", disable=["strip_quranic_recitation_marks"]) == (
        BEH + chr(0x06E1)
    )
