"""OCR for pages without a usable text layer: ``dhad.load(path, ocr=dhad.ocr.tesseract())``."""

from __future__ import annotations

from dhad.ocr._tesseract import TesseractOcr, tesseract
from dhad.ocr.base import OcrImage, OcrProvider, OcrResult

__all__ = ["OcrImage", "OcrProvider", "OcrResult", "TesseractOcr", "tesseract"]
