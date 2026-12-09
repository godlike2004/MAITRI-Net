"""One-time download of the pretrained models MAITRI uses. After this, the app runs fully offline.

    .venv\\Scripts\\python scripts\\download_models.py            # face models only (small, ~17 MB)
    .venv\\Scripts\\python scripts\\download_models.py --audio    # + wav2vec2 speech models (~1 GB)

Nothing here is trained by us; these are third-party pretrained weights (see README for licences).
"""
import argparse
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import os
MODELS = Path(os.getenv("MAITRI_MODELS_DIR", ROOT / "models"))
MODELS.mkdir(parents=True, exist_ok=True)

FILES = {
    # OpenCV Zoo YuNet face detector (MIT)
    "face_detection_yunet_2023mar.onnx":
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    # HSEmotion EfficientNet-B0, AffectNet-trained, 8 classes (Apache-2.0)
    "enet_b0_8_best_vgaf.onnx":
        "https://github.com/av-savchenko/face-emotion-recognition/raw/main/models/affectnet_emotions/onnx/enet_b0_8_best_vgaf.onnx",
}

HF_MODELS = {
    "wav2vec2_ser": "superb/wav2vec2-base-superb-er",
    "wav2vec2_dim": "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim",
}


def fetch(name, url):
    dst = MODELS / name
    if dst.exists() and dst.stat().st_size > 1000:
        print(f"[skip] {name} already present")
        return
    print(f"[get ] {name}")
    urllib.request.urlretrieve(url, dst)
    print(f"       {dst.stat().st_size/1e6:.1f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", action="store_true", help="also download speech-emotion models from Hugging Face")
    args = ap.parse_args()
    for n, u in FILES.items():
        try:
            fetch(n, u)
        except Exception as e:
            print(f"[fail] {n}: {e}", file=sys.stderr)
    if args.audio:
        from huggingface_hub import snapshot_download
        for local, repo in HF_MODELS.items():
            dst = MODELS / local
            if dst.exists() and any(dst.iterdir()):
                print(f"[skip] {local}")
                continue
            print(f"[get ] {repo}")
            try:
                # the audeering repo ships duplicate weight formats; keep safetensors only.
                # (the SUPERB-ER repo only has pytorch_model.bin, so do not filter it)
                ignore = ["*.bin", "*.h5", "*.msgpack", "*.onnx", "*.ot"] if local == "wav2vec2_dim" else None
                snapshot_download(repo_id=repo, local_dir=str(dst), ignore_patterns=ignore)
            except Exception as e:
                print(f"[fail] {repo}: {e}", file=sys.stderr)
    print("Done.")


if __name__ == "__main__":
    main()
