"""normalize() and explain()."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from dhad.normalization.profiles import Step, resolve

__all__ = ["Change", "StepChange", "explain", "normalize"]


@dataclass(frozen=True, slots=True)
class Change:
    """One edit made by a step.

    ``old`` at code-point offset ``start`` of *that step's input* (``StepChange.before``,
    not the original text) became ``new``. Adjacent edits are merged, so each
    ``Change`` is a maximal run of changed characters.
    """

    start: int
    old: str
    new: str


@dataclass(frozen=True, slots=True)
class StepChange:
    """What one step did: its input, its output and the edits between them."""

    step: str
    before: str
    after: str
    changes: tuple[Change, ...]

    @property
    def changed(self) -> bool:
        return self.before != self.after


def _plan(
    text: str,
    profile: str | None,
    language: str,
    enable: Iterable[str],
    disable: Iterable[str],
) -> tuple[Step, ...]:
    if not isinstance(text, str):
        raise TypeError(f"text must be str, not {type(text).__name__}")
    return resolve(profile, language=language, enable=enable, disable=disable)


def normalize(
    text: str,
    profile: str | None = None,
    *,
    language: str = "ar",
    enable: Iterable[str] = (),
    disable: Iterable[str] = (),
) -> str:
    """Normalize ``text`` with a named profile.

    Args:
        text: the text to normalize.
        profile: one of ``"display"``, ``"embedding"``, ``"search"``,
            ``"quran-safe"``. Required: there is no default, so the choice is
            always visible. ``dhad.profiles()`` lists the steps of each.
        language: only ``"ar"`` for now.
        enable: extra step names to run on top of the profile.
        disable: step names of the profile to skip.

    Raises:
        ProfileError: missing or unknown profile, language or step.
        TypeError: ``text`` is not a ``str``.
    """
    for step in _plan(text, profile, language, enable, disable):
        text = step.func(text)
    return text


def _changes(text: str, edits: list[tuple[int, int, str]]) -> tuple[Change, ...]:
    """Merge a step's sorted, non-overlapping edits into maximal runs. Linear time."""
    runs: list[tuple[int, int, list[str]]] = []  # (start, end, replacement parts)
    for start, end, new in edits:
        if runs and runs[-1][1] == start:
            first, _, parts = runs[-1]
            parts.append(new)
            runs[-1] = (first, end, parts)
        else:
            runs.append((start, end, [new]))
    return tuple(Change(start, text[start:end], "".join(parts)) for start, end, parts in runs)


def explain(
    text: str,
    profile: str | None = None,
    *,
    language: str = "ar",
    enable: Iterable[str] = (),
    disable: Iterable[str] = (),
) -> tuple[StepChange, ...]:
    """Run ``normalize`` step by step and report what each step changed.

    Takes the same arguments as :func:`normalize`. Returns one ``StepChange``
    per step that ran, in order; steps that changed nothing have no changes.
    """
    report = []
    for step in _plan(text, profile, language, enable, disable):
        after = step.func(text)
        changes = _changes(text, step.edits(text)) if after != text else ()
        report.append(StepChange(step.info.name, text, after, changes))
        text = after
    return tuple(report)
