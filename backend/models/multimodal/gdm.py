"""Layer 4 - multi-task prediction heads (T1, T2, T3) and the Guided Distillation Module (GDM).

    T1 = fv(Fv)  facial emotion -> scalar "negative-affect" score in [0,1] (+ probability map)
    T2 = fa(Fa)  vocal stress index in [0,1]
    T3 = fp(Fp)  physiological arousal score in [0,1] (from HR / HRV)

    EPI = sigmoid(Wf [T1, T2, T3])        (paper formulation)

HONESTY NOTE: no multimodal fusion training data is available, so Wf is NOT learned. This is a
deterministic, confidence-weighted *prototype approximation* of guided distillation:
  * confidence-aware weighting      - each modality weight is scaled by its confidence
  * missing-modality handling       - modalities below the confidence floor are masked and the
                                      remaining weights renormalised
  * temporal correlation weighting  - an EMA of recent inputs; modalities that agree with the
                                      cross-modal consensus (high running correlation) are up-weighted
EPI is oriented so that 1 = relaxed / well, 0 = high stress (matches the dashboard gauge).
The scale/offset constants below are hand-set demo values, not validated against any dataset.
"""
from collections import deque

import numpy as np

# Valence-style weights per facial emotion: 1 = positive/calm, 0 = distressed (hand-set)
EMOTION_WELLBEING = {"Happy": 1.0, "Neutral": 0.75, "Surprise": 0.6, "Sad": 0.2, "Disgust": 0.25,
                     "Angry": 0.1, "Fear": 0.05}
# Prior importance of each modality in Wf (hand-set, sums to 1)
BASE_W = {"face": 0.40, "audio": 0.35, "physio": 0.25}
SIGMOID_GAIN = 6.0   # steepness of sigma around 0.5 (demo constant)


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def t1_face(probs):
    """Facial-emotion probability map -> well-being score in [0,1] (1 = calm/positive)."""
    return float(sum(p * EMOTION_WELLBEING.get(e, 0.5) for e, p in probs.items()))


class GuidedDistillationModule:
    def __init__(self, min_conf=0.30, hist=30):
        self.min_conf = min_conf
        self.hist = {k: deque(maxlen=hist) for k in BASE_W}
        self.ema_epi = None

    def reset(self):
        for h in self.hist.values():
            h.clear()
        self.ema_epi = None

    def _temporal_agreement(self, name):
        """Running agreement of a modality with the mean of the other modalities, in [0.5, 1]."""
        h = self.hist[name]
        others = [self.hist[o] for o in self.hist if o != name and len(self.hist[o]) >= 5]
        if len(h) < 5 or not others:
            return 1.0
        n = min([len(h)] + [len(o) for o in others])
        a = np.array(list(h)[-n:])
        b = np.mean([list(o)[-n:] for o in others], axis=0)
        if a.std() < 1e-3 or b.std() < 1e-3:
            # flat signals: agreement via level difference instead of correlation
            return float(1.0 - 0.5 * min(abs(a.mean() - b.mean()), 1.0))
        r = float(np.corrcoef(a, b)[0, 1])
        return 0.5 + 0.5 * max(r, 0.0)

    def fuse(self, face=None, audio=None, physio=None):
        """Each input is None (unavailable) or dict(score=[0,1], conf=[0,1]) where score is
        *well-being oriented* (1 = relaxed). Returns dict(epi, weights, used, missing, t=[T1,T2,T3])."""
        inputs = {"face": face, "audio": audio, "physio": physio}
        raw_w, used, missing, t = {}, [], [], {}
        for k, v in inputs.items():
            if v is None or v.get("score") is None or v.get("conf", 0) < self.min_conf:
                missing.append(k)
                t[k] = None
                continue
            self.hist[k].append(v["score"])
            raw_w[k] = BASE_W[k] * v["conf"] * self._temporal_agreement(k)
            t[k] = float(v["score"])
            used.append(k)
        if not used:
            return dict(epi=None, weights={}, used=[], missing=missing, t=[None, None, None], raw=None)
        total = sum(raw_w.values())
        weights = {k: raw_w[k] / total for k in used}
        fused = sum(weights[k] * t[k] for k in used)                 # in [0,1]
        # Wf applied as a centred, scaled linear map followed by the paper's sigmoid
        epi = float(sigmoid(SIGMOID_GAIN * (fused - 0.5)))
        lo, hi = sigmoid(-SIGMOID_GAIN * 0.5), sigmoid(SIGMOID_GAIN * 0.5)
        epi = float((epi - lo) / (hi - lo))                          # renormalise to exactly [0,1]
        self.ema_epi = epi if self.ema_epi is None else 0.6 * self.ema_epi + 0.4 * epi
        return dict(epi=float(np.clip(self.ema_epi, 0, 1)), raw=epi, weights=weights, used=used,
                    missing=missing, t=[t["face"], t["audio"], t["physio"]])

    @staticmethod
    def agreement_score(t_values):
        """Inter-modality agreement in [0,1] from available T values (1 - mean abs deviation)."""
        v = [x for x in t_values if x is not None]
        if len(v) < 2:
            return None
        return float(1.0 - np.mean(np.abs(np.array(v) - np.mean(v))) * 2)
