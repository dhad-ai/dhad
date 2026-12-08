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

## What OCR in dhad does not do

* **Latin words and digits** inside Arabic lines are Tesseract's weak spot:
  Latin words can come out as digits, and on real scans dates and numbers were
  often misread. Check numbers in OCR'd text before relying on them.
* **Stamps, logos and signatures** produce noise characters.
* No layout analysis: multi-column pages and tables are read as Tesseract
  segments them.
* No handwriting.
* No GPU or vision-language models are built in. They can be used through
  your own provider.
