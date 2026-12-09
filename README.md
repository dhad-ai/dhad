# dhad (ضاد)

Arabic-correct text for AI pipelines. One line.

> **Alpha (0.0.1a1).** The released version has text normalization only; repairing
> reversed text, loading PDFs, chunking and token reports are in `main` for the
> next release, together with OCR for scanned pages.
> The API of `normalize()` and `explain()` is stable; everything else may change.

## Install

```sh
pip install dhad
```

Pure Python, no dependencies, Python 3.10 or newer.

## Quickstart

```python
import dhad

# PDFs often contain presentation forms instead of real letters
print(dhad.normalize("ﺍﻟﻌﺮﺑﻴﺔ", "display"))

# For keyword search: drop harakat and tatweel, unify alef, ASCII digits
print(dhad.normalize("أَحْمَــد ١٤٤٦", "search"))

# Turn any single step off (or on)
print(dhad.normalize("أَحْمَد", "search", disable=["strip_harakat"]))

# See exactly what each step changed
for step in dhad.explain("أَحْمَد", "search"):
    if step.changed:
        print(step.step, len(step.changes))
```

Output:

```text
العربية
احمد 1446
اَحْمَد
strip_harakat 3
unify_alef 1
```

## Load PDFs (in the next release)

```python
doc = dhad.load("report.pdf")   # pip install "dhad[pdf]"
for page in doc.pages:
    print(page.number, page.verdict)   # ok, repaired, needs_ocr, mixed or empty
```

Each page says whether its text can be trusted, and why. See
[docs/load.md](docs/load.md), including what it does not do yet. Scanned pages
and images can be recognized with OCR: `dhad.load(path, ocr=dhad.ocr.tesseract())`
(`pip install "dhad[ocr]"`; the Arabic model is downloaded only if you pass
`allow_download=True`). Where digits and dates matter, `dhad.ocr.nuqta()` uses
Nuqta-Arabic-OCR through Ollama: more accurate, much slower. See [docs/ocr.md](docs/ocr.md).

## Repair reversed Arabic (in the next release)

Text extracted from PDFs by many tools comes out reversed. `fix_order` detects
how it was reversed and repairs it, and leaves text alone when the evidence is
weak:

```python
dhad.diagnose_order(text)   # kind, confidence and the reasons
dhad.fix_order(text)        # repaired text, or the same text if unsure
```

Lines whose order is ambiguous (a Latin word next to a number, for example)
are kept as they were, with a warning, instead of being guessed.

See [docs/order.md](docs/order.md), including its limitations.

## Chunk, count tokens, keep index and queries consistent (in the next release)

```python
chunks = dhad.chunk(doc.normalized("embedding"), tokenizer="o200k_base", max_tokens=512)
dhad.tokens.report(text, tokenizers=["o200k_base", "hf:<model id>"], baseline=english_text)
dhad.Manifest(profile="embedding", tokenizer="o200k_base").save("index.dhad.json")
```

Chunks are cut at headings, paragraphs, then sentences (`. ؟ ؛ ،`), never inside
a word, and keep their page numbers. There is no default tokenizer, and nothing
is downloaded unless you pass `allow_download=True`. A `Manifest` records how an
index was normalized and warns when queries are normalized differently. See
[docs/chunking.md](docs/chunking.md).

## Profiles

There is no default: you always name the profile, and you should use the **same
profile for your index and your queries**.

| Profile | For | Lossy |
|---|---|---|
| `display` | text shown to people: presentation forms to letters, stray bidi controls removed | no |
| `embedding` | text sent to an embedding model: display + tatweel and all bidi controls removed | no |
| `search` | keyword/BM25 indexes and their queries: embedding + harakat, Quranic marks, alef variants, Arabic-Indic digits | **yes** |
| `quran-safe` | text where no letter or mark may change: only bidi controls removed | no |

`dhad.profiles()` lists the steps of each profile and `dhad.steps()` describes
every step. The full reference, including what each lossy step costs, is in
[docs/normalization.md](docs/normalization.md).

## Reference for Arabic correctness

dhad's primary reference for Arabic correctness is the
[King Salman Global Academy for Arabic Language](https://ksaa.gov.sa/)
(مجمع الملك سلمان العالمي للغة العربية); Unicode is the reference for encoding.
Our comparison with the Academy's *Arabic Computational Linguistics Standards* is in
[docs/STANDARDS_ALIGNMENT.md](docs/STANDARDS_ALIGNMENT.md).
dhad is independent and not endorsed by the Academy.

## What dhad does not do (yet)

- It does not recognize handwriting, and OCR'd digits, dates and Latin words need checking (see [docs/ocr.md](docs/ocr.md)).
- It does not split text by meaning (semantic chunking); chunk boundaries are structural.
- It does not stem, lemmatize, expand synonyms, add diacritics, translate or identify dialects.
- It does not apply blanket Unicode NFKC.
- It does not remove HTML or other markup; use an HTML parser first.
- Only Arabic (`language="ar"`) is supported. Persian and Urdu are planned.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Character tables are
derived from the Unicode Character Database under the Unicode License v3.
