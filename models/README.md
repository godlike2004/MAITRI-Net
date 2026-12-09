# Pretrained model files

Populated by `python scripts/download_models.py [--audio]`. These are third-party weights; MAITRI does not train or modify them.

| File / folder | Model | Source | Licence |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | YuNet face detector | OpenCV Zoo | MIT |
| `enet_b0_8_best_vgaf.onnx` | HSEmotion EfficientNet-B0 facial emotion (AffectNet) | github.com/av-savchenko/face-emotion-recognition | Apache-2.0 |
| `wav2vec2_ser/` | superb/wav2vec2-base-superb-er (IEMOCAP: neutral/happy/angry/sad) | Hugging Face | Apache-2.0 |
| `wav2vec2_dim/` | audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim (arousal/valence/dominance) | Hugging Face | CC-BY-NC-SA-4.0 (non-commercial, fine for academic use) |

To swap a model, replace the file and adjust the loader in `backend/models/<modality>/`.
