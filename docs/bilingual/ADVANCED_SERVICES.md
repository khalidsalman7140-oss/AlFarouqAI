# Advanced services (0.3.0a3) / الخدمات المتقدمة

All are offline, CPU-only, deterministic and covered by `tests/test_advanced.py` (real data: scikit-learn's bundled iris/diabetes, this repository's own source, Arabic and English documents). None generates text with a model: answers are extracted from your data and cite their sources.
جميعها تعمل دون اتصال وعلى CPU وحتمية ومغطاة في `tests/test_advanced.py` (بيانات حقيقية: iris/diabetes المرفقة مع scikit-learn، وشيفرة هذا المستودع، ومستندات عربية وإنجليزية). لا تولّد أي منها نصاً بنموذج: الإجابات مقتبسة من بياناتك مع مصدرها.

## Two lines to a working assistant / سطران لمساعد يعمل

```python
from alfarouqai import ask
print(ask('my_docs/', 'How many days do customers have to request a refund?').data['answer'])
```
CLI: `alfarouq ask my_docs/ "كم يوما من الإجازة السنوية؟"`

**EN.** `project.ask` reads every txt/md/csv/json/log/py file (and pdf/docx/xlsx with the `documents` extra) under the folder (hidden folders and `node_modules`/`venv`/`build` are skipped), indexes it with BM25 and light stemming, and returns the best sentences with `source` and query-word `coverage`. Unreadable files are listed in `skipped`, not fatal. `answer` is `None` when no sentence shares a query word. **Limits:** extractive only (no reasoning or synthesis), lexical (no synonyms), scanned PDFs need OCR first (`vision.ocr` → `kb.index(text=...)`).
**AR.** تقرأ `project.ask` كل ملفات txt/md/csv/json/log/py (وpdf/docx/xlsx مع إضافة `documents`) تحت المجلد (تُتجاهل المجلدات المخفية وnode_modules/venv/build)، وتفهرسها بـBM25 مع تجذيع خفيف، وتعيد أفضل الجمل مع `source` و`coverage`. الملفات غير المقروءة تُسرد في `skipped` ولا توقف العمل. تكون `answer` هي `None` إن لم تشارك أي جملة كلمة من السؤال. **الحدود:** استخراجية فقط (بلا استدلال أو توليف)، ومعجمية (بلا مرادفات)، والـPDF الممسوح يحتاج OCR أولاً.

## Reference / المرجع

| Task | Inputs (besides `config`) | Returns | Errors | Tested against |
|---|---|---|---|---|
| `project.ask` | `folder`, `question`, `k=3`, `chunk_size=600`, `max_files=500` | `answer`, `evidence[{sentence,source,coverage}]`, `documents_indexed`, `skipped` | `ValidationError`: missing/empty folder, empty question | EN+AR policy folder, hidden-folder exclusion, corrupt PDF |
| `ml.automl` | `data` CSV, `target`, `problem`, `folds=5`, `seed`, `time_budget_seconds=60`, `predict=[rows]` | `leaderboard` (cross-validated metrics, std, seconds), `best`, `baseline`, `improvement_over_baseline`, `predictions` | `ValidationError`: bad problem/folds, <20 rows, class smaller than folds, unknown target | iris (leaderboard value re-computed with plain scikit-learn), diabetes |
| `ml.explain` | `data`, `target`, `problem`, `repeats=5`, `top=20` | `rows[{feature, importance_mean, importance_std}]`, `holdout_score` | as above | synthetic data with a known informative column |
| `data.drift` | `reference`, `current` CSV, `columns`, `bins=10` | per column: `psi`, `ks_statistic`, `ks_p_value`, `status` (stable <0.1 ≤ moderate <0.25 ≤ major), null rates, `new_categories` | `ValidationError`: no shared columns, malformed CSV | KS statistic equals SciPy's to 1e-4; shifted vs unshifted Gaussians; categories, nulls |
| `kb.search_multi` | `query`, `stores=[...]`, `k=5`, `method`, `rerank='mmr'/'none'`, `diversity=0.3`, `rrf_k=60` | `rows` with `store`, fused `score` | `ValidationError`: bad stores/params | duplicate removal, cross-store fusion (Arabic) |
| `kb.graph` | `query`, `store`, `k=5`, `related_terms=10`, `damping=0.85` | `seed_terms`, `related_terms`, `rows` (`contains_query_term`) | `ValidationError` | finds a chunk that lacks the query word, which plain BM25 cannot |
| `memory.add` / `memory.recall` / `memory.forget` | `text`, `store`, `tags`, `importance`; `query`, `k`, `half_life_days`, `tags`; `id` or `tag` | ids, ranked memories with `relevance`, `recency`, `score` | `ValidationError` | recency vs relevance ordering with a fixed clock, dedupe after Arabic folding, tag filter/forget |
| `code.search` | `path`, `query`, `k=10`, `max_files` | `rows{file,line,kind,name,signature,doc,score}`, `unparsable` | `ValidationError` | this repository (line numbers verified), excluded directories only inside the root |
| `kb.index(stem=True)` | as before + `stem` | — | cannot mix stem modes in one store | exact-word vs stem recall |

**EN.** Honest notes: `ml.automl` searches a *fixed small set* of scikit-learn models and does no feature engineering; scores are cross-validated estimates, not guarantees; nothing is saved. `kb.graph` is a *word co-occurrence* graph, not entity/relation extraction. `memory.*` recall is lexical, not semantic. `code.search` indexes Python names and docstrings only. Light stemming is rule-based (see `alfarouqai.local.light_stem`), not a morphological analyser.
**AR.** ملاحظات صريحة: يبحث `ml.automl` في مجموعة *ثابتة صغيرة* من نماذج scikit-learn دون هندسة خصائص؛ الدرجات تقديرات بالتحقق المتقاطع لا ضمانات؛ ولا يُحفظ شيء. `kb.graph` رسم لتلازم الكلمات لا استخراج كيانات وعلاقات. استدعاء `memory.*` معجمي لا دلالي. `code.search` يفهرس أسماء Python وتوثيقها فقط. التجذيع الخفيف قائم على قواعد (`alfarouqai.local.light_stem`) وليس محللاً صرفياً.

## Example project / مشروع مثال

`examples/projects/enterprise_assistant.py` chains five services (documents Q&A, memory, drift check, AutoML, code lookup) in ~25 lines and is run by the test suite. / يربط خمس خدمات في نحو 25 سطراً ويُشغَّل ضمن الاختبارات.
