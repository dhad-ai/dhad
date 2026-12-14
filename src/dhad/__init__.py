"""dhad: Arabic-correct text for AI pipelines.

Normalize (docs/normalization.md), repair order (docs/order.md), load files
(docs/load.md), count tokens and chunk (docs/chunking.md).
"""

from __future__ import annotations

from dhad import ocr, tokens
from dhad._version import __version__
from dhad.chunking import chunk
from dhad.errors import (
    DhadError,
    DhadWarning,
    FallbackTokenizerWarning,
    InputError,
    MissingExtraError,
    NormalizationMismatchWarning,
    OrderRepairError,
    OrderRepairWarning,
    ProfileError,
    ProviderError,
    ProviderUnavailableError,
    ResourceLimitError,
    TokenizerError,
    UnsupportedFormatError,
)
from dhad.io.api import load
from dhad.io.limits import Limits
from dhad.manifest import Manifest, Mismatch
from dhad.normalization.api import Change, StepChange, explain, normalize
from dhad.normalization.profiles import StepInfo, profiles, steps
from dhad.order.api import diagnose_order, diagnose_order_many, fix_order, fix_order_many
from dhad.order.detect import OrderDiagnosis
from dhad.tokens import TokenCounter
from dhad.types import Chunk, Document, Issue, Page

__all__ = [
    "Change",
    "Chunk",
    "DhadError",
    "DhadWarning",
    "Document",
    "FallbackTokenizerWarning",
    "InputError",
    "Issue",
    "Limits",
    "Manifest",
    "Mismatch",
    "MissingExtraError",
    "NormalizationMismatchWarning",
    "OrderDiagnosis",
    "OrderRepairError",
    "OrderRepairWarning",
    "Page",
    "ProfileError",
    "ProviderError",
    "ProviderUnavailableError",
    "ResourceLimitError",
    "StepChange",
    "StepInfo",
    "TokenCounter",
    "TokenizerError",
    "UnsupportedFormatError",
    "__version__",
    "chunk",
    "diagnose_order",
    "diagnose_order_many",
    "explain",
    "fix_order",
    "fix_order_many",
    "load",
    "normalize",
    "ocr",
    "profiles",
    "steps",
    "tokens",
]
