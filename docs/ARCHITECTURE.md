# Architecture - research-to-implementation mapping

The MAITRI-Net paper PDF was not available in the workspace; the specification in the project brief (layers, dimensions, EPI
formulation, reported metrics) was used as the source of truth. Reconcile against the paper if it is added later.

```
Webcam ──JPEG 25fps──┐                      ┌─► T1 face (HSEmotion) ─┐
                     ├─ WS /ws/stream ─► L1/L2 ─► T2 voice (wav2vec2)  ├─► GDM ─► EPI ─► policy ─► alerts ─► SQLite
Mic ──PCM 16kHz──────┘   timestamps          └─► T3 physio (POS rPPG) ─┘            │                         │
                                                                                      └─► WS /ws/telemetry ◄────┘ ─► AURA UI
```

| Layer | Paper component | Implementation |
|---|---|---|
| 1 Sensing | Visual / audio / physiological streams, timestamps | `frontend/src/services/media.js` (getUserMedia → WebSocket); server clock timestamps in `backend/core/pipeline.py`; rolling buffers (20 s video-ROI, 12 s audio) |
| 2 Pre-processing | Face detect + ROI tracking + Kalman + lighting norm | `preprocessing/visual.py`: YuNet (Haar fallback), `KalmanBox`, CLAHE, 224×224 crop. *Dlib was not used (no Windows wheels); YuNet's 5 landmarks replace 68-point landmarks.* |
| | Noise reduction, VAD, segmentation, MFCC | `preprocessing/audio.py`: spectral gating, energy+ZCR VAD, `segment_speech`, `mfcc40` (40-d) |
| | Skin ROI, filtering, artifact removal | `preprocessing/visual.py::skin_roi_means` (forehead + cheeks), `preprocessing/physio.py` (POS, detrend, 0.7-4 Hz Butterworth, motion-artifact ratio) |
| | 5-10 s synchronised windows | 8 s window (`settings.window_seconds`), 1 Hz fusion tick |
| 3 Feature extraction | Visual encoder (ResNet-18, 128-d) | **Deviation:** pretrained EfficientNet-B0 (HSEmotion/AffectNet) because the brief requires pretrained models and no ResNet-18 FER checkpoint was vetted. 7 classes (Contempt folded into Disgust). Embedding is not exposed. |
| | Audio encoder (2-layer GRU, 64-d) | **Deviation:** pretrained wav2vec2 models instead of a GRU on MFCC. MFCC pipeline still implemented and tested. |
| | Physiological encoder (TCN) | **Deviation:** training-free signal processing (`models/physiological/estimator.py`) instead of a learned TCN. |
| 4 Prediction + GDM | T1/T2/T3 and `EPI = σ(Wf[T1,T2,T3])` | `models/multimodal/gdm.py`: `t1_face`, vocal stress (`speech_emotion/model.py::stress_from_avd`), `physio_stress_score`; confidence-aware weights, temporal agreement weighting, masking of unreliable modalities, renormalised sigmoid output in [0,1]. **Hand-set Wf; not trained guided distillation.** |
| | Multi-task loss with L_distill | `models/multimodal/losses.py` (reference only, unused) |
| 5 Policy | Rule engine (0.70 / 0.40) | `alerts/policy.py`, thresholds editable at runtime (`PUT /api/config/thresholds`) |
| | Two-level alerts | `alerts/manager.py`: persistence (6 s / 12 s), 60 s cooldown, recovery clearing, manual acknowledgement, incident report JSON; `alerts/ground_control.py` simulated notification |
| | Adaptive conversation | `conversation/` (Ollama + rule-based CBT-style fallback, breathing/grounding/motivation scripts, crisis-language escalation) |
| | Bio-adaptive control | `services/bio_adaptive.py` + `BioAdaptivePanel.jsx` (simulated; WebAudio tone preview) |
| 6 Presentation + storage | AURA dashboard | `frontend/src/` |
| | Local storage, reports | `database/models.py` + `repo.py` (SQLAlchemy 2 / Alembic; PostgreSQL or SQLite: users, sessions, readings, alerts, chat, recommendations, ground_notifications, audit_log; every query is scoped to a user), `services/reports.py` (CSV/PDF) |

## Data-quality labelling
Every modality in each telemetry message carries `source ∈ {real, estimated, simulated, unavailable}` plus a note explaining why a reading is
missing (no face, low rPPG quality, microphone off, model not downloaded). The GDM masks any modality whose confidence is below
`min_confidence` (0.30) and renormalises weights over the rest; with nothing usable, EPI is `null` (never fabricated).

## Web-application layer
- **Auth** (`backend/auth/`): argon2id, JWT access (15 min) + rotating hashed refresh tokens (reuse revokes the family) in httpOnly SameSite=Strict cookies, CSRF header, lockout, rate limit, forced password change for admin-issued passwords. WebSockets authenticate from the cookie and check `Origin`.
- **Roles**: astronaut (own data), ground_control (read derived crew data, acknowledge alerts), admin (users + audit). Isolation is enforced in `ScopedRepo`, which cannot address another user's rows.
- **Runtime**: one shared `ModelHub` (models loaded once, inference serialised) and a `PipelineManager` giving each user their own `MaitriPipeline` (buffers, tracker, GDM, alerts, thresholds), evicted when idle.
- **Realtime**: `/ws/telemetry` (own user), `/ws/crew` (Ground Control compact feed), `/ws/stream` (sensing, one stream per user).
- **Deploy**: Caddy (HTTPS, SPA, proxy) -> backend -> PostgreSQL; see [DEPLOYMENT.md](DEPLOYMENT.md).

## Privacy
Raw video frames and audio are processed in memory and **not stored**; only derived readings (EPI, emotion label, stress, HR/HRV, sources) are written to the database.
Ground Control sees derived readings, alerts and reports only (never raw A/V or chat). Users can export or delete their own data; derived readings are purged after `MAITRI_RETENTION_DAYS`.
Report downloads, exports, sign-ins and user changes are audit-logged.

## Known limitations
One backend process (no horizontal scaling); CPU inference limits concurrent live users; one live sensing stream per user; webcam rPPG HRV is noisy; vocal-stress mapping and face→well-being weights are heuristics; SER covers four classes; no validation on astronaut or isolation data.
