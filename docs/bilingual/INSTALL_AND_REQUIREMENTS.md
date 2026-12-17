# Installation and requirements / التثبيت والمتطلبات

## 1. Supported Python and platforms / إصدارات Python والمنصات

**EN.** `requires-python >=3.10`. Real installs and test runs were performed on Python 3.11, 3.12 and 3.13 on Linux x86-64 (CPU only). Python 3.10 and 3.14, macOS and Windows were only checked by dependency resolution (`uv pip compile`), not by running code. The core has no third-party runtime dependency.

**AR.** المتطلب `python >=3.10`. أُجريت تثبيتات واختبارات فعلية على Python 3.11 و3.12 و3.13 على Linux x86-64 (CPU فقط). أما Python 3.10 و3.14 وmacOS وWindows فقد فُحصت بحل الاعتماديات فقط (`uv pip compile`) دون تشغيل الكود. النواة بلا أي اعتمادية تشغيل خارجية.

## 2. Core install / التثبيت الأساسي

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
python -m pip install alfarouqai                       # after publication; from a checkout: pip install .
alfarouq --version
```

**EN.** Until 0.3.0a3 is published, install from the source tree or the wheel in `dist/`.
**AR.** إلى أن يُنشر الإصدار 0.3.0a3 ثبّت من شجرة المصدر أو من ملف wheel في `dist/`.

## 3. One-command full install / التثبيت الشامل بأمر واحد

```bash
python -m pip install "alfarouqai[all]"
```

**EN.** `all` = ml, vision, documents, speech, semantic, objects, persistence, local, torchvision, deep, vector, iot, diffusion, nlp, api, onnx, tensorflow, industrial, ocr, gdrive (not `dev`). Measured: fresh Python 3.12 venv, 139 packages in ~28 s with a warm cache, `pip check` reports no conflicts, every extra's packages import. It installs *Python packages only*; it does not download model weights, GPU drivers, Tesseract, espeak-ng or Mosquitto. `tensorflow` uses `tensorflow-cpu` (skipped on macOS) and ONNX Runtime is skipped on Python 3.14/macOS where no wheel exists, so `all` does not fail there. The install is large (PyTorch, TensorFlow); use single extras if you do not need everything.

**AR.** `all` = ml وvision وdocuments وspeech وsemantic وobjects وpersistence وlocal وtorchvision وdeep وvector وiot وdiffusion وnlp وapi وonnx وtensorflow وindustrial وocr وgdrive (دون `dev`). المقاس: بيئة Python 3.12 نظيفة، 139 حزمة في نحو 28 ثانية بذاكرة تخزين دافئة، و`pip check` بلا تعارضات، وكل حزم الإضافات تُستورد. يثبّت *حزم Python فقط*، ولا ينزّل أوزان النماذج ولا تعريفات GPU ولا Tesseract ولا espeak-ng ولا Mosquitto. يستخدم `tensorflow` الحزمة `tensorflow-cpu` (يُتخطى على macOS) ويُتخطى ONNX Runtime حيث لا توجد wheel (Python 3.14/macOS) كي لا يفشل `all`. التثبيت كبير (PyTorch وTensorFlow)؛ استخدم إضافات منفردة إن لم تحتج الكل.

## 4. Extras and what each needs / الإضافات ومتطلباتها

| Extra | Python packages / الحزم | Extra requirements outside pip / متطلبات خارج pip |
|---|---|---|
| ml | scikit-learn, pandas | — |
| vision | opencv-python-headless, Pillow | — (`image.*` services) |
| ocr | Pillow | Tesseract binary + language packs (`eng`, `ara`) for `vision.ocr` |
| documents | pypdf, python-docx, openpyxl | — |
| speech | faster-whisper, av | Whisper weights (download or local path); espeak-ng for `speech.synthesize` |
| semantic, vector | sentence-transformers (+ faiss-cpu for vector) | embedding-model weights (download or local) |
| local, objects | transformers, torch, safetensors | LLM / detector weights (download or local) |
| nlp | nltk, scikit-learn | NLTK data packages if you use them |
| torchvision | torch, torchvision, Pillow | pretrained weights for detect/classify/segment (download) |
| deep, persistence | torch, safetensors, scikit-learn, pandas / skops | — |
| vector | faiss-cpu | — |
| iot / industrial | paho-mqtt, pyserial / pymodbus | Mosquitto broker / hardware for real use |
| onnx, tensorflow | onnxruntime, tensorflow-cpu | your own model file |
| api | fastapi, uvicorn | — (`alfarouq serve` needs `ALFAROUQ_API_KEY`) |
| diffusion | diffusers | weights and substantial GPU/RAM; not runtime-tested |

**EN.** Model weights are never downloaded implicitly; services that need them state so and accept a local path or an explicit download call. GPU: PyTorch picks CUDA if your installed wheel and driver provide it; this was *not* tested (the test machine has no GPU).
**AR.** لا تُنزَّل أوزان النماذج ضمنياً؛ الخدمات التي تحتاجها تذكر ذلك وتقبل مساراً محلياً أو أمر تنزيل صريحاً. بالنسبة لـGPU يستخدم PyTorch‏ CUDA إن وفّرته الحزمة والتعريف المثبتان؛ هذا *لم يُختبر* (جهاز الاختبار بلا GPU).

## 5. Troubleshooting / استكشاف الأخطاء

- **EN.** `import sentence_transformers` fails with a Keras 3 message after `[all]`: TensorFlow installs Keras 3, which Transformers does not support. AlFarouqAI's own services set `USE_TF=0` automatically; in your own code set `USE_TF=0` (environment variable) before importing Transformers/sentence-transformers.
  **AR.** يفشل `import sentence_transformers` برسالة Keras 3 بعد `[all]`: يثبّت TensorFlow مكتبة Keras 3 غير المدعومة في Transformers. خدمات AlFarouqAI تضبط `USE_TF=0` تلقائياً؛ في شيفرتك اضبط المتغير `USE_TF=0` قبل الاستيراد.
- **EN.** `MissingDependency` means an extra is not installed; the message names it.
  **AR.** `MissingDependency` تعني أن الإضافة غير مثبتة؛ الرسالة تسمّيها.
- **EN.** `vision.ocr` fails: install Tesseract and the `ara`/`eng` packs (`apt install tesseract-ocr tesseract-ocr-ara`).
  **AR.** فشل `vision.ocr`: ثبّت Tesseract وحزمتي `ara`/`eng`.
