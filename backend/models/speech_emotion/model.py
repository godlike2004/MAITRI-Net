"""Layer 3 (audio encoder) - pretrained speech emotion + vocal stress.

Two pretrained wav2vec2 models from Hugging Face (not trained by us):
  * superb/wav2vec2-base-superb-er  -> categorical emotion (neutral/happy/angry/sad)
  * audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim -> arousal / dominance / valence in [0,1]

Vocal stress index (T2) is a documented, hand-set mapping of the dimensional output:
    stress = 0.5*arousal + 0.3*(1 - valence) + 0.2*(1 - dominance)
This is a heuristic prototype mapping, NOT a clinically validated stress measure.
The 40-d MFCC pipeline (preprocessing/audio.py) is still used for VAD/segmentation features
and the speech-rate/energy cues shown on the dashboard.
"""
import numpy as np

from backend.config import MODELS_DIR

SER_DIR = MODELS_DIR / "wav2vec2_ser"
DIM_DIR = MODELS_DIR / "wav2vec2_dim"


def stress_from_avd(arousal, valence, dominance):
    s = 0.5 * arousal + 0.3 * (1 - valence) + 0.2 * (1 - dominance)
    return float(np.clip(s, 0.0, 1.0))


class SpeechEmotionModel:
    name = "wav2vec2 SER (SUPERB-ER) + audeering A/V/D (pretrained)"

    def __init__(self):
        self.ser = self.dim = None
        self.error = None
        self._load()

    def _load(self):
        try:
            import torch
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
            self.torch = torch
            torch.set_num_threads(max(1, torch.get_num_threads() // 2))
            if SER_DIR.exists() and any(SER_DIR.iterdir()):
                self.ser_fe = AutoFeatureExtractor.from_pretrained(str(SER_DIR))
                self.ser = AutoModelForAudioClassification.from_pretrained(str(SER_DIR)).eval()
            if DIM_DIR.exists() and any(DIM_DIR.iterdir()):
                self.dim = _load_dim_model(DIM_DIR, torch)
            if self.ser is None and self.dim is None:
                self.error = "Speech models missing - run scripts/download_models.py --audio"
        except Exception as e:
            self.error = f"Could not load speech models: {e}"

    @property
    def available(self):
        return self.ser is not None or self.dim is not None

    def status(self):
        return dict(name=self.name, available=self.available, pretrained=True, error=self.error,
                    categorical=self.ser is not None, dimensional=self.dim is not None)

    def predict(self, y, sr=16000):
        """y: float32 mono waveform at 16 kHz (speech only, 1-8 s).
        Returns dict(emotion_probs, stress, arousal, valence, dominance, confidence)."""
        if not self.available or len(y) < sr // 2:
            return None
        torch = self.torch
        out = dict(emotion_probs=None, stress=None, arousal=None, valence=None, dominance=None, confidence=0.0)
        y = np.asarray(y, np.float32)
        y = (y - y.mean()) / (y.std() + 1e-7)
        with torch.no_grad():
            if self.ser is not None:
                inp = self.ser_fe(y, sampling_rate=sr, return_tensors="pt")
                p = torch.softmax(self.ser(**inp).logits[0], -1).numpy()
                labels = [self.ser.config.id2label[i] for i in range(len(p))]
                out["emotion_probs"] = {l: float(v) for l, v in zip(labels, p)}
                out["confidence"] = float(p.max())
            if self.dim is not None:
                a, d, v = self.dim(torch.from_numpy(y)[None])  # model order: arousal, dominance, valence
                a, d, v = float(a), float(d), float(v)
                out.update(arousal=a, dominance=d, valence=v, stress=stress_from_avd(a, v, d))
                out["confidence"] = max(out["confidence"], 0.6)
        if out["stress"] is None and out["emotion_probs"]:
            # categorical-only fallback: angry/sad raise stress, happy/neutral lower it
            ep = {k.lower(): v for k, v in out["emotion_probs"].items()}
            out["stress"] = float(np.clip(
                0.8 * (ep.get("ang", 0) + ep.get("angry", 0)) + 0.6 * (ep.get("sad", 0)) +
                0.15 * (ep.get("neu", 0) + ep.get("neutral", 0)) + 0.1 * (ep.get("hap", 0) + ep.get("happy", 0)), 0, 1))
        return out


def _load_dim_model(path, torch):
    """audeering model needs a custom regression head (published on its model card)."""
    import torch.nn as nn
    from transformers import Wav2Vec2Processor
    from transformers.models.wav2vec2.modeling_wav2vec2 import Wav2Vec2Model, Wav2Vec2PreTrainedModel

    class RegressionHead(nn.Module):
        def __init__(self, config):
            super().__init__()
            self.dense = nn.Linear(config.hidden_size, config.hidden_size)
            self.dropout = nn.Dropout(config.final_dropout)
            self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

        def forward(self, x):
            x = self.dropout(x)
            x = torch.tanh(self.dense(x))
            x = self.dropout(x)
            return self.out_proj(x)

    class EmotionModel(Wav2Vec2PreTrainedModel):
        def __init__(self, config):
            super().__init__(config)
            self.config = config
            self.wav2vec2 = Wav2Vec2Model(config)
            self.classifier = RegressionHead(config)
            self.post_init()

        def forward(self, x):
            h = self.wav2vec2(x)[0].mean(dim=1)
            return self.classifier(h)

    model = EmotionModel.from_pretrained(str(path)).eval()

    def run(x):
        logits = model(x)[0]
        return logits[0], logits[1], logits[2]

    return run
