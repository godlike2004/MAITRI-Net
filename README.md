# 🚀 MAITRI-Net

<p align="center">
  <img src="docs/banner.png" alt="MAITRI-Net" width="85%">
</p>

<p align="center">
  <b>Face • Voice • Pulse → One Well-Being Score</b><br>
  Offline multimodal AI assistant for astronaut emotional and physiological well-being<br>
  <sub>Built with FastAPI + React + ONNX Runtime + wav2vec2 &nbsp;|&nbsp; A personal project</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/React-Dashboard-61DAFB?style=for-the-badge&logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/ONNX-Runtime-005CED?style=for-the-badge&logo=onnx&logoColor=white" />
  <img src="https://img.shields.io/badge/Ollama-Local_LLM-00c853?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" />
  <img src="https://img.shields.io/badge/Offline-First-ff9800?style=for-the-badge" />
</p>

> ⚠️ **Not a medical device.** MAITRI-Net is a research prototype. All outputs are estimates, thresholds are configurable demo values, and the companion is CBT-*inspired* supportive guidance, not clinical treatment.

---

## 🌌 Overview

Astronauts on long missions face isolation, confinement and delayed contact with Earth, yet well-being is mostly checked by scheduled questionnaires and calls. **MAITRI-Net** turns an ordinary **webcam and microphone** into a continuous, private well-being monitor:

- 😀 **Face** → emotion from the webcam
- 🎙️ **Voice** → vocal stress from the microphone
- ❤️ **Pulse** → heart rate (and HRV when the signal is good) from the camera, with no wearable

The three signals are fused by **reliability** into one **Emotional-Physiological Index (EPI, 0 to 1)**. A policy layer raises alerts, an AI companion offers support, and **Ground Control** sees the crew status. Everything runs on one local machine, and **no raw video or audio is stored**.

> *"Sense → Fuse → Act → Support."* 🛰️

---

## 🎥 Demo Video

Watch the full walkthrough (sign-in, Mission Monitor, companion, alerts, Ground Control, admin):

👉 **https://youtu.be/CND4UTkRuYA**

---

## 📸 Screenshots

Captured in Demo mode, so all values are **simulated** (scripted synthetic inputs), not measurements of a real person.

### 📊 Mission Monitor (EPI gauge, emotion, pulse, alerts)
![Mission Monitor](docs/screenshots/mission-monitor.png)

### 🛰️ Ground Control console
![Ground Control](docs/screenshots/ground-control.png)

### 💬 AI Companion
![AI Companion](docs/screenshots/ai-companion.png)

### 💡 Bio-adaptive control and model status
![Bio-adaptive control and model status](docs/screenshots/bio-adaptive-model-status.png)

---

## ✨ Features

### 🧠 Multimodal sensing
* **Face emotion:** YuNet face detection, Kalman-tracked crop, EfficientNet-B0 (HSEmotion ONNX), 7 classes.
* **Voice stress:** noise reduction, voice-activity detection, wav2vec2 emotion plus arousal / valence / dominance.
* **Pulse (rPPG):** skin-ROI colour signal, POS algorithm, band-pass filter, Welch spectrum, signal-quality score, HRV only when quality allows.

### ⚖️ Reliability-aware fusion (EPI)
* Base weights face 0.40, voice 0.35, physiology 0.25, scaled by each signal's confidence and agreement.
* Missing or unreliable signals are dropped and the weights renormalised, so the score keeps working.

### 🚨 Smart alerts
* Self-assist after 6 s below 0.40, critical after 12 s below 0.25, 60 s cooldown.
* Critical alerts need acknowledgement and notify Ground Control.

### 🤖 AI companion
* Local **Ollama** model (default `llama3`), or a rule-based CBT-style fallback. No cloud API.
* Quick actions: guided breathing (4-4-6), grounding exercise, mission motivation, "How am I doing?".

### 🛰️ Ground Control and reports
* Crew status cards with live EPI, per-crew history and alerts, acknowledge, CSV and PDF reports.
* Sees derived indicators only: no raw video, audio or chat.

### 🔐 Secure by design
* Argon2id passwords, JWT access token (15 min) with rotating refresh token, CSRF header, lockout after 5 failed logins.
* Roles: **Astronaut / Ground Control / Admin**, per-user data isolation, audit log, 90-day retention, export and delete own data.

---

## 🏗️ Architecture

```
Webcam + Mic (browser)
        ↓   one WebSocket  (/ws/stream: video 25 fps JPEG, audio 16 kHz PCM)
Pre-processing   (YuNet + Kalman · noise reduction + VAD · skin ROI)
        ↓
Feature extraction   T1 Face emotion · T2 Voice stress · T3 Pulse / HRV
        ↓
Confidence-weighted fusion (GDM)  →  EPI  (0 stress … 1 relaxed)
        ↓
Policy: relaxed > 0.70 · moderate 0.40–0.70 · stress < 0.40
        ↓
Alerts · AI companion · Dashboard · Ground Control · Database · Reports
```

See [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) for a plain-language walkthrough, [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module mapping and [docs/API.md](docs/API.md) for the endpoints.

---

## ✅ What is real, simulated, or not claimed

| Item | Status |
|---|---|
| Facial emotion (7 classes) | **Pretrained** HSEmotion EfficientNet-B0 (AffectNet), run locally via ONNX. Not trained or fine-tuned by me. |
| Speech emotion | **Pretrained** `superb/wav2vec2-base-superb-er` (4 classes: neutral/happy/angry/sad). |
| Vocal stress index (T2) | Hand-set heuristic over **pretrained** audeering wav2vec2 arousal/valence/dominance. Not a validated stress measure. |
| Heart rate / HRV | **Training-free** POS rPPG + Welch spectrum + peak-based RMSSD. Labelled *estimated*; HRV only when signal quality allows. |
| Fusion / EPI | `EPI = σ(Wf[T1,T2,T3])` with **hand-set** Wf, confidence + temporal-agreement weighting and missing-modality masking. A *prototype approximation*, **not** trained guided distillation (no fusion training data exists). |
| Conversation | Local Ollama model when running (default `llama3`), otherwise a rule-based CBT-style fallback. No cloud API. |
| Ground Control | **Real in-app** notification to Ground Control users. An external HTTP endpoint is used only if `MAITRI_GROUND_CONTROL_URL` is set. Demo-mode alerts are labelled DEMO. |
| Bio-adaptive control | **Simulated** visual/audio preview. No hardware is driven. |
| Demo mode | Scripted **synthetic** inputs, tagged `simulated` everywhere (UI, DB, CSV/PDF). |
| Accuracy numbers | Prototype metrics read `Not yet evaluated` until you run `training/evaluate.py` on datasets you provide. Accuracy on real people has **not** been evaluated. |

There is **no training code** by design: every model is pretrained or training-free.

---

## 🤖 Automation in this project

Almost everything that can run by itself does, so a person only has to look at the dashboard.

**At runtime**
* 🔄 **Zero-touch sensing pipeline:** once the camera and mic start, frames and audio flow through detection, feature extraction, fusion and scoring automatically (about 5 Hz face, rolling 8 s windows for voice and pulse, 1 Hz telemetry). Each user gets a private pipeline that is created on demand and **cleaned up automatically once it has been idle for 30 minutes** (checked hourly).
* 🚨 **Automatic alerting:** the policy engine watches the EPI and raises *self-assist* and *critical* alerts by itself (6 s and 12 s persistence, 60 s cooldown), then **notifies Ground Control automatically**. No one has to poll for problems.
* 🧠 **Automatic fallbacks:** if a signal is unreliable the fusion drops it and re-weights, and if Ollama is not running the companion switches to the rule-based engine, so the system keeps working.
* 🧹 **Automatic data retention:** an hourly background task removes old readings (default 90 days, `MAITRI_RETENTION_DAYS`).
* 🔐 **Automatic security handling:** token refresh with rotation, account lockout after repeated failures, and an audit log entry for sensitive actions.
* 🎬 **One-click demo mode:** scripted synthetic scenarios (calm, rising stress, recovery) run without any camera, microphone or hardware.

**For setup and operation**
* ⚡ `scripts/setup.ps1` builds the virtual environment, installs dependencies, builds the frontend and downloads the pretrained models in one command. `scripts/run.ps1` starts the app.
* 🐳 `docker compose up -d --build` starts the app, PostgreSQL and the HTTPS proxy together, with `restart: unless-stopped` and health checks.
* 🗄️ **Database migrations** (Alembic) run automatically at startup, and the first admin account is bootstrapped from `.env`.
* 💾 `scripts/backup_db.ps1` makes timestamped, compressed PostgreSQL backups and prunes old ones (schedule it with Task Scheduler).
* ✅ `pytest` runs the full test suite, and `scripts/smoke_test.py` runs an end-to-end check against a live server: login, create users, fire a demo alert, acknowledge it in Ground Control, download reports and verify data isolation.

---

## ⚙️ Tech Stack

* **Backend:** Python, FastAPI, SQLAlchemy, Alembic, WebSockets
* **Frontend:** React 19, Vite, Tailwind, Recharts
* **AI / signals:** ONNX Runtime, EfficientNet-B0 (HSEmotion), YuNet, wav2vec2, OpenCV, SciPy
* **LLM:** Ollama (local), rule-based fallback
* **Database:** SQLite (development), PostgreSQL (Docker)
* **Deploy:** Docker Compose, Caddy (HTTPS)

---

## 🛠️ Installation

### 1️⃣ Clone the repo

```bash
git clone https://github.com/godlike2004/MAITRI-Net.git
cd MAITRI-Net
```

### 2️⃣ Local development (Windows)

Requirements: Python 3.11+, Node 20+, optionally [Ollama](https://ollama.com) with a model pulled.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Audio   # venv, deps, frontend build, pretrained models (~1 GB with -Audio)
.venv\Scripts\python scripts\create_admin.py                        # first run: create the administrator
scripts\run.ps1                                                     # http://localhost:8000  -> sign in
```

Hot reload: `scripts\run.ps1 -Dev` (dashboard on http://localhost:5173). After the one-time model download nothing needs the internet. Without the download, face/speech panels report *unavailable* and Demo mode still works.

### 3️⃣ Production (Docker Compose + PostgreSQL + HTTPS)

```bash
cp .env.example .env        # set secrets, MAITRI_HOST, first admin
docker compose up -d --build
```

Full guide: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## 🎮 Usage

There is no public sign-up: the administrator creates accounts (a temporary password is shown once and must be changed at first sign-in).

| Role | What you can do |
|---|---|
| 👨‍🚀 **Astronaut** | Mission Monitor, Data & Reports, Profile (password, own thresholds, export / delete own data) |
| 🛰️ **Ground Control** | Crew status cards, per-crew history and alerts, acknowledge, CSV/PDF reports, notifications |
| 🛠️ **Admin** | User management (create, role, disable, reset password, unlock) and audit log |

1. **Demo mode:** pick a scenario and *Start demo* (synthetic data, labelled `simulated`).
2. **Live mode:** *Start camera* / *Start mic* (needs HTTPS or localhost). rPPG needs about 5 to 10 s of a still, well-lit face.
3. **AI Companion:** free chat or quick actions.
4. **Alerts:** critical alerts need acknowledgement and notify Ground Control.

---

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

## 🧪 Tests

```powershell
.venv\Scripts\python -m pytest tests -q
```

The suite covers authentication (login, lockout, refresh rotation, CSRF), role guards, per-user data isolation, admin flows, privacy export/delete, migrations, MFCC/VAD/noise reduction, rPPG recovery on a synthetic pulse, fusion bounds and missing-modality handling, alert persistence and cooldown, conversation intents, every REST endpoint and the WebSockets.

## 🔍 Verification status (what has and has not been tested)
- Automated tests: pass (see above). `scripts/smoke_test.py` (39 checks: login, roles, isolation, demo alert -> Ground Control acknowledge, reports) passed against a locally running server on SQLite.
- **The Docker / PostgreSQL / Caddy path has NOT been run** (Docker and PostgreSQL were unavailable on the development machine). Run `scripts/smoke_test.py` against your deployment to confirm it. rPPG is validated **only on a synthetic signal**, not on real video.
- Live camera + real face, and live microphone + real speech, were **not** exercised in the development session (no camera/speech input there). The WebSocket sensing path was tested with a blank frame and synthetic audio. Please test with your own webcam/mic; expect rPPG quality to vary with lighting and motion.
- The speech models were smoke-tested on a synthetic tone (load + inference ~1.7 s on CPU), not on speech.
- Ollama `llama3` replies take ~6-7 s on the development CPU (the paper's 1.3 s figure is a paper reference, not reproduced here).

---

## 📁 Project Structure

```text
MAITRI-Net/
│
├── backend/        FastAPI app: auth, api, core (hub, pipeline, demo), preprocessing,
│                   models (face, speech, physiological, fusion), alerts, conversation, services
├── frontend/       Vite + React + Tailwind + Recharts dashboard
├── migrations/     Alembic database migrations
├── scripts/        setup, run, create_admin, download_models, smoke_test
├── tests/          pytest suite
├── training/       evaluate.py (optional model evaluation)
├── docs/           ARCHITECTURE, API, DEPLOYMENT, screenshots
├── models/         pretrained weights (downloaded, not committed)
├── Dockerfile / docker-compose.yml / Caddyfile
└── README.md
```

---

## 🚀 Roadmap

* Evaluate the models on public face, speech and physiology datasets
* Learn the fusion weights from data
* Test with volunteers and refine thresholds
* Run the Docker deployment and speech models end to end
* Edge hardware and real bio-adaptive control
* More languages and better companion support

---

## 📜 Third-party model licences
YuNet (MIT), HSEmotion (Apache-2.0), SUPERB-ER wav2vec2 (Apache-2.0), audeering wav2vec2 A/V/D (CC-BY-NC-SA-4.0, non-commercial). See [models/README.md](models/README.md).

---

## 🤝 Contributing

Ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE) (note the separate licences of the pretrained models above).

---

## ⭐ Support

If you like this project:
👉 Star the repo
👉 Share it with someone who likes space and AI 🚀

---

## 💬 Final Thought

Space is the loneliest workplace there is.

MAITRI-Net is an attempt to give astronauts a **quiet companion that notices**. 🌌

---

## 👨‍💻 Author

**Harshit Singh Rathore**
AI Systems | Signal Processing | Full-Stack Development

🔗 GitHub: https://github.com/godlike2004
