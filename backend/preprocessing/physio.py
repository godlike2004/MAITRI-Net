"""Layer 2 (physiological): rPPG signal preparation. Training-free POS algorithm
(Wang et al., 2017) with detrending, 0.7-4 Hz Butterworth bandpass and
motion-artifact rejection."""
import numpy as np
from scipy.signal import butter, filtfilt, detrend

LOW_HZ, HIGH_HZ = 0.7, 4.0   # 42-240 BPM


def bandpass(x, fs, lo=LOW_HZ, hi=HIGH_HZ, order=3):
    nyq = fs / 2
    b, a = butter(order, [lo / nyq, min(hi, nyq * 0.95) / nyq], btype="band")
    return filtfilt(b, a, x, padlen=min(len(x) - 1, 3 * max(len(a), len(b))))


def resample_uniform(ts, rgb, fs=30.0):
    ts = np.asarray(ts, float)
    rgb = np.asarray(rgb, float)
    t_new = np.arange(ts[0], ts[-1], 1.0 / fs)
    out = np.stack([np.interp(t_new, ts, rgb[:, c]) for c in range(3)], axis=1)
    return t_new, out


def pos_signal(rgb, fs, win_s=1.6):
    """POS pulse extraction over sliding windows. rgb: (N,3). Returns pulse (N,)."""
    N = len(rgb)
    L = int(win_s * fs)
    H = np.zeros(N)
    P = np.array([[0, 1, -1], [-2, 1, 1]], float)
    for n in range(L, N + 1):
        seg = rgb[n - L : n]
        Cn = seg / (seg.mean(axis=0) + 1e-9)
        S = P @ Cn.T
        h = S[0] + (S[0].std() / (S[1].std() + 1e-9)) * S[1]
        H[n - L : n] += h - h.mean()
    return H


def motion_artifact_ratio(rgb, fs):
    """Fraction of 1-s blocks whose mean intensity jumps (motion / lighting change)."""
    inten = rgb.mean(axis=1)
    blk = int(fs)
    if len(inten) < 2 * blk:
        return 0.0
    means = np.array([inten[i : i + blk].mean() for i in range(0, len(inten) - blk, blk)])
    d = np.abs(np.diff(means)) / (means[:-1] + 1e-9)
    return float((d > 0.04).mean())


def prepare_pulse(ts, rgb, fs_target=30.0):
    """Full preprocessing: resample -> POS -> detrend -> bandpass.
    Returns (pulse, fs, artifact_ratio) or None if the signal is too short."""
    if len(ts) < 3 or (ts[-1] - ts[0]) < 4.0:
        return None
    _, rgb_u = resample_uniform(ts, rgb, fs_target)
    if len(rgb_u) < int(4 * fs_target):
        return None
    art = motion_artifact_ratio(rgb_u, fs_target)
    pulse = pos_signal(rgb_u, fs_target)
    pulse = bandpass(detrend(pulse), fs_target)
    return pulse, fs_target, art
