"""Split-conformal prediction sets for the CCRI acceptance decision.

A probability alone is not a measurement. This module turns the fitted score
into a set that contains the true label with a finite-sample guarantee, so the
instrument can say "accept", "reject" or "I cannot tell" instead of always
producing a number.

Guarantee: if calibration and deployment questions are exchangeable, then
``P(label in set) >= 1 - alpha`` on average, for any alpha in (0, 1).

The calibration split is made over *questions*, never over answers, because nine
answers to one question are not independent.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np

DEFAULT_ALPHA = 0.10


def quantile(scores: Sequence[float], alpha: float = DEFAULT_ALPHA) -> float:
    """Split-conformal threshold with the finite-sample correction."""
    ordered = np.sort(np.asarray(scores, dtype=float))
    n = len(ordered)
    if n == 0:
        raise ValueError("calibration scores are empty")
    rank = math.ceil((n + 1) * (1 - alpha))
    if rank > n:
        return 1.0
    return float(ordered[rank - 1])


def nonconformity(probability: float, label: int) -> float:
    """1 minus the probability the model assigns to the observed label."""
    return 1.0 - (probability if label == 1 else 1.0 - probability)


def prediction_set(probability: float, threshold: float) -> list[int]:
    """Labels whose nonconformity does not exceed the calibrated threshold."""
    chosen = []
    if 1.0 - probability <= threshold:
        chosen.append(1)
    if probability <= threshold:
        chosen.append(0)
    return chosen


def cross_conformal_scores(
    fit_predict,
    rows: Sequence[dict],
    groups: Sequence[str],
    label_key: str = "acceptable",
    folds: int = 5,
    seed: int = 0,
) -> np.ndarray:
    """Out-of-fold nonconformity scores over question groups.

    ``fit_predict(train_rows, test_rows) -> probabilities`` is supplied by the
    caller so this module stays independent of the model family.
    """
    rows = list(rows)
    groups = np.asarray(groups)
    unique = np.unique(groups)
    rng = np.random.default_rng(seed)
    order = rng.permutation(unique)
    chunks = np.array_split(order, min(folds, len(order)))

    scores = np.full(len(rows), np.nan)
    for chunk in chunks:
        held = set(chunk.tolist())
        test_idx = [i for i, g in enumerate(groups) if g in held]
        train_idx = [i for i, g in enumerate(groups) if g not in held]
        if not train_idx or not test_idx:
            continue
        probs = fit_predict([rows[i] for i in train_idx], [rows[i] for i in test_idx])
        for local, i in enumerate(test_idx):
            scores[i] = nonconformity(float(probs[local]), int(rows[i][label_key]))
    missing = np.isnan(scores)
    if missing.any():
        scores[missing] = 0.5
    return scores


def coverage_report(
    probabilities: Sequence[float],
    labels: Sequence[int],
    threshold: float,
    groups: Sequence[str] | None = None,
) -> dict:
    """Empirical coverage and sharpness on a held-out partition."""
    sets = [prediction_set(float(p), threshold) for p in probabilities]
    labels = np.asarray(labels, dtype=int)
    covered = np.array([int(lab in s) for lab, s in zip(labels, sets)], dtype=float)
    sizes = np.array([len(s) for s in sets], dtype=float)
    report = {
        "n": int(len(labels)),
        "coverage": round(float(covered.mean()), 4) if len(labels) else None,
        "mean_set_size": round(float(sizes.mean()), 3) if len(labels) else None,
        "escalation_rate": round(float((sizes > 1).mean()), 4) if len(labels) else None,
        "empty_sets": int((sizes == 0).sum()),
    }
    if groups is not None:
        by_group = {}
        for g, c in zip(groups, covered):
            by_group.setdefault(g, []).append(c)
        report["group_coverage_min"] = round(float(min(np.mean(v) for v in by_group.values())), 4)
        report["group_coverage_max"] = round(float(max(np.mean(v) for v in by_group.values())), 4)
    return report


def sharpness_sweep(
    scores: Sequence[float],
    probabilities: Sequence[float],
    labels: Sequence[int],
    alphas: Iterable[float] = (0.20, 0.10, 0.05),
) -> list[dict]:
    """Coverage and escalation at several guarantee levels."""
    out = []
    for alpha in alphas:
        q = quantile(scores, alpha)
        rep = coverage_report(probabilities, labels, q)
        out.append({"alpha": alpha, "target": round(1 - alpha, 3),
                    "threshold": round(q, 4), **rep})
    return out
