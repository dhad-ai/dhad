"""Resource limits for loading untrusted files."""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = ["DEFAULT_LIMITS", "Limits"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Limits:
    """Limits checked by ``dhad.load``.

    * ``max_file_bytes``, ``max_pages``: exceeding them raises ``ResourceLimitError``.
    * ``max_chars_per_page``: a page with more characters is not read (issue
      ``page.too_large``); this bounds the memory and time spent per page.
    * ``page_timeout_s``: with ``isolate=True`` (the default for PDFs), a page that
      takes longer is abandoned and the worker process restarted (``page.timeout``).
    * ``max_consecutive_timeouts``: after this many timeouts in a row the remaining
      pages are skipped (``page.skipped``): a file of slow pages fails fast.
    * ``max_ocr_pixels``: a page is rendered for OCR at a lower resolution if needed
      to stay under this many pixels; an image file declaring more is not read
      (``ocr.too_large``). This caps the rendered page, not the memory PDFium
      uses while decoding images embedded in it.
    * ``max_total_s``: reading stops when the whole document has taken this long;
      the remaining pages are skipped (``page.skipped``). Checked between pages;
      with ``isolate=True`` opening the file, each page's time limit and each
      worker restart are also cut to the time left, so the overrun is a few
      seconds (stopping a worker). With ``isolate=False`` a slow page can overrun it.
    """

    max_file_bytes: int = 100 * 1024 * 1024  # 100 MiB
    max_pages: int = 2000
    max_chars_per_page: int = 100_000
    page_timeout_s: float = 30.0
    max_consecutive_timeouts: int = 3
    max_total_s: float = 600.0
    max_ocr_pixels: int = 50_000_000

    def __post_init__(self) -> None:
        values = (
            self.max_file_bytes,
            self.max_pages,
            self.max_chars_per_page,
            self.page_timeout_s,
            self.max_consecutive_timeouts,
            self.max_total_s,
            self.max_ocr_pixels,
        )
        if any(isinstance(v, bool) or not isinstance(v, int | float) for v in values):
            raise ValueError("limits must be numbers")
        if any(not math.isfinite(v) or v <= 0 for v in values):
            raise ValueError("limits must be positive and finite")


DEFAULT_LIMITS = Limits()
