"""Layer 3 (physiological encoder) - training-free rPPG heart-rate / HRV estimation.

No learned weights are used: POS pulse extraction (preprocessing/physio.py), Welch spectrum
for HR, peak detection for inter-beat intervals (RMSSD / SDNN). Respiration is reported only
when a clean low-frequency peak exists.

Webcam-rPPG HRV is notoriously noisy; values are labelled "estimated" and HRV is only
reported when signal quality is sufficient. This prototype is not a medical device.
"""
import numpy as np
from scipy.signal import find_peaks, welch

from backend.preprocessing import physio


def estimate(ts, rgb):
    """ts: timestamps (s), rgb: (N,3) mean skin colour per frame.
    Returns dict(hr, hrv_rmssd, sdnn, resp_rate, quality, snr, source, reason, pulse)."""
    res = dict(hr=None, hrv_rmssd=None, sdnn=None, resp_rate=None, quality=0.0, snr=0.0,
               source="unavailable", reason="", pulse=None)
    prep = physio.prepare_pulse(ts, rgb)
    if prep is None:
        res["reason"] = "collecting signal (need >= 5 s of face video)"
        return res
    pulse, fs, art = prep
    res["pulse"] = pulse

    f, pxx = welch(pulse, fs=fs, nperseg=min(len(pulse), int(fs * 8)), nfft=4096)
    band = (f >= physio.LOW_HZ) & (f <= physio.HIGH_HZ)
    if not band.any() or pxx[band].sum() <= 0:
        res["reason"] = "no spectral energy"
        return res
    fb, pb = f[band], pxx[band]
    peak = fb[np.argmax(pb)]
    # SNR: power within +-0.15 Hz of the peak (and its 2nd harmonic) vs the rest of the band
    sig = pb[(np.abs(fb - peak) < 0.15) | (np.abs(fb - 2 * peak) < 0.15)].sum()
    snr = float(sig / max(pb.sum() - sig, 1e-12))
    quality = float(np.clip(snr / 2.0, 0, 1) * (1 - min(art * 1.5, 0.9)))
    res.update(snr=snr, quality=quality, hr=float(peak * 60.0))

    if quality < 0.25:
        res["source"] = "unavailable"
        res["reason"] = "low signal quality (hold still, improve lighting)"
        res["hr"] = None
        return res
    res["source"] = "estimated"

    # Inter-beat intervals from peaks (HRV) - only when quality is decent
    if quality >= 0.45:
        min_dist = int(fs * 60.0 / min(res["hr"] * 1.4, 220))
        pk, _ = find_peaks(pulse, distance=max(min_dist, 1), prominence=0.3 * np.std(pulse))
        if len(pk) >= 6:
            ibi = np.diff(pk) / fs * 1000.0
            ibi = ibi[(ibi > 300) & (ibi < 1500)]
            med = np.median(ibi) if len(ibi) else 0
            ibi = ibi[np.abs(ibi - med) < 0.3 * med] if med else ibi
            if len(ibi) >= 5:
                res["hrv_rmssd"] = float(np.sqrt(np.mean(np.diff(ibi) ** 2)))
                res["sdnn"] = float(np.std(ibi))
    # Respiration: slow modulation 0.1-0.5 Hz of the raw (pre-bandpass) signal is not retained,
    # so we only report it if the envelope shows a clear peak.
    env = np.abs(pulse)
    if len(env) > fs * 15:
        fr, pr = welch(env - env.mean(), fs=fs, nperseg=int(fs * 15), nfft=2048)
        rb = (fr >= 0.1) & (fr <= 0.5)
        if rb.any() and pr[rb].max() > 4 * np.median(pr[rb]):
            res["resp_rate"] = float(fr[rb][np.argmax(pr[rb])] * 60.0)
    return res


def physio_stress_score(hr, hrv):
    """Map HR/HRV to a 0-1 'physiological arousal' score (hand-set heuristic, not validated).
    Resting-baseline assumptions: HR 70, RMSSD 40 ms."""
    if hr is None:
        return None
    s = np.clip((hr - 65.0) / 50.0, 0, 1)
    if hrv is not None:
        s = 0.6 * s + 0.4 * np.clip(1 - hrv / 60.0, 0, 1)
    return float(s)
