# Third-party components

Every dependency, model, dataset and font used by dhad is listed here with its
version, license and reason. Runtime entries are checked in CI by
`scripts/check_runtime_licenses.py` (allowlist: MIT, BSD, Apache-2.0, ISC, PSF).

## Runtime: core (`pip install dhad`)

None. The core is pure Python with zero third-party runtime dependencies.

## Runtime: optional extras

Each one is added only after the maintainer approves it (license, maintenance
status, install size).

| Extra | Package | Version | License | Reason |
|---|---|---|---|---|
| `pdf` | pypdfium2 | >=5.15,<6 (5.15.2 tested) | BSD-3-Clause and Apache-2.0; bundles the PDFium binary, whose dependency licenses (read 2026-12-08) are Apache-2.0, BSD, MIT, Boost, zlib, libpng, FreeType (FTL) and Unicode v3. The musllinux wheels also bundle libgcc/libstdc++ (GPL with the GCC Runtime Library Exception). pypdfium2's documentation is CC-BY-4.0. | Reading PDF text layers and glyph positions (ADR-0022). Listed as a reviewed exception in the runtime license check because its declared license is a compound string; the exception names the reviewed versions, so a new release fails the check until its bundled licenses are read again. |
| `tokens` | tiktoken | >=0.14,<1 (0.14.0 tested) | MIT | Counting tokens with OpenAI encodings (ADR-0027). Encoding files are read from the local cache only unless the caller passes `allow_download=True`. |
| `tokens` | tokenizers | >=0.23,<1 (0.23.3 tested) | Apache-2.0 | Counting tokens with Hugging Face tokenizers (ADR-0027). |
| `tokens` | huggingface-hub | >=1,<3 (2.6.0 tested) | Apache-2.0 | Finding a model's `tokenizer.json` in the local cache (`local_files_only=True` unless `allow_download=True`). |
| `ocr` | tesserocr | >=2.13,<3 (2.13.0 tested) | MIT | Tesseract OCR for pages without a usable text layer (ADR-0029). Its wheels bundle Tesseract 5.5 (Apache-2.0) and its libraries; the Windows wheel's bundled licenses (read 2026-12-08, `dist-info/licenses/.wheel-licenses/`) include Leptonica (BSD-2), ICU (Unicode), OpenSSL (Apache-2.0), libcurl (curl), libxml2 (MIT), libarchive, zlib, zstd, lz4, libpng, libjpeg-turbo, libtiff, libwebp, giflib, openjpeg, libssh2, krb5, bzip2, liblzma, lerc, libdeflate, libpsl, ca-certificates, **libiconv (LGPL, a separate DLL)** and the Microsoft C++ runtime; the maintainer approved these. The Linux and macOS wheels (2.13.0, read 2026-12-10) ship only tesserocr's own LICENSE, not the licenses of the libraries they bundle: the manylinux wheels bundle Leptonica, libjpeg, libpng, libtiff, libwebp, Tesseract and **libjbig (JBIG-KIT, GPL-2.0-or-later; https://www.cl.cam.ac.uk/~mgk25/jbigkit/)**, linked by libtiff; the musllinux wheel adds libgcc_s and libstdc++ (GCC Runtime Library Exception); the macOS wheels (macOS 15 or later only) bundle liblzma and libzstd. dhad does not redistribute these wheels: the user's installer downloads them from PyPI when `dhad[ocr]` is chosen, and dhad itself stays Apache-2.0. The maintainer approved keeping the extra (2026-12-10); users with GPL constraints should install Tesseract from their own source. Tesserocr does not need Pillow. |

Packages the `tokens` extra pulls in (2026-12-10: 26 packages with `pdf` and `ocr`): all MIT, BSD, Apache-2.0 or PSF, except
certifi (MPL-2.0, through tiktoken -> requests), tqdm (MPL-2.0 AND MIT, through huggingface-hub), regex
(Apache-2.0 AND CNRI-Python) and packaging (Apache-2.0 OR BSD-2-Clause). The maintainer approved these on
2026-12-08; each is a named exception in the license check, so another MPL package still fails it.
Installed size, measured by hand for the dependency review (fresh virtual environment, Windows, 2026-12-08;
not produced by a repo script): tiktoken with its dependencies 5.7 MB, tokenizers with its dependencies 28 MB.

## Data

| Data | Version | License | Use |
|---|---|---|---|
| Unicode Character Database (`UnicodeData.txt`) | 18.0.0 (sha256 `0736451d...08950`) | Unicode License v3 (`LICENSES/Unicode-3.0.txt`) | Source of the generated tables in `src/dhad/_unicode/tables.py` (presentation-form mapping). The UCD file itself is not committed; `scripts/gen_unicode_tables.py` reads a local copy. |
| Unicode Character Database (`DerivedBidiClass.txt`, `BidiBrackets.txt`, `BidiMirroring.txt`) | 18.0.0 | Unicode License v3 | Source of `src/dhad/_unicode/bidi_tables.py` (bidi class, paired brackets, mirroring). Hashes in the generated file. |
| Unicode `BidiCharacterTest.txt`, subset (test data only) | 18.0.0 | Unicode License v3 | `tests/data/BidiCharacterTest-implicit-18.0.0.txt.gz`: the 91,605 test lines without explicit formatting characters; conformance test for `dhad.order.bidi`. Not shipped in the wheel. |

## Models, datasets, fonts

| Item | Version | License | Use |
|---|---|---|---|
| Tesseract `ara.traineddata` (tessdata_best) | commit 9ddc24e7 (2017-09-14), sha256 `ab9d157d...5896`, 12.6 MB | Apache-2.0 | OCR model; **not shipped**: downloaded only with `allow_download=True` (or provided by the user) into the user cache; downloaded in the CI `ocr` job for one test. |
| Nuqta-Arabic-OCR 0.8B and 4B, GGUF Q4_K_M (Hugging Face `SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF`, `-4B-GGUF`; base models Qwen3.5) | as pulled by the user | Apache-2.0 (model cards, read 2026-12-09) | Model for `dhad.ocr.nuqta()`; **not shipped and never downloaded by dhad**: the user pulls it with Ollama. Ollama itself (MIT) is not a dependency; dhad talks to it over HTTP with the standard library. |
| `bench/ocr/pages/*.txt` | 2026-12-09 | Apache-2.0 (text written for dhad; fictional association, no real document) | Expected text of the synthetic OCR measurement pages; images are generated by `bench/ocr/make_pages.py` and not committed. |
| `tests/data/ocr/arabic-lines.jpg` and `.txt` | made with `scripts/make_ocr_fixture.py`, 2026-12-08 | Apache-2.0 (text written for dhad); rendered with Noto Naskh Arabic (OFL-1.1) | OCR test image (three lines of dhad's own text); test data only. |
| `tests/data/review/regulation_16.*` | text from the maintainer's review, 2026-12-14; PDFs made with Chrome and LibreOffice by `tests/data/review/make_pdfs.py` (versions in `VERSIONS.txt`) | Apache-2.0 (text written for dhad's tests); the PDFs embed subsets of Noto Naskh Arabic (OFL-1.1): the variable font in tests/data/fonts (Chrome) and an installed static NotoNaskhArabic-Regular (LibreOffice, which ignores @font-face) | Fixture for order repair and lines rebuilt from glyph positions; test data only. |
| Noto Naskh Arabic (variable), `tests/data/fonts/` | from google/fonts, 2026-12-08 (sha256 `67b5a525...b72f`) | SIL Open Font License 1.1 (`tests/data/fonts/OFL-NotoNaskhArabic.txt`) | Test fixtures only; not shipped in the wheel. |

## Dev-only (not distributed)

These are used to develop, test and build dhad. They are never installed by
`pip install dhad` and are not covered by the runtime license check. Versions
are the ones `uv.lock` resolves for Python ≥ 3.11 as of 2026-12-07; on 3.10 the
lock resolves some older versions (e.g. hypothesis 6.168.5, coverage 7.16.2,
pre-commit 4.6.2). **`uv.lock` is the authoritative list** of exact dev
versions, including transitive dev-only dependencies. Licenses were read from installed
package metadata (pip-licenses `--from=mixed`) or, for non-Python tools, from
the GitHub repository's license field.

| Tool | Version | License | Reason |
|---|---|---|---|
| ruff | 0.17.6 | MIT | lint and format |
| mypy | 2.4.1 | MIT | static type checking (`--strict`) |
| pytest | 9.2.0 | MIT | test runner |
| pytest-cov | 7.1.0 | MIT | coverage measurement |
| coverage | 7.18.0 | Apache-2.0 | used by pytest-cov |
| hypothesis | 6.170.32 | MPL-2.0 | property-based tests (idempotency etc.) |
| pre-commit | 4.7.0 | MIT | git hooks |
| pre-commit-hooks | v6.0.0 | MIT | standard hygiene hooks (via pre-commit) |
| pip-licenses | 6.0.1 | MIT | runtime license check (run via `uv tool run`) |
| actionlint | 1.7.12 | MIT | GitHub Actions workflow lint (binary, CI and local) |
| hatchling | (build backend, ≥1.27) | MIT | builds sdist and wheel; not a runtime dependency |
| uv | 0.13.13 (local) | Apache-2.0 OR MIT | environment and tool management |
| Pillow | (any, not in `uv.lock`) | MIT-CMU | only for `scripts/make_ocr_fixture.py`, run by hand in a separate environment |

Transitive dev-only dependencies with non-allowlisted licenses, for awareness:
`pathspec` (MPL-2.0, via mypy). Like hypothesis, it is never distributed.

## GitHub Actions used in CI (not distributed)

| Action | Pinned version |
|---|---|
| actions/checkout | v7.0.1 (SHA-pinned) |
| astral-sh/setup-uv | v10.4.2 (SHA-pinned) |
| actions/upload-artifact | v7.0.2 (SHA-pinned) |
| actions/download-artifact | v8.0.2 (SHA-pinned) |
