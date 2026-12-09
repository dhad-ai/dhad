"""OCR for pages without a usable text layer.

``dhad.load(path, ocr=dhad.ocr.tesseract())`` (fast, CPU, ``pip install "dhad[ocr]"``) or
``dhad.load(path, ocr=dhad.ocr.nuqta())`` (more accurate, a model served by Ollama).
"""

from __future__ import annotations

from dhad.ocr._ollama import OllamaOcr, nuqta
from dhad.ocr._tesseract import TesseractOcr, tesseract
from dhad.ocr.base import OcrImage, OcrProvider, OcrResult

__all__ = [
    "OcrImage",
    "OcrProvider",
    "OcrResult",
    "OllamaOcr",
    "TesseractOcr",
    "nuqta",
    "tesseract",
]
