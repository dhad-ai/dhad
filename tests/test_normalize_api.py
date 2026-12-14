"""Public API: normalize(), explain(), profiles(), steps()."""

from __future__ import annotations

import itertools

import pytest

import dhad
from dhad.errors import ProfileError

LRM, RLM, PDF = "\u200e", "\u200f", "\u202c"
ZWNJ, ZWJ = "\u200c", "\u200d"

PROFILES = ("display", "embedding", "search", "quran-safe")


def test_profiles_listing() -> None:
    listed = dhad.profiles()
    assert set(listed) == set(PROFILES)
    assert listed["quran-safe"] == ("strip_bidi_controls",)
    assert listed["display"] == (
        "map_presentation_forms",
        "strip_stray_bidi_controls",
        "fix_lam_alef_order",
    )
    assert listed["embedding"] == (
        "map_presentation_forms",
        "strip_tatweel",
        "strip_bidi_controls",
        "fix_lam_alef_order",
    )
    assert listed["search"] == (
        "map_presentation_forms",
        "strip_tatweel",
        "strip_harakat",
        "strip_quranic_recitation_marks",
        "strip_quranic_pause_marks",
        "strip_bidi_controls",
        "unify_alef",
        "digits_to_ascii",
        "separators_to_ascii",
        "fix_lam_alef_order",
    )


def test_steps_listing_marks_lossy_steps() -> None:
    info = {st.name: st for st in dhad.steps()}
    assert set(info) == {
        "map_presentation_forms",
        "fix_lam_alef_order",
        "strip_tatweel",
        "strip_harakat",
        "strip_quranic_recitation_marks",
        "strip_quranic_pause_marks",
        "strip_bidi_controls",
        "strip_stray_bidi_controls",
        "unify_alef",
        "teh_marbuta_to_heh",
        "alef_maqsura_to_yeh",
        "digits_to_ascii",
        "separators_to_ascii",
    }
    lossy = {name for name, st in info.items() if st.lossy}
    assert lossy == {
        "strip_harakat",
        "strip_quranic_recitation_marks",
        "strip_quranic_pause_marks",
        "unify_alef",
        "teh_marbuta_to_heh",
        "alef_maqsura_to_yeh",
    }
    assert all(st.summary for st in info.values())


def test_no_lossy_letter_step_is_on_in_any_profile() -> None:
    for steps in dhad.profiles().values():
        assert "teh_marbuta_to_heh" not in steps
        assert "alef_maqsura_to_yeh" not in steps


def test_profile_is_required_and_error_lists_choices() -> None:
    with pytest.raises(ProfileError) as excinfo:
        dhad.normalize("text")
    for name in PROFILES:
        assert name in str(excinfo.value)


def test_unknown_profile() -> None:
    with pytest.raises(ProfileError, match="unknown profile 'serch'"):
        dhad.normalize("text", "serch")


def test_unknown_language() -> None:
    with pytest.raises(ProfileError, match="unsupported language 'xx'"):
        dhad.normalize("text", "search", language="xx")


def test_unknown_step_in_enable_or_disable() -> None:
    with pytest.raises(ProfileError, match="unknown step 'strip_everything'"):
        dhad.normalize("text", "search", enable=["strip_everything"])
    with pytest.raises(ProfileError, match="unknown step 'nope'"):
        dhad.normalize("text", "search", disable=["nope"])


def test_step_both_enabled_and_disabled() -> None:
    with pytest.raises(ProfileError, match="both enabled and disabled"):
        dhad.normalize("text", "search", enable=["strip_harakat"], disable=["strip_harakat"])


def test_enable_disable_reject_a_bare_string() -> None:
    with pytest.raises(TypeError, match="list of step names"):
        dhad.normalize("text", "search", disable="strip_harakat")
    with pytest.raises(TypeError, match="list of step names"):
        dhad.normalize("text", "search", enable="unify_alef")


def test_text_must_be_str() -> None:
    with pytest.raises(TypeError):
        dhad.normalize(b"bytes", "search")  # type: ignore[arg-type]


def test_profile_error_is_a_value_error_and_dhad_error() -> None:
    assert issubclass(ProfileError, ValueError)
    assert issubclass(ProfileError, dhad.DhadError)


def test_enable_and_disable_toggle_single_steps() -> None:
    text = "م\u064fح\u064eم\u0651\u064eد مدرسة"
    assert dhad.normalize(text, "search") == "محمد مدرسة"
    assert dhad.normalize(text, "search", disable=["strip_harakat"]) == text
    assert dhad.normalize(text, "search", enable=["teh_marbuta_to_heh"]) == ("محمد مدرسه")


def test_enabled_step_runs_in_global_order() -> None:
    # unify_alef enabled on top of display must still run after presentation forms are
    # mapped, so the alef inside the lam-alef-with-hamza ligature gets unified.
    assert dhad.normalize("ﻷ", "display", enable=["unify_alef"]) == "لا"


# ------------------------------------------------------------ regression strings
MIXED = (
    "ﺍﻟﺘﺎﺭﻳﺨ 1446/05/12 النسبة 25% "
    + LRM
    + LRM
    + "+966 50 123 4567 https://example.com/ملف?x=1 "
    + "\U0001f469"
    + ZWJ
    + "\U0001f4bb می"
    + ZWNJ
    + "خواهم ١٢٣٪"
)


def test_regression_display() -> None:
    expected = (
        "التاريخ 1446/05/12 النسبة 25% "
        + LRM
        + "+966 50 123 4567 https://example.com/ملف?x=1 "
        + "\U0001f469"
        + ZWJ
        + "\U0001f4bb می"
        + ZWNJ
        + "خواهم ١٢٣٪"
    )
    assert dhad.normalize(MIXED, "display") == expected


def test_regression_search() -> None:
    expected = (
        "التاريخ 1446/05/12 النسبة 25% "
        + "+966 50 123 4567 https://example.com/ملف?x=1 "
        + "\U0001f469"
        + ZWJ
        + "\U0001f4bb می"
        + ZWNJ
        + "خواهم 123%"  # Arabic percent sign mapped after 0.1.0a1 (separators_to_ascii)
    )
    assert dhad.normalize(MIXED, "search") == expected


def test_regression_quran_safe_keeps_everything_but_bidi_controls() -> None:
    ayah = "ب\u0650س\u0652م\u0650 ٱلل\u0651\u064eه\u0650 \u06d6"
    assert dhad.normalize(RLM + ayah + PDF, "quran-safe") == ayah


# ------------------------------------------------------------ explain()
def test_explain_reports_each_resolved_step_in_order() -> None:
    text = "أ\u064eـحمد"  # أ\u064eـحمد
    report = dhad.explain(text, "search")
    assert [c.step for c in report] == list(dhad.profiles()["search"])
    assert report[0].before == text
    assert report[-1].after == dhad.normalize(text, "search")
    for previous, current in itertools.pairwise(report):
        assert previous.after == current.before


def test_explain_change_spans() -> None:
    text = "مـد"  # مـد
    report = {c.step: c for c in dhad.explain(text, "embedding")}
    tatweel = report["strip_tatweel"]
    assert tatweel.changed
    assert [(ch.start, ch.old, ch.new) for ch in tatweel.changes] == [(1, "ـ", "")]
    assert not report["strip_bidi_controls"].changed
    assert report["strip_bidi_controls"].changes == ()


def test_explain_validates_like_normalize() -> None:
    with pytest.raises(ProfileError):
        dhad.explain("text")


def test_explain_merges_adjacent_edits_and_uses_step_input_offsets() -> None:
    report = {c.step: c for c in dhad.explain("xxأإآ ـأ", "search")}
    unify = report["unify_alef"]
    # offsets refer to unify_alef's input, which no longer has the tatweel
    assert [(c.start, c.old, c.new) for c in unify.changes] == [
        (2, "أإآ", "ااا"),
        (6, "أ", "ا"),
    ]


def test_explain_is_linear_time() -> None:
    import time

    text = ("أ\u064eـ\u200fﻻ١ abc " * 6000)[:60000]
    start = time.perf_counter()
    dhad.explain(text, "search")
    assert time.perf_counter() - start < 5.0  # quadratic diffing took minutes
