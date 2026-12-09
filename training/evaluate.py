"""Evaluate the PRETRAINED models on datasets you place in datasets/ (nothing is trained or downloaded).

Results are written to reports/evaluation/<task>.json and appear on the dashboard under
"Prototype Evaluation Metrics". Numbers are only ever produced by running this script on real data.

    python training/evaluate.py fer  --root datasets/facial/fer2013      # <root>/test/<emotion>/*.png
    python training/evaluate.py ser  --root datasets/audio/ravdess        # Actor_XX/*.wav (RAVDESS)
    python training/evaluate.py rppg --root datasets/physiological/ubfc   # UBFC-rPPG DATASET_2: subjectN/{vid.avi,ground_truth.txt}
    add --limit N to evaluate a subset quickly.
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import EMOTIONS, REPORTS_DIR  # noqa: E402

OUT = REPORTS_DIR / "evaluation"
OUT.mkdir(parents=True, exist_ok=True)
IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp"}


def save(name, result):
    result.update(task=name, evaluated_at=datetime.now().isoformat(timespec="seconds"))
    (OUT / f"{name}.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


def confusion(y_true, y_pred, labels):
    idx = {l: i for i, l in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)), int)
    for t, p in zip(y_true, y_pred):
        m[idx[t], idx[p]] += 1
    return m


def classification_summary(y_true, y_pred, labels):
    from sklearn.metrics import precision_recall_fscore_support
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    acc = float(np.mean(np.array(y_true) == np.array(y_pred)))
    return dict(
        accuracy=round(acc, 4), macro_f1=round(float(f.mean()), 4), n=len(y_true),
        per_class={l: dict(precision=round(float(p[i]), 3), recall=round(float(r[i]), 3), f1=round(float(f[i]), 3),
                           support=int(s[i])) for i, l in enumerate(labels)},
        confusion_matrix=dict(labels=labels, matrix=confusion(y_true, y_pred, labels).tolist()))


# ----------------------------------------------------------------------------- FER
def eval_fer(root, limit):
    from backend.models.facial_emotion.model import FacialEmotionModel
    model = FacialEmotionModel()
    if not model.available:
        sys.exit(f"Facial model unavailable: {model.error}")
    split = Path(root) / "test"
    split = split if split.exists() else Path(root)
    name_map = {"happy": "Happy", "sad": "Sad", "angry": "Angry", "fear": "Fear", "surprise": "Surprise",
                "disgust": "Disgust", "neutral": "Neutral"}
    files = [(p, name_map[p.parent.name.lower()]) for p in sorted(split.rglob("*"))
             if p.suffix.lower() in IMG_EXT and p.parent.name.lower() in name_map]
    if not files:
        sys.exit(f"No images found. Expected {split}/<emotion>/*.png (FER-2013 folder layout).")
    if limit:
        rng = np.random.default_rng(0)
        files = [files[i] for i in rng.permutation(len(files))[:limit]]
    yt, yp, t0 = [], [], time.time()
    for path, label in files:
        img = cv2.imread(str(path))
        if img is None:
            continue
        probs, _ = model.predict(cv2.resize(img, (224, 224)))
        yt.append(label)
        yp.append(max(probs, key=probs.get))
    res = classification_summary(yt, yp, EMOTIONS)
    res.update(dataset="FER-2013 (user-provided)", model=model.name, sec_per_image=round((time.time() - t0) / len(yt), 4),
               note="Pretrained model, no fine-tuning. FER-2013 images are 48x48 and noisy; face crops are not re-detected.")
    save("fer", res)


# ----------------------------------------------------------------------------- SER
RAVDESS = {"01": "neu", "02": "neu", "03": "hap", "04": "sad", "05": "ang"}   # SUPERB-ER classes only


def eval_ser(root, limit):
    import librosa
    from backend.models.speech_emotion.model import SpeechEmotionModel
    model = SpeechEmotionModel()
    if model.ser is None:
        sys.exit(f"Speech model unavailable: {model.error}")
    files = []
    for p in sorted(Path(root).rglob("*.wav")):
        parts = p.stem.split("-")
        if len(parts) == 7 and parts[2] in RAVDESS:
            files.append((p, RAVDESS[parts[2]]))
    if not files:
        sys.exit("No RAVDESS wav files found (expected Actor_XX/03-01-05-01-01-01-01.wav naming).")
    if limit:
        rng = np.random.default_rng(0)
        files = [files[i] for i in rng.permutation(len(files))[:limit]]
    yt, yp = [], []
    for path, label in files:
        y, _ = librosa.load(path, sr=16000)
        out = model.predict(y)
        if out and out["emotion_probs"]:
            ep = out["emotion_probs"]
            yt.append(label)
            yp.append(max(ep, key=ep.get))
    labels = ["neu", "hap", "ang", "sad"]
    res = classification_summary(yt, yp, labels)
    res.update(dataset="RAVDESS (user-provided), mapped to SUPERB-ER 4 classes", model=model.name,
               note="calm->neutral. fear/disgust/surprise clips excluded (not in the pretrained model's label set). "
                    "Vocal-stress index (T2) has no ground-truth labels and is NOT evaluated.")
    save("ser", res)


# ---------------------------------------------------------------------------- rPPG
def eval_rppg(root, limit):
    from backend.models.physiological import estimator
    from backend.preprocessing import visual as vprep
    tracker = vprep.FaceTracker()
    subs = sorted(p for p in Path(root).iterdir() if (p / "vid.avi").exists() and (p / "ground_truth.txt").exists())
    if not subs:
        sys.exit("No UBFC-rPPG subjects found (expected <root>/subjectN/vid.avi + ground_truth.txt).")
    if limit:
        subs = subs[:limit]
    errs, per = [], {}
    for s in subs:
        gt = np.loadtxt(s / "ground_truth.txt")            # rows: PPG, HR, time
        gt_hr, gt_t = gt[1], gt[2]
        cap = cv2.VideoCapture(str(s / "vid.avi"))
        ts, rgb, tracker = [], [], vprep.FaceTracker()
        i = 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            det = tracker.detect(frame)
            if det and det["box"] and not det.get("tracked_only"):
                m, n = vprep.skin_roi_means(frame, det["box"])
                if m is not None:
                    ts.append(i / fps); rgb.append(m)
            i += 1
        ts, rgb = np.array(ts), np.array(rgb)
        s_err = []
        for start in np.arange(0, ts[-1] - 10, 5.0):       # 10-s windows, 5-s hop
            sel = (ts >= start) & (ts < start + 10)
            if sel.sum() < 100:
                continue
            r = estimator.estimate(ts[sel], rgb[sel])
            if r["hr"] is None:
                continue
            ref = float(np.mean(gt_hr[(gt_t >= start) & (gt_t < start + 10)]))
            s_err.append(abs(r["hr"] - ref))
        if s_err:
            per[s.name] = round(float(np.mean(s_err)), 2)
            errs += s_err
    if not errs:
        sys.exit("No valid windows evaluated (signal quality too low or face not found).")
    save("rppg", dict(dataset="UBFC-rPPG (user-provided)", model="POS rPPG, training-free", windows=len(errs),
                      hr_mae_bpm=round(float(np.mean(errs)), 2), hr_rmse_bpm=round(float(np.sqrt(np.mean(np.square(errs)))), 2),
                      within_5bpm=round(float(np.mean(np.array(errs) < 5)), 3), per_subject_mae=per,
                      note="HR only. Windows rejected for low signal quality are not counted, which flatters the MAE; "
                           "HRV (RMSSD) is not evaluated against ground truth."))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=["fer", "ser", "rppg"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    if not Path(a.root).exists():
        sys.exit(f"Dataset folder not found: {a.root}\nSee datasets/README.md for where to place each dataset.")
    {"fer": eval_fer, "ser": eval_ser, "rppg": eval_rppg}[a.task](a.root, a.limit)


if __name__ == "__main__":
    main()
