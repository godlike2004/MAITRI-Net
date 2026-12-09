"""ModelHub: heavy pretrained models are loaded ONCE per process and shared by every user's pipeline.
Per-user state (buffers, Kalman tracker, fusion history, alerts) lives in MaitriPipeline."""
import threading

from backend.conversation.engine import ConversationEngine
from backend.models.facial_emotion.model import FacialEmotionModel
from backend.models.speech_emotion.model import SpeechEmotionModel


class ModelHub:
    def __init__(self):
        self.face_model = FacialEmotionModel()     # ONNX session; onnxruntime run() is thread-safe
        self.speech_model = None                   # lazy: ~1.5 GB of weights
        self.speech_loading = False
        self.chat = ConversationEngine()           # holds only Ollama availability state
        self._speech_gate = threading.Semaphore(1)  # one wav2vec2 inference at a time (CPU bound)
        self._load_lock = threading.Lock()

    def ensure_speech(self):
        with self._load_lock:
            if self.speech_model or self.speech_loading:
                return
            self.speech_loading = True

        def load():
            try:
                self.speech_model = SpeechEmotionModel()
            finally:
                self.speech_loading = False
        threading.Thread(target=load, daemon=True).start()

    def predict_speech(self, y):
        with self._speech_gate:
            return self.speech_model.predict(y)

    def status(self):
        sp = (self.speech_model.status() if self.speech_model else
              dict(name="wav2vec2 (pretrained)", available=None,
                   error="loading..." if self.speech_loading else "not loaded yet"))
        return dict(face=self.face_model.status(), speech=sp)
