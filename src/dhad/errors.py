"""Exception hierarchy for dhad.

Every exception raised deliberately by dhad derives from :class:`DhadError`, so
callers can catch one type. The hierarchy is described in ``docs/DESIGN.md``.
Phase 0 defines only the classes; behaviour arrives with the modules that raise
them.
"""

from __future__ import annotations

__all__ = [
    "DhadError",
    "InputError",
    "MissingExtraError",
    "OrderRepairError",
    "ProfileError",
    "ProviderError",
    "ResourceLimitError",
    "TokenizerError",
    "UnsupportedFormatError",
]


class DhadError(Exception):
    """Base class for all errors raised by dhad."""


class InputError(DhadError):
    """The input could not be read or is malformed (corrupt PDF, bad encoding, ...)."""


class UnsupportedFormatError(InputError):
    """The input format is not supported, or not supported without an extra."""


class ResourceLimitError(InputError):
    """The input exceeded a configured limit (file size, page count, page timeout)."""


class MissingExtraError(DhadError, ImportError):
    """A feature needs an optional extra that is not installed, e.g. ``dhad[pdf]``."""


class ProfileError(DhadError, ValueError):
    """An unknown normalization profile or step name was requested."""


class OrderRepairError(DhadError):
    """Order repair was asked to do something it cannot do safely."""


class TokenizerError(DhadError):
    """A tokenizer could not be loaded or used."""


class ProviderError(DhadError):
    """An OCR provider failed."""
