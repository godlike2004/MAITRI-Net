# How MAITRI-Net works (plain language)

## 1. Getting the signals
The browser asks for the webcam and microphone and sends them over **one WebSocket** to the local server:
video as JPEG frames (about 25 fps, 480x360) and audio as 16 kHz mono PCM. Each user has a **private pipeline**. Timestamps come from the server clock, so the browser cannot skew them.

## 2. Three signals
| Signal | How it is obtained |
|---|---|
| **Face emotion (T1)** | YuNet finds the face, a Kalman filter keeps the box steady, CLAHE evens out lighting, the crop (224x224) goes to EfficientNet-B0 (HSEmotion, ONNX) about 5 times a second. Probabilities are smoothed with an exponential moving average. |
| **Voice stress (T2)** | Every 4 s an 8 s audio window is cleaned (spectral gating), silence is removed by voice-activity detection, and wav2vec2 gives emotion plus arousal / valence / dominance. Stress = 0.5 x arousal + 0.3 x (1 - valence) + 0.2 x (1 - dominance). |
| **Pulse (T3)** | Average skin colour (R, G, B) is tracked for 8 s. The **POS** algorithm turns it into a pulse signal, a 0.7 to 4 Hz band-pass filter and a Welch spectrum find the heart rate, and a signal-quality score says how much to trust it. HRV (RMSSD, SDNN) is shown only when quality is at least 0.45. |

## 3. Fusion into the EPI
Each signal has a base weight (face 0.40, voice 0.35, physiology 0.25). The weight is scaled by that signal's **confidence** and by how much it **agrees** with the others. Signals below confidence 0.30 are dropped and the rest are renormalised. A sigmoid (gain 6) and a moving average give the **EPI from 0 (stress) to 1 (relaxed)**. If nothing is usable the EPI is empty instead of guessed.

## 4. Policy and alerts
- Above 0.70: relaxed. 0.40 to 0.70: moderate. Below 0.40: stress.
- **Self-assist** after 6 s below 0.40, **critical** after 12 s below 0.25, with a 60 s cooldown so alerts do not spam.
- Critical alerts must be acknowledged and are sent to Ground Control.

## 5. Support and display
The companion (local Ollama LLM, or a rule-based engine) offers breathing and grounding exercises. The React dashboard shows the live EPI, emotions, pulse and alerts; Ground Control sees crew status and reports. Only **derived values** are stored; raw video and audio are not.

## What is not claimed
All models are pretrained or training-free, the fusion weights are hand-set, and accuracy on real people has **not** been evaluated. Demo data is simulated. See the README table for the full list.
