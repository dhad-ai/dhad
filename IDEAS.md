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
