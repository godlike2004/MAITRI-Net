"""Layer 3 (visual encoder) - pretrained facial emotion recognition.

Uses the HSEmotion EfficientNet-B0 ONNX model (trained on AffectNet by its authors).
We do NOT train it. Output is mapped to the paper's seven classes:
Happy, Sad, Angry, Fear, Surprise, Disgust, Neutral (the model's 'Contempt' class is folded
into 'Disgust').
"""
import cv2
import numpy as np

from backend.config import EMOTIONS, MODELS_DIR

MODEL_PATH = MODELS_DIR / "enet_b0_8_best_vgaf.onnx"
# class order of enet_b0_8_best_vgaf
SRC_CLASSES = ["Angry", "Contempt", "Disgust", "Fear", "Happy", "Neutral", "Sad", "Surprise"]
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def _softmax(x):
    e = np.exp(x - x.max())
    return e / e.sum()


class FacialEmotionModel:
    name = "HSEmotion EfficientNet-B0 (AffectNet, pretrained)"

    def __init__(self):
        self.session = None
        self.error = None
        if not MODEL_PATH.exists():
            self.error = "Model file missing - run scripts/download_models.py"
            return
        try:
            import onnxruntime as ort
            self.session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
            self.input_name = self.session.get_inputs()[0].name
        except Exception as e:
            self.error = f"Could not load model: {e}"

    @property
    def available(self):
        return self.session is not None

    def status(self):
        return dict(name=self.name, available=self.available, pretrained=True, error=self.error)

    def predict(self, face_bgr_224):
        """face_bgr_224: 224x224 BGR crop. Returns (probs[7] dict, confidence, embedding or None)."""
        if not self.available:
            return None
        rgb = cv2.cvtColor(face_bgr_224, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        x = ((rgb - MEAN) / STD).transpose(2, 0, 1)[None].astype(np.float32)
        logits = self.session.run(None, {self.input_name: x})[0][0]
        p = _softmax(logits)
        src = dict(zip(SRC_CLASSES, p))
        probs = {
            "Happy": src["Happy"], "Sad": src["Sad"], "Angry": src["Angry"], "Fear": src["Fear"],
            "Surprise": src["Surprise"], "Disgust": src["Disgust"] + src["Contempt"], "Neutral": src["Neutral"],
        }
        arr = np.array([probs[e] for e in EMOTIONS], np.float64)
        arr /= arr.sum()
        return {e: float(v) for e, v in zip(EMOTIONS, arr)}, float(arr.max())
