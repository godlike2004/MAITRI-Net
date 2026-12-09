"""Documented multi-task loss from the paper:  L = sum_i alpha_i * L_i  +  beta * L_distill

Provided as a reference implementation for future work. MAITRI does NOT train any model
(pretrained encoders only), so this module is not used at inference time.
"""
import numpy as np


def cross_entropy(probs, label_idx):
    return float(-np.log(max(probs[label_idx], 1e-9)))


def mse(pred, target):
    return float((pred - target) ** 2)


def distill_loss(feat_a, feat_b):
    """Feature-consistency term: 1 - cosine similarity between modality embeddings."""
    a, b = np.asarray(feat_a, float), np.asarray(feat_b, float)
    return float(1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def total_loss(task_losses, alphas, l_distill, beta=0.1):
    return float(sum(a * l for a, l in zip(alphas, task_losses)) + beta * l_distill)
