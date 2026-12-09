# dhad (ضاد)

Arabic-correct text for AI pipelines. One line.

> **Alpha (0.1.0a1).** The API of `normalize()` and `explain()` is stable;
> everything else (loading, order repair, chunking, tokens, OCR) may still change.

## Install

```sh
pip install dhad
```

The core is pure Python with no dependencies (Python 3.10 or newer). Optional
extras add more:

```sh
pip install "dhad[pdf]"     # read PDFs (pypdfium2)
pip install "dhad[tokens]"  # count tokens with tiktoken or Hugging Face tokenizers
pip install "dhad[ocr]"     # OCR scanned pages with Tesseract (wheels include it)
```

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

## From a PDF to RAG chunks

```python
import dhad

doc = dhad.load("report.pdf")            # pip install "dhad[pdf,tokens]"
missing = [p.number for p in doc.pages if p.verdict == "needs_ocr"]  # scanned: see OCR below
chunks = dhad.chunk(doc.normalized("embedding"), tokenizer="o200k_base",
                    max_tokens=512, allow_download=True)  # downloads the encoding once
rows = [{"text": c.text, "pages": c.pages, "heading": c.heading} for c in chunks]
query = dhad.normalize("ما هي شروط الإعارة؟", "embedding")  # same profile as the index
```

## Load PDFs, text files and images

```python
doc = dhad.load("report.pdf")   # pip install "dhad[pdf]"
for page in doc.pages:
    print(page.number, page.verdict)   # ok, repaired, needs_ocr, mixed or empty
```

`load()` reads PDF, UTF-8 `.txt`/`.md` and image files. Each page says whether
its text can be trusted, and why. See [docs/load.md](https://github.com/dhad-ai/dhad/blob/main/docs/load.md), including
what it does not do yet. Scanned pages and images are left out unless you pass an
OCR provider: `dhad.load(path, ocr=dhad.ocr.tesseract(allow_download=True))`
(`pip install "dhad[ocr]"`; the 12.6 MB Arabic model is downloaded only with
`allow_download=True`). Tesseract misreads many Arabic-Indic digits; where digits
and dates matter, `dhad.ocr.nuqta()` uses Nuqta-Arabic-OCR through Ollama, which
read them far better on dhad's test pages and is much slower
([bench/ocr](https://github.com/dhad-ai/dhad/blob/main/bench/ocr), ADR-0031 in [DECISIONS.md](https://github.com/dhad-ai/dhad/blob/main/DECISIONS.md)).
See [docs/ocr.md](https://github.com/dhad-ai/dhad/blob/main/docs/ocr.md).

## Repair reversed Arabic

Text extracted from PDFs by many tools comes out reversed. `fix_order` detects
how it was reversed and repairs it, and leaves text alone when the evidence is
weak:

```python
dhad.diagnose_order(text)   # kind, confidence and the reasons
dhad.fix_order(text)        # repaired text, or the same text if unsure
```

Lines whose order is ambiguous (a Latin word next to a number, for example)
are kept as they were, with a warning, instead of being guessed.

Short texts (a word or two) rarely carry enough evidence: `fix_order` then
returns them unchanged. If you know how a text was reversed, say so:
`dhad.fix_order(text, kind="reversed_line")`. See
[docs/order.md](https://github.com/dhad-ai/dhad/blob/main/docs/order.md), including its limitations.

## Chunk, count tokens, keep index and queries consistent

```python
# allow_download=True: tiktoken fetches the o200k_base file once, then works offline
chunks = dhad.chunk(doc.normalized("embedding"), tokenizer="o200k_base", max_tokens=512,
                    allow_download=True)
print(dhad.tokens.report(arabic_text, tokenizers=["o200k_base"], baseline=english_text,
                         allow_download=True).table())
dhad.Manifest(profile="embedding", tokenizer="o200k_base").save("index.dhad.json")
```

Chunks are cut at headings, paragraphs, sentences (`. ! ? ؟`), then `؛` and `،`,
then spaces, never inside a word, and keep their page numbers. There is no default tokenizer, and nothing
is downloaded unless you pass `allow_download=True`. A `Manifest` records how an
index was normalized and warns when queries are normalized differently. See
[docs/chunking.md](https://github.com/dhad-ai/dhad/blob/main/docs/chunking.md).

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
[docs/normalization.md](https://github.com/dhad-ai/dhad/blob/main/docs/normalization.md).

## Reference for Arabic correctness

dhad's primary reference for Arabic correctness is the
[King Salman Global Academy for Arabic Language](https://ksaa.gov.sa/)
(مجمع الملك سلمان العالمي للغة العربية); Unicode is the reference for encoding.
Our comparison with the Academy's *Arabic Computational Linguistics Standards* is in
[docs/STANDARDS_ALIGNMENT.md](https://github.com/dhad-ai/dhad/blob/main/docs/STANDARDS_ALIGNMENT.md).
dhad is independent and not endorsed by the Academy.

## What dhad does not do

- It does not OCR anything unless you pass `ocr=`: scanned pages are reported (`needs_ocr`) and left out of `doc.text` and chunks.
- Its OCR is not exact: Tesseract misreads many Arabic-Indic digits and Latin words; Nuqta needs Ollama and takes minutes per page on a CPU. Check numbers that matter (see [docs/ocr.md](https://github.com/dhad-ai/dhad/blob/main/docs/ocr.md)).
- It does not recognize handwriting, and does no layout analysis (multi-column pages and tables are read as the engine segments them).
- It reads PDF, UTF-8 text and image files only: no DOCX, HTML, EPUB, or text in other encodings (convert Windows-1256 files to UTF-8 first).
- Text rebuilt from glyph positions (some macOS and browser PDFs) is experimental and may contain errors.
- It does not split text by meaning (semantic chunking); chunk boundaries are structural.
- It does not stem, lemmatize, expand synonyms, add diacritics, translate or identify dialects.
- It does not apply blanket Unicode NFKC.
- It does not remove HTML or other markup; use an HTML parser first.
- Only Arabic (`language="ar"`) is supported. Persian and Urdu are planned.

## License

Apache-2.0. See [LICENSE](https://github.com/dhad-ai/dhad/blob/main/LICENSE) and [NOTICE](https://github.com/dhad-ai/dhad/blob/main/NOTICE). Character tables are
derived from the Unicode Character Database under the Unicode License v3.
