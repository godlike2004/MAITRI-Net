"""Demonstration mode: clearly-labelled SYNTHETIC inputs (source = "simulated").

These are scripted scenario curves, not sensor measurements. They exist so the full
pipeline (fusion -> EPI -> alerts -> chat -> reports) can be demonstrated on a laptop with
no camera/microphone or when pretrained weights are not installed.
"""
import numpy as np

from backend.config import EMOTIONS

SCENARIOS = {
    "calm_stress_recovery": "Calm -> rising stress -> recovery (about 2 minutes)",
    "sustained_stress": "Persistent high stress (triggers self-assist then critical alert)",
    "missing_modality": "Calm, with the microphone and rPPG dropping out (missing-modality handling)",
    "calm": "Steady calm baseline",
}


def _emotion_probs(stress, rng):
    """Synthetic emotion distribution that shifts from Happy/Neutral to Angry/Fear/Sad with stress."""
    base = np.array([0.30 * (1 - stress) + 0.02,  # Happy
                     0.08 + 0.25 * stress,         # Sad
                     0.03 + 0.28 * stress,         # Angry
                     0.02 + 0.30 * stress,         # Fear
                     0.04, 0.02 + 0.05 * stress,   # Surprise, Disgust
                     0.55 * (1 - stress) + 0.05])  # Neutral
    base = np.abs(base + rng.normal(0, 0.015, 7))
    base /= base.sum()
    return {e: float(p) for e, p in zip(EMOTIONS, base)}


class DemoSource:
    def __init__(self, scenario="calm_stress_recovery", seed=7):
        self.scenario = scenario
        self.t0 = None
        self.rng = np.random.default_rng(seed)

    def set_scenario(self, name):
        if name in SCENARIOS:
            self.scenario, self.t0 = name, None

    def _stress_level(self, t):
        s = self.scenario
        if s == "calm":
            return 0.08
        if s == "sustained_stress":
            return float(np.clip(0.1 + t / 10.0, 0.1, 0.95))
        if s == "missing_modality":
            return 0.12
        # calm_stress_recovery: 0-30 calm, 30-60 ramp up, 60-80 peak, 80-120 recover
        if t < 30:
            return 0.1
        if t < 60:
            return 0.1 + 0.8 * (t - 30) / 30
        if t < 80:
            return 0.9
        if t < 120:
            return 0.9 - 0.8 * (t - 80) / 40
        return 0.1

    def sample(self, now):
        if self.t0 is None:
            self.t0 = now
        t = now - self.t0
        if self.scenario == "calm_stress_recovery" and t > 130:
            self.t0, t = now, 0
        stress = self._stress_level(t) + self.rng.normal(0, 0.02)
        stress = float(np.clip(stress, 0, 1))
        probs = _emotion_probs(stress, self.rng)
        emo = max(probs, key=probs.get)
        from backend.models.multimodal.gdm import t1_face
        face_conf = float(max(probs.values()) + 0.3)
        face_in = dict(score=t1_face(probs), conf=min(face_conf, 1.0))
        face_info = dict(detected=True, emotion=emo, confidence=face_in["conf"], probs=probs,
                         source="simulated", note="DEMO: synthetic scenario")

        a_stress = float(np.clip(stress * 0.9 + self.rng.normal(0, 0.03), 0, 1))
        aud_in = dict(score=1 - a_stress, conf=0.75)
        aud_info = dict(status="speech", stress=a_stress, source="simulated", emotion_probs=None,
                        vad=True, note="DEMO: synthetic scenario")

        hr = float(62 + 48 * stress + self.rng.normal(0, 1.5))
        hrv = float(np.clip(58 - 40 * stress + self.rng.normal(0, 2), 8, 90))
        from backend.models.physiological.estimator import physio_stress_score
        phy_in = dict(score=1 - physio_stress_score(hr, hrv), conf=0.8)
        phy_info = dict(hr=hr, hrv=hrv, sdnn=None, resp=None, quality=0.8, snr=3.0, source="simulated",
                        reason="DEMO: synthetic scenario")

        if self.scenario == "missing_modality" and t > 15:
            if int(t // 20) % 2 == 1:   # drop audio + physio for 20 s windows
                aud_in = phy_in = None
                aud_info = dict(status="silence", stress=None, source="unavailable", emotion_probs=None,
                                vad=False, note="DEMO: microphone dropout")
                phy_info = dict(hr=None, hrv=None, sdnn=None, resp=None, quality=0, snr=0,
                                source="unavailable", reason="DEMO: signal dropout")
        return face_in, face_info, aud_in, aud_info, phy_in, phy_info
