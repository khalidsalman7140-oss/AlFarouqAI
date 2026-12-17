# Known limitations — 0.3.0a3 / القيود المعروفة

## English
- **Not verified here (no torch, no model weights, no GPU):** `local.generate`, `nlp.classify`, `deep.*`, `vision.detect/classify/segment`, `video.track`, `speech.recognize`, `rag.*` embeddings, diffusion adapters. Their code was statically reviewed; the left-truncation change in `LocalLanguageModel` is untested with real weights. No GPU support or accuracy figure is claimed anywhere.
- **Skipped in this environment (20 tests):** real-weight tests, ONNX/pymodbus/reportlab/Mosquitto/torch tests (optional dependencies or hardware absent). They passed in the 0.3.0a1 owner environment per `reports/`, but were not re-run here.
- `kb.*` and `document.search` are **lexical** (shared words + light Arabic folding). No synonyms, morphology or semantic matching; use `rag.index` (needs sentence-transformers + faiss + a cached model) for semantic search.
- `text.language` detects **scripts**, not languages (Arabic vs Persian/Urdu, English vs French are indistinguishable).
- `ml.crossval` uses random folds and a RandomForest baseline; it is not time/group aware.
- `alfarouq serve`: no TLS, in-memory per-process rate limiting only, text-only task allow-list. Not a hardened production gateway.
- Tesseract/espeak-ng are external programs you install yourself; Arabic OCR quality depends on language packs and scan quality.
- `ALFAROUQ_AI_OWNER_MASTER_GUIDE_AR.*` is marked owner-private yet is present in the public GitHub repository. Review before publishing further.
- The "coding guide" outputs for the original 61 services were recorded in the 0.3.0a1 environment; only the 7 new examples were executed in this release.
- Claims such as "the single reference in the world" cannot be substantiated by software alone; this project makes no such claim.

## العربية
- **غير مُتحقَّق منه هنا (لا torch ولا أوزان ولا GPU):** التوليد المحلي، التصنيف بالنموذج، الشبكات العميقة، رؤية TorchVision، التتبع، التعرف على الكلام، تضمينات RAG، محولات الانتشار. روجعت شيفرتها ساكنًا فقط، وتعديل القص من اليسار في `LocalLanguageModel` لم يُختبر بأوزان حقيقية. لا ندّعي دعم GPU ولا أي دقة.
- **20 اختبارًا متخطى هنا:** اختبارات الأوزان الحقيقية وONNX وpymodbus وreportlab وMosquitto وtorch لغياب الاعتماديات أو العتاد.
- البحث في `kb.*` و`document.search` **معجمي** (كلمات مشتركة مع توحيد عربي خفيف) بلا مرادفات ولا دلالة؛ للبحث الدلالي استخدم `rag.index`.
- `text.language` يكشف **نظام الكتابة** لا اللغة (العربية والفارسية والأردية متماثلة).
- `ml.crossval` طيات عشوائية ونموذج RandomForest أساسي، وغير مناسب للبيانات الزمنية أو المجمّعة.
- `alfarouq serve` بلا TLS، وتحديد المعدل داخل العملية فقط، ومهام نصية فقط؛ ليس بوابة إنتاج محصّنة.
- دليل المالك الخاص موجود في مستودع GitHub العام؛ راجعه قبل أي نشر.
- لا يمكن لأي برنامج أن يثبت ادعاء "المرجع الأوحد في العالم"؛ لا يدّعي المشروع ذلك.

## Added in the advanced-services round (0.3.0a3) / مضاف في جولة الخدمات المتقدمة
- `project.ask`, `memory.recall`, `kb.*` are lexical (BM25 + optional light stemming); no synonyms or semantic matching without the `semantic`/`vector` extras and model weights. Character n-gram retrieval is not implemented (scikit-learn's is stronger on the article/typo benchmark).
- `ml.automl` tries a fixed list of 9 scikit-learn pipelines with 3-10-fold CV; no feature engineering, ensembling, time-series or deep models; nothing is persisted.
- `kb.graph` uses word co-occurrence, not entity/relation extraction. `code.search` covers Python names/docstrings only.
- `data.drift` PSI thresholds are conventions; the KS p-value is asymptotic.
- Not implemented: fine-tuning loops, federated learning, streaming/distributed execution, experiment tracking/model registry, digital-twin simulation, learned re-rankers, multimodal fusion. They are listed in `docs/bilingual/COMPARISON.md` as gaps, not claimed.
- PyPI: `scripts/publish_pypi.py` was dry-run only; no upload was made (needs owner approval and token).
