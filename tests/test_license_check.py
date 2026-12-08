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


def test_reviewed_exception_applies_to_the_reviewed_string_only(lic: ModuleType) -> None:
    declared, versions, _reason = lic.EXCEPTIONS["pypdfium2"]
    reviewed = {"Name": "pypdfium2", "Version": min(versions), "License": declared}
    changed = {**reviewed, "License": declared + ", GPL-3.0"}
    unreviewed = {**reviewed, "Version": "999.0"}
    assert lic.disallowed([reviewed]) == []
    assert len(lic.disallowed([changed])) == 1
    assert len(lic.disallowed([unreviewed])) == 1


def test_approved_mpl_packages_pass_by_name_only(lic: ModuleType) -> None:
    certifi = {"Name": "certifi", "Version": "2099.1.1", "License": lic.EXCEPTIONS["certifi"][0]}
    other = {**certifi, "Name": "some-other-package"}
    assert lic.disallowed([certifi]) == []
    assert len(lic.disallowed([other])) == 1


def test_a_full_license_text_must_match_its_reviewed_hash(lic: ModuleType) -> None:
    reviewed, _, _ = lic.EXCEPTIONS["tiktoken"]
    assert reviewed.startswith("sha256:")
    same_first_line = "MIT License" + chr(10) + "plus other terms"
    tiktoken = {"Name": "tiktoken", "Version": "0.14.0", "License": same_first_line}
    assert len(lic.disallowed([tiktoken])) == 1
