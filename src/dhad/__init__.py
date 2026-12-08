"""dhad: Arabic-correct text for AI pipelines.

Public API so far (Phase 1): :func:`normalize`, :func:`explain`,
:func:`profiles`, :func:`steps`. See docs/normalization.md.
"""

from __future__ import annotations

from dhad._version import __version__
from dhad.errors import DhadError, ProfileError
from dhad.io.api import load
from dhad.io.limits import Limits
from dhad.normalization.api import Change, StepChange, explain, normalize
from dhad.normalization.profiles import StepInfo, profiles, steps
from dhad.order.api import diagnose_order, fix_order
from dhad.order.detect import OrderDiagnosis
from dhad.types import Document, Issue, Page

__all__ = [
    "Change",
    "DhadError",
    "Document",
    "Issue",
    "Limits",
    "OrderDiagnosis",
    "Page",
    "ProfileError",
    "StepChange",
    "StepInfo",
    "__version__",
    "diagnose_order",
    "explain",
    "fix_order",
    "load",
    "normalize",
    "profiles",
    "steps",
]
