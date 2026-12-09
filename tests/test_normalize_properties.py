"""Property-based tests (hypothesis) for the hard rules on normalization."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

import dhad
from dhad.normalization import steps as s

BIDI = "\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
STEP_NAMES = sorted(st_.name for st_ in dhad.steps())

# Text that stresses the interesting parts: Arabic, presentation forms, all bidi
# controls, ZWJ/ZWNJ, Latin, digits, punctuation, newlines, emoji.
arabic_text = st.text(
    alphabet=st.one_of(
        st.characters(min_codepoint=0x0600, max_codepoint=0x06FF),
        st.characters(min_codepoint=0xFB50, max_codepoint=0xFDFF),
        st.characters(min_codepoint=0xFE70, max_codepoint=0xFEFF),
        st.characters(min_codepoint=0x0870, max_codepoint=0x08FF),  # Arabic Extended-A/B
        # every bidi paragraph separator (class B) besides the newline below
        st.sampled_from([chr(c) for c in (0x0D, 0x1C, 0x1D, 0x1E, 0x85, 0x2029)]),
        st.sampled_from(BIDI + "\u200c\u200d\ufeff"),
        st.sampled_from("abcXYZ 0123456789/.,:%()[]«»-\n"),
        st.sampled_from(["\U0001f469", "\U0001f4bb", "\U0001f1f8"]),
    ),
    max_size=80,
)


@given(arabic_text, st.sampled_from(["display", "embedding", "search", "quran-safe"]))
def test_every_profile_is_idempotent(text: str, profile: str) -> None:
    once = dhad.normalize(text, profile)
    assert dhad.normalize(once, profile) == once


DISPLAY = set(dhad.profiles()["display"])


@given(arabic_text, st.sets(st.sampled_from(STEP_NAMES)))
def test_any_combination_of_steps_is_idempotent(text: str, wanted: set[str]) -> None:
    # Reach any set of steps, including the empty set, from the display profile.
    enable, disable = sorted(wanted - DISPLAY), sorted(DISPLAY - wanted)
    once = dhad.normalize(text, "display", enable=enable, disable=disable)
    assert dhad.normalize(once, "display", enable=enable, disable=disable) == once


@given(arabic_text)
def test_each_steps_edits_reproduce_its_output(text: str) -> None:
    for name in STEP_NAMES:
        out, cursor = [], 0
        for start, end, new in s.EDITS[name](text):
            assert start >= cursor, name  # sorted, non-overlapping
            out.append(text[cursor:start])
            out.append(new)
            cursor = end
        out.append(text[cursor:])
        assert "".join(out) == getattr(s, name)(text), name


@given(arabic_text)
def test_each_step_is_idempotent(text: str) -> None:
    for name in STEP_NAMES:
        step = getattr(s, name)
        once = step(text)
        assert step(once) == once, name


@given(arabic_text)
def test_quran_safe_changes_nothing_but_bidi_controls(text: str) -> None:
    expected = "".join(ch for ch in text if ch not in BIDI)
    assert dhad.normalize(text, "quran-safe") == expected


@given(arabic_text, st.sampled_from(["display", "embedding", "search", "quran-safe"]))
def test_zwnj_and_zwj_are_never_removed(text: str, profile: str) -> None:
    out = dhad.normalize(text, profile)
    assert out.count("\u200c") == text.count("\u200c")
    assert out.count("\u200d") == text.count("\u200d")


@given(arabic_text)
def test_display_only_removes_bidi_controls_beyond_presentation_forms(text: str) -> None:
    mapped = s.map_presentation_forms(text)
    out = dhad.normalize(text, "display")
    assert "".join(c for c in out if c not in BIDI) == "".join(c for c in mapped if c not in BIDI)


@given(arabic_text, st.sampled_from(["display", "embedding", "search"]))
def test_explain_chain_matches_normalize(text: str, profile: str) -> None:
    report = dhad.explain(text, profile)
    assert report[0].before == text
    assert report[-1].after == dhad.normalize(text, profile)
    for change in report:
        rebuilt = []
        cursor = 0
        for ch in change.changes:
            rebuilt.append(change.before[cursor : ch.start])
            assert change.before[ch.start : ch.start + len(ch.old)] == ch.old
            rebuilt.append(ch.new)
            cursor = ch.start + len(ch.old)
        rebuilt.append(change.before[cursor:])
        assert "".join(rebuilt) == change.after


# A small alphabet that actually builds the patterns steps react to (alef forms,
# lam, one-letter prefixes, tatweel, marks, bidi controls), so interactions
# between steps are found: the wide alphabet above almost never produces them
# (a review found non-idempotent inputs it had missed, 2026-12-10).
dense_text = st.text(
    alphabet=st.sampled_from(
        "\u0627\u0623\u0625\u0622\u0671\u0644\u0648\u0641\u0628\u0643\u0647\u0649\u0629"
        "\u0640\u064e\u064f\u0650\u0651\u0652\u0670 "
        + BIDI
        + "\ufefb\ufef7\ufef9\ufef5"  # lam-alef presentation forms
    ),
    max_size=12,
)


@given(dense_text, st.sets(st.sampled_from(STEP_NAMES)))
def test_steps_are_idempotent_on_dense_patterns(text: str, wanted: set[str]) -> None:
    enable, disable = sorted(wanted - DISPLAY), sorted(DISPLAY - wanted)
    once = dhad.normalize(text, "display", enable=enable, disable=disable)
    assert dhad.normalize(once, "display", enable=enable, disable=disable) == once


@given(dense_text, st.sampled_from(["display", "embedding", "search", "quran-safe"]))
def test_profiles_are_idempotent_on_dense_patterns(text: str, profile: str) -> None:
    once = dhad.normalize(text, profile)
    assert dhad.normalize(once, profile) == once
