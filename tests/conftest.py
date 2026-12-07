"""Shared test configuration.

Hypothesis profiles: the default runs in CI. For a deeper local run:
    HYPOTHESIS_PROFILE=thorough uv run pytest tests/test_normalize_properties.py
"""

from __future__ import annotations

import os

from hypothesis import settings

settings.register_profile("dhad", max_examples=300)
settings.register_profile("thorough", max_examples=5000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dhad"))
