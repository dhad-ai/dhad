"""Make tests/data/ocr/arabic-lines.jpg: three lines written for dhad, in Noto Naskh Arabic (OFL).

Developer tool, not run in CI: needs Microsoft Edge (to shape Arabic correctly),
pypdfium2 and Pillow. The lines are in tests/data/ocr/arabic-lines.txt.

Usage: python scripts/make_ocr_fixture.py PATH_TO_MSEDGE
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "tests" / "data" / "fonts" / "NotoNaskhArabic-Variable.ttf"
OUT = ROOT / "tests" / "data" / "ocr"


def main(edge: str) -> None:
    lines = (OUT / "arabic-lines.txt").read_text(encoding="utf-8").splitlines()
    body = "".join(f"<p>{line}</p>" for line in lines)
    html = (
        "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><style>"
        f"@font-face {{ font-family: N; src: url('{FONT.as_uri()}'); }}"
        "body { font-family: N; font-size: 16pt; margin: 1cm; } p { margin: 0 0 8pt; }"
        f"</style></head><body>{body}</body></html>"
    )
    with tempfile.TemporaryDirectory() as tmp:
        src, pdf = Path(tmp) / "page.html", Path(tmp) / "page.pdf"
        src.write_text(html, encoding="utf-8")
        subprocess.run(  # noqa: S603  (the developer's own Edge path)
            [edge, "--headless", "--disable-gpu", "--no-pdf-header-footer",
             f"--print-to-pdf={pdf}", src.as_uri()],
            check=True, capture_output=True, timeout=120,
        )  # fmt: skip
        image = pdfium.PdfDocument(str(pdf))[0].render(scale=300 / 72).to_pil().convert("L")
    box = Image.eval(image, lambda v: 255 - v).getbbox()
    if box is None:
        raise SystemExit("the rendered page is blank")
    left, top, right, bottom = box
    image = image.crop((max(0, left - 40), max(0, top - 40), right + 40, bottom + 40))
    image.save(OUT / "arabic-lines.jpg", quality=85, dpi=(300, 300))
    print(image.size, (OUT / "arabic-lines.jpg").stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
