"""The OCR provider protocol: what dhad.load() needs from an OCR engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = ["OcrImage", "OcrProvider", "OcrResult"]


@dataclass(frozen=True, slots=True, kw_only=True)
class OcrImage:
    """One page image: an image file (``path``), or 8-bit grayscale ``pixels``.

    For pixels, ``bytes_per_line`` may exceed ``width`` (row padding). ``dpi`` is
    the resolution the page was rendered at (or the file declares).
    """

    path: str | None = None
    pixels: bytes | None = None
    width: int = 0
    height: int = 0
    bytes_per_line: int = 0
    dpi: int = 300


@dataclass(frozen=True, slots=True, kw_only=True)
class OcrResult:
    """Recognized text, lines separated by newlines, in logical (reading) order if possible.

    ``confidence`` is the engine's mean confidence from 0 to 100, if it reports one.
    """

    text: str
    confidence: float | None = None


@runtime_checkable
class OcrProvider(Protocol):
    """Anything with a ``name`` and ``recognize(image) -> OcrResult`` can be passed to load()."""

    @property
    def name(self) -> str: ...

    def recognize(self, image: OcrImage) -> OcrResult: ...
