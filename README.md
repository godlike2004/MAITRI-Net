# MAITRI-Net - Multimodal AI Assistant for Astronaut Well-Being

A personal project: an offline-capable prototype implementing the six-layer **MAITRI-Net** architecture
(sensing → preprocessing → encoders → multi-task prediction + guided distillation → policy/intervention → presentation/storage),
with a FastAPI backend, a React **AURA** dashboard, and a production web-app layer: **login, roles (Astronaut / Ground Control / Admin), a SQL database (PostgreSQL in Docker, SQLite for development) and one-command Docker deployment** - see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

> **Not a medical device.** All outputs are estimates from a prototype. EPI thresholds are configurable demo values, not
> medically validated boundaries. The conversational assistant is CBT-*inspired* supportive guidance, not clinical treatment.

## Demo

**Video walkthrough:** https://youtu.be/CND4UTkRuYA

### Screenshots

Captured in Demo mode, so all values are **simulated** (scripted synthetic inputs), not measurements of a real person.

| Mission Monitor (EPI gauge, emotion, pulse, alerts) | Ground Control console |
|---|---|
| ![Mission Monitor](docs/screenshots/mission-monitor.png) | ![Ground Control](docs/screenshots/ground-control.png) |

| AI Companion | Bio-adaptive control and model status |
|---|---|
| ![AI Companion](docs/screenshots/ai-companion.png) | ![Bio-adaptive control and model status](docs/screenshots/bio-adaptive-model-status.png) |

## What is real, simulated, or not claimed

| Item | Status |
|---|---|
| Facial emotion (7 classes) | **Pretrained** HSEmotion EfficientNet-B0 (AffectNet), run locally via ONNX. Not trained or fine-tuned by us. |
| Speech emotion | **Pretrained** `superb/wav2vec2-base-superb-er` (4 classes: neutral/happy/angry/sad). |
| Vocal stress index (T2) | Hand-set heuristic over **pretrained** audeering wav2vec2 arousal/valence/dominance. Not a validated stress measure. |
| Heart rate / HRV | **Training-free** POS rPPG + Welch spectrum + peak-based RMSSD. Labelled *estimated*; HRV only when signal quality allows. |
| Fusion / EPI | `EPI = σ(Wf[T1,T2,T3])` with **hand-set** Wf, confidence + temporal-agreement weighting and missing-modality masking. A *prototype approximation*, **not** trained guided distillation (no fusion training data exists). The paper's loss `L = Σαᵢ Lᵢ + β·L_distill` is documented in `backend/models/multimodal/losses.py` but unused. |
| Conversation | Local Ollama model when running (default `llama3`), otherwise a rule-based CBT-style fallback. No cloud API. |
| Ground Control | **Real in-app** notification to Ground Control users (they see it in the console). An external HTTP endpoint is used only if `MAITRI_GROUND_CONTROL_URL` is set, otherwise reported as *not configured*. Alerts raised in demo mode are labelled DEMO and are not counted as real incidents. |
| Bio-adaptive control | **Simulated** visual/audio preview. No hardware is driven. |
| Demo mode | Scripted **synthetic** inputs, tagged `simulated` everywhere (UI, DB, CSV/PDF). |
| Accuracy numbers | The paper's results are shown only as **"Research Paper Reference Results"**. Prototype metrics read `Not yet evaluated` until you run `training/evaluate.py` on datasets you provide. |

There is **no training code** by design: every model is pretrained or training-free.

## Quick start (Windows, local development)

Requirements: Python 3.11+ (developed on 3.14), Node 20+, optionally [Ollama](https://ollama.com) with a model pulled.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Audio   # venv, deps, frontend build, pretrained models (~1 GB with -Audio)
.venv\Scripts\python scripts\create_admin.py                        # first run: create the administrator (prompts for password)
scripts\run.ps1                                                     # http://localhost:8000  -> sign in
```
Development with hot reload: `scripts\run.ps1 -Dev` (dashboard on http://localhost:5173, proxying to the backend).
Local development uses SQLite (`data/maitri.db`); the Docker deployment uses PostgreSQL. After the one-time model download nothing needs the internet.
Without the download, face/speech panels report *unavailable* and Demo mode still works.

### Production (Docker Compose + PostgreSQL + HTTPS)
```bash
cp .env.example .env        # set secrets, MAITRI_HOST, first admin
docker compose up -d --build
```
Full guide, HTTPS/camera notes, backups and updates: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### Using it
There is no public sign-up: the administrator creates accounts (a temporary password is shown once and must be changed at first sign-in).
- **Astronaut** - *Mission Monitor*, *Data & Reports*, *Profile* (password, own thresholds, export / delete own data).
  1. **Demo mode**: pick a scenario and *Start demo* - synthetic data, labelled `simulated` everywhere.
  2. **Live mode**: *Start camera* / *Start mic* (browser asks permission; needs HTTPS or localhost). rPPG needs ~5-10 s of a still, well-lit face.
  3. **AI Companion**: free chat or quick actions (breathing runs an animated 4-4-6 guide).
  4. **Alerts**: critical alerts need acknowledgement and notify Ground Control.
- **Ground Control** - crew status cards with live EPI, per-crew history/alerts, acknowledge, CSV/PDF reports, notifications. Sees derived indicators only (no raw video/audio, no chat).
- **Admin** - user management (create, role, disable, reset password, unlock) and audit log.

## Configuration (`.env.example`)
All settings use the `MAITRI_` prefix (`MAITRI_ENV`, `MAITRI_SECRET_KEY`, `MAITRI_DATABASE_URL`, `MAITRI_COOKIE_SECURE`, `MAITRI_ALLOWED_ORIGINS`, `MAITRI_RETENTION_DAYS`, `MAITRI_OLLAMA_URL/MODEL`, `MAITRI_GROUND_CONTROL_URL`, ...); see `backend/config.py`.
In production the app refuses to start with the development secret or insecure cookies. Per-user alert thresholds live in **Profile**; persistence times (self-assist 6 s, critical 12 s, cooldown 60 s) are in `backend/config.py`.

## Evaluating the pretrained models (optional)
Place datasets as described in [datasets/README.md](datasets/README.md), then:
```powershell
.venv\Scripts\python training\evaluate.py fer  --root datasets\facial\fer2013
.venv\Scripts\python training\evaluate.py ser  --root datasets\audio\ravdess
.venv\Scripts\python training\evaluate.py rppg --root datasets\physiological\ubfc
```
Results go to `reports/evaluation/*.json` and appear in the dashboard. AffectNet, CREMA-D and SID are not bundled or auto-downloaded (restricted/large); SID is not publicly available to this project.

## Tests
```powershell
.venv\Scripts\python -m pytest tests -q
```
89 tests. Cover authentication (login, lockout, refresh rotation/reuse, cookies, CSRF), role guards, per-user data isolation, admin flows, privacy export/delete, migrations (up/down), MFCC/VAD/noise reduction, rPPG heart-rate recovery on a synthetic pulse, Kalman ROI, GDM bounds and missing-modality renormalisation, alert persistence/cooldown/acknowledgement, conversation intents and crisis escalation, every REST endpoint, the authenticated WebSockets, demo and live-without-device scenarios, CSV/PDF generation.

## Verification status (what has and has not been tested)
- Automated tests: pass (see above). `scripts/smoke_test.py` (39 checks: login, roles, isolation, demo alert -> Ground Control acknowledge, reports) passed against a locally running server on SQLite.
- **The Docker / PostgreSQL / Caddy path has NOT been run** (Docker and PostgreSQL were unavailable on the development machine). Run `scripts/smoke_test.py` against your deployment to confirm it. rPPG is validated **only on a synthetic signal**, not on real video.
- Live camera + real face, and live microphone + real speech, were **not** exercised in the development session (no camera/speech input there). The WebSocket sensing path was tested with a blank frame and synthetic audio. Please test with your own webcam/mic; expect rPPG quality to vary with lighting and motion.
- The speech models were smoke-tested on a synthetic tone (load + inference ~1.7 s on CPU), not on speech.
- Ollama `llama3` replies take ~6-7 s on the development CPU (the paper's 1.3 s figure is a paper reference, not reproduced here).

## Layout
```
backend/   main.py (app factory) · config.py · auth/ · api/ (monitor, crew, admin, me, realtime) · database/ (SQLAlchemy models, repo) · core/ (hub, manager, pipeline, demo) · preprocessing/ (visual, audio, physio)
           models/{facial_emotion,speech_emotion,physiological,multimodal} · alerts/ · conversation/ · services/ · database/
frontend/  Vite + React + Tailwind + Recharts (src/{components,pages,dashboard,charts,services})
migrations/  Alembic   Dockerfile/docker-compose.yml/Caddyfile   datasets/  placement guide (no data)   models/  pretrained weights (downloaded)   training/evaluate.py   reports/   tests/   scripts/   docs/
```
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the paper-to-module mapping and [docs/API.md](docs/API.md) for endpoints.

## Third-party model licences
YuNet (MIT), HSEmotion (Apache-2.0), SUPERB-ER wav2vec2 (Apache-2.0), audeering wav2vec2 A/V/D (CC-BY-NC-SA-4.0, non-commercial). See [models/README.md](models/README.md).
