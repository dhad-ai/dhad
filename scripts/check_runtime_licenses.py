"""Check the licenses of dhad's *runtime* dependencies only.

Installs a built wheel (with the given extras) into a fresh, empty virtual
environment and runs pip-licenses against that environment from outside it, so
dev-only tools (e.g. hypothesis, MPL-2.0) are never scanned and pip-licenses
itself never pollutes the result. See DECISIONS.md ADR-0007.

Every license string a package declares must be allowed. pip-licenses' own
``--allow-only`` passes a package if *any one* of its ``;``-separated licenses is
allowed (e.g. "MIT License; GNU GPL" would pass), so this script does the
check itself on pip-licenses' JSON output.

Usage:
    python scripts/check_runtime_licenses.py dist/dhad-*.whl [--extras all]

Requires `uv` on PATH. Exit codes: 0 all allowed, 1 a license is not allowed,
2 usage or environment error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Exact strings as pip-licenses reports them (`--from=mixed`: Trove classifier
# or SPDX License-Expression), after splitting on ";". Keep in sync with
# docs/THIRD_PARTY.md. MPL-2.0 is intentionally absent: it needs the
# maintainer's approval first. SPDX compound expressions ("A OR B") are not
# parsed: add each one here only after reviewing it.
ALLOWED: frozenset[str] = frozenset(
    {
        "MIT",
        "MIT License",
        "BSD License",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "Apache-2.0",
        "Apache Software License",
        "Apache License 2.0",
        "ISC",
        "ISC License (ISCL)",
        "PSF-2.0",
        "Python Software Foundation License",
    }
)

# Reviewed per-package exceptions:
# {"package-name": (declared license, reviewed versions or None for any, reason)}.
# An exception applies only while the package declares exactly the reviewed
# string, or, for a package that declares a whole license text, a text with the
# reviewed SHA-256 ("sha256:<hex>"); with a version set, only to those versions,
# so a new release fails the check until it is reviewed and added.
# MPL-2.0 is not in ALLOWED: each MPL package is approved here, by name.
EXCEPTIONS: dict[str, tuple[str, frozenset[str] | None, str]] = {
    # Declared as "BSD-3-Clause, Apache-2.0, dependency licenses". The bundled PDFium
    # binary's licenses (dist-info/licenses/BUILD_LICENSES) were read on 2026-12-08:
    # Apache-2.0, BSD, MIT, Boost, zlib, libpng, FreeType (FTL), Unicode v3; GPL only
    # in libgcc/libstdc++ of the musllinux wheels, with the GCC Runtime Library
    # Exception. CC-BY-4.0 covers pypdfium2's documentation only. ADR-0022, ADR-0025.
    "pypdfium2": (
        "BSD-3-Clause, Apache-2.0, dependency licenses",
        frozenset({"5.15.2"}),
        "reviewed 2026-12-08: permissive, see docs/THIRD_PARTY.md",
    ),
    # The [tokens] extra, approved by the maintainer on 2026-12-08 (ADR-0027).
    "tiktoken": (
        "sha256:418cb499b436128d653d79941333a5437b7be2ea9213dcc2f04d15d5d2c51d86",
        None,
        "declares the full MIT license text (read 2026-12-08, tiktoken 0.14.0)",
    ),
    "certifi": (
        "MPL-2.0; Mozilla Public License 2.0 (MPL 2.0)",
        None,
        "MPL-2.0, approved for the tokens extra (via tiktoken -> requests)",
    ),
    "tqdm": (
        "MPL-2.0 AND MIT",
        None,
        "MPL-2.0, approved for the tokens extra (via huggingface-hub)",
    ),
    "regex": (
        "Apache-2.0 AND CNRI-Python",
        None,
        "CNRI-Python is a permissive, OSI-approved license; approved for the tokens extra",
    ),
    "packaging": ("Apache-2.0 OR BSD-2-Clause", None, "either license is allowed"),
}

PIP_LICENSES = "pip-licenses==6.0.1"


def run(cmd: list[str], *, capture: bool = False) -> str:
    print("+", " ".join(cmd), file=sys.stderr, flush=True)
    result = subprocess.run(  # noqa: S603  (fixed argv, no shell)
        cmd, check=True, capture_output=capture, encoding="utf-8" if capture else None
    )
    return result.stdout if capture else ""


def disallowed(packages: list[dict[str, str]]) -> list[str]:
    """Return a message for every package with at least one non-allowed license."""
    problems = []
    for pkg in packages:
        name, version, declared = pkg["Name"], pkg["Version"], pkg["License"]
        exception = EXCEPTIONS.get(name.lower())
        if exception is not None:
            reviewed, versions, _reason = exception
            text = declared
            if reviewed.startswith("sha256:"):
                text = "sha256:" + hashlib.sha256(declared.encode("utf-8")).hexdigest()
            if text == reviewed and (versions is None or version in versions):
                continue
        parts = [p.strip() for p in declared.split(";") if p.strip()]
        bad = [p for p in parts if p not in ALLOWED] or ([] if parts else ["<none declared>"])
        if bad:
            problems.append(f"{name} {version}: not allowed: {bad} (declared: {declared!r})")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Check runtime dependency licenses.")
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--extras", default="", help="comma-separated extras, e.g. 'all'")
    args = parser.parse_args()

    uv = shutil.which("uv")
    if uv is None:
        print("error: uv not found on PATH", file=sys.stderr)
        return 2
    wheel: Path = args.wheel.resolve()
    if not wheel.is_file():
        print(f"error: wheel not found: {wheel}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="dhad-lic-") as tmp:
        venv = Path(tmp) / "venv"
        run([uv, "venv", "--quiet", str(venv)])
        py = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        spec = f"{wheel}[{args.extras}]" if args.extras else str(wheel)
        run([uv, "pip", "install", "--quiet", "--python", str(py), spec])
        out = run(
            [uv, "tool", "run", "--from", PIP_LICENSES, "pip-licenses",
             "--python", str(py), "--from=mixed", "--format=json", "--with-urls"],
            capture=True,
        )  # fmt: skip

    packages: list[dict[str, str]] = json.loads(out)
    for pkg in packages:
        print(f"{pkg['Name']:30} {pkg['Version']:12} {pkg['License']}")
    problems = disallowed(packages)
    if problems:
        print("\nruntime license check: FAILED", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return 1
    print(f"\nruntime license check: OK ({len(packages)} packages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
