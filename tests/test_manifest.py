"""dhad.Manifest: record how an index was built; flag queries processed differently."""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import pytest

import dhad
from dhad.errors import InputError, ProfileError


def quiet_check(m: dhad.Manifest, *args: object, **kwargs: object) -> list[dhad.Mismatch]:
    return m.check(*args, warn=False, **kwargs)  # type: ignore[arg-type]


# ------------------------------------------------------------ creation
def test_records_version_and_resolved_steps() -> None:
    m = dhad.Manifest(profile="search")
    assert m.dhad_version == dhad.__version__
    assert m.steps == dhad.profiles()["search"]
    assert m.language == "ar"


def test_enable_and_disable_change_the_steps() -> None:
    m = dhad.Manifest(profile="search", disable=["strip_harakat"])
    assert "strip_harakat" not in m.steps
    assert m.disable == ("strip_harakat",)


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ProfileError):
        dhad.Manifest(profile="nope")


def test_chunk_settings_are_recorded() -> None:
    m = dhad.Manifest(profile="embedding", tokenizer="o200k_base", max_tokens=512, overlap=64)
    assert (m.tokenizer, m.max_tokens, m.overlap) == ("o200k_base", 512, 64)


# ------------------------------------------------------------ files
def test_save_and_load_round_trip(tmp_path: Path) -> None:
    m = dhad.Manifest(profile="search", disable=["unify_alef"], tokenizer="chars", max_tokens=300)
    path = tmp_path / "index.dhad.json"
    m.save(path)
    assert dhad.Manifest.load(path) == m
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == 1
    assert data["steps"] == list(m.steps)


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        json.dumps({"format": 1}),
        json.dumps({"format": 99, "profile": "search"}),
        json.dumps({"format": 1, "profile": "search", "language": "ar", "steps": "x"}),
    ],
)
def test_bad_files_are_input_errors(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(InputError):
        dhad.Manifest.load(path)


# ------------------------------------------------------------ check
def test_same_settings_match() -> None:
    m = dhad.Manifest(profile="search")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert m.check("search") == []


def test_a_different_profile_is_flagged_and_warns() -> None:
    m = dhad.Manifest(profile="search")
    with pytest.warns(dhad.NormalizationMismatchWarning):
        (mismatch,) = m.check("embedding")
    assert mismatch.field == "steps"
    assert "strip_harakat" in mismatch.message


def test_a_disabled_step_is_flagged_even_with_the_same_profile_name() -> None:
    m = dhad.Manifest(profile="search", disable=["strip_harakat"])
    (mismatch,) = quiet_check(m, "search")
    assert mismatch.field == "steps"


def test_language_and_tokenizer_are_compared() -> None:
    m = dhad.Manifest(profile="search", tokenizer="o200k_base")
    fields = {x.field for x in quiet_check(m, "search", tokenizer="cl100k_base")}
    assert fields == {"tokenizer"}
    assert quiet_check(m, "search") == []  # no tokenizer given: not compared


def test_another_dhad_version_is_reported_without_a_warning() -> None:
    m = dhad.Manifest(profile="search")
    old = dhad.Manifest.from_dict({**m.to_dict(), "dhad_version": "0.0.0"})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        (mismatch,) = old.check("search")
    assert (mismatch.field, mismatch.severity) == ("dhad_version", "info")


# ------------------------------------------------------------ normalize like the index
def test_normalize_applies_the_recorded_settings() -> None:
    m = dhad.Manifest(profile="search", disable=["unify_alef"])
    text = "إ\u0650لى الأمام"
    assert m.normalize(text) == dhad.normalize(text, "search", disable=["unify_alef"])


def test_normalize_warns_when_this_version_resolves_other_steps() -> None:
    m = dhad.Manifest(profile="search")
    changed = dhad.Manifest.from_dict({**m.to_dict(), "steps": ["strip_tatweel"]})
    with pytest.warns(dhad.NormalizationMismatchWarning):
        changed.normalize("نص")


def test_a_manifest_saved_with_the_0_1_0a1_search_steps_reports_a_mismatch() -> None:
    m = dhad.Manifest(profile="search")
    old_steps = [step for step in m.steps if step != "separators_to_ascii"]
    assert len(old_steps) == len(m.steps) - 1  # the step is in today's search profile
    old = dhad.Manifest.from_dict({**m.to_dict(), "steps": old_steps})
    mismatches = quiet_check(old, "search")
    assert any(x.field == "steps" and "separators_to_ascii" in x.message for x in mismatches)


# ------------------------------------------------------------ review regressions
def test_a_profile_with_every_step_disabled_round_trips(tmp_path: Path) -> None:
    only = dhad.profiles()["quran-safe"]
    m = dhad.Manifest(profile="quran-safe", disable=list(only))
    assert m.steps == ()
    m.save(tmp_path / "m.json")
    assert dhad.Manifest.load(tmp_path / "m.json") == m


def test_steps_and_version_cannot_be_passed() -> None:
    with pytest.raises(TypeError):
        dhad.Manifest(profile="search", steps=("bogus",))  # type: ignore[call-arg]


@pytest.mark.parametrize(("max_tokens", "overlap"), [(0, None), (-5, None), (10, 10), (10, -1)])
def test_bad_budgets_are_rejected(max_tokens: int, overlap: int | None) -> None:
    with pytest.raises(ValueError):
        dhad.Manifest(profile="search", max_tokens=max_tokens, overlap=overlap)


def test_format_must_be_the_integer_one() -> None:
    data = {**dhad.Manifest(profile="search").to_dict(), "format": True}
    with pytest.raises(InputError):
        dhad.Manifest.from_dict(data)


@pytest.mark.parametrize("field", ["enable", "disable"])
def test_a_bare_string_is_not_split_into_letters(field: str) -> None:
    with pytest.raises(TypeError, match="list of step names"):
        dhad.Manifest(profile="search", **{field: "unify_alef"})  # type: ignore[arg-type]
