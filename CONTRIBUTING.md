# Contributing to MAITRI-Net

Thanks for your interest! This is a personal research prototype, but ideas and pull requests are welcome.

## Getting started
1. Fork the repo and clone it.
2. Follow the **Installation** section of the [README](README.md) (`scripts/setup.ps1`, or `pip install -r requirements.txt` plus `npm install` in `frontend/`).
3. Run the tests before you change anything: `python -m pytest tests -q`.

## Good places to help
- Evaluating the pretrained models on public datasets (`training/evaluate.py`, see `datasets/README.md`)
- Learning the fusion weights from data
- Better rPPG robustness (motion, lighting)
- More languages and safer companion responses
- Docs and tests

## Guidelines
- Keep the project honest: label anything simulated, and never claim accuracy that was not measured.
- Add or update tests for behaviour changes.
- Do not commit secrets, `.env`, databases or model weights (`data/` and `models/` are git-ignored).
- Keep pull requests small and describe what changed and why.

## Reporting problems
Open an issue with what you did, what you expected, what happened, and your OS and Python/Node versions.

MAITRI-Net is **not a medical device**. Please do not present it as one.
