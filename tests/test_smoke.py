"""Scaffold smoke tests: the package imports and exposes its version and error base."""

from __future__ import annotations

import importlib.resources
import re

import dhad
from dhad import errors


def test_version_is_pep440_string() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+((a|b|rc)\d+)?(\.dev\d+)?", dhad.__version__)


def test_all_errors_derive_from_dhad_error() -> None:
    """Exceptions derive from DhadError; warnings from DhadWarning (a UserWarning)."""
    for name in errors.__all__:
        cls = getattr(errors, name)
        if name.endswith("Warning"):
            assert issubclass(cls, errors.DhadWarning), name
            assert issubclass(cls, UserWarning), name
        else:
            assert issubclass(cls, dhad.DhadError), name


def test_py_typed_marker_ships() -> None:
    assert importlib.resources.files("dhad").joinpath("py.typed").is_file()
