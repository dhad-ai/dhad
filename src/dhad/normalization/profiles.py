"""Step and profile registry, keyed by language.

A profile is a *set* of steps. The steps a call runs (profile + enable -
disable) are always sorted into the language's single global order, so the
same set of steps always behaves the same (DESIGN.md section 6).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from dhad.errors import ProfileError
from dhad.normalization import steps as s

__all__ = ["Step", "StepInfo", "profiles", "resolve", "steps"]


@dataclass(frozen=True, slots=True)
class StepInfo:
    """Public description of a normalization step."""

    name: str
    lossy: bool
    summary: str


@dataclass(frozen=True, slots=True)
class Step:
    info: StepInfo
    func: Callable[[str], str]
    edits: Callable[[str], list[s.Edit]]


def _step(func: Callable[[str], str], *, lossy: bool, summary: str) -> Step:
    return Step(StepInfo(func.__name__, lossy, summary), func, s.EDITS[func.__name__])


# The global order. Reasons: presentation forms are mapped first because they
# expand into tatweel, harakat and alef variants; tatweel, harakat and Quranic marks are
# removed before bidi controls so the stray-control step sees the final neighbours; bidi
# controls are removed before unify_alef so "alef, control, hamza" is unified;
# fix_lam_alef_order runs last, because every deletion or unification before it can
# complete its pattern (running it earlier made normalize() non-idempotent).
_AR_STEPS: tuple[Step, ...] = (
    _step(s.map_presentation_forms, lossy=False, summary="presentation forms to base letters"),
    _step(s.strip_tatweel, lossy=False, summary="remove tatweel U+0640"),
    _step(s.strip_harakat, lossy=True, summary="remove harakat and superscript alef"),
    _step(
        s.strip_quranic_recitation_marks,
        lossy=True,
        summary="remove Uthmani recitation marks (sukun shape, open tanween, small madd letters)",
    ),
    _step(s.strip_quranic_pause_marks, lossy=True, summary="remove Quranic pause (waqf) marks"),
    _step(s.strip_bidi_controls, lossy=False, summary="remove all 12 bidi controls"),
    _step(
        s.strip_stray_bidi_controls,
        lossy=False,
        summary="remove only bidi controls that have no effect",
    ),
    _step(s.unify_alef, lossy=True, summary="map alef variants to bare alef"),
    _step(s.teh_marbuta_to_heh, lossy=True, summary="map teh marbuta to heh"),
    _step(s.alef_maqsura_to_yeh, lossy=True, summary="map alef maqsura to yeh"),
    _step(s.digits_to_ascii, lossy=False, summary="Arabic-Indic digits to 0-9"),
    _step(
        s.separators_to_ascii,
        lossy=False,
        summary="Arabic decimal and thousands separators and percent sign to . , %",
    ),
    _step(s.fix_lam_alef_order, lossy=False, summary="restore lam-alef stored alef-first"),
)

_AR_PROFILES: dict[str, frozenset[str]] = {
    "quran-safe": frozenset({"strip_bidi_controls"}),
    "display": frozenset(
        {"map_presentation_forms", "fix_lam_alef_order", "strip_stray_bidi_controls"}
    ),
    "embedding": frozenset(
        {"map_presentation_forms", "fix_lam_alef_order", "strip_bidi_controls", "strip_tatweel"}
    ),
    "search": frozenset(
        {
            "map_presentation_forms",
            "fix_lam_alef_order",
            "strip_bidi_controls",
            "strip_tatweel",
            "strip_harakat",
            "strip_quranic_recitation_marks",
            "strip_quranic_pause_marks",
            "unify_alef",
            "digits_to_ascii",
            "separators_to_ascii",
        }
    ),
}

_REGISTRY: dict[str, tuple[tuple[Step, ...], dict[str, frozenset[str]]]] = {
    "ar": (_AR_STEPS, _AR_PROFILES),
}


def _language(language: str) -> tuple[tuple[Step, ...], dict[str, frozenset[str]]]:
    try:
        return _REGISTRY[language]
    except KeyError:
        supported = ", ".join(sorted(_REGISTRY))
        raise ProfileError(f"unsupported language {language!r}; supported: {supported}") from None


def steps(language: str = "ar") -> tuple[StepInfo, ...]:
    """All normalization steps for a language, in the order they run."""
    ordered, _ = _language(language)
    return tuple(step.info for step in ordered)


def profiles(language: str = "ar") -> dict[str, tuple[str, ...]]:
    """Profile name -> the step names it runs, in order."""
    ordered, named = _language(language)
    return {
        name: tuple(step.info.name for step in ordered if step.info.name in members)
        for name, members in named.items()
    }


def resolve(
    profile: str | None,
    *,
    language: str,
    enable: Iterable[str],
    disable: Iterable[str],
) -> tuple[Step, ...]:
    """The steps to run for a call, validated and in global order."""
    ordered, named = _language(language)
    choices = ", ".join(sorted(named))
    if profile is None:
        raise ProfileError(f"choose a normalization profile: {choices}")
    if profile not in named:
        raise ProfileError(f"unknown profile {profile!r}; choose one of: {choices}")
    for label, names in (("enable", enable), ("disable", disable)):
        if isinstance(names, str):
            raise TypeError(f"{label} must be a list of step names, not a str: [{names!r}]")
    known = {step.info.name for step in ordered}
    enabled, disabled = set(enable), set(disable)
    for name in sorted(enabled | disabled):
        if name not in known:
            raise ProfileError(f"unknown step {name!r}; steps are: {', '.join(sorted(known))}")
    both = enabled & disabled
    if both:
        raise ProfileError(f"step(s) both enabled and disabled: {', '.join(sorted(both))}")
    active = (named[profile] | enabled) - disabled
    return tuple(step for step in ordered if step.info.name in active)
