"""The README quickstart runs and prints exactly what the README says it prints."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "run_readme_quickstart.py"


def load() -> ModuleType:
    if not SCRIPT.is_file():  # install jobs check out tests/ only
        pytest.skip("scripts/ not available in this checkout")
    spec = importlib.util.spec_from_file_location("run_readme_quickstart", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_quickstart_output_matches() -> None:
    actual, expected = load().run(ROOT / "README.md")
    assert actual == expected
