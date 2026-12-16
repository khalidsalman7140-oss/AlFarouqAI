# Dependency and install report — 0.3.0a3

**Measured (this sandbox: Linux x86-64, CPU, 7 GB RAM).**
- Published 0.3.0a2 in clean venvs on Python 3.11, 3.12, 3.13: installs, `alfarouq --version` prints 0.3.0a1 (mismatch), `[all]` warns "does not provide the extra 'all'".
- Local wheel `alfarouqai[all]` into fresh Python 3.12 venv (uv): 139 packages, ~28 s, `uv pip check`: all compatible; torch 2.15.0 (CPU, cuda=False), tensorflow 2.22.0, transformers 4.57.6; all 20 runtime extras import via `doctor()`; suite there: 153 passed / 16 skipped (skips: real weights, reportlab, Mosquitto, network approvals). Final re-run for the release is recorded in the final report.
- Resolver matrix (`uv pip compile --extra all`): Python 3.10–3.14 × linux-x86_64 / macOS-arm64 / windows — all 15 resolve (markers added for onnxruntime/faster-whisper on Python 3.14 + macOS, tensorflow-cpu skipped on macOS). Resolution only; no code was run on 3.10, 3.14, macOS or Windows.
**Known issues.** Direct `import sentence_transformers` after `[all]` needs `USE_TF=0` (Keras 3 vs Transformers); library entry points set it automatically. `tf-keras` is not added because it requires full `tensorflow` and would conflict with `tensorflow-cpu`.
**Not tested.** GPU/CUDA; real model weights (huggingface.co and download.pytorch.org are blocked in the sandbox); Mosquitto, espeak-ng; Whisper, SmolLM2, MiniLM, TorchVision inference.
