# Test report — 0.3.0a3 (actually executed, Linux, Python 3.13, CPU)

| Run | Result |
|---|---|
| Full suite, source tree, light extras (ml, vision, documents, nlp, api, persistence) | **147 passed, 20 skipped, 0 failed** |
| Core-only profile (`-m 'not optional and not model and not system'`), wheel installed in a clean venv, no extras | **110 passed, 11 skipped, 0 failed** |
| New regression/feature tests `tests/test_v03a3.py` | 34 tests; 8 defect tests verified to fail on 0.3.0a1 |
| `python -m build` + `twine check` | wheel and sdist PASSED |
| Real `alfarouq serve` subprocess + HTTP round-trip | passed |
| Network blocked at socket level, core services | passed |
| New services executed as guide examples | 7/7 passed |

Benchmark (`reports/benchmark-0.3.0a3.json`, synthetic, tracemalloc inflates time): 100k-row CSV profile 4.0 s / 53 MiB; 100k-row correlation 3.4 s / 57 MiB; 100k-row classification metrics 1.1 s / 47 MiB; 940 KiB text analysis 0.5 s / 23 MiB.

Skipped (20): real model weights, ONNX, pymodbus, reportlab, Mosquitto, torch — not available here. See `KNOWN_LIMITATIONS.md`.
Not tested: GPU, torch/transformers paths, physical devices.

## Final release run (2026-12-16) / التشغيل النهائي
| Environment | Result |
|---|---|
| Source tree, Python 3.13, light extras (ml, vision, documents, api, nlp...) | 179 passed, 22 skipped |
| Built wheel + `[all]`, fresh Python 3.12 venv (141 packages, `pip check` clean) | 185 passed, 16 skipped |
| Built wheel, core only, fresh Python 3.11 | 133 passed, 60 skipped |
| Built wheel, core only, fresh Python 3.13 | 133 passed, 60 skipped |
Skips are tests that need real model weights, Mosquitto, a network opt-in or optional packages absent from that environment; they were not run. New in this release: `tests/test_textkit.py` (21 tests: gold sentence cases, spelling, BM25/TF-IDF vs brute-force reference), `tests/test_imagekit.py` (9 tests, synthetic ground truth, Tesseract pipeline), tiny-random-model torch tests, dependency-drift tests. Guide: 77 snippets; 54 re-executed with 0.3.0a3 this release; 23 (model-weight/espeak/Mosquitto cases) keep their earlier recorded result files (library_version 0.3.0a1) because they cannot run here.
