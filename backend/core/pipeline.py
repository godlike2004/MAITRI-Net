"""MAITRI-Net runtime pipeline (Layers 1-6 glue).

Sensing (timestamped buffers) -> preprocessing -> pretrained encoders -> T1/T2/T3 -> GDM/EPI
-> policy + alerts -> SQLite -> telemetry for the AURA dashboard.

Every modality in the telemetry carries a `source` tag: real | simulated | unavailable.
Timestamps are taken from one server clock (time.time()) at arrival, which keeps the three
streams synchronised for the 8-second processing windows.
"""
import threading
import time
from collections import deque

import cv2
import numpy as np

from backend.alerts import policy
from backend.alerts.manager import AlertManager
from backend.config import EMOTIONS, settings
from backend.core import demo as demo_mod
from backend.models.multimodal.gdm import GuidedDistillationModule, t1_face
from backend.models.physiological import estimator as physio_est
from backend.preprocessing import audio as aprep
from backend.preprocessing import visual as vprep

FACE_HOLD_S = 3.0      # keep last face emotion this long after the face disappears
AUDIO_HOLD_S = 20.0    # keep last speech analysis this long after speech stops
SPEECH_EVERY_S = 4.0


class MaitriPipeline:
    """Per-user pipeline. `db` is a ScopedRepo bound to the user; `hub` holds the shared heavy models."""

    def __init__(self, user_id, db, hub, thresholds):
        self.user_id = user_id
        self.db = db
        self.hub = hub
        self.th = thresholds                # per-user Thresholds (shared object with the AlertManager)
        self.lock = threading.RLock()
        self.tracker = vprep.FaceTracker()  # per-user Kalman state
        self.gdm = GuidedDistillationModule(thresholds.min_confidence)
        self.alerts = AlertManager(db, thresholds, crew_id=user_id)
        self.last_access = time.time()
        self.bio_override = {}              # simulated bio-adaptive overrides (per user)

        self.session_id = None
        self.mode = "idle"                  # idle | live | demo
        self.camera_on = False
        self.mic_on = False
        self.demo = None
        self._reset_state()
        self.latest = self._empty_telemetry()

    # ------------------------------------------------------------------ state
    def _reset_state(self):
        self.rgb_buf = deque(maxlen=30 * 20)     # (ts, r, g, b) ~20 s
        self.audio_buf = deque(maxlen=16000 * 12)
        self.audio_buf_ts = 0.0
        self.face = dict(detected=False, box=None, probs=None, conf=0.0, ts=0.0, ema=None)
        self.last_emotion_infer = 0.0
        self.speech = dict(result=None, ts=0.0, speech_ratio=0.0, vad_active=False, note="")
        self.last_speech_run = 0.0
        self.recs_last = {}
        self.history = deque(maxlen=120)          # last EPI telemetry for sparkline seeding
        self.gdm.reset()
        self.alerts.reset()

    # shared heavy models (see ModelHub)
    @property
    def face_model(self):
        return self.hub.face_model

    @property
    def speech_model(self):
        return self.hub.speech_model

    @property
    def _speech_loading(self):
        return self.hub.speech_loading

    @property
    def chat(self):
        return self.hub.chat

    def set_thresholds(self, relaxed, moderate, critical):
        self.th.relaxed, self.th.moderate, self.th.critical = relaxed, moderate, critical

    def _empty_telemetry(self):
        return dict(ts=time.time(), mode=self.mode, session_id=self.session_id, epi=None, state=None,
                    state_label="No data", camera_on=False, mic_on=False,
                    face=dict(detected=False, emotion=None, confidence=0, probs=None, source="unavailable",
                              note="camera off"),
                    audio=dict(status="off", stress=None, source="unavailable", emotion_probs=None, note="microphone off"),
                    physio=dict(hr=None, hrv=None, resp=None, quality=0, source="unavailable", reason="camera off"),
                    fusion=dict(weights={}, used=[], missing=["face", "audio", "physio"], t=[None, None, None],
                                agreement=None, method="confidence-weighted prototype approximation"),
                    alert=dict(level=0, id=None), new_alerts=[], new_recs=[], models=self.model_status())

    def model_status(self):
        sp = self.speech_model.status() if self.speech_model else dict(
            name="wav2vec2 (pretrained)", available=None,
            error="not loaded yet" if not self._speech_loading else "loading...")
        return dict(face=self.face_model.status(), speech=sp,
                    physio=dict(name="POS rPPG (training-free)", available=True, pretrained=False,
                                error=None),
                    detector=dict(name="YuNet" if self.tracker.detector is not None else "Haar cascade (fallback)",
                                  available=self.tracker.available, error=self.tracker.error),
                    fusion=dict(name="GDM prototype (hand-set Wf, not trained)", available=True))

    # ------------------------------------------------------------- lifecycle
    def start_session(self, mode):
        with self.lock:
            if self.session_id:
                self.stop_session()
            self._reset_state()
            self.mode = mode
            self.session_id = self.db.start_session(mode)
            if mode == "demo":
                self.demo = demo_mod.DemoSource()
            return self.session_id

    def stop_session(self):
        with self.lock:
            if self.session_id:
                self.db.end_session(self.session_id)
            self.session_id = None
            self.mode = "idle"
            self.demo = None
            self.camera_on = self.mic_on = False

    def ensure_live_session(self):
        with self.lock:
            if self.mode != "live":
                self.start_session("live")

    def set_camera(self, on):
        with self.lock:
            if on:
                self.ensure_live_session()
            self.camera_on = on
            if not on:
                self.face.update(detected=False, box=None)
                self.rgb_buf.clear()

    def set_mic(self, on):
        with self.lock:
            if on:
                self.ensure_live_session()
                self._ensure_speech_model()
            self.mic_on = on
            if not on:
                self.audio_buf.clear()
                self.speech.update(vad_active=False)

    def _ensure_speech_model(self):
        self.hub.ensure_speech()

    # --------------------------------------------------------------- sensing
    def process_frame(self, jpeg: bytes):
        """Layer 1/2 visual path. Called per received webcam frame (~25-30 FPS)."""
        if not self.camera_on or self.mode != "live":
            return None
        now = time.time()
        bgr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            return None
        H, W = bgr.shape[:2]
        det = self.tracker.detect(bgr)
        with self.lock:
            if det is None or det["box"] is None:
                self.face.update(detected=False, box=None)
                return dict(box=None)
            box = det["box"]
            self.face.update(detected=not det.get("tracked_only", False), box=box, ts=now)
            # physiological stream: skin ROI means every frame
            if not det.get("tracked_only"):
                rgb, n = vprep.skin_roi_means(bgr, box)
                if rgb is not None and n > 200:
                    self.rgb_buf.append((now, *rgb))
            # visual emotion inference (throttled ~5 Hz)
            if (self.face_model.available and not det.get("tracked_only")
                    and now - self.last_emotion_infer > 0.2):
                self.last_emotion_infer = now
                crop = vprep.crop_face(vprep.normalize_lighting(bgr), box, 224)
                if crop is not None:
                    out = self.face_model.predict(crop)
                    if out:
                        probs, _ = out
                        ema = self.face["ema"]
                        arr = np.array([probs[e] for e in EMOTIONS])
                        ema = arr if ema is None else 0.6 * ema + 0.4 * arr
                        self.face.update(ema=ema, probs={e: float(v) for e, v in zip(EMOTIONS, ema)})
                        self.face["conf"] = float(ema.max()) * max(self.tracker.stability, 0.3)
        x, y, w, h = box
        return dict(box=[x / W, y / H, w / W, h / H])

    def process_audio(self, pcm16: bytes):
        """Layer 1/2 audio path: 16 kHz int16 mono chunks."""
        if not self.mic_on or self.mode != "live":
            return
        y = aprep.pcm16_to_float(pcm16)
        with self.lock:
            self.audio_buf.extend(y.tolist())
            self.audio_buf_ts = time.time()
            if len(y) >= 480:
                _, ratio = aprep.vad(y[-1600:] if len(y) > 1600 else y)
                self.speech["vad_active"] = ratio > 0.4

    # ------------------------------------------------------------ modalities
    def _face_modality(self, now):
        f = self.face
        if not self.camera_on:
            return None, dict(detected=False, emotion=None, confidence=0, probs=None, source="unavailable",
                              note="camera off")
        if not self.face_model.available:
            return None, dict(detected=f["detected"], emotion=None, confidence=0, probs=None,
                              source="unavailable", note=self.face_model.error)
        if f["probs"] is None or now - f["ts"] > FACE_HOLD_S:
            return None, dict(detected=False, emotion=None, confidence=0, probs=None, source="unavailable",
                              note="no face detected")
        probs = f["probs"]
        emo = max(probs, key=probs.get)
        info = dict(detected=f["detected"], emotion=emo, confidence=f["conf"], probs=probs, source="real",
                    note="")
        return dict(score=t1_face(probs), conf=f["conf"]), info

    def _audio_modality(self, now):
        sp = self.speech
        if not self.mic_on:
            return None, dict(status="off", stress=None, source="unavailable", emotion_probs=None,
                              note="microphone off")
        if self.speech_model is None or not self.speech_model.available:
            note = (self.speech_model.error if self.speech_model else "loading speech model...")
            return None, dict(status="listening" if sp["vad_active"] else "silence", stress=None,
                              source="unavailable", emotion_probs=None, vad=sp["vad_active"],
                              note=note or "speech model unavailable")
        res = sp["result"]
        if res is None or res.get("stress") is None or now - sp["ts"] > AUDIO_HOLD_S:
            return None, dict(status="listening" if sp["vad_active"] else "silence", stress=None,
                              source="unavailable", emotion_probs=None, vad=sp["vad_active"],
                              note="waiting for speech")
        info = dict(status="speech", stress=res["stress"], source="real", emotion_probs=res["emotion_probs"],
                    arousal=res.get("arousal"), valence=res.get("valence"), vad=sp["vad_active"], note="")
        return dict(score=1.0 - res["stress"], conf=res["confidence"]), info

    def _physio_modality(self, now):
        if not self.camera_on:
            return None, dict(hr=None, hrv=None, resp=None, quality=0, source="unavailable",
                              reason="camera off")
        buf = [b for b in self.rgb_buf if now - b[0] <= settings.window_seconds + 2]
        if len(buf) < 30:
            return None, dict(hr=None, hrv=None, resp=None, quality=0, source="unavailable",
                              reason="collecting signal (need a stable face)")
        arr = np.array(buf)
        r = physio_est.estimate(arr[:, 0], arr[:, 1:4])
        info = dict(hr=r["hr"], hrv=r["hrv_rmssd"], sdnn=r["sdnn"], resp=r["resp_rate"],
                    quality=r["quality"], snr=r["snr"], source=r["source"], reason=r["reason"])
        if r["hr"] is None:
            return None, info
        s = physio_est.physio_stress_score(r["hr"], r["hrv_rmssd"])
        return dict(score=1.0 - s, conf=r["quality"]), info

    def _run_speech_analysis(self, now):
        """Heavy: run wav2vec2 on the last speech in the buffer (called from the tick thread)."""
        if now - self.last_speech_run < SPEECH_EVERY_S or not self.speech_model or not self.speech_model.available:
            return
        self.last_speech_run = now
        y = np.array(self.audio_buf, np.float32)[-16000 * 8:]
        if len(y) < 16000:
            return
        y = aprep.reduce_noise(y)
        segs = aprep.segment_speech(y)
        if not segs:
            return
        speech = np.concatenate(segs)[-16000 * 8:]
        if len(speech) < 16000:
            return
        res = self.hub.predict_speech(speech)
        if res:
            self.speech.update(result=res, ts=now, speech_ratio=len(speech) / len(y))

    # ------------------------------------------------------------------ tick
    def tick(self):
        """Run once per second: fuse the modalities, apply policy, store, and return telemetry."""
        now = time.time()
        with self.lock:
            if self.mode == "idle":
                self.latest = self._empty_telemetry()
                return self.latest
            sid = self.session_id
        if self.mode == "live" and self.mic_on:
            try:
                self._run_speech_analysis(now)
            except Exception as e:  # keep the loop alive
                self.speech["note"] = f"speech analysis error: {e}"

        with self.lock:
            if self.mode == "demo" and self.demo:
                face_in, face_info, aud_in, aud_info, phy_in, phy_info = self.demo.sample(now)
                self.camera_on = self.mic_on = True
            else:
                face_in, face_info = self._face_modality(now)
                aud_in, aud_info = self._audio_modality(now)
                phy_in, phy_info = self._physio_modality(now)

            fused = self.gdm.fuse(face_in, aud_in, phy_in)
            epi = fused["epi"]
            state = policy.classify(epi, self.th)
            emotion = face_info.get("emotion")
            ctx = dict(epi=epi, state=state, emotion=emotion, stress=aud_info.get("stress"),
                       hr=phy_info.get("hr"), mode=self.mode)
            self.ctx = ctx
            new_alerts = self.alerts.update(sid, epi, ctx, now) if epi is not None else []

            # recommendation feed: add when the state changes or every 45 s
            new_recs = []
            if state:
                last = self.recs_last.get("state"), self.recs_last.get("ts", 0)
                if last[0] != state or now - last[1] > 45:
                    for cat, text in policy.recommendations_for(state, emotion, aud_info.get("stress"),
                                                                phy_info.get("hr")):
                        self.db.add_rec(sid, cat, text)
                        new_recs.append(dict(ts=now, category=cat, text=text))
                    self.recs_last = dict(state=state, ts=now)

            tel = dict(
                ts=now, mode=self.mode, session_id=sid, epi=epi, state=state,
                state_label=policy.LABELS.get(state, "No data"),
                camera_on=self.camera_on, mic_on=self.mic_on,
                face=face_info, audio=aud_info, physio=phy_info,
                fusion=dict(weights=fused["weights"], used=fused["used"], missing=fused["missing"], t=fused["t"],
                            agreement=self.gdm.agreement_score(fused["t"]),
                            method="confidence-weighted prototype approximation (Wf hand-set, not trained)"),
                alert=dict(level=self.alerts.active_level, id=self.alerts.active_alert_id),
                new_alerts=[dict(id=a["id"], ts=a["ts"], level=a["level"], title=a["title"], message=a["message"],
                                 epi=a["epi"], ground_control=a.get("ground_control")) for a in new_alerts],
                new_recs=new_recs, models=self.model_status(),
                thresholds=dict(relaxed=self.th.relaxed, moderate=self.th.moderate, critical=self.th.critical),
            )
            if epi is not None:
                srcs = lambda d: d.get("source", "unavailable")
                self.db.add_reading(sid, dict(
                    ts=now, epi=epi, emotion=emotion, emotion_conf=face_info.get("confidence"),
                    stress=aud_info.get("stress"), hr=phy_info.get("hr"), hrv=phy_info.get("hrv"),
                    face_src=srcs(face_info), audio_src=srcs(aud_info), physio_src=srcs(phy_info),
                    payload=dict(t=fused["t"], weights=fused["weights"])))
            self.latest = tel
            return tel

    def context(self):
        return getattr(self, "ctx", dict(epi=None, state=None))
