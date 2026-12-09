"""Measure OCR on the synthetic pages of bench/ocr (Phase 5b).

Two ways to get the text of each page image in bench/out/ocr/pages/:

* ``--engine tesseract``: dhad.load(image, ocr=dhad.ocr.tesseract(...)) here.
* ``--engine nuqta``: dhad.load(image, ocr=dhad.ocr.nuqta(...)), with Ollama running here.
* ``--results FILE.json``: text produced elsewhere (for example a VLM run on a
  GPU machine, see vlm_run.py), as {"<image file name>": {"text": ..., "seconds": ...}}.

For each image it reports:

* CER, character error rate: edit distance between the recognized and the
  expected text, divided by the expected length. Runs of whitespace (including
  line breaks) count as one space on both sides; nothing else is normalized,
  so a wrong digit form, a missing hamza or a lost stamp-free word all count.
* numbers: share of the expected numbers (dates, article and decree numbers,
  amounts, codes) found intact in the output, multiset match. A number is a
  run of digits joined by / : . or -, and Arabic-Indic (and Persian) digits are
  compared as ASCII digits, so 1446/04/01 written either way counts as found:
  an engine that changes the digit form is caught by CER, not by this count.
* CER after dhad.normalize(profile "embedding") on both sides: what reaches
  a RAG pipeline that uses dhad (bidi marks an engine adds are removed there).
* seconds per page.

Writes bench/out/ocr/<label>.json and prints a Markdown table with the
versions and the date, as required for any number published from it.
"""

from __future__ import annotations

import argparse
import datetime
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # bench/
from metrics import cer, number_recall

ROOT = Path(__file__).resolve().parents[2]
PAGES = ROOT / "bench" / "ocr" / "pages"
IMAGES = ROOT / "bench" / "out" / "ocr" / "pages"
OUT = ROOT / "bench" / "out" / "ocr"

PROFILE = "embedding"  # what a RAG pipeline would apply (strips bidi controls, tatweel)


def score(expected: str, got: str) -> dict[str, Any]:
    import dhad

    found, total = number_recall(expected, got)
    return {
        "cer": cer(expected, got),
        "cer_normalized": cer(dhad.normalize(expected, PROFILE), dhad.normalize(got, PROFILE)),
        "numbers_found": found,
        "numbers_total": total,
    }


def run_engine(
    images: list[Path], engine: str, tessdata: str | None, languages: tuple[str, ...], size: str
) -> dict[str, dict[str, Any]]:
    import dhad
    import dhad.ocr

    ocr: dhad.ocr.OcrProvider
    if engine == "nuqta":
        ocr = dhad.ocr.nuqta(size, timeout_s=1800)
    else:
        ocr = dhad.ocr.tesseract(languages=languages, tessdata=tessdata)
    out: dict[str, dict[str, Any]] = {}
    for image in images:
        start = time.perf_counter()
        doc = dhad.load(image, ocr=ocr)
        seconds = time.perf_counter() - start
        out[image.name] = {"text": "\n".join(p.text for p in doc.pages), "seconds": seconds}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--engine", choices=["tesseract", "nuqta"])
    source.add_argument("--results", type=Path, help="JSON produced elsewhere (vlm_run.py)")
    parser.add_argument("--label", required=True, help="name of this run, e.g. tesseract-baseline")
    parser.add_argument("--languages", default="ara", help="Tesseract languages, e.g. ara+eng")
    parser.add_argument("--size", default="0.8b", help="Nuqta size: 0.8b or 4b")
    parser.add_argument("--tessdata", help="folder with ara.traineddata (default: dhad's cache)")
    args = parser.parse_args()

    images = sorted(p for p in IMAGES.iterdir() if p.suffix in (".png", ".jpg"))
    if not images:
        raise SystemExit(f"no images in {IMAGES}: run make_pages.py first")
    if args.engine:
        languages = tuple(args.languages.split("+"))
        results = run_engine(images, args.engine, args.tessdata, languages, args.size)
        import dhad

        versions = {"dhad": dhad.__version__, "engine": args.engine}
        if args.engine == "nuqta":
            versions["model"] = args.size
        else:
            import tesserocr

            versions["languages"] = args.languages
            versions["tesseract"] = tesserocr.tesseract_version().split()[1]
    else:
        loaded = json.loads(args.results.read_text(encoding="utf-8"))
        # {"pages": {...}, "versions": {...}}, or the bare <label>.texts.json written below
        results = loaded.get("pages", loaded)
        versions = loaded.get("versions", {}) if "pages" in loaded else {}

    rows = []
    for image in images:
        page = image.name.rsplit("-", 1)[0]
        variant = image.stem.rsplit("-", 1)[1]
        expected = (PAGES / f"{page}.txt").read_text(encoding="utf-8")
        got = results.get(image.name)
        if got is None:
            raise SystemExit(f"no result for {image.name}")
        rows.append({"image": image.name, "page": page, "variant": variant,
                     "seconds": got.get("seconds"), **score(expected, got["text"])})  # fmt: skip

    report = {
        "label": args.label,
        "date": datetime.date.today().isoformat(),
        "versions": versions,
        "machine": f"{platform.system()} {platform.machine()} py{platform.python_version()}",
        "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{args.label}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT / f"{args.label}.texts.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    print(f"## {args.label} ({report['date']}; {versions}; {report['machine']})\n")
    print(f"| variant | pages | CER | CER after {PROFILE} | numbers found | s/page |")
    print("|---|---|---|---|---|---|")
    for variant in ("clean", "scan", "poor"):
        part = [r for r in rows if r["variant"] == variant]
        if not part:
            continue
        cer = sum(r["cer"] for r in part) / len(part)
        cer_n = sum(r["cer_normalized"] for r in part) / len(part)
        found = sum(r["numbers_found"] for r in part)
        total = sum(r["numbers_total"] for r in part)
        secs = [r["seconds"] for r in part if r["seconds"] is not None]
        mean_s = f"{sum(secs) / len(secs):.1f}" if secs else "-"
        print(f"| {variant} | {len(part)} | {cer:.1%} | {cer_n:.1%} | {found}/{total} | {mean_s} |")


if __name__ == "__main__":
    main()
