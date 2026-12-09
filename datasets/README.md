# Datasets

MAITRI uses **pretrained** models and never trains. Datasets are only needed to *evaluate* those models
(`training/evaluate.py`). Nothing is downloaded automatically; these datasets are licensed or restricted,
so obtain them yourself from the official sources and respect their terms.

| Task | Dataset | Place at | Evaluate |
|---|---|---|---|
| Facial emotion | FER-2013 (Kaggle) | `datasets/facial/fer2013/test/<emotion>/*.png` | `python training/evaluate.py fer --root datasets/facial/fer2013` |
| Facial emotion | AffectNet (request-only) | `datasets/facial/affectnet/` (same folder layout as above) | `... fer --root datasets/facial/affectnet` |
| Speech emotion | RAVDESS | `datasets/audio/ravdess/Actor_XX/*.wav` | `python training/evaluate.py ser --root datasets/audio/ravdess` |
| Speech emotion | CREMA-D | `datasets/audio/cremad/` (not wired into evaluate.py yet) | - |
| HR / rPPG | UBFC-rPPG (DATASET_2) | `datasets/physiological/ubfc/subjectN/{vid.avi,ground_truth.txt}` | `python training/evaluate.py rppg --root datasets/physiological/ubfc` |
| Isolation scenarios | Simulated Isolation Dataset (SID) | `datasets/simulated/` | Not available to this project; use **Demo mode** in the dashboard |

Results are written to `reports/evaluation/*.json` and shown on the dashboard (Data & Reports tab) under
"Prototype Evaluation Metrics". Until you run an evaluation, that section says **Not yet evaluated**.
