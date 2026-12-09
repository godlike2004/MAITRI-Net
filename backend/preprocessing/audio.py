"""Layer 2 (audio): noise reduction, energy/ZCR voice-activity detection,
segmentation and 40-dim MFCC extraction at 16 kHz."""
import numpy as np
import librosa

SR = 16000


def reduce_noise(y, sr=SR, frame=512):
    """Simple spectral gating: estimate the noise floor from the quietest frames."""
    if len(y) < frame * 4:
        return y
    S = librosa.stft(y, n_fft=frame, hop_length=frame // 2)
    mag, ph = np.abs(S), np.angle(S)
    energy = mag.mean(axis=0)
    k = max(2, int(0.1 * len(energy)))
    noise = mag[:, np.argsort(energy)[:k]].mean(axis=1, keepdims=True)
    gain = np.clip((mag - 1.5 * noise) / (mag + 1e-9), 0.1, 1.0)
    return librosa.istft(gain * mag * np.exp(1j * ph), hop_length=frame // 2, length=len(y))


def vad(y, sr=SR, frame_ms=30):
    """Energy + zero-crossing-rate VAD. Returns (frame mask, speech_ratio)."""
    n = int(sr * frame_ms / 1000)
    if len(y) < n:
        return np.zeros(0, bool), 0.0
    frames = y[: len(y) // n * n].reshape(-1, n)
    e = np.sqrt((frames ** 2).mean(axis=1))
    zcr = (np.abs(np.diff(np.sign(frames), axis=1)) > 0).mean(axis=1)
    thr = max(0.008, 0.5 * np.median(e) + 0.3 * np.percentile(e, 90))
    mask = (e > thr) & (zcr < 0.45)
    mask = np.convolve(mask.astype(float), np.ones(3) / 3, mode="same") > 0.5
    return mask, float(mask.mean())


def segment_speech(y, sr=SR, min_ms=300):
    """Return a list of speech segments (arrays) based on the VAD mask."""
    mask, _ = vad(y, sr)
    n = int(sr * 0.03)
    segs, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            if (i - start) * 30 >= min_ms:
                segs.append(y[start * n : i * n])
            start = None
    if start is not None and (len(mask) - start) * 30 >= min_ms:
        segs.append(y[start * n :])
    return segs


def mfcc40(y, sr=SR):
    """40-dim MFCC sequence, shape (T, 40)."""
    return librosa.feature.mfcc(y=y, sr=sr, n_mfcc=40, n_fft=400, hop_length=160).T


def pcm16_to_float(b):
    return np.frombuffer(b, dtype="<i2").astype(np.float32) / 32768.0
