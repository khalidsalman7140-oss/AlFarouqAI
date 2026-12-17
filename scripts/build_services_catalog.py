"""Generate docs/bilingual/SERVICES_CATALOG.md from the live registry (English description + Arabic description + evidence)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT))
from alfarouqai import Client, __version__
from examples.guide_catalog import CASES, UNVERIFIED

AR = {
 'text.analyze': 'إحصاءات نص عربي/إنجليزي وملخص استخراجي وكلمات مفتاحية',
 'data.profile': 'تحليل ملف CSV: القيم المفقودة والإحصاءات الرقمية',
 'ml.train': 'تدريب RandomForest واختباره مع تحديد الهدف ونوع المسألة صراحة',
 'image.analyze': 'إحصاءات الصورة وكشف الوجوه الأمامية محلياً',
 'image.objects': 'كشف كائنات عام بنموذج محلي مراجَع (يتطلب أوزاناً)',
 'video.motion': 'مناطق الحركة في فيديو بفرق الإطارات (محدود)',
 'audio.info': 'بيانات ملف WAV (PCM)',
 'speech.transcribe': 'تفريغ كلام بـWhisper بنموذج محلي صريح',
 'document.read': 'استخراج نص من TXT/PDF/DOCX/XLSX',
 'code.analyze': 'مراجعة شيفرة/مشروع Python عبر AST دون تنفيذ',
 'security.logs': 'تحليل دفاعي لسجلات المصادقة',
 'iot.analyze': 'كشف شذوذ z-score في سلاسل حساسات دون اتصال',
 'llm.chat': 'محادثة نصية/بصرية مع Ollama (اختيارية بموافقة)',
 'local.generate': 'توليد نص بنموذج لغوي محلي',
 'nlp.classify': 'تصنيف نص بترجيح احتمال التسميات بنموذج محلي',
 'code.generate': 'اقتراح شيفرة Python بنموذج محلي (غير موثوقة)',
 'code.repair': 'اقتراح إصلاح شيفرة من النص والخطأ',
 'code.test': 'تشغيل ملفات unittest موثوقة بموافقة صريحة',
 'document.summarize': 'تلخيص نص مستند بنموذج محلي',
 'vision.detect': 'كشف كائنات COCO بـTorchVision SSDlite',
 'vision.classify': 'تصنيف صور بـMobileNet V3',
 'vision.segment': 'قناع تجزئة دلالية بـLRASPP',
 'vision.ocr': 'قراءة نص مطبوع بـTesseract (عربي/إنجليزي)',
 'video.track': 'كشف كائنات وربطها بين الإطارات بمعرفات مؤقتة',
 'speech.recognize': 'تفريغ كلام بأوزان Whisper محلية (CTranslate2)',
 'speech.synthesize': 'توليد ملف صوتي WAV عبر espeak-ng الخارجي',
 'deep.train': 'تدريب شبكة PyTorch متعددة الطبقات وتقييمها',
 'data.forecast': 'اتجاه زمني خطي مع تحقق زمني',
 'data.recommend': 'توصية عناصر بالتشابه التعاوني',
 'security.anomalies': 'شذوذ متعدد المتغيرات بـIsolationForest',
 'rag.index': 'فهرسة مستند بتضمينات دلالية متعددة اللغات',
 'rag.search.semantic': 'بحث دلالي بـFAISS مع مواضع المصدر',
 'rag.answer': 'إجابة مولَّدة تعيد مصادرها من الاسترجاع الدلالي',
 'agents.llm': 'وكيل بنموذج محلي يرتب الأدوات المسموحة ويراجع نتائجها',
 'automation.tick': 'تشغيل المهام المستحقة المحفوظة مرة واحدة',
 'iot.mqtt.publish': 'نشر رسالة MQTT معتمدة وانتظار التأكيد',
 'iot.mqtt.read': 'قراءة رسائل MQTT من وسيط معرّف صراحة',
 'robotics.serial': 'تبادل بيانات محدود مع منفذ تسلسلي معتمد',
 'image.generate': 'توليد صور بـStable Diffusion (تجريبي، غير مختبر بأوزان)',
 'video.generate': 'توليد فيديو بـCogVideoX (تجريبي، غير مختبر)',
 'arabic.process': 'تطبيع وتقطيع وتجذيع النص العربي',
 'nlp.train': 'تدريب مصنّف نصوص عربي/متعدد اللغات وتقييمه',
 'nlp.topics': 'اكتشاف مواضيع استكشافي بـLDA',
 'nlp.similarity': 'ترتيب مقاطع بتشابه TF-IDF حرفي',
 'sales.forecast': 'تجميع المبيعات شهرياً وتوقعها بخطوط أساس زمنية',
 'data.clean': 'تنظيف CSV: قص الحقول وإزالة التكرار الحرفي للمراجعة',
 'data.group': 'تجميع سجلات تشغيلية حسب عمود',
 'privacy.redact': 'إخفاء البريد والهاتف (ليس إخفاء هوية كاملاً)',
 'finance.reconcile': 'مطابقة دفتري حسابات بمبالغ عشرية دقيقة',
 'industry.sensors': 'إحصاءات اهتزاز/حساسات وأطياف مأخوذة صراحة',
 'industry.control': 'فحص قياسات مقابل حدود تحكم أساسية',
 'industry.production': 'حساب الإنتاجية والمرفوضات ومعدل الساعة',
 'industry.maintenance': 'تقييم مصنّف صيانة مُشرَف عليه على بيانات تاريخية',
 'industry.defects': 'مواضع اختلاف صورة عن مرجع محاذٍ لفحص الجودة',
 'database.profile': 'مخطط SQLite وأعداد الصفوف دون تعديل',
 'code.tests.generate': 'اقتراح اختبارات unittest بنموذج محلي مع تشخيص الصياغة',
 'api.schema': 'مخطط OpenAPI لواجهة النص الموثقة',
 'onnx.predict': 'تشغيل موترات ONNX محلية على CPU',
 'tensorflow.predict': 'تشغيل نموذج Keras محلي أحادي المخرج',
 'llm.compatible': 'استدعاء نقطة استدلال متوافقة مع OpenAI بموافقة',
 'iot.modbus.read': 'قراءة سجلات Modbus محدودة من بوابة محلية معتمدة',
 'document.insights': 'استخراج نص وكلمات مفتاحية وتواريخ وملخص من ملف',
 'document.search': 'بحث معجمي في مقاطع المستند مع مراجع',
 'ai.search': 'أقصر مسار على شبكة بـA* (تكلفة موحدة)',
 'eval.classification': 'الدقة والاستدعاء وF1 ومصفوفة الالتباس من CSV تنبؤات',
 'eval.regression': 'MAE/MSE/RMSE/R2 من CSV تنبؤات رقمية',
 'ml.crossval': 'تحقق متقاطع k-fold آمن من التسرب',
 'text.language': 'ملف سكربت يونيكود (عربي/لاتيني/مختلط، الاتجاه، التشكيل)',
 'data.correlate': 'مصفوفة ارتباط Pearson/Spearman',
 'kb.index': 'فهرسة مستند أو نص في قاعدة معرفة معجمية دائمة تدعم العربية',
 'kb.search': 'بحث BM25/TF-IDF في قاعدة المعرفة مع مواضع المصدر',
 'text.normalize': 'تطبيع قابل للضبط: التشكيل والتطويل والألف والياء والتاء والأرقام',
 'text.sentences': 'تقطيع جمل عربي/إنجليزي مع المواضع',
 'text.chunk': 'تقسيم نص طويل لقطع واعية بالجمل (RAG)',
 'text.spell': 'تصحيح إملائي بمفردات تقدمها أنت مع توحيد عربي',
 'image.quality': 'مقاييس الحدّة والسطوع والتباين والضجيج والتعريض',
 'image.enhance': 'عمليات تحسين متتابعة تُكتب في PNG جديد',
 'image.transform': 'تغيير الحجم/تدوير/اقتصاص/قلب إلى PNG جديد',
 'image.similarity': 'كشف الصور شبه المكررة ببصمات إدراكية',
 'image.skew': 'تقدير ميلان المستند وتصحيحه اختيارياً',
 'ml.automl': 'اختيار نموذج بالتحقق المتقاطع مع لوحة ترتيب وتنبؤ اختياري',
 'ml.explain': 'أهمية الأعمدة بالتبديل على جزء اختبار',
 'data.drift': 'تقرير انجراف PSI وKS بين ملفين',
 'kb.search_multi': 'بحث عبر عدة قواعد بدمج الرتب وتنويع MMR',
 'kb.graph': 'استرجاع بالرسم البياني لتلازم الكلمات (PageRank شخصي)',
 'memory.add': 'حفظ ذاكرة دائمة للوكيل بوسوم وأهمية',
 'memory.recall': 'استدعاء الذكريات بالصلة والأهمية والحداثة',
 'memory.forget': 'حذف ذكريات بالمعرّف أو الوسم',
 'code.search': 'بحث في دوال/أصناف مستودع Python بالأسماء والتوثيق',
 'project.ask': 'فهرسة مجلد مستندات والإجابة بجمل مقتبسة مع مصادرها',
}


def build():
    caps = Client().capabilities()
    ver = {e['task']: e for e in json.loads((ROOT / 'reports/coding-guide-verification.json').read_text())['examples']}
    lines = [f'# Services catalog / فهرس الخدمات — AlFarouqAI {__version__}', '',
             'Generated by `scripts/build_services_catalog.py` from the live registry; run it again after adding a service. '
             'Call any service with `Client().run(name, **inputs)` (CLI: `alfarouq run NAME --inputs JSON`). '
             'Evidence column: **ran 0.3.0a3** = the guide example was executed in this release; **earlier run** = needs weights/hardware/programs unavailable in the release sandbox, last executed in an earlier verified run; **untested** = no example could be run.',
             '', 'مولَّد من السجل الحي. استدعِ أي خدمة بـ`Client().run(name, **inputs)`. عمود الدليل: **ran** = نُفِّذ مثال الدليل في هذا الإصدار؛ **earlier** = يحتاج أوزاناً/عتاداً/برامج غير متاحة هنا ونُفِّذ في جولة سابقة؛ **untested** = لا مثال يمكن تشغيله.', '',
             '| Service | Extra | Required inputs | English | العربية | Evidence |', '|---|---|---|---|---|---|']
    for c in caps:
        n = c['name']
        if n in UNVERIFIED:
            ev = 'untested'
        elif n in ver:
            ev = 'ran 0.3.0a3' if ver[n].get('executed_with_library_version') == __version__ else 'earlier run'
        else:
            ev = 'no guide example'
        lines.append(f"| `{n}` | {c.get('extra') or 'core'} | {', '.join(c['required']) or '-'} | {c['description']} | {AR.get(n, '??')} | {ev} |")
    return '\n'.join(lines) + '\n', [c['name'] for c in caps if c['name'] not in AR]


if __name__ == '__main__':
    text, missing = build()
    if missing:
        raise SystemExit(f'Arabic description missing for: {missing}')
    (ROOT / 'docs/bilingual/SERVICES_CATALOG.md').write_text(text, encoding='utf-8')
    print('services catalog written:', text.count('\n| `'))
