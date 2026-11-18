"""Frozen, deployable CCRI instrument.

Human labels fit and validate the index; they do not compute it. Once ``freeze``
has run, scoring an answer needs no rater, no network and no retraining: the
artifact is a JSON file of coefficients, a scaler and one conformal threshold.

Two modes exist because consistency is a property of a question *group*:

``quality``  four quality dimensions, scoreable from a single answer.
``full``     quality plus batch consistency, needs the nine generations.

The difference in held-out performance between them is the price of consistency
and is reported rather than assumed.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Sequence

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from . import conformal

QUALITY_FEATURES = ["correctness", "groundedness", "completeness", "relevance"]
CONSISTENCY_FEATURES = ["semantic_consistency", "contradiction_rate",
                        "material_omission_rate", "abstention_mismatch_rate",
                        "lexical_cosine"]

FEATURE_SETS = {
    "quality": QUALITY_FEATURES,
    "full": QUALITY_FEATURES + CONSISTENCY_FEATURES,
}

ARTIFACT_VERSION = 1


def _matrix(rows: Sequence[dict], features: Sequence[str]) -> np.ndarray:
    return np.asarray([[float(r[f]) for f in features] for r in rows], dtype=float)


def _fit(rows: Sequence[dict], features: Sequence[str], label_key: str, seed: int):
    X = _matrix(rows, features)
    y = np.asarray([int(r[label_key]) for r in rows])
    scaler = StandardScaler().fit(X)
    model = LogisticRegression(C=1.0, max_iter=2000, random_state=seed).fit(
        scaler.transform(X), y)
    return scaler, model


def _probabilities(scaler, model, rows: Sequence[dict], features: Sequence[str]) -> np.ndarray:
    return model.predict_proba(scaler.transform(_matrix(rows, features)))[:, 1]


def freeze(rows: Sequence[dict], mode: str = "quality", alpha: float = 0.10,
           threshold: float = 0.5, n_boot: int = 200, seed: int = 0,
           meta: dict | None = None, training_partition: str = "development") -> dict:
    """Fit on the development partition and calibrate a conformal threshold.

    Calibration uses out-of-fold predictions over development *questions*, so the
    guarantee is not inflated by paraphrases of the same question appearing on
    both sides of the split. The held-out test partition is never touched here.
    """
    features = FEATURE_SETS[mode]
    dev = [r for r in rows if r.get("split") == training_partition]
    if len(dev) < 20:
        raise ValueError("need at least 20 development rows to freeze an artifact")

    groups = [r["question_id"] for r in dev]

    def fit_predict(train_rows, test_rows):
        scaler, model = _fit(train_rows, features, "acceptable", seed)
        return _probabilities(scaler, model, test_rows, features)

    scores = conformal.cross_conformal_scores(
        fit_predict, dev, groups, "acceptable", folds=5, seed=seed)
    q_threshold = max(0.5, conformal.quantile(scores, alpha))

    scaler, model = _fit(dev, features, "acceptable", seed)

    # bootstrap the coefficients over question clusters for an interval on p
    rng = np.random.default_rng(seed)
    unique = sorted(set(groups))
    by_group = {g: [r for r in dev if r["question_id"] == g] for g in unique}
    boot_coef, boot_intercept = [], []
    for _ in range(n_boot):
        pick = rng.choice(unique, size=len(unique), replace=True)
        sample = [r for g in pick for r in by_group[g]]
        if len({int(r["acceptable"]) for r in sample}) < 2:
            continue
        s2, m2 = _fit(sample, features, "acceptable", seed)
        boot_coef.append([round(float(v), 5) for v in m2.coef_[0]])
        boot_intercept.append(round(float(m2.intercept_[0]), 5))

    artifact = {
        "version": ARTIFACT_VERSION,
        "mode": mode,
        "features": list(features),
        "mean": [round(float(v), 6) for v in scaler.mean_],
        "scale": [round(float(v), 6) for v in scaler.scale_],
        "coef": [round(float(v), 6) for v in model.coef_[0]],
        "intercept": round(float(model.intercept_[0]), 6),
        "boot_coef": boot_coef,
        "boot_intercept": boot_intercept,
        "q_conformal": round(float(q_threshold), 6),
        "alpha": alpha,
        "threshold": threshold,
        "meta": {
            "frozen_at": datetime.now().isoformat(timespec="seconds"),
            "n_development_rows": len(dev),
            "n_development_questions": len(unique),
            "n_bootstrap": len(boot_coef),
            "seed": seed,
            **(meta or {}),
        },
    }
    artifact["fingerprint"] = fingerprint(artifact)
    return artifact


def fingerprint(artifact: dict) -> str:
    import hashlib
    core = json.dumps([artifact["mode"], artifact["features"], artifact["coef"],
                       artifact["intercept"], artifact["mean"], artifact["scale"],
                       artifact["q_conformal"]], sort_keys=True)
    return hashlib.sha256(core.encode()).hexdigest()[:12]


def save(artifact: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    return path


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def predict(artifact: dict, row: dict, alpha: float | None = None) -> dict:
    """Score one answer. No labels, no network, no rater."""
    features = artifact["features"]
    x = np.asarray([float(row[f]) for f in features], dtype=float)
    z = (x - np.asarray(artifact["mean"])) / np.where(np.asarray(artifact["scale"]) == 0,
                                                      1.0, np.asarray(artifact["scale"]))
    p = float(1.0 / (1.0 + np.exp(-(z @ np.asarray(artifact["coef"]) + artifact["intercept"]))))

    a = artifact["alpha"] if alpha is None else alpha
    boot = artifact.get("boot_coef") or []
    if boot:
        zs = np.asarray(boot) @ z + np.asarray(artifact["boot_intercept"])
        probs = 1.0 / (1.0 + np.exp(-np.clip(zs, -30, 30)))
        lo, hi = np.percentile(probs, [100 * a / 2, 100 * (1 - a / 2)])
    else:
        lo = hi = p

    chosen = conformal.prediction_set(p, artifact["q_conformal"])
    return {
        "p_accept": round(p, 4),
        "interval_low": round(float(lo), 4),
        "interval_high": round(float(hi), 4),
        "decision": int(p >= artifact["threshold"]),
        "conformal_set": chosen,
        "decided": len(chosen) == 1,
        "escalate": len(chosen) != 1,
        "mode": artifact["mode"],
        "artifact_version": artifact["version"],
    }


def score_run(artifact: dict, rows: Sequence[dict]) -> list[dict]:
    return [predict(artifact, r) for r in rows]


def load_run_rows(run_dir: Path) -> list[dict]:
    """Join features, the frozen split and the rater consensus for one run.

    Consensus is a strict majority across raters; ties are dropped, matching the
    convention recorded in ``human_agreement.json``. The result is verified
    against the row table produced by ``analyze`` so the two can never drift.
    """
    import csv

    run_dir = Path(run_dir)
    features_path = run_dir / "features.csv"
    split_path = run_dir / "split.json"
    ratings_path = run_dir / "analysis" / "ratings_used.csv"
    for required in (features_path, split_path, ratings_path):
        if not required.exists():
            raise FileNotFoundError(f"{required} not found; run analyze first")

    with features_path.open(newline="", encoding="utf-8") as handle:
        features = {row["response_id"]: row for row in csv.DictReader(handle)}
    split = json.loads(split_path.read_text(encoding="utf-8"))

    votes: dict[str, list[int]] = {}
    with ratings_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            votes.setdefault(row["response_id"], []).append(int(float(row["acceptable"])))

    rows = []
    for response_id, rating_list in votes.items():
        total = len(rating_list)
        yes = sum(rating_list)
        if total < 2 or yes * 2 == total:
            continue
        base = features.get(response_id)
        if base is None:
            continue
        row = dict(base)
        row["acceptable"] = 1 if yes * 2 > total else 0
        row["split"] = split.get(row["question_id"])
        row["n_raters"] = total
        rows.append(row)

    # cross-check against the table analyze produced
    reference_path = run_dir / "analysis" / "predictions.csv"
    if reference_path.exists():
        with reference_path.open(newline="", encoding="utf-8") as handle:
            reference = {r["response_id"]: int(float(r["acceptable"]))
                         for r in csv.DictReader(handle)}
        mismatched = [r["response_id"] for r in rows
                      if r["response_id"] in reference
                      and reference[r["response_id"]] != r["acceptable"]]
        if mismatched:
            raise ValueError(f"consensus disagrees with analysis output for {mismatched[:3]}")
    return rows


def evaluate_artifact(artifact: dict, rows: Sequence[dict], partition: str = "test") -> dict:
    """Coverage, sharpness and Brier on an untouched partition."""
    from sklearn.metrics import brier_score_loss

    subset = [r for r in rows if r.get("split") == partition]
    if not subset:
        raise ValueError(f"no rows in partition {partition!r}")
    scores = predict_all(artifact, subset)
    probabilities = [s["p_accept"] for s in scores]
    labels = [int(r["acceptable"]) for r in subset]
    report = conformal.coverage_report(probabilities, labels, artifact["q_conformal"],
                                       groups=[r["question_id"] for r in subset])
    report["brier"] = round(float(brier_score_loss(labels, probabilities)), 6)
    report["partition"] = partition
    report["n_questions"] = len({r["question_id"] for r in subset})
    report["artifact_fingerprint"] = artifact.get("fingerprint")
    return report


def predict_all(artifact: dict, rows: Sequence[dict]) -> list[dict]:
    return [predict(artifact, r) for r in rows]
