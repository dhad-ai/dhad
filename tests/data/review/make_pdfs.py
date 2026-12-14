"""Regenerate the review PDFs from regulation_16.txt (not run by tests or CI).

    python tests/data/review/make_pdfs.py --chrome PATH [--soffice PATH]

Writes regulation_16.html, regulation_16.chrome.pdf and regulation_16.libreoffice.pdf
next to this file, and records the tool versions in VERSIONS.txt (a tool not
run this time keeps its line). The text was written for dhad's tests
(Apache-2.0); the font is Noto Naskh Arabic (OFL, tests/data/fonts). Chrome uses
the font from that folder; LibreOffice ignores @font-face and needs Noto Naskh
Arabic installed (the committed PDF embeds NotoNaskhArabic-Regular). Tests and
CI only read the PDFs: neither tool is needed to run them.
"""

from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE.parent / "fonts" / "NotoNaskhArabic-Variable.ttf"


def write_html() -> Path:
    lines = (HERE / "regulation_16.txt").read_text(encoding="utf-8").splitlines()
    body = "\n".join(f"<p>{html.escape(line)}</p>" for line in lines)
    page = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<style>
@font-face {{ font-family: 'Noto Naskh Arabic'; src: url('../fonts/{FONT.name}'); }}
body {{ font-family: 'Noto Naskh Arabic'; font-size: 15px; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""
    out = HERE / "regulation_16.html"
    out.write_bytes(page.encode("utf-8"))
    return out


def version(tool: str) -> str:
    result = subprocess.run([tool, "--version"], capture_output=True, text=True, check=False)  # noqa: S603  (path given by the maintainer)
    return (result.stdout or result.stderr).strip().splitlines()[0] if result else "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--chrome", help="path to Chrome or Chromium")
    parser.add_argument("--soffice", help="path to LibreOffice's soffice")
    args = parser.parse_args()
    source = write_html()
    versions: dict[str, str] = {}
    record = HERE / "VERSIONS.txt"
    if record.exists():
        for line in record.read_text(encoding="utf-8").splitlines():
            tool, _, value = line.partition(": ")
            if value:
                versions[tool] = value
    if args.chrome:
        out = HERE / "regulation_16.chrome.pdf"
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run(  # noqa: S603
                [args.chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                 "--allow-file-access-from-files", "--virtual-time-budget=10000",
                 f"--user-data-dir={profile}", f"--print-to-pdf={out}", source.as_uri()],
                check=True, capture_output=True, timeout=120,
            )  # fmt: skip
        versions["chrome"] = version(args.chrome)
    if args.soffice:
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(  # noqa: S603
                [args.soffice, "--headless", "--convert-to", "pdf", "--outdir", work, str(source)],
                check=True,
                capture_output=True,
                timeout=300,
            )
            shutil.move(Path(work) / "regulation_16.pdf", HERE / "regulation_16.libreoffice.pdf")
        versions["libreoffice"] = version(args.soffice)
    lines = [f"{tool}: {value}" for tool, value in sorted(versions.items())]
    record.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
