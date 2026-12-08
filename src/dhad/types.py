"""Public data types for loaded documents (docs/DESIGN.md section 4)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = ["Document", "Issue", "Page", "Severity", "Verdict"]

Verdict = Literal["ok", "repaired", "needs_ocr", "mixed", "empty"]
Severity = Literal["info", "warning", "error"]


@dataclass(frozen=True, slots=True)
class Issue:
    """Something dhad noticed or did on a page.

    ``code`` is stable and machine-readable (for example ``"text.garbled_lines"``);
    ``detail`` holds the measured values and the thresholds they were compared
    with, as ``(name, value)`` pairs.
    """

    code: str
    message: str
    severity: Severity
    detail: tuple[tuple[str, str | int | float], ...] = ()


@dataclass(frozen=True, slots=True)
class Page:
    """One page of a document, in logical reading order."""

    number: int  # 1-based
    text: str
    verdict: Verdict
    issues: tuple[Issue, ...]
    source: str  # "text-layer", "rebuilt-from-positions", "plain" or "none"


@dataclass(frozen=True, slots=True)
class Document:
    """A loaded document: its pages and where it came from (file name only)."""

    pages: tuple[Page, ...]
    source: str
    language: str

    @property
    def text(self) -> str:
        """The text of all pages, separated by blank lines."""
        return "\n\n".join(page.text for page in self.pages if page.text)
