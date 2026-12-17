# 0.3.0a3 — 2026-12-16
**PyPI note.** PyPI currently holds 0.3.0a1 and 0.3.0a2. The 0.3.0a2 files contain the 0.3.0a1 *code* (only `pyproject.toml` and the README differ; `alfarouqai.__version__` reports `0.3.0a1`) and have no `all` extra, so `pip install "alfarouqai[all]"` only warns. 0.3.0a3 is the first release with the fixes, the `all` extra and a matching `__version__`. It has **not** been published; publishing needs the owner's explicit approval.
Audit-and-hardening release of the supplied 0.3.0a1 source (identical to GitHub `main`).
90 capabilities; every defect below has a regression test that fails on 0.3.0a1.

## Fixed
- Arabic tokenisation split words at diacritics (harakat), so `text.analyze`, keywords and search returned fragments such as `ال`. Diacritics/tatweel are now stripped before tokenising.
- Lexical retrieval (`document.search`, `KnowledgeBase`) missed matches across alef variants, ya/alef-maqsura, ta-marbuta and diacritics; light Arabic folding added.
- `code.analyze` silently skipped a whole project whose absolute path contained `build`, `dist`, `venv`, ... — exclusions now apply only inside the analysed root.
- `Scheduler.add` with a duplicate id left a transaction open, so every later `tick()` failed with "cannot start a transaction within a transaction". Now a clear `ValidationError`, with rollback. Added `Scheduler.result`, `recover_running`, context manager.
- `vision.ocr` parsed Tesseract TSV with CSV quoting; any recognised `"` merged rows and produced garbage text.
- `database.profile` crashed with `AttributeError` on Python builds lacking `Connection.enable_load_extension`.
- Binary/non-UTF-8 files raised raw `UnicodeDecodeError`/`csv.Error` (HTTP 500 through the API); now `ValidationError`. Corrupt knowledge-base JSON likewise.
- `Config(timeout=True)` / `max_rows=True` were accepted (bool is an int).
- `audio.info` divided by zero on a WAV header with sample rate 0.
- `data.recommend` used `list.index` per row (quadratic); now O(1) lookups.
- Local LLM prompts longer than 1024 tokens lost the question (right-side truncation); now left-truncated. (Logic change only; not re-verified with real weights in this environment.)
- API: non-ASCII `Authorization` header handled; version single-sourced from `__version__`.
- `DELIVERY_MANIFEST.json` was stale; regenerated for this release.

## Added
- `eval.classification`, `eval.regression` — precision/recall/F1, confusion matrix, MAE/RMSE/R2 (cross-checked against scikit-learn/numpy in tests).
- `ml.crossval` — leakage-safe k-fold cross-validation.
- `text.language` — Unicode-script profile (Arabic/Latin/mixed, RTL, diacritics, Arabic-Indic digits).
- `data.correlate` — Pearson/Spearman matrix.
- `kb.index` / `kb.search` — persistent offline Arabic-aware lexical knowledge base (no model download).
- `TextModel.save` and `load_model()` — consent-gated skops persistence.
- `models.verify()` and `alfarouq models --verify NAME` — offline SHA-256 integrity check of cached weights.
- `alfarouq serve` — authenticated text API (loopback by default), per-address rate limiting, `/v1/capabilities`.
- stdlib `logging` logger `alfarouqai`; `scripts/benchmark.py`.
- `pip install "alfarouqai[all]"` — new `all` extra (every runtime extra, not `dev`) plus a new `ocr` extra. Verified: clean Python 3.12 venv, 139 packages, `pip check` clean; resolver-checked for Python 3.10–3.14 on Linux/macOS/Windows (see `reports/INSTALL_REPORT_0.3.0a3.md`). `dependencies.EXTRAS` is test-guarded against `pyproject.toml`.
- Text services (pure Python, offline): `text.normalize`, `text.sentences`, `text.chunk`, `text.spell` (`alfarouqai/textkit.py`).
- `KnowledgeBase`: inverted index, BM25 (`method='bm25'`, now default for `kb.search`; `'tfidf'` kept), word-safe chunking, `kb.index(text=..., source=...)` for OCR output.
- Image services (classical, offline): `image.quality`, `image.enhance`, `image.transform`, `image.similarity`, `image.skew` (`alfarouqai/imagekit.py`); the `vision` extra now includes Pillow.
- Advanced services (`alfarouqai/advanced.py`, `docs/bilingual/ADVANCED_SERVICES.md`): `ml.automl`, `ml.explain`, `data.drift`, `kb.search_multi` (rank fusion + MMR), `kb.graph` (co-occurrence graph, personalised PageRank), `memory.add/recall/forget` (SQLite, relevance x importance x recency), `code.search` (AST), `project.ask` + `alfarouqai.ask()` + `alfarouq ask` (folder Q&A with citations).
- Opt-in light Arabic/English stemming (`kb.index(..., stem=True)`, `alfarouqai.local.light_stem`): the definite-article benchmark row goes from 0.03 to 0.97 recall@1.
- `scripts/publish_pypi.py` (dry-run by default, refuses to upload without `--owner-approved`), `scripts/build_services_catalog.py` (generated bilingual service catalogue, test-guarded).
- `scripts/benchmark_nlp.py` — reproducible Arabic retrieval benchmark vs scikit-learn.

# 0.3.0a1 — 2026-11-19
Incremental release from the owner's supplied 0.2 archive. 64 capabilities;
133 installed-wheel tests, 88 dependency-light tests and 61 exact examples pass.
Adds real Arabic NLP and business/industrial/developer services, ONNX/Keras,
resource hints, a reusable one-call model gateway and cautious text fallback.
Adds complete Arabic/English guides, private owner master guide, mobile HTML,
locally executed notebook and owner-controlled publishing/Drive helpers.
Source license now Apache-2.0 per latest open-source request; founder identity
assets separately reserved. No public publication or Google OAuth upload.
Unverified actual-weight adapters and hardware/cloud limits are documented in
reports/RELEASE_REPORT.ar.md; no assertion of universal task/model support.

# 0.2.0 — 2026-11-15 (local alpha; not published)
- Preserved all 0.1.0 tools/tests, identity and proprietary rights.
- Actual local SmolLM2, multilingual MiniLM, Whisper and pretrained TorchVision engines.
- OCR/TTS, neural training+safetensors restore, FAISS+SQLite RAG, LLM-guided agents.
- Durable local scheduler, forecasting/recommendations/anomaly detection, real MQTT/Serial transports.
- PyAV compatibility fix and additional optional dependency plans.
- Experimental diffusion adapters explicitly NOT runtime-tested with weights.
- Updated bilingual handbook/curriculum, notebooks and deployment preparation.

# Changelog
## 0.1.0 — 2026-11-14 (local alpha; not published)
- Dependency-free core, explicit bilingual router and result exports.
- Local text/CSV/code/log/sensor tools; optional ML, vision and documents.
- Bounded agent DAG, lexical retrieval and local-model adapters.
- Safety policies, bilingual docs, founder assets, tests and local packaging.
- See reports/FINAL_REPORT.ar.md for measured verification and limitations.
