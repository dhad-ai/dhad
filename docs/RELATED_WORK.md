# Related work

Other projects that work on Arabic text from PDFs, credited here. Facts were
checked on 2026-12-08 from each project's own repository and PyPI page; they
may have changed since. Nothing below was copied into dhad.

| Project | What it does | License (as published) | Notes |
|---|---|---|---|
| [qalam](https://github.com/misraj-ai/qalam) (Misraj AI) | Logical-order Arabic extraction from digitally-born PDFs without OCR; base letters instead of presentation forms; per-page verdict on which pages need OCR. Rust + Python. | GPL-3.0 in the repository (the PyPI page says MIT) | The closest project to dhad. Planned as a baseline in dhad's benchmark, run as a separate program (ADR-0023). |
| [versed](https://github.com/bilalghalib/versed) (`versed-pdf`) | Arabic and bilingual PDF extraction, glyph repair, source-mapped reading preparation. | MIT; its `pdf` extra uses PyMuPDF (AGPL) | |
| [arabic-repair](https://github.com/balswyan/arabic-repair) | Detects and repairs visually baked Arabic from PDFs, OCR and legacy sources. | MPL-2.0 on PyPI; no license file in the repository | |
| [mini-rag](https://github.com/bakrianoo/mini-rag) (Abu Bakr Soliman) | Educational, step-by-step RAG application, widely followed by Arabic developers. | Apache-2.0 | Loads PDFs with PyMuPDF through LangChain, with no Arabic-specific handling: the kind of pipeline dhad's planned LangChain loader is meant to help. |
| [KITAB-Bench](https://github.com/mbzuai-oryx/KITAB-Bench) (MBZUAI, ACL 2025) | Benchmark for Arabic OCR and document understanding. | MIT (code); data license to be checked | Candidate source for dhad's benchmark (Phase 7). |

How dhad differs, by design: Apache-2.0 with a pure-Python core; named,
toggleable normalization profiles (including `quran-safe`); order repair that is
explained (`reasons`), built on a conformance-tested implementation of the
Unicode Bidirectional Algorithm, and that leaves ambiguous lines unchanged
rather than guessing. Measured comparisons will come only from dhad's published
benchmark script.
