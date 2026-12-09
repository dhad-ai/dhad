# Ideas (parked, out of current scope)

Ideas that came up outside the current phase. Not commitments.

- Dependabot (or Renovate) for SHA-pinned GitHub Actions and uv.lock updates. Would need maintainer approval as a repo setting.
- A `Makefile` (or `uv run` task scripts) for `make bench`, `make check`, etc. `make` is not available on stock Windows, so consider a cross-platform task runner, or plain `python scripts/...` entry points.
- An npm package under `@dhad-ai` (e.g. a JS port of fix_order for browser and Node pipelines). Name reserved by the org only.
- `drop_hamza` step (e.g. ؤ→و, ئ→ي, standalone ء): the brief lists it as an example lossy step, but the exact mapping is a linguistic decision for the maintainer. Not implemented in Phase 1.
- Canonical composition/ordering of Arabic marks (NFC-like, Arabic only), so text with the same marks in a different order compares equal when harakat are kept.
- Optional mapping of Arabic punctuation and separators (٫ ٬ ٪ ، ؛ ؟) to ASCII for search.
- Strip a leading BOM U+FEFF.
- Persian/Urdu (`fa`, `ur`) profiles: ی/ي and ک/ك unification, ZWNJ-aware rules.
- Search with inflections and synonyms (KSGAAL standard, section سابعًا "استعمال خصائص العربية في البحث"): an optional stemming/lemmatization adapter. Any processor (e.g. Farasa) needs a license review first: no copyleft or non-commercial licenses.
- OCR plan for Phase 5 (discussed with the maintainer 2026-12-08). Biggest resource saving: OCR only pages whose verdict is needs_ocr. Default `[ocr]` provider: a light CPU engine (Tesseract or RapidOCR, Apache-2.0), chosen by measurement. Optional VLM providers, opt-in with explicit download and license shown on first use: `bakrianoo/arabic-legal-documents-ocr-1.0` (Gemma-3-4B fine-tune, Gemma license: needs maintainer approval), QARI-OCR (Qwen2-VL-2B, Apache-2.0). Excluded: Arabic-Nougat (GPL-3.0). Compare all on the same pages: character error rate, seconds per page, peak RAM/VRAM.

- **Dictionary-based word segmentation for glued words** (from ADR-0026): split
  glued tokens on rebuilt or reversed pages, where gap-based restoration is not
  applied. Needs an openly licensed Arabic word list (license review first).

- **OCR quality on real scans** (from ADR-0030): use Tesseract's per-word confidences to mark or drop noise from stamps and logos; a second pass for digits and dates (they were often misread); detect Latin runs and re-read them with `eng`.
- **MinerU adapter** (maintainer decision, ADR-0029): an optional OCR provider for users who install MinerU, forcing telemetry off and local parsing (or refusing). Planned with the Phase 6 integrations.

- **Memory cap for the worker process** (from the Phase 5 review): `RLIMIT_AS` on POSIX, a job object on Windows, so a PDF whose embedded images are huge cannot exhaust memory while rendering or reading.
- **Arabic document intelligence** (from an outside review, 2026-12-10): tables in government documents, bilingual Arabic/English layout, provenance of every value. Large; only after the benchmark shows where dhad helps (ADR-0032).
