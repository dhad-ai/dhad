"""Make synthetic "scanned" pages for the OCR measurement (Phase 5b).

The text of every page is in bench/ocr/pages/*.txt, written for dhad (a fictional
library association; no real document is copied). Each page is printed with
Noto Naskh Arabic (OFL) by Microsoft Edge (which shapes Arabic correctly),
rendered at 300 dpi with pypdfium2, and saved in three variants:

* clean: the rendered page, PNG.
* scan:  rotated 0.7 degrees, light noise and blur, JPEG quality 60.
* poor:  rotated 1.5 degrees, strong noise, half resolution then back, blur,
         JPEG quality 35.

Pages 01 and 05 carry a round stamp over part of the text, as real decisions do.
The stamp's own words are not part of the expected text: an engine that reads
them is charged for it, as it would be on a real scan.

Developer tool, not run in CI. Needs Edge, pypdfium2 and Pillow:
    uv run --with pillow python bench/ocr/make_pages.py PATH_TO_MSEDGE
Output: bench/out/ocr/pages/ (git-ignored). The noise is seeded, so the output
is the same on every run with the same Pillow and pdfium versions.
"""

from __future__ import annotations

import html
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "tests" / "data" / "fonts" / "NotoNaskhArabic-Variable.ttf"
PAGES = ROOT / "bench" / "ocr" / "pages"
OUT = ROOT / "bench" / "out" / "ocr" / "pages"
DPI = 300
STAMPED = {"01-decision", "05-final"}

STAMP = (
    "<div class='stamp'><div>الجمعية التجريبية</div><div>للمكتبات العامة</div><div>ختم</div></div>"
)
CSS = (
    "@font-face {{ font-family: N; src: url('{font}'); }}"
    "@page {{ size: A4; margin: 2cm; }}"
    "body {{ font-family: N; font-size: 14pt; line-height: 1.7; }}"
    "p {{ margin: 0 0 6pt; }}"
    ".stamp {{ position: absolute; top: 2.2cm; left: 1.5cm; width: 4.2cm; height: 4.2cm;"
    " border: 3px double #1d3f9e; border-radius: 50%; color: #1d3f9e; opacity: 0.75;"
    " transform: rotate(-14deg); display: flex; flex-direction: column;"
    " justify-content: center; text-align: center; font-size: 12pt; line-height: 1.4; }}"
)


def page_html(name: str, lines: list[str]) -> str:
    body = "".join(f"<p>{html.escape(line)}</p>" for line in lines)
    stamp = STAMP if name in STAMPED else ""
    css = CSS.format(font=FONT.as_uri())
    return (
        "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>{stamp}{body}</body></html>"
    )


def render(edge: str, name: str, lines: list[str], tmp: Path) -> Image.Image:
    src, pdf = tmp / f"{name}.html", tmp / f"{name}.pdf"
    src.write_text(page_html(name, lines), encoding="utf-8")
    subprocess.run(  # noqa: S603  (the developer's own Edge path)
        [edge, "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={pdf}", src.as_uri()],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    doc = pdfium.PdfDocument(str(pdf))
    try:
        if len(doc) != 1:
            raise SystemExit(f"{name}: expected one page, got {len(doc)}")
        image = doc[0].render(scale=DPI / 72, grayscale=True).to_pil().convert("L")
    finally:
        doc.close()
    return image


def noisy(image: Image.Image, rng: random.Random, amplitude: int) -> Image.Image:
    """Add seeded uniform noise of +-amplitude grey levels."""
    raw = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    noise = raw.point(lambda v: 128 + (v - 128) * amplitude // 128)
    return ImageChops.add(image, noise, scale=1.0, offset=-128)


def degrade(image: Image.Image, seed: str, *, angle: float, amplitude: int,
            blur: float, halve: bool) -> Image.Image:  # fmt: skip
    rng = random.Random(seed)  # noqa: S311  (seeded image noise, not security)
    out = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255)
    if halve:
        size = out.size
        out = out.resize((size[0] // 2, size[1] // 2), Image.Resampling.BILINEAR)
        out = out.resize(size, Image.Resampling.BILINEAR)
    out = noisy(out, rng, amplitude)
    return out.filter(ImageFilter.GaussianBlur(blur))


def main(edge: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for text in sorted(PAGES.glob("*.txt")):
            name = text.stem
            lines = text.read_text(encoding="utf-8").splitlines()
            clean = render(edge, name, lines, Path(tmp))
            clean.save(OUT / f"{name}-clean.png", dpi=(DPI, DPI))
            scan = degrade(clean, f"{name}-scan", angle=0.7, amplitude=40, blur=0.6, halve=False)
            scan.save(OUT / f"{name}-scan.jpg", quality=60, dpi=(DPI, DPI))
            poor = degrade(clean, f"{name}-poor", angle=-1.5, amplitude=90, blur=1.0, halve=True)
            poor.save(OUT / f"{name}-poor.jpg", quality=35, dpi=(DPI, DPI))
            print(name, clean.size)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
