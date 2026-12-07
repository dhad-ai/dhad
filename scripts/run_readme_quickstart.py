"""Run the README quickstart and check its printed output against the README.

Used by tests/test_readme.py (against the source tree) and by the release
workflow (against the package installed from TestPyPI), so the quickstart is
known to work copy-paste.

Usage:
    python scripts/run_readme_quickstart.py [README.md]
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_README = Path(__file__).resolve().parent.parent / "README.md"
_CODE = re.compile(r"## Quickstart\s+```python\n(.*?)```", re.S)
_OUTPUT = re.compile(r"Output:\s+```text\n(.*?)```", re.S)


def extract(readme: str) -> tuple[str, str]:
    code, output = _CODE.search(readme), _OUTPUT.search(readme)
    if code is None or output is None:
        raise ValueError("README needs a '## Quickstart' python block and an 'Output:' text block")
    return code.group(1), output.group(1)


def run(readme_path: Path) -> tuple[str, str]:
    """Return (actual output, expected output)."""
    code, expected = extract(readme_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "quickstart.py"
        script.write_text(code, encoding="utf-8")
        result = subprocess.run(  # noqa: S603  (runs our own README snippet)
            [sys.executable, "-X", "utf8", str(script)],
            capture_output=True,
            encoding="utf-8",
            check=True,
            cwd=tmp,  # so `import dhad` resolves to the installed package
        )
    return result.stdout, expected


def main() -> int:
    readme = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_README
    actual, expected = run(readme)
    if actual != expected:
        print("README quickstart output differs.", file=sys.stderr)
        print("expected:", ascii(expected), file=sys.stderr)
        print("actual:  ", ascii(actual), file=sys.stderr)
        return 1
    print("README quickstart: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
