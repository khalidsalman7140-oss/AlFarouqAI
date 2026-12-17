# Audit report — AlFarouqAI 0.3.0a3

**Input:** `AlFarouqAI-main.zip` (563 files, 33 Python modules). Compared with GitHub `khalidsalman7140-oss/AlFarouqAI` (`main`, one commit): **byte-identical**, no missing/outdated files.
**Baseline:** 88 passed / 45 skipped with core deps; 113 passed / 20 skipped after installing light extras. No test failed — all defects below were found by running real inputs, and each was reproduced before fixing.

| # | Defect (reproduced) | Cause | Fix |
|---|---|---|---|
| 1 | Arabic words split at diacritics (`الْعِلْمُ` → `ال`, `ور`) | `\w+` regex; harakat are combining marks | `local.tokens` strips marks first |
| 2 | `kb/document.search` misses `ابراهيم` vs `إبراهيم`, diacritics | no normalisation | `fold_arabic` in retrieval |
| 3 | `code.analyze` finds 0 files if absolute path contains `build`/`dist`/`venv` | exclusion tested on absolute path parts | relative parts only |
| 4 | After duplicate `Scheduler.add`, every `tick` fails (open transaction) | no rollback | rollback + `ValidationError` |
| 5 | `vision.ocr` returns garbage when text contains `"` | TSV parsed with CSV quoting | `QUOTE_NONE` |
| 6 | `database.profile` AttributeError on some Python builds | `enable_load_extension` absent | guarded |
| 7 | Binary input → raw `UnicodeDecodeError` (API 500) | undecoded errors | `ValidationError` |
| 8 | `Config(timeout=True)` accepted | bool is int | rejected |
| 9 | `audio.info` ZeroDivisionError on rate 0 | no check | `ValidationError` |
| 10 | `data.recommend` quadratic | `list.index` per row | dict lookups |
| 11 | Long LLM prompts lose the question | right truncation | left truncation (static fix) |
| 12 | Stale `DELIVERY_MANIFEST.json`; `__pycache__` in archive | not regenerated | regenerated, cleaned |

Defects 1–4, 7–9 were confirmed to **fail on the original code** with the same tests that pass now.
Reviewed and found sound: config validation, consent gates, path/size limits, API auth (constant-time), model hashing, agent DAG cycle detection.
Security scan: no secrets/keys found. Observation: the owner-private guide is in the public repo.
