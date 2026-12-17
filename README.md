# AlFarouq AI 0.3.0a3
**Local-first Python services, one clear interface.**
Copyright © 2026 Khalid Salman — Yemen — AI Solutions Engineering.
Contact: khalidsalman7140@gmail.com.

```python
from alfarouqai import AI
result = AI("حلل هذا النص", text="الذكاء الاصطناعي يساعد الطلاب.")
print(result.to_dict())
```

## Install this delivered source release
Python 3.10+ targeted; tested Python 3.12/Linux/CPU. Create and activate a venv,
then `python -m pip install .`, or install the matching wheel from dist.
No mandatory runtime dependencies. Add optional engines only when needed, e.g.
`python -m pip install '.[nlp,ml]'`. No automatic download or paid API requirement.
This is a privately delivered alpha, not a claimed public PyPI/GitHub publication.

## Real services and clear limits
71 registered capabilities; the current report separates the 68 exercised example
paths from three actual-weight-unverified adapters. Arabic NLP projects, CSV and
sales forecasts, labeled ML/neural training, pretrained vision, OCR, speech, RAG,
bounded agents, source review, API schema, ONNX/Keras and industrial transports.
Verification counts and platform limits: [current report](reports/RELEASE_REPORT.ar.md).
General natural language routes conservatively; missing labels/references/permissions
are not invented. A small local model is the text fallback, not an unrestricted agent.

## Learn and develop
- [Arabic user guide](USER_GUIDE_AR.md) · [English user guide](USER_GUIDE_EN.md)
- [Every capability with executed snippets](ALFAROUQ_AI_COMPLETE_CODING_GUIDE.md)
- [Offline documentation](docs/index.html) · [API](docs/en/api.md)
- [Release/publishing](PUBLICATION_GUIDE.ar.md) · [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md) · [Licensing](LICENSING.md) · [External notices](THIRD_PARTY_NOTICES.md)

Use Model for a reusable local session or an explicitly approved compatible/Ollama
endpoint. environment/model_plan expose resource hints, not a promise that any huge
model fits. Actual GPU, vendor daemons and cloud platforms were not tested here.
Image/video generation and the legacy image.objects adapter remain actual-weight
unverified. PTY/MQTT/Modbus verification is local software transport, not physical
robot/PLC certification. Not a medical, credit or safety decision system.

## Founder and rights
Khalid Salman / خالد سلمان, Yemen / اليمن. Specialization: Artificial Intelligence;
field: AI Solutions Engineering. Age 22 as originally supplied, not automatically
updated or independently verified. Original portrait: identity/founder/khalid-salman-original.jpg.
Original code/documentation Apache-2.0, copyright remains Khalid Salman. Founder
photo/identity and all third-party code/model/dataset terms are separate. This is
an actual open-source license grant, not a no-copy permission statement. No claim
of ownership over external libraries. The private owner guide is excluded from
public publication staging; review the private ZIP before any public upload.

Prior release documentation/evidence is retained under reports/history and dated
handbooks; the new release report is authoritative for this delivery. No public
repository, PyPI registration or cloud-account authorization was completed here.

## New in 0.3.0a3
Audit release: 12 verified defects fixed (Arabic diacritics, OCR quotes, scheduler lock-up, ...) and 7 new
offline services: `eval.classification`, `eval.regression`, `ml.crossval`, `text.language`,
`data.correlate`, `kb.index`, `kb.search`. See [CHANGELOG](CHANGELOG.md),
[audit report](reports/AUDIT_0.3.0a3.md), [test report](reports/TEST_REPORT_0.3.0a3.md) and
[known limitations](KNOWN_LIMITATIONS.md).

```bash
alfarouq run kb.index --inputs '{"document":"notes.txt","store":"kb.json"}'
alfarouq run kb.search --inputs '{"query":"إبراهيم","store":"kb.json"}'
ALFAROUQ_API_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(32))") alfarouq serve   # needs '.[api]'
```

## Install everything with one command
```bash
python -m pip install "alfarouqai[all]"     # all Python extras (not model weights, GPU drivers or Tesseract)
```
Details, per-extra requirements and troubleshooting: [docs/bilingual/INSTALL_AND_REQUIREMENTS.md](docs/bilingual/INSTALL_AND_REQUIREMENTS.md).
Text and image services: [docs/bilingual/NLP_AND_VISION.md](docs/bilingual/NLP_AND_VISION.md).
Honest comparison with PyTorch, TensorFlow, Transformers, scikit-learn, spaCy, NLTK, OpenCV, PaddleOCR, ONNX Runtime, LangChain, LlamaIndex: [docs/bilingual/COMPARISON.md](docs/bilingual/COMPARISON.md).
PyPI status: [reports/PYPI_STATUS_0.3.0a3.md](reports/PYPI_STATUS_0.3.0a3.md) — 0.3.0a3 is built but **not yet published**.
New offline services: `text.normalize`, `text.sentences`, `text.chunk`, `text.spell`, `image.quality`, `image.enhance`, `image.transform`, `image.similarity`, `image.skew`; `kb.search` now uses BM25. Also: `ml.automl`, `ml.explain`, `data.drift`, `kb.search_multi`, `kb.graph`, `memory.add/recall/forget`, `code.search`, `project.ask`, `alfarouq ask`.

## Quick start: three lines / البدء في ثلاثة أسطر
```python
from alfarouqai import ask
print(ask("my_docs/", "How many days do customers have to request a refund?").data["answer"])   # cited, offline, no model download
```
All 90 services with Arabic and English descriptions, required inputs and evidence: [docs/bilingual/SERVICES_CATALOG.md](docs/bilingual/SERVICES_CATALOG.md).
Advanced services (AutoML, drift, multi-store and graph retrieval, agent memory, code search, folder Q&A): [docs/bilingual/ADVANCED_SERVICES.md](docs/bilingual/ADVANCED_SERVICES.md).
Honest gaps versus the big libraries: [docs/bilingual/COMPARISON.md](docs/bilingual/COMPARISON.md). Publishing (owner only): [docs/bilingual/PYPI_PUBLISHING.md](docs/bilingual/PYPI_PUBLISHING.md).
