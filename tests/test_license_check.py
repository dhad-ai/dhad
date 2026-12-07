"""Tests for the allowlist logic in scripts/check_runtime_licenses.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_runtime_licenses.py"


@pytest.fixture(scope="module")
def lic() -> ModuleType:
    if not SCRIPT.is_file():  # tests run against an installed wheel without scripts/
        pytest.skip("scripts/ not available in this checkout")
    spec = importlib.util.spec_from_file_location("check_runtime_licenses", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pkg(license_: str) -> dict[str, str]:
    return {"Name": "p", "Version": "1", "License": license_}


@pytest.mark.parametrize("license_", ["MIT", "MIT; MIT License", "BSD License", "Apache-2.0"])
def test_allowed(lic: ModuleType, license_: str) -> None:
    assert lic.disallowed([pkg(license_)]) == []


@pytest.mark.parametrize(
    "license_",
    [
        "MIT License; GNU General Public License v3 (GPLv3)",  # one bad part must fail
        "MPL-2.0",
        "Apache-2.0 OR BSD-2-Clause",  # compound SPDX: needs explicit review
        "UNKNOWN",
        "",
    ],
)
def test_disallowed(lic: ModuleType, license_: str) -> None:
    assert len(lic.disallowed([pkg(license_)])) == 1
