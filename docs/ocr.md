# OCR

<!-- skip: needs dhad[ocr] and the Arabic model -->
```python
import dhad

ocr = dhad.ocr.tesseract(allow_download=True)  # pip install "dhad[ocr]"; downloads ara once
doc = dhad.load("scan.pdf", ocr=ocr)
for page in doc.pages:
    print(page.number, page.source, page.verdict)  # source "ocr" for recognized pages
```

`dhad.load(path, ocr=...)` recognizes the text of pages that have no usable
text layer, and of image files (PNG, JPEG, TIFF, BMP, WebP). Only pages
whose verdict is `needs_ocr` are recognized: pages with a good text layer are
never OCR'd, which keeps loading fast and avoids replacing exact text with
recognized text. Without `ocr`, those pages keep the verdict `needs_ocr`.

## The built-in provider: Tesseract

`dhad.ocr.tesseract()` uses Tesseract 5 through tesserocr, installed with
`pip install "dhad[ocr]"` (the wheels include Tesseract itself). Why Tesseract:
DECISIONS.md, ADR-0029 (an informal comparison; the benchmark will measure OCR
properly).

| Argument | Default | Meaning |
|---|---|---|
| `languages` | `("ara",)` | Tesseract language codes |
| `tessdata` | dhad's cache folder | a folder with `<language>.traineddata` files |
| `allow_download` | `False` | download a missing Arabic model |
| `dpi` | `300` | resolution PDF pages are rendered at |

**The model is downloaded only if you allow it.** Tesseract needs
`ara.traineddata` (from tessdata_best, Apache-2.0, 12.6 MB). With
`allow_download=True`, dhad downloads it from a pinned commit on GitHub, checks
its size and SHA-256, logs a warning on the `dhad` logger, and keeps it in the
cache folder: `DHAD_CACHE_DIR` if set, otherwise the user cache folder of your
platform. Without it, a missing model raises `ProviderError`. You can also pass
`tessdata=` a folder you manage yourself (needed for languages other than
`ara`).

## A more accurate provider: Nuqta through Ollama

Tesseract misreads many Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩), even on clean
pages, so dates and decree numbers come out wrong. `dhad.ocr.nuqta()` sends
each page to [Nuqta-Arabic-OCR](https://github.com/SalahAlHaismawi/nuqta-ocr)
(Apache-2.0), a vision model served by [Ollama](https://ollama.com) on your
machine. On dhad's measurement pages it read the text and the digits far more
accurately than Tesseract, and it is far slower (DECISIONS.md, ADR-0031).

<!-- skip: needs Ollama and the model -->
```python
import dhad

doc = dhad.load("scan.pdf", ocr=dhad.ocr.nuqta())  # 4B; nuqta("0.8b") is faster
```

Once, before the first use:

```
ollama pull hf.co/SalahALHaismawi/Nuqta-Arabic-OCR-4B-GGUF:Q4_K_M
```

| Argument | Default | Meaning |
|---|---|---|
| `size` | `"4b"` | `"4b"` (2.9 GB at 4-bit) or `"0.8b"` (560 MB; faster, but on real scans it sometimes invented text) |
| `url` | `http://127.0.0.1:11434` | the Ollama server |
| `dpi` | `150` | resolution PDF pages are rendered at (an A4 page is then about 2.2 megapixels) |
| `timeout_s` | `600` | how long one request may wait for the server |

* dhad adds no dependency for this: it talks to Ollama with the standard
  library, and never downloads the model itself.
* Pages go only to `url`, never through a proxy. Each page sent is logged on
  the `dhad` logger (DEBUG on this machine, WARNING if `url` is another one).
* **Speed** (ADR-0031): with a GPU (a T4), a few seconds to about 20 s per
  page; on a CPU only, 4B took several minutes per page and 0.8B about a
  minute. Use it for the pages where accuracy matters, or with a GPU.
* **Dates** come out in the order the page shows them; dhad does not reorder
  them.
* **Time:** this provider runs in your process, so `page_timeout_s` does not
  apply to it; `max_total_s` (600 s by default) is checked between pages. A
  vision model takes far longer per page than Tesseract, so raise
  `max_total_s` for long scans, or the remaining pages get `ocr.skipped`.
* If the model writes one phrase over and over instead of reading the page (a
  loop seen on real scans), that page gets `ocr.failed` instead of the
  invented text.
* If Ollama cannot be reached or does not have the model, the first page gets
  `ocr.failed` with the reason and OCR stops for the rest of the document
  (`ocr.skipped`).
* PDF pages are sent as PNG at `dpi`; image files are sent as they are
  (Ollama decodes them, and may not read every format dhad accepts). In the
  measurement, A4 pages scanned at 300 dpi were slower and less accurate than
  the same pages at 150 dpi (ADR-0031): scale large scans down first.
* The model reports no confidence, so these pages never get
  `ocr.low_confidence`. Like any OCR, check numbers that matter.
* Pass `ocr=dhad.ocr.OllamaOcr(model=..., prompt=...)` to use another model
  served by Ollama, or write your own provider (below) for any other engine.
  dhad ships presets only for engines it has measured as safe for numbers.
  For example, `bakrianoo/arabic-legal-documents-ocr-1.0` (a model for Arabic
  legal scans) had a lower error rate than Tesseract on dhad's pages, but it
  rewrote dates (`١٤٤٦/٠٣/١٢` became `١٢/٣/١٤٤٦`) and changed some digits, so it
  has no preset (ADR-0031). Check its license (Gemma Terms of Use) before use.

## What an OCR'd page looks like

* `page.source` is `"ocr"`.
* The issues that made the page need OCR are kept, followed by `ocr.applied`
  (provider, mean confidence from 0 to 100, dpi).
* The text gets a verdict from the same rules as a text layer (`ok`, `mixed`,
  ...). Its order is repaired only if it is confidently reversed.
* `ocr.low_confidence` (warning) when the engine's mean confidence is below 80
  (a starting point, see ADR-0030; to be calibrated in the benchmark). Check the
  text of those pages.
* If OCR found nothing, the page stays `needs_ocr` with `ocr.no_text`.
* If OCR could not run, the page stays `needs_ocr` with one of `ocr.failed`,
  `ocr.timeout`, `ocr.too_large`, `ocr.unsupported_image` or `ocr.skipped`,
  and the other pages are unaffected.

Pages that could not be read at all (`page.timeout`, `page.too_large`,
`page.skipped`, `page.error`) are not sent to OCR.

## Limits and isolation

OCR uses the limits of `dhad.Limits`:

* `max_ocr_pixels` (50 million by default): a PDF page is rendered at a lower
  resolution if 300 dpi would exceed it; an image file whose header declares
  more pixels is not read (`ocr.too_large`). Image files whose header dhad
  cannot measure are not passed to the engine (`ocr.unsupported_image`). GIF
  and animated WebP are always refused: their headers do not bound the size of
  their frames.
* Time, with `isolate=True` (the default) and the built-in provider: OCR runs
  in the worker process, so `page_timeout_s` applies to each page. For PDFs,
  `max_total_s` and `max_consecutive_timeouts` also apply, as when reading
  (remaining pages get `ocr.skipped`). An image file gets `page_timeout_s` plus
  the time to start the worker.
* Your own provider runs in your process, **without a time limit**. For PDF
  pages it receives the page rendered (in the worker) as pixels; for image
  files it receives the file's path and reads it itself.
* `max_ocr_pixels` caps the rendered page, not the memory PDFium needs to
  decode images embedded in the PDF while rendering. The worker process has no
  memory limit.

## Your own provider

Any object with a `name` and `recognize(image) -> OcrResult` works:

```python
class MyOcr:
    name = "my-ocr"

    def recognize(self, image: dhad.ocr.OcrImage) -> dhad.ocr.OcrResult:
        # image.path (an image file) or image.pixels (8-bit grayscale,
        # image.width x image.height, image.bytes_per_line per row) at image.dpi
        return dhad.ocr.OcrResult(text="...", confidence=None)
```

Its text goes through the same checks. A provider that raises an exception
gets `ocr.failed` on that page only.

## Numbers and dates

A misread digit looks like any other digit, so dhad cannot find most of them.
It can find the ones that make a date impossible: an OCR'd page whose text has
such a date gets the warning `ocr.suspect_numbers`, with how many dates were
impossible, how many were found, and up to three of them as `examples`. The
text is not changed: the right digits cannot be known from it. Treat every
number on a page with this warning as unreliable, and read the page again with
a provider that reads digits better (`dhad.ocr.nuqta()`) or check it by hand.

What counts as a date: three groups of digits (ASCII, Arabic-Indic or Extended
Arabic-Indic) separated by `/`, followed by a calendar marker `هـ`, `ه` or `م`
written as a word of its own, not the start of a longer word (one stray digit between them is allowed, as
Tesseract leaves it). Without the marker, case and reference numbers
(`١٢/٧/٣٥٠`) look the same, so they are not checked.

A date is possible if it can be read as day, month and year with the year first
or last, day and month either way round, and:

| Part | Allowed |
|---|---|
| Year | four digits from 1300 to 1500 (Hijri) or 1900 to 2100 (Gregorian), or two digits |
| Month | 1 to 12, one or two digits |
| Day | 1 to 30 in a Hijri year, 1 to 31 otherwise, one or two digits |

Limits: a misread date that is still possible (`١٧٦` read as `111`, `٥/٩` read
as `8/4`) is not noticed, and neither are numbers that are not dates. Dates
before 1300 AH or 1900 CE are reported as impossible. Only OCR'd pages are
checked: a text layer holds the characters the author typed. Dates written with
other separators (`-`, `.`), with month names, or with the marker in a
presentation form (`ﻫ`) are not checked. A typo in the original page gives the
same warning as a misread.

## What OCR in dhad does not do

* **Arabic-Indic digits and Latin words** are Tesseract's weak spot: most
  Arabic-Indic digits were misread even on clean pages, and Latin words can come
  out as digits. Use `dhad.ocr.nuqta()` where numbers matter, and check numbers
  in OCR'd text before relying on them. `ocr.suspect_numbers` catches only the
  misreads that make a date impossible (see [Numbers and dates](#numbers-and-dates)).
* **Stamps, logos and signatures** produce noise characters.
* No layout analysis: multi-column pages and tables are read as Tesseract
  segments them.
* No handwriting.
* No OCR model is bundled or downloaded by default: `tesseract()` downloads
  its model only with `allow_download=True`, and `nuqta()` / `OllamaOcr` need
  an Ollama server you run yourself.
