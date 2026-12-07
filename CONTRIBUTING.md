# Contributing to dhad

> The full bilingual guide arrives in Phase 8. This is the minimum needed to work on the code today.

## Setup

```sh
# Install uv: https://docs.astral.sh/uv/
uv sync                       # creates .venv with dev tools from uv.lock
uv run pre-commit install     # optional: run checks on every commit
```

## Always use UTF-8

dhad processes Arabic text. On Windows, Python can default to a legacy code page and silently corrupt it.

- Set `PYTHONUTF8=1` in your shell (CI does this):
  - PowerShell: `$env:PYTHONUTF8 = "1"` (or set it permanently in your user environment variables)
  - bash/zsh: `export PYTHONUTF8=1`
- Always pass `encoding="utf-8"` to `open()`, `Path.read_text()` and `Path.write_text()`. Ruff rule PLW1514 enforces this.
- Tests must not depend on printing Arabic to the console. Assert on strings or code points.

## Checks (all must pass before a PR)

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
```

## Rules

These rules apply to every contribution.

**Licensing**
- dhad is Apache-2.0. Do not copy code from GPL, LGPL or AGPL projects (for example PyArabic, PyMuPDF). Reading their docs for ideas is fine; implement from the Unicode standard (UAX #9, the Unicode Arabic charts) and your own reasoning.
- Do not add a dependency, model, dataset or font without discussing it in an issue first. Every one is recorded in [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md) with its license. The core stays pure Python.
- Test fonts must be OFL-licensed.

**Security and privacy**
- dhad is offline by default: no network calls unless the user explicitly enables a feature that needs one, and no telemetry, ever.
- Never use `eval`, `exec` or `pickle` on input.
- Never commit documents unless they are public domain or openly licensed, with the source URL and license recorded in [corpus/MANIFEST.yaml](corpus/MANIFEST.yaml).

**Honesty**
- No number goes into the README or docs unless a script in this repo produced it, with dataset, versions and date recorded next to it.
- Compare fairly with other tools, credit them, and never disparage them. No "first", "best" or "state of the art" claims.

**Arabic correctness**
- The primary reference for Arabic correctness is the King Salman Global Academy for Arabic Language (its Arabic Computational Linguistics Standards and the Riyadh Dictionary); Unicode is the reference for code points. Cite the source for any linguistic claim in a PR. Never claim the Academy endorses dhad.
- Every transformation is a named, documented step that can be turned on or off on its own.
- Normalization is idempotent: `normalize(normalize(x)) == normalize(x)`.
- The `quran-safe` profile changes no letters and no marks.
- Lossy steps (e.g. ة→ه, ى→ي, dropping hamza) are off by default, and the docs explain the trade-off.
- Do not strip ZWNJ (U+200C) blindly: it carries meaning in Persian.

**Workflow**
- Write the failing test first for core logic. Never weaken or skip a test to make it pass.
- Small commits with [Conventional Commit](https://www.conventionalcommits.org/) messages (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
- Design decisions go in [DECISIONS.md](DECISIONS.md); ideas outside the current scope go in [IDEAS.md](IDEAS.md).
