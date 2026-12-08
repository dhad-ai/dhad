"""The per-page word-gap threshold used to restore lost spaces (ADR-0026)."""

from __future__ import annotations

import unicodedata

import pytest

from dhad.io.pdf import (
    MIN_SPACE_SAMPLES,
    SPACE_GAP_MAX,
    SPACE_GAP_MIN,
    Item,
    insert_spaces,
    space_gaps_of,
    space_threshold,
)


def test_too_few_samples_give_no_threshold() -> None:
    assert space_threshold([0.3] * (MIN_SPACE_SAMPLES - 1)) is None


def test_learned_from_the_low_end_of_real_spaces() -> None:
    gaps = [0.2] + [0.3] * 9  # 10th percentile is 0.2; times the 0.9 margin
    assert space_threshold(gaps) == pytest.approx(0.18)


def test_order_of_samples_does_not_matter() -> None:
    gaps = [0.3, 0.25, 0.4, 0.22, 0.5, 0.28, 0.31, 0.27, 0.26, 0.33]
    assert space_threshold(gaps) == space_threshold(sorted(gaps, reverse=True))


def test_low_thresholds_are_raised_to_the_minimum() -> None:
    assert space_threshold([0.01] * 20) == SPACE_GAP_MIN


def test_wide_word_gaps_give_no_threshold() -> None:
    """Producers whose in-word gaps are as wide as word gaps: leave the page alone."""
    assert space_threshold([SPACE_GAP_MAX / 0.9 + 0.05] * 20) is None


# ------------------------------------------------------------ insert_spaces (ADR-0026)
SIZE = 10.0
WIDTH = 5.0  # half the font size


def layout(*parts: tuple[str, float]) -> list[Item]:
    """Characters laid out right to left; each part is (text, gap before it in font sizes).

    A space character in ``text`` becomes a real space item (no box). Marks
    (category M) get a small box over the middle of the previous letter.
    """
    items: list[Item] = []
    x = 1000.0
    for text, gap in parts:
        x -= gap * SIZE
        for ch in text:
            if ch == " ":
                items.append((ch, None, False))
                x -= 0.25 * SIZE
            elif ch == "\n":
                items.append((ch, None, True))
                x = 1000.0
            elif unicodedata.category(ch).startswith("M"):
                items.append((ch, (x + 1.5, x + 3.5, 0.0, SIZE), False))
            else:
                items.append((ch, (x - WIDTH, x, 0.0, SIZE), False))
                x -= WIDTH
    return items


def spaced(*parts: tuple[str, float]) -> str:
    return insert_spaces(layout(*parts), 0.17)[0]


def test_wide_gap_between_arabic_letters_gets_a_space() -> None:
    assert spaced(("كتب", 0), ("علم", 0.3)) == "كتب علم"


def test_narrow_gap_is_kept() -> None:
    assert spaced(("كتب", 0), ("علم", 0.05)) == "كتبعلم"


def test_a_mark_does_not_move_the_gap() -> None:
    """Reviewer finding: a fatha's small box made the next gap look wide."""
    fatha = chr(0x064E)
    assert spaced(("ك" + fatha, 0), ("تب", 0.05)) == "ك" + fatha + "تب"


def test_digits_are_never_split() -> None:
    assert spaced(("18", 0), ("5", 0.5)) == "185"
    assert spaced(("١٨", 0), ("٥", 0.5)) == "١٨٥"


def test_letter_spaced_latin_is_not_split() -> None:
    assert spaced(*[(c, 0.3) for c in "CONTENTS"]) == "CONTENTS"


def test_after_punctuation_only_before_an_arabic_letter() -> None:
    assert spaced(("name@site.", 0), ("com", 0.4)) == "name@site.com"
    assert spaced(("قال،", 0), ("ثم", 0.3)) == "قال، ثم"


def test_non_joining_letters_need_a_wider_gap() -> None:
    assert spaced(("ورد", 0), ("كم", 0.2)) == "وردكم"
    assert spaced(("ورد", 0), ("كم", 0.25)) == "ورد كم"


def test_line_breaks_reset_the_gap() -> None:
    assert spaced(("كتب", 0), ("\nعلم", 0.0)) == "كتب\nعلم"


def test_existing_spaces_are_kept_and_not_doubled() -> None:
    assert spaced(("كتب علم", 0)) == "كتب علم"


def test_space_gaps_are_learned_from_real_spaces_only() -> None:
    gaps = space_gaps_of(layout(("كتب علم", 0), ("ثم", 0.05)))
    assert gaps == [pytest.approx(0.25)]


@pytest.mark.parametrize("attached", [chr(0x0640), chr(0x06E5), chr(0x06E6)])
def test_tatweel_and_quranic_small_letters_stay_attached(attached: str) -> None:
    """Second review: these are category Lm, but attach to the letter before them."""
    assert spaced(("انه", 0), (attached, 0.3)) == "انه" + attached
