import numpy as np

from backend.models.physiological import estimator
from backend.preprocessing import audio as aprep
from backend.preprocessing import visual as vprep

SR = 16000


def tone(sec, f=220, amp=0.3):
    t = np.arange(int(sec * SR)) / SR
    return (amp * np.sin(2 * np.pi * f * t) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)


def test_mfcc_is_40_dim():
    m = aprep.mfcc40(tone(2))
    assert m.ndim == 2 and m.shape[1] == 40 and m.shape[0] > 100


def test_vad_silence_vs_voiced():
    silence = (np.random.default_rng(0).normal(0, 0.001, SR * 2)).astype(np.float32)
    _, r_sil = aprep.vad(silence)
    _, r_voice = aprep.vad(np.concatenate([silence, tone(2), silence]))
    assert r_sil < 0.1
    assert 0.2 < r_voice < 0.7


def test_segmentation_finds_speech():
    sil = np.zeros(SR, np.float32) + 1e-4
    segs = aprep.segment_speech(np.concatenate([sil, tone(1.5), sil]))
    assert len(segs) >= 1 and max(len(s) for s in segs) > SR


def test_noise_reduction_preserves_length():
    y = tone(2) + np.random.default_rng(1).normal(0, 0.02, SR * 2).astype(np.float32)
    assert len(aprep.reduce_noise(y)) == len(y)


def synthetic_rgb(bpm=72, seconds=20, fs=30, noise=0.15, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * fs)) / fs
    pulse = np.sin(2 * np.pi * (bpm / 60) * t)
    base = np.array([150.0, 115.0, 100.0])
    rgb = base[None] * (1 + np.stack([0.002 * pulse, 0.006 * pulse, 0.003 * pulse], 1))
    rgb += rng.normal(0, noise, rgb.shape)
    return t + 1000.0, rgb


def test_rppg_recovers_heart_rate():
    ts, rgb = synthetic_rgb(72)
    r = estimator.estimate(ts, rgb)
    assert r["source"] == "estimated"
    assert abs(r["hr"] - 72) < 3.0
    assert r["quality"] > 0.25


def test_rppg_unavailable_on_noise():
    rng = np.random.default_rng(3)
    t = np.arange(600) / 30 + 5.0
    rgb = rng.normal(120, 4, (600, 3))
    r = estimator.estimate(t, rgb)
    assert r["hr"] is None or r["quality"] < 0.5


def test_rppg_needs_enough_signal():
    ts, rgb = synthetic_rgb(72, seconds=2)
    assert estimator.estimate(ts, rgb)["source"] == "unavailable"


def test_kalman_box_smooths():
    k = vprep.KalmanBox()
    outs = [k.update((100 + (3 if i % 2 else -3), 100, 80, 80)) for i in range(20)]
    xs = [o[0] for o in outs[-6:]]
    assert max(xs) - min(xs) < 6


def test_lighting_normalisation_shape():
    img = np.random.default_rng(0).integers(0, 255, (120, 160, 3), dtype=np.uint8)
    assert vprep.normalize_lighting(img).shape == img.shape
