"""The built-in OCR provider: Tesseract through tesserocr (``pip install "dhad[ocr]"``).

Measured as the most accurate and fastest CPU option on Arabic pages
(DECISIONS.md, ADR-0029). Weak spot: Latin words inside Arabic lines.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from dhad.errors import MissingExtraError, ProviderError
from dhad.ocr.base import OcrImage, OcrResult
from dhad.ocr.models import tessdata_for

__all__ = ["TesseractOcr", "tesseract"]

_APIS: dict[tuple[str, str], tuple[Any, threading.Lock]] = {}
_APIS_LOCK = threading.Lock()


def _tesserocr() -> Any:
    try:
        import tesserocr
    except ImportError as exc:
        raise MissingExtraError('OCR needs the optional extra: pip install "dhad[ocr]"') from exc
    return tesserocr


def _api(tessdata: str, lang: str) -> tuple[Any, threading.Lock]:
    with _APIS_LOCK:
        if (tessdata, lang) not in _APIS:
            tesserocr = _tesserocr()
            try:
                api = tesserocr.PyTessBaseAPI(path=tessdata, lang=lang)
            except RuntimeError as exc:
                raise ProviderError(f"Tesseract could not start with {lang!r}: {exc}") from exc
            _APIS[(tessdata, lang)] = (api, threading.Lock())
        return _APIS[(tessdata, lang)]


@dataclass(frozen=True, slots=True, kw_only=True)
class TesseractOcr:
    """Tesseract with a resolved model folder. Create it with :func:`tesseract`."""

    languages: tuple[str, ...]
    tessdata: str
    dpi: int = 300

    @property
    def name(self) -> str:
        return "tesseract:" + "+".join(self.languages)

    def recognize(self, image: OcrImage) -> OcrResult:
        api, lock = _api(self.tessdata, "+".join(self.languages))
        with lock:  # one Tesseract instance is not thread-safe
            if image.path is not None:
                api.SetImageFile(image.path)
            elif image.pixels is not None:
                api.SetImageBytes(
                    image.pixels, image.width, image.height, 1, image.bytes_per_line or image.width
                )
            else:
                raise ProviderError("an OcrImage needs a path or pixels")
            if image.dpi:  # 0: an image file; Tesseract reads its resolution
                api.SetSourceResolution(image.dpi)
            text = api.GetUTF8Text()
            confidence = float(api.MeanTextConf())
        return OcrResult(text=text.strip("\n"), confidence=confidence)

    def to_spec(self) -> dict[str, Any]:
        """Plain data, so the worker process can rebuild this provider."""
        return {
            "kind": "tesseract",
            "languages": list(self.languages),
            "tessdata": self.tessdata,
            "dpi": self.dpi,
        }

    @classmethod
    def from_spec(cls, spec: dict[str, Any]) -> TesseractOcr:
        return cls(
            languages=tuple(spec["languages"]), tessdata=str(spec["tessdata"]), dpi=int(spec["dpi"])
        )


def tesseract(
    *,
    languages: Sequence[str] = ("ara",),
    tessdata: str | os.PathLike[str] | None = None,
    allow_download: bool = False,
    dpi: int = 300,
) -> TesseractOcr:
    """The Tesseract OCR provider, ready to pass to ``dhad.load(path, ocr=...)``.

    Args:
        languages: Tesseract language codes; ``("ara",)`` by default. Only
            ``"ara"`` can be downloaded by dhad (pinned); others need ``tessdata``.
        tessdata: a folder with ``<language>.traineddata`` files. Default: dhad's
            cache folder (``DHAD_CACHE_DIR`` or the platform's user cache).
        allow_download: download a missing pinned model (logged, SHA-256 checked).
            Default False: no network.
        dpi: resolution PDF pages are rendered at for OCR.

    Raises:
        MissingExtraError: tesserocr is not installed (``dhad[ocr]``).
        ProviderError: a model is missing, cannot be downloaded or fails its check.
    """
    _tesserocr()
    if isinstance(languages, str):
        raise ValueError('languages must be a list, e.g. ["ara"], not a str')
    langs = tuple(languages)
    if not langs:
        raise ValueError('languages must be a non-empty list, e.g. ["ara"]')
    if not 72 <= dpi <= 600:
        raise ValueError("dpi must be from 72 to 600")
    folder = tessdata_for(langs, tessdata, allow_download)
    return TesseractOcr(languages=langs, tessdata=folder, dpi=dpi)
