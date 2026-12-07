"""dhad: Arabic-correct text for AI pipelines.

Phase 0 scaffold: the public API is designed in ``docs/DESIGN.md`` and is not
implemented yet.
"""

from __future__ import annotations

from dhad._version import __version__
from dhad.errors import DhadError

__all__ = ["DhadError", "__version__"]
