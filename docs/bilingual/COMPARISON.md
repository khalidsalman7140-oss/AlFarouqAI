# Honest comparison with well-known libraries / مقارنة صادقة مع المكتبات المعروفة

**EN.** AlFarouqAI is a small, local-first façade with a few original algorithms; it is **not** a replacement for the frameworks below and makes no claim of being faster or more accurate than them. Statements marked *(measured)* come from tests/benchmarks in this repository; unmarked statements are general knowledge about those projects and may be out of date. Where AlFarouqAI wraps a library, quality is that library's, not ours.
**AR.** AlFarouqAI واجهة محلية صغيرة مع بضع خوارزميات أصلية؛ هي **ليست** بديلاً عن الأطر أدناه ولا تدّعي أنها أسرع أو أدق منها. العبارات الموسومة *(مقاس)* مصدرها اختبارات/قياسات في هذا المستودع؛ وغير الموسومة معرفة عامة عن تلك المشاريع وقد تكون قديمة. حين تغلّف AlFarouqAI مكتبة فجودة النتيجة جودة تلك المكتبة.

| Library / المكتبة | What it is far stronger at / تتفوق بوضوح في | What AlFarouqAI offers around it / ما تقدمه AlFarouqAI | Status in AlFarouqAI / الحالة |
|---|---|---|---|
| PyTorch | Training, autograd, GPU, ecosystem | `deep.train`, `local.*`, torchvision services call it | Wrapper; tested on CPU only (measured) / غلاف؛ CPU فقط |
| TensorFlow | Production training/serving, TF ecosystem | `tensorflow.predict` for a saved Keras model | Partial: inference only / جزئي: استدلال فقط |
| Hugging Face Transformers | Thousands of models, pipelines, fine-tuning | `local.generate`, `nlp.classify`, `speech.*` adapters with offline-first model cache and SHA-256 verify | Wrapper; real-weight inference **not re-tested** here (hosts blocked) / غلاف؛ لم يُعد اختبار الأوزان |
| scikit-learn | Breadth/maturity of ML algorithms | `ml.*`, `eval.classification/regression`, `ml.crossval` (metrics cross-checked against sklearn in tests *(measured)*) | Thin wrapper + checked metrics / غلاف رقيق |
| spaCy | Production NLP pipelines: tokenizer, POS, NER, parsing, 70+ languages | Arabic-aware normalisation, sentences, chunking, spelling, lexical search with no model | **No** NER, POS, morphology, dependency parsing, sentiment, dialect models, translation or summarisation offline — **not available** / غير متوفر |
| NLTK | Corpora, classic algorithms, teaching | `nlp` extra exposes NLTK; own rule-based Arabic sentence splitter (7 gold cases) | Partial / جزئي |
| OpenCV | Thousands of mature, optimised vision functions | `image.quality/enhance/transform/similarity/skew` (small classical subset, NumPy/Pillow, CLAHE via OpenCV) | Partial subset / جزء صغير |
| PaddleOCR | Deep-learning OCR incl. layout and Arabic models | `vision.ocr` wraps Tesseract (`ara`/`eng`) + deskew + text pipeline | Weaker engine; Arabic quality not benchmarked / محرك أضعف؛ لم تُقَس الجودة |
| ONNX Runtime | Fast cross-platform inference, many accelerators | `onnx.predict` for a user-supplied model | Wrapper, minimal / غلاف أدنى |
| LangChain | Orchestration, many integrations, agents | `AgentTeam` bounded DAG, `Scheduler`, consent-gated `Config`, OpenAI-compatible endpoint client | Much smaller; stricter safety defaults / أصغر بكثير؛ افتراضيات أمان أشد |
| LlamaIndex | Data connectors, advanced RAG, vector stores | `KnowledgeBase` (BM25/TF-IDF, offline), `rag.*` with FAISS + SQLite | Basic RAG; no connectors / RAG أساسي |

## Where AlFarouqAI is useful / أين تفيد AlFarouqAI

- **EN.** (1) One consistent call (`Client.run(task, **inputs)`) returning `Result` with backend, warnings and provenance across ~80 tasks. (2) Offline-by-default with explicit consent flags and path/size limits. (3) Built-in Arabic folding in retrieval *(measured: recall@1 0.97 vs 0.16–0.27 for default scikit-learn vectorisers on diacritised/variant queries, small synthetic benchmark; the gap disappears with equivalent preprocessing)*. (4) Dependency-free core; one-command full install that resolves on Python 3.10–3.14 *(resolution measured; runtime on 3.11–3.13)*.
- **AR.** (1) استدعاء موحد (`Client.run(task, **inputs)`) يعيد `Result` مع المحرك والتحذيرات والمصدر لنحو 80 مهمة. (2) العمل دون اتصال افتراضياً مع أعلام موافقة صريحة وحدود للمسارات والأحجام. (3) توحيد عربي مدمج في الاسترجاع *(مقاس: recall@1 ‏0.97 مقابل 0.16–0.27 لموجّهات scikit-learn الافتراضية على استعلامات مشكّلة/متغيرة الإملاء، قياس اصطناعي صغير؛ تختفي الفجوة مع معالجة مسبقة مكافئة)*. (4) نواة بلا اعتماديات وتثبيت شامل بأمر واحد يُحلّ على Python 3.10–3.14 *(الحل مقاس؛ والتشغيل على 3.11–3.13)*.

## Not claimed / غير مُدَّعى

**EN.** Speed or accuracy superiority over any library above; dialect support; advanced Arabic morphology/NER/sentiment; translation/summarisation without a model you supply; GPU support; medical/industrial validity.
**AR.** التفوق في السرعة أو الدقة على أي مكتبة أعلاه؛ دعم اللهجات؛ الصرف والكيانات والمشاعر العربية المتقدمة؛ الترجمة/التلخيص دون نموذج تقدمه؛ دعم GPU؛ الصلاحية الطبية/الصناعية.
