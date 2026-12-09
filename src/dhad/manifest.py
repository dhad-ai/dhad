"""dhad.Manifest: how an index was built, so queries can be processed the same way.

A retrieval index silently degrades when documents and queries are normalized
differently (for example harakat stripped from documents but not from
queries). A Manifest records the dhad version, language, profile and the exact
list of steps that ran (after ``enable``/``disable``), plus the tokenizer and
chunk budget, in a small JSON file stored next to the index. ``check()``
compares query-time settings with it; ``normalize()`` applies the recorded
settings to a query.
"""

from __future__ import annotations

import json
import os
import warnings
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from dhad._version import __version__
from dhad.errors import InputError, NormalizationMismatchWarning
from dhad.normalization.api import normalize
from dhad.normalization.profiles import resolve

__all__ = ["FORMAT", "Manifest", "Mismatch"]

FORMAT = 1  # version of the JSON layout


@dataclass(frozen=True, slots=True, kw_only=True)
class Mismatch:
    """One difference between an index's settings and a query's."""

    field: str  # "language", "steps", "tokenizer" or "dhad_version"
    index: str  # the value recorded for the index
    query: str  # the value at query time
    message: str
    severity: Literal["warning", "info"] = "warning"


def _step_names(
    profile: str, language: str, enable: Iterable[str], disable: Iterable[str]
) -> tuple[str, ...]:
    steps = resolve(profile, language=language, enable=enable, disable=disable)
    return tuple(s.info.name for s in steps)


def _check_budget(max_tokens: Any, overlap: Any, error: type[Exception]) -> None:
    for name, value in (("max_tokens", max_tokens), ("overlap", overlap)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
            raise error(f"{name} must be an integer or None")
    if max_tokens is not None and max_tokens < 1:
        raise error("max_tokens must be positive")
    if overlap is not None and (overlap < 0 or (max_tokens is not None and overlap >= max_tokens)):
        raise error("overlap must be from 0 to max_tokens - 1")


@dataclass(frozen=True, slots=True, kw_only=True)
class Manifest:
    """Normalization and chunking settings of an index.

    ``Manifest(profile="search")`` resolves and records the steps that profile
    runs in this dhad version. ``steps`` and ``dhad_version`` are filled in by
    dhad (they cannot be passed); ``load``/``from_dict`` restore them from a file.
    """

    profile: str
    language: str = "ar"
    enable: Sequence[str] = ()  # stored as a tuple
    disable: Sequence[str] = ()  # stored as a tuple
    tokenizer: str | None = None
    max_tokens: int | None = None
    overlap: int | None = None
    steps: tuple[str, ...] = field(init=False)
    dhad_version: str = field(init=False)

    def __post_init__(self) -> None:
        for label, names in (("enable", self.enable), ("disable", self.disable)):
            if isinstance(names, str):
                raise TypeError(f"{label} must be a list of step names, not a str: [{names!r}]")
        object.__setattr__(self, "enable", tuple(self.enable))
        object.__setattr__(self, "disable", tuple(self.disable))
        _check_budget(self.max_tokens, self.overlap, ValueError)
        steps = _step_names(self.profile, self.language, self.enable, self.disable)  # validates
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "dhad_version", __version__)

    # ------------------------------------------------------------ query time
    def check(
        self,
        profile: str,
        *,
        language: str = "ar",
        enable: Iterable[str] = (),
        disable: Iterable[str] = (),
        tokenizer: str | None = None,
        warn: bool = True,
    ) -> list[Mismatch]:
        """Differences between these index settings and the given query settings.

        Steps are compared, not profile names: ``search`` with a step disabled is
        a different normalization. A different dhad version is reported as
        ``info`` (steps can change behaviour between versions). With ``warn``,
        a ``NormalizationMismatchWarning`` is emitted when there is any
        ``warning``-severity mismatch.
        """
        found: list[Mismatch] = []
        if language != self.language:
            found.append(
                Mismatch(
                    field="language",
                    index=self.language,
                    query=language,
                    message=f"index language {self.language!r}, query language {language!r}",
                )
            )
        query_steps = _step_names(profile, language, enable, disable)
        if query_steps != self.steps:
            missing = [s for s in self.steps if s not in query_steps]
            extra = [s for s in query_steps if s not in self.steps]
            parts = []
            if missing:
                parts.append(f"not applied to queries: {', '.join(missing)}")
            if extra:
                parts.append(f"applied to queries only: {', '.join(extra)}")
            found.append(
                Mismatch(
                    field="steps",
                    index=", ".join(self.steps),
                    query=", ".join(query_steps),
                    message="queries are normalized differently from the index ("
                    + "; ".join(parts or ["same steps, different order"])
                    + ")",
                )
            )
        if tokenizer is not None and self.tokenizer is not None and tokenizer != self.tokenizer:
            found.append(
                Mismatch(
                    field="tokenizer",
                    index=self.tokenizer,
                    query=tokenizer,
                    message=f"index chunked with {self.tokenizer!r}, query uses {tokenizer!r}",
                )
            )
        if self.dhad_version != __version__:
            found.append(
                Mismatch(
                    field="dhad_version",
                    index=self.dhad_version,
                    query=__version__,
                    message=f"index built with dhad {self.dhad_version}, this is {__version__}",
                    severity="info",
                )
            )
        if warn and any(m.severity == "warning" for m in found):
            warnings.warn(
                "; ".join(m.message for m in found if m.severity == "warning"),
                NormalizationMismatchWarning,
                stacklevel=2,
            )
        return found

    def normalize(self, text: str) -> str:
        """Normalize ``text`` (a query) with the index's settings.

        Warns with ``NormalizationMismatchWarning`` if this dhad version resolves
        the recorded profile to different steps than the ones recorded.
        """
        now = _step_names(self.profile, self.language, self.enable, self.disable)
        if now != self.steps:
            warnings.warn(
                f"this dhad version ({__version__}) runs other steps for this profile than "
                f"the index recorded (dhad {self.dhad_version}): {', '.join(now)} instead of "
                f"{', '.join(self.steps)}",
                NormalizationMismatchWarning,
                stacklevel=2,
            )
        return normalize(
            text, self.profile, language=self.language, enable=self.enable, disable=self.disable
        )

    # ------------------------------------------------------------ files
    def to_dict(self) -> dict[str, Any]:
        """A JSON-ready dict (``format`` names the layout version)."""
        return {
            "format": FORMAT,
            "dhad_version": self.dhad_version,
            "language": self.language,
            "profile": self.profile,
            "enable": list(self.enable),
            "disable": list(self.disable),
            "steps": list(self.steps),
            "tokenizer": self.tokenizer,
            "max_tokens": self.max_tokens,
            "overlap": self.overlap,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Manifest:
        """Rebuild a Manifest from ``to_dict`` output; raises InputError if malformed."""
        if not isinstance(data, Mapping):
            raise InputError("a manifest must be a JSON object")
        if type(data.get("format")) is not int or data.get("format") != FORMAT:
            raise InputError(
                f"unsupported manifest format {data.get('format')!r}; this dhad reads {FORMAT}"
            )

        def get(key: str, kind: type | tuple[type, ...], default: Any = None) -> Any:
            value = data.get(key, default)
            if not isinstance(value, kind) or (isinstance(value, bool) and kind is not bool):
                raise InputError(f"manifest field {key!r} is missing or has the wrong type")
            return value

        def names(key: str) -> tuple[str, ...]:
            value = get(key, list, [])
            if not all(isinstance(v, str) for v in value):
                raise InputError(f"manifest field {key!r} must be a list of strings")
            return tuple(value)

        if not isinstance(data.get("steps"), list):
            raise InputError("manifest field 'steps' is missing or has the wrong type")
        values: dict[str, Any] = {
            "profile": get("profile", str),
            "language": get("language", str),
            "enable": names("enable"),
            "disable": names("disable"),
            "tokenizer": get("tokenizer", (str, type(None))),
            "max_tokens": get("max_tokens", (int, type(None))),
            "overlap": get("overlap", (int, type(None))),
            "steps": names("steps"),  # may be empty: a profile with every step disabled
            "dhad_version": get("dhad_version", str),
        }
        _check_budget(values["max_tokens"], values["overlap"], InputError)
        # Restored as recorded, without resolving: the profile may have changed since.
        manifest = cls.__new__(cls)
        for key, value in values.items():
            object.__setattr__(manifest, key, value)
        return manifest

    def save(self, path: str | os.PathLike[str]) -> None:
        """Write the manifest as UTF-8 JSON."""
        text = json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"
        Path(path).write_text(text, encoding="utf-8")

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> Manifest:
        """Read a manifest written by ``save``; raises InputError if unreadable."""
        file = Path(path)
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise InputError(f"could not read the manifest {file.name}: {exc}") from exc
        return cls.from_dict(data)
