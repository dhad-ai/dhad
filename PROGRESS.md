# Progress

Checklist for v0.1.0. `[x]` done, `[ ]` open. See DECISIONS.md for the why.

## Phase 0: Foundations

- [x] Name availability checked (PyPI, npm, GitHub); option 1 chosen (ADR-0001)
- [x] uv installed (0.13.13); dev tools approved as a batch (ADR-0005)
- [x] Scaffold: pyproject (hatchling, src/ layout, py.typed), errors.py, smoke tests
- [x] Quality config: ruff (incl. PLW1514 preview, bandit), mypy --strict, pytest, coverage
- [x] CI: lint+types+actionlint; test matrix 3 OS × py3.10–3.13; build; install wheel+sdist; runtime license check
- [x] pre-commit config; .gitattributes (LF, binaries); .gitignore (corpus/private/)
- [x] LICENSE (Apache-2.0), NOTICE, DECISIONS.md, IDEAS.md, docs/THIRD_PARTY.md, corpus/MANIFEST.yaml, CONTRIBUTING.md (minimal)
- [x] docs/DESIGN.md drafted
- [x] Fresh-reviewer subagent review; 10 should-fix + 6 nits addressed (ADR-0007 revision, ADR-0009, ADR-0010, DESIGN Q7–Q9)
- [ ] Maintainer review of docs/DESIGN.md (open questions Q1–Q6)
- [x] Repo public at github.com/dhad-ai/dhad; first CI run green: 28/28 jobs (run 47833903603, 2026-12-07)

## Phase 1: normalize

- [ ] Plan
- [ ] Unicode tables generated and pinned
- [ ] Steps + profile registry, test-first
- [ ] explain()
- [ ] Property tests (idempotency, quran-safe, ZWNJ)
- [ ] Freeze the public API with maintainer sign-off
- [ ] Prepare 0.0.1a1 alpha release (README marked alpha); publish only on approval

## Phase 2: order repair
- [ ] not started

## Phase 3: load and per-page verdict
- [ ] not started

## Phase 4: chunk and tokens
- [ ] not started

## Phase 5: OCR provider
- [ ] not started

## Phase 6: integrations and CLI
- [ ] not started

## Phase 7: benchmark
- [ ] not started

## Phase 8: docs, demo, community files
- [ ] not started

## Phase 9: release preparation
- [ ] not started
