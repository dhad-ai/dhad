# Decisions (ADR log)

Short records: decision, alternatives, reason. Newest at the bottom.

## ADR-0001: Name: `dhad` on PyPI, `dhad-ai` on GitHub and npm (2026-12-07)

- **Decision:** PyPI distribution and import name `dhad`. GitHub org `dhad-ai`, repo `dhad-ai/dhad`. npm scope `@dhad-ai`. The maintainer creates the GitHub and npm orgs from their personal account.
- **Availability check (2026-12-07):** PyPI `dhad` free (404). npm unscoped `dhad` taken. npm scope `@dhad` taken (org/user exists, no public packages). GitHub user `dhad` taken. `dhad-ai` free on PyPI, GitHub and npm.
- **Known look-alikes** (avoid confusion in docs and search):
  - npm `dhad`: "Arabic Programming compiler", MIT, v1.0.0, 2016.
  - `maljefairi/dhad`: Arabic programming language, MIT; README says `pip install dhad-lang` (that name was not on PyPI at check time).
  - `tahaalrowaily/dhad`: volunteer AI agents for Arabic language and heritage work, MIT.
  - `hasanalaaa/dhad`: no description, AGPL-3.0. Do not read or copy its code.
  - Also seen: `daadturki1/Dhad` (a dataset), GitHub user `DHad`.
- **Alternatives:** `dhadlib` everywhere; `dhad-text` / `dhad_text`.
- **Reason:** keeps `pip install dhad` / `import dhad` exactly as planned; only the repo URL differs.
- **Name claim:** no placeholder upload. At the end of Phase 1, prepare a real `0.0.1a1` alpha (working, tested `normalize()`, README marked alpha). Publish only with explicit approval.

## ADR-0002: License Apache-2.0 with NOTICE (2026-12-07)

- **Decision:** Apache-2.0 (official text from apache.org), NOTICE copyright "The dhad Authors". Both ship in the wheel via `license-files`.
- **Alternatives:** MIT (no patent grant), MPL-2.0.
- **Reason:** given by the brief; the patent grant matters to companies adopting it in production.

## ADR-0003: Build with hatchling, manage with uv, src/ layout (2026-12-07)

- **Decision:** hatchling backend, version in `src/dhad/_version.py`, `uv.lock` committed, dev tools in a PEP 735 `[dependency-groups] dev` (not an extra, so they never appear in published metadata).
- **Alternatives:** setuptools; poetry; hatch-vcs for git-derived versions.
- **Reason:** given by the brief. A static version file is simplest and works from an sdist without git.

## ADR-0004: Pure-Python core, zero runtime dependencies (2026-12-07)

- **Decision:** `dependencies = []`. Anything else lives behind extras, each approved one by one.
- **Reason:** hard rule; makes `pip install dhad` trivial to audit and install everywhere.

## ADR-0005: Dev-only tools approved as a batch (2026-12-07)

- **Decision:** ruff, mypy, pytest, hypothesis, pytest-cov, pip-licenses, pre-commit, actionlint are approved as dev-only and are not distributed. Listed in docs/THIRD_PARTY.md. Runtime dependencies still need approval one by one.

## ADR-0006: CI pins third-party actions by commit SHA (2026-12-07)

- **Decision:** every `uses:` is pinned to a full commit SHA with the tag as a comment. actionlint is downloaded at a pinned version.
- **Alternatives:** tag pins (`@v7`).
- **Reason:** a moved tag cannot silently change what CI runs. Cost: updates are manual (Dependabot for actions can be added later; see IDEAS.md).

## ADR-0007: License check scans runtime dependencies only (2026-12-07)

- **Decision:** `scripts/check_runtime_licenses.py` builds a fresh venv, installs only the built wheel (plus extras once they exist), and runs pip-licenses 6.0.1 against it from outside (`--python`), with an allowlist of MIT, BSD, Apache-2.0, ISC and PSF variants.
- **Alternatives:** scan the dev environment (fails on MPL-2.0 hypothesis and pathspec, which are dev-only); install pip-licenses into the scanned venv (pollutes the result with pip-licenses' own dependencies).
- **Reason:** only what we distribute matters for users.
- **Revision (same day, after review):** pip-licenses' own `--allow-only` passes a package if *any one* of its `;`-separated licenses is allowed (verified by the reviewer: "Artistic License; GPL; GPLv2+" passed). The script now reads pip-licenses' JSON and requires *every* part to be allowed, with a reviewed per-package `EXCEPTIONS` dict for justified cases. Unit-tested in `tests/test_license_check.py`. SPDX compound expressions (`A OR B`) are not parsed and fail until added on purpose after review.

## ADR-0008: Enforce explicit encoding with ruff PLW1514 (preview) (2026-12-07)

- **Decision:** enable `PLW1514` via `preview = true` + `explicit-preview-rules = true`, so no other preview rule is turned on. Verified with a canary file that `Path.read_text()` without encoding is flagged (ruff 0.17.6).
- **Also:** `PYTHONUTF8=1` in CI and in contributor docs; `.gitattributes` forces LF; tests never depend on printing Arabic.
- **Reason:** Windows defaults to a legacy code page; a missing `encoding=` silently corrupts Arabic.
- **Also:** ruff's RUF001–003 ("ambiguous unicode character") are ignored project-wide, because Arabic in strings, docstrings and comments is intentional here.

## ADR-0009: Test-install the built artifacts, not just the source tree (2026-12-07)

- **Decision:** CI builds the sdist and wheel once, then installs each into a clean venv on 3 OSes × Python {3.10, 3.13} and runs the test suite against the installed package (asserting it was imported from site-packages).
- **Alternatives:** the full 3×4 matrix for install too.
- **Reason:** catches packaging mistakes (missing py.typed, missing files) at the lowest and highest supported versions; the full 3×4 matrix already runs from source.
- **Also:** the install jobs install test tools from `uv.lock` (`uv export`), not unpinned. One extra job (Windows, py3.13, wheel) runs with `PYTHONUTF8=0`, the Windows default most users have, because PLW1514 does not cover everything (e.g. `subprocess(..., text=True)`, console output).

## ADR-0010: mypy runs on the full matrix and on scripts/ and tests/ (2026-12-07)

- **Decision:** `mypy --python-version <matrix version>` runs in every test-matrix cell; `files = ["src", "scripts", "tests"]`.
- **Reason:** OS- and version-specific typing issues (e.g. `sys.platform` branches) would otherwise only be checked on ubuntu/3.12.
- **Also:** hatchling ≥ 1.27 is required for the PEP 639 `license` / `license-files` form we use (the hatchling changelog shows `license-files` became a plain glob array in the 1.26 line, with License-Expression fixes in 1.27).
