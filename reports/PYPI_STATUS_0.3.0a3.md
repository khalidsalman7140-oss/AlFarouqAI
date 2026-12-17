# PyPI / GitHub / local status — 2026-12-16 (EN / AR)

**EN.** Verified by downloading every published file and comparing it with the GitHub `main` zip and the local tree.
**AR.** تم التحقق بتنزيل كل الملفات المنشورة ومقارنتها مع GitHub `main` والنسخة المحلية.

| Item | PyPI 0.3.0a1 | PyPI 0.3.0a2 | GitHub `main` (a48fa7b) | Local 0.3.0a3 |
|---|---|---|---|---|
| Uploaded | 2026-11-19 13:57 | 2026-11-19 15:01 | — | not published |
| Code | a1 | **identical to a1** | a1 | fixed + new services |
| `__version__` | 0.3.0a1 | **0.3.0a1** (mismatch) | 0.3.0a1 | 0.3.0a3 |
| `all` extra | no | no (`[all]` only warns) | no | yes |
| Capabilities | 64 | 64 | 64 | 80 |
| Arabic diacritics bug | present | present *(measured: keywords `ال`,`ور`)* | present | fixed |
| Yanked | no | no | | |

**EN.** Differences a1→a2: only `pyproject.toml` (version, description) and README. Clean-venv installs of the published 0.3.0a2 on Python 3.11/3.12/3.13 succeed and run (measured). PyPI files cannot be edited; the fixes can only ship as a new version, **0.3.0a3**, which is built (`dist/`) and `twine check`-clean but **not uploaded**. Upload requires the owner's explicit approval and a PyPI token that this environment does not have.
**AR.** الفروق بين a1 وa2: ملف `pyproject.toml` (الإصدار والوصف) وREADME فقط. التثبيت في بيئات نظيفة لـ0.3.0a2 المنشورة على Python 3.11/3.12/3.13 ينجح ويعمل (مقاس). لا يمكن تعديل ملفات PyPI؛ تُنشر الإصلاحات فقط كإصدار جديد **0.3.0a3** المبني في `dist/` والنظيف عند `twine check` لكنه **غير مرفوع**. الرفع يتطلب موافقة المالك الصريحة ورمز PyPI غير المتوفر في هذه البيئة.
