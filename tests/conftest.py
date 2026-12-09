"""Shared test configuration.

Hypothesis profiles: the default runs in CI. For a deeper local run:
    HYPOTHESIS_PROFILE=thorough uv run pytest tests/test_normalize_properties.py
"""

from __future__ import annotations

import os

from hypothesis import settings

# 1 s per example, not the 200 ms default: a loaded machine made property tests
# flaky (DeadlineExceeded). Speed has its own tests (e.g. test_chunk.py).
settings.register_profile("dhad", max_examples=300, deadline=1000)
settings.register_profile("thorough", max_examples=5000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dhad"))
