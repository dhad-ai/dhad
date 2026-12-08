# Loading documents

```python
import dhad

doc = dhad.load("report.pdf")           # PDF needs: pip install "dhad[pdf]"
doc.text                                 # all pages, in logical order
for page in doc.pages:
    print(page.number, page.verdict, page.source, [i.code for i in page.issues])

clean = dhad.normalize(doc.text, "search")  # load() does not normalize
```

`dhad.load` reads PDF, plain text (`.txt`, `.text`) and Markdown (`.md`,
`.markdown`) files. Text files are split into pages at form feeds (`\f`).
Images are accepted but get the verdict `needs_ocr`: dhad has no OCR yet.

## Verdicts

| Verdict | Meaning |
|---|---|
| `ok` | The page has a usable text layer, already in logical order. |
| `repaired` | The page has a usable text layer that dhad put back in logical order. The issues say how (`order.repaired`, `order.rebuilt_from_positions`). |
| `needs_ocr` | No usable text: no text layer on a page with images, a page that is mostly image, too many characters the extractor could not map, at least half of the lines garbled, or a page that took too long to read. |
| `mixed` | Some lines are garbled and some are fine (fewer than half garbled). The text is returned; the garbled lines need OCR. |
| `empty` | No text and no images. |

Every decision is explained in `page.issues`: each `Issue` has a stable `code`,
a message, a severity and a `detail` with the measured values and the
thresholds they were compared with.

### Thresholds

Defined in `dhad/io/verdict.py`. They are starting points, to be calibrated on
real documents in the benchmark.

| Rule | Threshold |
|---|---|
| A line is garbled if this share of its characters is U+FFFD, U+0000, private-use or a control character | 20% |
| ... or if this share of its letters are Latin-1 accented letters (Arabic decoded with the wrong code page, such as `ÇáÚÑÈíÉ`) | 30% |
| The page needs OCR if this share of its lines is garbled (otherwise, with any garbled line, it is mixed) | 50% |
| A page with images and fewer non-space characters than this is mostly image | 20 |
| The page needs OCR if the extractor flagged this share of characters as badly mapped | 5% |

## How the order of a PDF page is decided

PDF producers store Arabic in different ways. What dhad saw on public PDFs from
five producers (December 2026):

* Word, Illustrator and web pages printed to PDF reached it in **logical order**.
* macOS (Quartz) output had the **letters reversed inside words**, with the word
  order kept.
* Chrome output was **jumbled**: neither logical nor a clean reversal.

So for each page dhad:

1. takes the text layer as extracted (pypdfium2);
2. runs `diagnose_order` on it, and if the page alone has too little evidence,
   on the whole document;
3. keeps it if it is logical, or repairs it with `fix_order` if it is reversed
   with enough confidence (lines that cannot be repaired with certainty are kept
   as extracted, issue `order.lines_kept`);
4. only if neither is confident, rebuilds the lines from the positions of the
   glyphs on the page (issue `order.rebuilt_from_positions`, a warning).

Rebuilding from positions groups glyphs into lines by baseline, puts them in
display order, chooses word boundaries from the largest gaps between glyphs
(as many as there are space characters on the line), then converts each line to
logical order. On real pages the result is readable but **not exact**: word
spacing can be wrong (a space too many or too few), and brackets, diacritics
and dates can be misplaced. Treat such pages with care; the warning issue
marks them.

## Limits and isolation

```python
dhad.load(path, limits=dhad.Limits(max_file_bytes=200 * 2**20, max_pages=5000, page_timeout_s=60))
```

| Limit | Default | When exceeded |
|---|---|---|
| `max_file_bytes` | 100 MiB | `ResourceLimitError` before the file is opened |
| `max_pages` | 2000 | `ResourceLimitError` after the PDF is opened, before any page is read |
| `page_timeout_s` | 30 s | the page is skipped: verdict `needs_ocr`, issue `page.timeout` (error); reading continues with a fresh worker |

By default (`isolate=True`) PDF pages are read in a separate Python process
(`python -m dhad.io.worker`), so a slow or hostile page can be abandoned without
affecting your program. No `if __name__ == "__main__"` guard is needed. With
`isolate=False` pages are read in your process (faster for many small files)
and the page time limit is not enforced.

dhad never makes network calls while loading, and never runs code from a
document.

## What `load` does not do

* **No OCR.** Pages that need it are marked `needs_ocr`; OCR is planned.
* **No normalization.** Apply `dhad.normalize(text, profile)`; all profiles but
  `quran-safe` also restore lam-alef ligatures that Word and macOS store
  alef-first (`fix_lam_alef_order`).
* **No layout analysis.** Multi-column pages, tables, headers and footers are
  read line by line as the extractor returns them.
* **Words glued together** in text layers that lack spaces (seen in Word
  output) are not separated.
* Lam-meem ligatures stored meem-first by Word are not repaired (see
  DECISIONS.md, ADR-0024).
