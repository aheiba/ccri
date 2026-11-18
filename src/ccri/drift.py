"""Drift monitoring for a frozen CCRI artifact.

A calibrated probability is only interpretable while incoming data resemble the
data the instrument was calibrated on. These statistics need no labels and cost
nothing per request, so they can run on every batch.

* Population Stability Index (PSI) against the reference deciles. Conventional
  reading: below 0.10 stable, 0.10-0.25 moderate, above 0.25 material.
* Two-sample Kolmogorov-Smirnov with a p-value.

Three events void the calibration and require a refit: a change to the judge
model or prompt, a change to the corpus, or a change to retrieval. This module
detects the third one even when nobody says it happened.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

PSI_MODERATE = 0.10
PSI_MAJOR = 0.25


def population_stability_index(reference: Sequence[float], current: Sequence[float],
                               bins: int = 10) -> float:
    ref = np.asarray(reference, dtype=float)
    cur = np.asarray(current, dtype=float)
    if len(ref) < 10 or len(cur) < 10:
        return 0.0
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf

    def shares(values):
        counts, _ = np.histogram(values, bins=edges)
        return np.clip(counts / max(1, counts.sum()), 1e-6, None)

    a, b = shares(ref), shares(cur)
    return float(np.sum((b - a) * np.log(b / a)))


def kolmogorov_smirnov(reference: Sequence[float], current: Sequence[float]) -> tuple[float, float]:
    from scipy.stats import ks_2samp
    result = ks_2samp(np.asarray(reference, float), np.asarray(current, float))
    return float(result.statistic), float(result.pvalue)


def status(value: float) -> str:
    if value >= PSI_MAJOR:
        return "major"
    if value >= PSI_MODERATE:
        return "moderate"
    return "stable"


def compare(
    reference_rows: Sequence[dict],
    current_rows: Sequence[dict],
    features: Sequence[str],
    reference_scores: Sequence[float] | None = None,
    current_scores: Sequence[float] | None = None,
) -> dict:
    """Compare a batch against the frozen calibration snapshot."""
    per_feature = []
    for name in features:
        ref = [float(r[name]) for r in reference_rows if name in r]
        cur = [float(r[name]) for r in current_rows if name in r]
        if not ref or not cur:
            continue
        psi_value = population_stability_index(ref, cur)
        statistic, pvalue = kolmogorov_smirnov(ref, cur)
        per_feature.append({
            "feature": name,
            "psi": round(psi_value, 4),
            "ks": round(statistic, 4),
            "ks_p": round(pvalue, 6),
            "status": status(psi_value),
            "reference_mean": round(float(np.mean(ref)), 4),
            "current_mean": round(float(np.mean(cur)), 4),
        })

    report = {
        "n_reference": len(reference_rows),
        "n_current": len(current_rows),
        "features": per_feature,
        "worst": max(per_feature, key=lambda d: d["psi"]) if per_feature else None,
    }

    if reference_scores is not None and current_scores is not None:
        psi_value = population_stability_index(list(reference_scores), list(current_scores))
        statistic, pvalue = kolmogorov_smirnov(list(reference_scores), list(current_scores))
        report["score_drift"] = {
            "psi": round(psi_value, 4),
            "ks": round(statistic, 4),
            "ks_p": round(pvalue, 6),
            "status": status(psi_value),
            "reference_mean": round(float(np.mean(reference_scores)), 4),
            "current_mean": round(float(np.mean(current_scores)), 4),
        }

    statuses = [d["status"] for d in per_feature]
    score_status = report.get("score_drift", {}).get("status")
    if "major" in statuses or score_status == "major":
        report["verdict"] = "recalibrate"
        report["advice"] = ("At least one distribution moved materially. Stop trusting the "
                            "probabilities and refit on fresh labels.")
    elif "moderate" in statuses or score_status == "moderate":
        report["verdict"] = "watch"
        report["advice"] = ("Distributions have shifted. Keep the index, but increase the audit "
                            "sample until the next recalibration.")
    else:
        report["verdict"] = "ok"
        report["advice"] = "Distributions sit inside the calibration envelope."
    return report
