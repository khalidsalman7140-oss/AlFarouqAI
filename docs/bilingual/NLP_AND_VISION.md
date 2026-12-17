# Text and image services (0.3.0a3) / خدمات النص والصور

All examples below are executed by `examples/guide_catalog.py` (see `ALFAROUQ_AI_COMPLETE_CODING_GUIDE.md`) and by `tests/test_textkit.py`, `tests/test_imagekit.py`.
جميع الأمثلة أدناه تُنفَّذ فعلياً عبر `examples/guide_catalog.py` وكذلك `tests/test_textkit.py` و`tests/test_imagekit.py`.

## 1. Text services (pure Python, no model, no network) / خدمات النص

| Task | Inputs | Returns (`result.data`) | Errors |
|---|---|---|---|
| `text.normalize` | `text`; options `remove_diacritics=True`, `remove_tatweel=True`, `unify_alef`, `unify_ya`, `unify_ta_marbuta` (all False), `digits=None/'latin'/'arabic'`, `nfkc`, `collapse_whitespace`, `strip_punctuation` | `text`, `changes`, `changed` | `ValidationError` for empty text or bad `digits` |
| `text.sentences` | `text` | `rows` of `{text,start,end}` (offsets index the original) | `ValidationError` |
| `text.chunk` | `text`, `max_chars` (100–100000), `overlap_sentences` (0–5) | `rows` of `{text,start,end}`; long sentences split on word boundaries | `ValidationError` |
| `text.spell` | `text` + one of `vocabulary` (word→count), `corpus`, `vocabulary_store` (a knowledge-base file); `max_distance` 1–3 | `corrected_text`, `corrections`, `vocabulary_size` | `ValidationError` if no vocabulary is given |

**EN.** Lossy steps (alef/ya/ta-marbuta unification, digits) are opt-in. The sentence splitter is rule-based (Arabic `؟ ؛ …`, decimals, URLs, initials, common English abbreviations, quotes, paragraph breaks) and is tested on 7 gold cases, not on a large annotated corpus. Spelling correction uses symmetric-delete candidates with Damerau-Levenshtein ranking and compares words after Arabic folding, so a word that differs only by diacritics or alef/ya/ta-marbuta form is treated as known. **No Arabic lexicon is shipped:** you supply the vocabulary; without one the service refuses rather than inventing corrections.
**AR.** الخطوات التي تفقد معلومات (توحيد الألف والياء والتاء المربوطة والأرقام) اختيارية. مقسّم الجمل قائم على قواعد (؟ ؛ …، الأعداد العشرية، الروابط، الأحرف الأولى، الاختصارات الإنجليزية الشائعة، علامات الاقتباس، فواصل الفقرات) واختُبر على 7 حالات مرجعية لا على مدونة موسومة كبيرة. يعتمد التصحيح الإملائي على مرشحين بالحذف المتماثل وترتيب Damerau-Levenshtein ويقارن الكلمات بعد التوحيد العربي، فالكلمة التي تختلف بالتشكيل أو شكل الألف/الياء/التاء المربوطة تُعدّ معروفة. **لا يُشحن معجم عربي:** أنت تقدّم المفردات، وبدونها تمتنع الخدمة بدل اختلاق تصحيحات.

```python
from alfarouqai import Client
ai = Client()
ai.run('text.normalize', text='إِبْرَاهِيمُ فِي المَدْرَسَةِ ١٢٣', unify_alef=True, digits='latin').data['text']
ai.run('text.spell', text='the libarry', vocabulary={'library': 8, 'the': 20}).data['corrected_text']  # 'the library'
```

### Knowledge base and BM25 / قاعدة المعرفة وBM25

**EN.** `kb.index` (`document=` file **or** `text=` plus `source=`, `store=`, `chunk_size`, `overlap`, `replace`) and `kb.search` (`query`, `store`, `k`, `method='bm25'|'tfidf'`) use a cached inverted index and word-safe chunks. The ranking of `tfidf` is test-verified to equal a brute-force reference. Retrieval is lexical (with Arabic folding), **not semantic**; semantic search needs the `semantic`/`vector` extras and weights (`rag.*`).
**AR.** تستخدم `kb.index` (ملف `document=` **أو** `text=` مع `source=`) و`kb.search` فهرساً مقلوباً مخزّناً وقطعاً لا تقطع الكلمات. ترتيب `tfidf` مُتحقَّق باختبار مقابل تنفيذ مرجعي بالقوة الغاشمة. الاسترجاع معجمي (مع التوحيد العربي) **وليس دلالياً**؛ البحث الدلالي يحتاج إضافتي `semantic`/`vector` وأوزاناً (`rag.*`).

### Measured: Arabic retrieval benchmark / قياس: استرجاع عربي

`python scripts/benchmark_nlp.py ar_utf8.txt` — 70 sentences of the Arabic UDHR (NLTK `udhr` corpus) as documents; queries are *synthetic* perturbations (50 % of words kept; with harakat and/or alef-ya-ta spelling variants). Result file: `reports/benchmark-nlp-0.3.0a3.json`. recall@1:

| Query perturbation | AlFarouqAI bm25 | AlFarouqAI tfidf | sklearn word TF-IDF | sklearn char_wb 2-4 |
|---|---|---|---|---|
| plain | 1.00 | 1.00 | 1.00 | 1.00 |
| + harakat | 1.00 | 1.00 | 0.17 | 0.30 |
| + spelling variants | 1.00 | 1.00 | 0.77 | 1.00 |
| both | 0.97 | 0.97 | 0.16 | 0.27 |
| definite article toggled (ال added/removed) | 0.03 | 0.03 | 0.03 | 0.99 |

With `stem=True` (new, opt-in; `kb.index(..., stem=True)`) AlFarouqAI BM25 scores 0.97 on the article row. / مع `stem=True` (جديد واختياري) يحقق BM25 قيمة 0.97 في صف أداة التعريف.

**EN.** Reading it honestly: the difference comes from Arabic-aware normalisation, not from a better ranking function — scikit-learn with the same normalisation applied in a preprocessor would be expected to do as well (we did not run that variant). The corpus is tiny and the perturbations are synthetic; this shows the benefit of built-in Arabic folding for users who do not write their own preprocessing, nothing more. **Weakness found by this benchmark:** by default AlFarouqAI matches whole words, so the definite article (`ال`) blocks matches (0.03) unless you enable `stem=True`; scikit-learn's character n-gram TF-IDF handles it without any Arabic rules (0.99) and is also more robust to arbitrary typos. AlFarouqAI has no character n-gram retrieval yet. Timings are sub-5 ms and not meaningful at this scale.
**AR.** قراءة صادقة: الفرق ناتج عن التوحيد العربي المدمج لا عن دالة ترتيب أفضل — يُتوقع أن يحقق scikit-learn النتيجة نفسها إذا طُبّق عليه التوحيد في معالج مسبق (لم نشغّل هذا المتغير). المدونة صغيرة والتشويشات اصطناعية؛ تُظهر النتيجة فائدة التوحيد العربي المدمج لمن لا يكتب معالجته، لا أكثر. **ضعف كشفه هذا القياس:** افتراضياً تطابق AlFarouqAI الكلمات الكاملة فتمنع أداة التعريف (`ال`) المطابقة (0.03) ما لم تُفعّل `stem=True`؛ أما TF-IDF بن-غرامات الحروف في scikit-learn فيتعامل معها دون قواعد عربية (0.99) وهو أكثر متانة أمام الأخطاء الإملائية العشوائية. ولا تملك AlFarouqAI استرجاعاً بن-غرامات حروف بعد. الأزمنة أقل من 5 ms وغير ذات دلالة بهذا الحجم.

## 2. Image services (classical, needs `vision` extra) / خدمات الصور

| Task | Inputs | Returns |
|---|---|---|
| `image.quality` | `image` | sharpness (Laplacian variance), brightness, contrast, entropy, noise σ (Immerkaer), under/over-exposed fractions |
| `image.enhance` | `image`, `output` (new `.png`), `operations`: `autocontrast`, `gamma:<0.1–5>`, `sharpen`, `denoise`, `clahe`, `grayscale` | output path, size |
| `image.transform` | `image`, `output`, optional `crop=[l,t,r,b]`, `rotate` (degrees), `resize=[w,h]`, `flip` | output path, size |
| `image.similarity` | `image`, `other` | dHash/pHash Hamming distances, `similarity`, `likely_same_image` |
| `image.skew` | `image`, optional `output`, `max_angle`, `step` | `skew_degrees` (counter-clockwise tilt), optional deskewed PNG |

**EN.** Outputs are never overwritten (`ValidationError`); images over 100 M pixels are refused; unreadable files raise `ValidationError`. Tests use synthetic images with known ground truth: skew recovered within 1° for −7°…+9°; noise σ estimate within ±10 % on unclipped noise; blur lowers sharpness >5×; near-duplicates (resized + JPEG) detected, unrelated noise image not; a pipeline test chains `image.skew → vision.ocr → text.normalize → kb.index → kb.search` with real Tesseract. **Not provided:** learned detection/segmentation without downloaded weights (`vision.detect/classify/segment` exist but need torchvision weights that could not be downloaded here, so they are untested in this release), face analysis, video analytics beyond `video.track`, tiling for gigapixel images, real-photo accuracy benchmarks.
**AR.** لا تُستبدل المخرجات أبداً (`ValidationError`)؛ تُرفض الصور فوق 100 مليون بكسل؛ الملفات غير المقروءة تثير `ValidationError`. تعتمد الاختبارات على صور اصطناعية ذات حقيقة معروفة: استُعيد الميلان ضمن 1° للزوايا −7°…+9°؛ تقدير ضجيج σ ضمن ±10٪ على ضجيج غير مقصوص؛ التمويه يخفض الحدّة أكثر من 5×؛ كُشفت النسخ القريبة (تصغير + JPEG) دون الصورة العشوائية؛ واختبار سلسلة يربط `image.skew ← vision.ocr ← text.normalize ← kb.index ← kb.search` مع Tesseract حقيقي. **غير متوفر:** كشف/تجزئة متعلّمة دون أوزان منزّلة (`vision.detect/classify/segment` موجودة لكن أوزان torchvision لم يمكن تنزيلها هنا فهي غير مختبرة في هذا الإصدار)، تحليل الوجوه، تحليلات فيديو تتجاوز `video.track`، التقسيم إلى بلاطات للصور الضخمة، ومقاييس دقة على صور حقيقية.
