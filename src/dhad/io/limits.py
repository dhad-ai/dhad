"""Resource limits for loading untrusted files."""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["DEFAULT_LIMITS", "Limits"]


@dataclass(frozen=True, slots=True)
class Limits:
    """Limits checked by ``dhad.load``; exceeding one raises ``ResourceLimitError``.

    The per-page timeout applies when pages are read in a separate process
    (``load(..., isolate=True)``, the default for PDFs): a page that takes longer
    is abandoned, the worker process is stopped, and the page gets the issue
    ``page.timeout``.
    """

    max_file_bytes: int = 100 * 1024 * 1024  # 100 MiB
    max_pages: int = 2000
    page_timeout_s: float = 30.0

    def __post_init__(self) -> None:
        if self.max_file_bytes <= 0 or self.max_pages <= 0 or self.page_timeout_s <= 0:
            raise ValueError("limits must be positive")


DEFAULT_LIMITS = Limits()
