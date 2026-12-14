"""dhad's benchmark: extraction quality, numbers intact, and retrieval, per system.

    python bench/run.py                      # files already in bench/out/data
    python bench/run.py --download           # fetch missing files first (logged)
    python bench/run.py --ocr nuqta          # OCR provider for scanned pages
    python bench/run.py --truth bench/out/review   # trial run on drafts (marked DRAFT)

Inputs (committed):

* ``bench/dataset.json``: the documents. Each has an ``id``, ``file`` (name in
  bench/out/data), ``source_url``, ``sha256``, ``license`` and the 1-based
  ``pages`` that are scored.
* ``bench/truth/<id>-p<page>.txt``: the page's text, verified by the maintainer
  (never generated from dhad's output). Pages without one are skipped.
* ``bench/questions.json``: ``[{"question", "doc", "pages"}]`` for retrieval.

Systems:

* ``dhad``: ``dhad.load()`` (order repair, word spaces, OCR for pages that need it).
* ``dhad+display``: the same text after ``dhad.normalize(profile="display")``,
  the documented lossless clean-up (restores lam-alef stored alef-first).
* ``pypdfium2``: the PDF's text layer as pypdfium2 returns it, nothing else:
  what a pipeline gets without dhad. Scanned pages give no text.

Metrics (bench/metrics.py): CER and WER against the truth; numbers, dates and
amounts found intact; retrieval recall@k with BM25 over the scored pages, on
the text as extracted and after ``dhad.normalize(profile="search")`` on
passages and questions. Writes bench/out/results-<date>.json and prints a
Markdown table with the versions and the date.

Network: only with ``--download``; each download is logged with its URL, and a
file whose SHA-256 differs from the dataset is rejected.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import logging
import platform
import shutil
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import BM25, cer, number_recall, recall_at_k, wer

BENCH = Path(__file__).resolve().parent
DATA = BENCH / "out" / "data"
log = logging.getLogger("bench")
KS = (1, 5)


@dataclass(frozen=True)
class Doc:
    id: str
    file: str
    source_url: str
    sha256: str
    license: str
    pages: tuple[int, ...]


def load_dataset(path: Path) -> list[Doc]:
    items = json.loads(path.read_text(encoding="utf-8"))
    docs = [
        Doc(
            id=d["id"],
            file=d["file"],
            source_url=d["source_url"],
            sha256=d["sha256"],
            license=d["license"],
            pages=tuple(d["pages"]),
        )
        for d in items
    ]
    if len({d.id for d in docs}) != len(docs):
        raise ValueError("document ids must be unique")
    return docs


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(doc: Doc, data: Path, *, download: bool) -> Path:
    """The document's file, downloaded first if allowed; its hash is always checked."""
    path = data / doc.file
    if not path.exists():
        if not download:
            raise SystemExit(f"{doc.file} is missing; run with --download to fetch it")
        log.warning("downloading %s", doc.source_url)
        data.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(path.suffix + ".part")
        with urllib.request.urlopen(doc.source_url, timeout=120) as reply, part.open("wb") as out:  # noqa: S310  (URL from the committed dataset)
            shutil.copyfileobj(reply, out)
        part.replace(path)
    actual = sha256(path)
    if actual != doc.sha256:
        raise SystemExit(f"{doc.file}: SHA-256 {actual} does not match the dataset")
    return path


def truths(docs: list[Doc], truth_dir: Path) -> dict[tuple[str, int], str]:
    out = {}
    for doc in docs:
        for page in doc.pages:
            f = truth_dir / f"{doc.id}-p{page}.txt"
            if f.exists():
                out[(doc.id, page)] = f.read_text(encoding="utf-8")
    return out


# ------------------------------------------------------------ systems
def extract_dhad(path: Path, pages: tuple[int, ...], ocr: Any) -> dict[int, str]:
    import dhad

    doc = dhad.load(path, ocr=ocr)
    wanted = set(pages)
    return {p.number: p.text for p in doc.pages if p.number in wanted}


def extract_pypdfium2(path: Path, pages: tuple[int, ...]) -> dict[int, str]:
    import pypdfium2 as pdfium

    if path.suffix.lower() != ".pdf":  # a page image: no text layer without OCR
        return dict.fromkeys(pages, "")
    pdf = pdfium.PdfDocument(str(path))
    try:
        out = {}
        for number in pages:
            textpage = pdf[number - 1].get_textpage()
            out[number] = textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
        return out
    finally:
        pdf.close()


def readme_status(path: Path) -> str:
    """The ``**Status ...**`` line of bench/truth/README.md, lower-cased ("" if none)."""
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("**Status"):
            return line.lower()
    return ""


def display(pages: dict[tuple[str, int], str]) -> dict[tuple[str, int], str]:
    """dhad's output after ``normalize(profile="display")`` (nothing lossy)."""
    import dhad

    return {key: dhad.normalize(text, "display") for key, text in pages.items()}


# ------------------------------------------------------------ scoring
def score_pages(
    truth: dict[tuple[str, int], str], got: dict[tuple[str, int], str]
) -> list[dict[str, Any]]:
    rows = []
    for key, expected in sorted(truth.items()):
        text = got.get(key, "")
        found, total = number_recall(expected, text)
        rows.append(
            {
                "doc": key[0],
                "page": key[1],
                "cer": cer(expected, text),
                "wer": wer(expected, text),
                "numbers_found": found,
                "numbers_total": total,
            }
        )
    return rows


def retrieval(
    passages: dict[tuple[str, int], str],
    questions: list[dict[str, Any]],
    *,
    normalize: bool,
) -> dict[str, float]:
    """recall@k over page passages; with ``normalize``, "search" on both sides."""
    import dhad

    keys = sorted(passages)

    def prep(text: str) -> str:
        return dhad.normalize(text, "search") if normalize else text

    index = BM25([prep(passages[k]) for k in keys])
    position = {k: i for i, k in enumerate(keys)}
    ranked = [index.top(prep(q["question"]), k=max(KS)) for q in questions]
    gold = [
        {position[(q["doc"], p)] for p in q["pages"] if (q["doc"], p) in position}
        for q in questions
    ]
    return {f"recall@{k}": recall_at_k(ranked, gold, k) for k in KS}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows) or 1
    return {
        "pages": len(rows),
        "cer": sum(r["cer"] for r in rows) / n,
        "wer": sum(r["wer"] for r in rows) / n,
        "numbers_found": sum(r["numbers_found"] for r in rows),
        "numbers_total": sum(r["numbers_total"] for r in rows),
    }


# ------------------------------------------------------------ main
def _ocr(name: str, tessdata: Path | None = None) -> Any:
    import dhad.ocr

    if name == "none":
        return None
    if name == "nuqta":
        return dhad.ocr.nuqta()
    return dhad.ocr.tesseract(tessdata=tessdata) if tessdata else dhad.ocr.tesseract()


def _versions() -> dict[str, str]:
    from importlib.metadata import version

    import dhad

    return {"dhad": dhad.__version__, "pypdfium2": version("pypdfium2")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--download", action="store_true", help="fetch missing files (network)")
    parser.add_argument("--ocr", choices=["none", "tesseract", "nuqta"], default="none")
    parser.add_argument("--dataset", type=Path, default=BENCH / "dataset.json")
    parser.add_argument(
        "--truth",
        type=Path,
        default=BENCH / "truth",
        help="truth folder; any other than bench/truth marks the run as a DRAFT (not citable)",
    )
    parser.add_argument("--questions", type=Path, default=BENCH / "questions.json")
    parser.add_argument("--tessdata", type=Path, help="folder with ara.traineddata (no download)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    docs = load_dataset(args.dataset)
    draft = args.truth.resolve() != (BENCH / "truth").resolve() or (
        args.questions.resolve() != (BENCH / "questions.json").resolve()
    )
    provisional = "provisional" in readme_status(BENCH / "truth" / "README.md")
    truth = truths(docs, args.truth)
    qfile = args.questions
    questions = json.loads(qfile.read_text(encoding="utf-8")) if qfile.exists() else []
    ocr = _ocr(args.ocr, args.tessdata)

    outputs: dict[str, dict[tuple[str, int], str]] = {"dhad": {}, "pypdfium2": {}}
    seconds: dict[str, float] = {"dhad": 0.0, "pypdfium2": 0.0}
    for doc in docs:
        path = fetch(doc, DATA, download=args.download)
        for system in ("dhad", "pypdfium2"):
            start = time.perf_counter()
            if system == "dhad":
                pages = extract_dhad(path, doc.pages, ocr)
            else:
                pages = extract_pypdfium2(path, doc.pages)
            seconds[system] += time.perf_counter() - start
            outputs[system].update({(doc.id, n): t for n, t in pages.items()})
    # dhad's documented use: load(), then the lossless "display" profile
    # (it restores lam-alef stored alef-first, which load() leaves as found).
    start = time.perf_counter()
    outputs["dhad+display"] = display(outputs["dhad"])
    seconds["dhad+display"] = seconds["dhad"] + time.perf_counter() - start

    report: dict[str, Any] = {
        "date": datetime.date.today().isoformat(),
        "draft": draft,
        "provisional": provisional,
        "versions": _versions(),
        "ocr": args.ocr,
        "machine": f"{platform.system()} {platform.machine()} py{platform.python_version()}",
        "systems": {},
    }
    for system, got in outputs.items():
        rows = score_pages(truth, got)
        report["systems"][system] = {
            "summary": summarize(rows),
            "seconds": seconds[system],
            "retrieval": {
                "as_extracted": retrieval(got, questions, normalize=False),
                "search_normalized": retrieval(got, questions, normalize=True),
            }
            if questions
            else {},
            "rows": rows,
        }
    suffix = "-draft" if draft else ""
    out = BENCH / "out" / f"results-{report['date']}{suffix}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    when = f"{report['date']}; {report['versions']}; OCR {args.ocr}; {report['machine']}"
    if draft:
        print("> DRAFT: unverified truth or questions. Do not cite these numbers.\n")
    elif provisional:
        print("> PROVISIONAL: the truth is not yet verified by the maintainer.\n")
    print(f"## dhad benchmark ({when})\n")
    columns = ["system", "pages", "CER", "WER", "numbers intact", "recall@1", "recall@5",
               "recall@5 (search)", "seconds"]  # fmt: skip
    print("| " + " | ".join(columns) + " |")
    print("|" + "---|" * len(columns))
    for system, r in report["systems"].items():
        s, ret = r["summary"], r["retrieval"]
        a, n = ret.get("as_extracted", {}), ret.get("search_normalized", {})
        cells = [
            system,
            str(s["pages"]),
            f"{s['cer']:.1%}",
            f"{s['wer']:.1%}",
            f"{s['numbers_found']}/{s['numbers_total']}",
            f"{a.get('recall@1', 0):.0%}",
            f"{a.get('recall@5', 0):.0%}",
            f"{n.get('recall@5', 0):.0%}",
            f"{r['seconds']:.1f}",
        ]
        print("| " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
