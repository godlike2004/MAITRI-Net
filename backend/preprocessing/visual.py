"""Layer 2 (visual): face detection (YuNet), Kalman-smoothed ROI tracking,
lighting normalisation (CLAHE), and skin-ROI extraction for rPPG."""
import cv2
import numpy as np

from backend.config import MODELS_DIR

YUNET_PATH = MODELS_DIR / "face_detection_yunet_2023mar.onnx"


class KalmanBox:
    """Constant-velocity Kalman filter over (cx, cy, w, h) to stabilise the face ROI."""

    def __init__(self):
        kf = cv2.KalmanFilter(8, 4)
        kf.transitionMatrix = np.eye(8, dtype=np.float32)
        for i in range(4):
            kf.transitionMatrix[i, i + 4] = 1.0
        kf.measurementMatrix = np.eye(4, 8, dtype=np.float32)
        kf.processNoiseCov = np.eye(8, dtype=np.float32) * 1e-2
        kf.measurementNoiseCov = np.eye(4, dtype=np.float32) * 1e-1
        self.kf, self.init = kf, False

    def update(self, box):
        x, y, w, h = box
        m = np.array([[x + w / 2], [y + h / 2], [w], [h]], np.float32)
        if not self.init:
            self.kf.statePost = np.vstack([m, np.zeros((4, 1), np.float32)])
            self.init = True
        self.kf.predict()
        s = self.kf.correct(m)
        cx, cy, w, h = s[:4, 0]
        return int(cx - w / 2), int(cy - h / 2), int(w), int(h)

    def predict_only(self):
        if not self.init:
            return None
        s = self.kf.predict()
        cx, cy, w, h = s[:4, 0]
        return int(cx - w / 2), int(cy - h / 2), int(w), int(h)


class FaceTracker:
    def __init__(self):
        self.detector = None
        self.error = None
        self.kalman = KalmanBox()
        self.miss = 0
        self.stability = 0.0
        if YUNET_PATH.exists():
            try:
                self.detector = cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (320, 320), 0.7, 0.3, 5000)
            except Exception as e:  # pragma: no cover
                self.error = f"YuNet load failed: {e}"
        else:
            self.error = "YuNet model missing (run scripts/download_models.py); using Haar fallback"
        self.haar = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    @property
    def available(self):
        return self.detector is not None or not self.haar.empty()

    def detect(self, bgr):
        """Return dict(box=(x,y,w,h), landmarks=5x2 or None, score) or None."""
        h, w = bgr.shape[:2]
        det = None
        if self.detector is not None:
            self.detector.setInputSize((w, h))
            _, faces = self.detector.detect(bgr)
            if faces is not None and len(faces):
                f = max(faces, key=lambda r: r[2] * r[3])
                det = dict(box=tuple(int(v) for v in f[:4]), landmarks=f[4:14].reshape(5, 2), score=float(f[14]))
        elif not self.haar.empty():
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            fs = self.haar.detectMultiScale(gray, 1.2, 5, minSize=(60, 60))
            if len(fs):
                f = max(fs, key=lambda r: r[2] * r[3])
                det = dict(box=tuple(int(v) for v in f), landmarks=None, score=0.6)
        if det is None:
            self.miss += 1
            self.stability = max(0.0, self.stability - 0.2)
            pred = self.kalman.predict_only() if self.miss <= 5 else None
            return dict(box=pred, landmarks=None, score=0.0, tracked_only=True) if pred else None
        self.miss = 0
        self.stability = min(1.0, self.stability + 0.1)
        det["box"] = self.kalman.update(det["box"])
        det["tracked_only"] = False
        return det


def normalize_lighting(bgr):
    """CLAHE on the L channel (lighting normalisation)."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)


def crop_face(bgr, box, size=224, margin=0.15):
    x, y, w, h = box
    H, W = bgr.shape[:2]
    mx, my = int(w * margin), int(h * margin)
    x0, y0 = max(0, x - mx), max(0, y - my)
    x1, y1 = min(W, x + w + mx), min(H, y + h + my)
    if x1 <= x0 or y1 <= y0:
        return None
    return cv2.resize(bgr[y0:y1, x0:x1], (size, size))


def skin_roi_means(bgr, box):
    """Mean RGB of forehead + both cheeks (rPPG skin regions). Returns (rgb[3], n_pixels)."""
    x, y, w, h = box
    H, W = bgr.shape[:2]
    rois = [
        (x + 0.25 * w, y + 0.05 * h, 0.50 * w, 0.18 * h),   # forehead
        (x + 0.12 * w, y + 0.50 * h, 0.22 * w, 0.20 * h),   # left cheek
        (x + 0.66 * w, y + 0.50 * h, 0.22 * w, 0.20 * h),   # right cheek
    ]
    px = []
    for rx, ry, rw, rh in rois:
        x0, y0 = int(max(0, rx)), int(max(0, ry))
        x1, y1 = int(min(W, rx + rw)), int(min(H, ry + rh))
        if x1 > x0 and y1 > y0:
            px.append(bgr[y0:y1, x0:x1].reshape(-1, 3))
    if not px:
        return None, 0
    allpx = np.concatenate(px).astype(np.float64)
    return allpx.mean(axis=0)[::-1], len(allpx)  # BGR -> RGB
