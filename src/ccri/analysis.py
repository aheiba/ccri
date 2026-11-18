"""Question-disjoint calibration, baseline comparison and clustered uncertainty."""
from __future__ import annotations

from pathlib import Path
import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ccri-matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss,
                             precision_recall_curve, roc_auc_score, roc_curve)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .io import write_json
from .judge import DIMENSIONS

CONSISTENCY_FEATURES = ["semantic_consistency", "contradiction_rate", "material_omission_rate",
                        "abstention_mismatch_rate", "lexical_cosine"]
METHODS = ("quality_only", "consistency_only", "calibrated_quality_only", "ccri")


def split_questions(questions: list[dict], seed: int, fraction: float) -> dict[str, str]:
    """Split before rating availability; never select a split based on outcomes.

    Stratify by task category when enough examples exist. This is question-level,
    not document/topic-level generalization; topics may appear in both partitions.
    """
    if not 0.1 <= fraction <= 0.5:
        raise ValueError("test_fraction must be in [0.1, 0.5]")
    ids = [q["question_id"] for q in questions]
    categories = [q["category"] for q in questions]
    counts = pd.Series(categories).value_counts()
    ntest = int(np.ceil(len(ids) * fraction))
    stratify = categories if counts.min() >= 2 and min(ntest, len(ids) - ntest) >= len(counts) else None
    development, test = train_test_split(ids, test_size=fraction, random_state=seed, stratify=stratify)
    return {**dict.fromkeys(development, "development"), **dict.fromkeys(test, "test")}


def reliability_bins(y: np.ndarray, p: np.ndarray, bins: int = 5) -> pd.DataFrame:
    """Equal-width bins; include predictions exactly zero and exactly one."""
    index = np.minimum((p * bins).astype(int), bins - 1)
    records = []
    for b in range(bins):
        mask = index == b
        if mask.any():
            records.append({"bin": b, "lower": b / bins, "upper": (b + 1) / bins,
                            "count": int(mask.sum()), "mean_prediction": float(p[mask].mean()),
                            "fraction_acceptable": float(y[mask].mean())})
    return pd.DataFrame(records)


def cluster_bootstrap(test: pd.DataFrame, repetitions: int, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Paired bootstrap resamples whole question groups, including all their rows.

    The estimand is equal-weight mean question Brier. Fits stay fixed, so intervals
    describe test-question uncertainty conditional on this development fit.
    """
    if repetitions < 100:
        raise ValueError("Use at least 100 bootstrap repetitions")
    losses = pd.DataFrame({m: (test[m] - test.acceptable) ** 2 for m in METHODS})
    losses["question_id"] = test.question_id
    grouped = losses.groupby("question_id")[list(METHODS)].mean()
    if len(grouped) < 2:
        raise ValueError("Need at least two rated held-out questions for grouped inference")
    rng = np.random.default_rng(seed)
    samples = rng.integers(0, len(grouped), size=(repetitions, len(grouped)))
    means = grouped.to_numpy()[samples].mean(axis=1)
    intervals, comparisons = [], []
    for i, method in enumerate(METHODS):
        low, high = np.quantile(means[:, i], [0.025, 0.975])
        intervals.append({"method": method, "macro_question_brier": float(grouped[method].mean()),
                          "brier_ci_low": float(low), "brier_ci_high": float(high)})
        if method != "ccri":
            delta = means[:, METHODS.index("ccri")] - means[:, i]
            lo, hi = np.quantile(delta, [0.025, 0.975])
            comparisons.append({"contrast": f"ccri_minus_{method}",
                                "delta_macro_brier": float((grouped.ccri - grouped[method]).mean()),
                                "ci_low": float(lo), "ci_high": float(hi), "negative_favors_ccri": True})
    return pd.DataFrame(intervals), pd.DataFrame(comparisons)


def analyze(features: pd.DataFrame, labels: pd.DataFrame, split: dict, config: dict, out: Path) -> dict:
    """Fit two interpretable probability models on development question groups only."""
    out.mkdir(parents=True, exist_ok=False)
    data = features.merge(labels, on="response_id", validate="one_to_one")
    data["split"] = data.question_id.map(split)
    if data["split"].isna().any():
        raise ValueError("Feature contains question absent from frozen split")
    train, test = data[data.split.eq("development")].copy(), data[data.split.eq("test")].copy()
    if train.empty or test.empty or train.acceptable.nunique() < 2:
        raise ValueError("Need both development classes and rated held-out questions; do not resplit based on labels")
    if set(train.question_id) & set(test.question_id):
        raise AssertionError("Question leakage")
    test["quality_only"] = test[DIMENSIONS].mean(axis=1)
    test["consistency_only"] = test.semantic_consistency
    coefficients = []
    models = {}
    for name, columns in (("calibrated_quality_only", DIMENSIONS), ("ccri", DIMENSIONS + CONSISTENCY_FEATURES)):
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000, random_state=config["seed"]))
        # Equal question weights prevent missing annotations from silently changing the estimand.
        weight = 1 / train.groupby("question_id").response_id.transform("count")
        weight *= len(weight) / weight.sum()
        model.fit(train[columns], train.acceptable, standardscaler__sample_weight=weight,
                  logisticregression__sample_weight=weight)
        test[name] = model.predict_proba(test[columns])[:, 1]
        scaler, logistic = model.steps[0][1], model.steps[1][1]
        models[name] = {"features": columns, "scaler_mean": scaler.mean_.tolist(),
                        "scaler_scale": scaler.scale_.tolist(), "coefficient": logistic.coef_[0].tolist(),
                        "intercept": float(logistic.intercept_[0]), "class_order": logistic.classes_.tolist(), "C": 1.0}
        coefficients.extend({"method": name, "feature": c, "standardized_coefficient": float(v)}
                            for c, v in zip(columns, logistic.coef_[0]))
    write_json(out / "models.json", models)
    pd.DataFrame(coefficients).to_csv(out / "coefficients.csv", index=False)
    intervals, paired = cluster_bootstrap(test, config["bootstrap_repetitions"], config["seed"])
    paired.to_csv(out / "paired_brier_differences.csv", index=False)
    metrics, bins_list, roc_rows, pr_rows = [], [], [], []
    y = test.acceptable.to_numpy()
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot([0, 1], [0, 1], "k--", label="Ideal")
    for method in METHODS:
        p = test[method].to_numpy()
        bins = reliability_bins(y, p)
        ece = float(np.average(abs(bins.mean_prediction - bins.fraction_acceptable), weights=bins["count"]))
        metrics.append({"method": method, "brier": float(brier_score_loss(y, p)), "ece_5_bins": ece,
                        "accuracy_at_0.5": float(accuracy_score(y, p >= .5)),
                        "roc_auc": float(roc_auc_score(y, p)) if len(set(y)) == 2 else None,
                        "average_precision": float(average_precision_score(y, p)) if len(set(y)) == 2 else None,
                        "test_responses": len(test), "test_questions": test.question_id.nunique(),
                        "rating_source": config["rating_source"]})
        bins["method"] = method
        bins_list.append(bins)
        ax.plot(bins.mean_prediction, bins.fraction_acceptable, "o-", label=method)
        if len(set(y)) == 2:
            fpr, tpr, thresholds = roc_curve(y, p)
            roc_rows.extend({"method": method, "fpr": float(f), "tpr": float(t), "threshold": float(v)}
                            for f, t, v in zip(fpr, tpr, thresholds))
            precision, recall, thresholds = precision_recall_curve(y, p)
            pr_rows.extend({"method": method, "precision": float(pr), "recall": float(re),
                            "threshold": float(thresholds[i]) if i < len(thresholds) else None}
                           for i, (pr, re) in enumerate(zip(precision, recall)))
    ax.set(xlim=(0, 1), ylim=(0, 1), xlabel="Predicted acceptability / raw baseline score",
           ylabel="Observed acceptance", title=f"Held-out reliability ({config['rating_source']} ratings)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "calibration.png", dpi=160); plt.close(fig)
    summary = pd.DataFrame(metrics).merge(intervals, on="method")
    markdown = [f"# Held-out results ({config['rating_source']} ratings)", "",
                "| Method | Brier | Mean question Brier | 95% question-bootstrap interval | Accuracy at 0.5 |",
                "|---|---:|---:|---|---:|"]
    for row in summary.to_dict("records"):
        markdown.append(f"| {row['method']} | {row['brier']:.5f} | {row['macro_question_brier']:.5f} | "
                        f"[{row['brier_ci_low']:.5f}, {row['brier_ci_high']:.5f}] | {row['accuracy_at_0.5']:.4f} |")
    markdown.extend(["", "Intervals resample held-out questions and condition on the fitted development models.",
                     "Paired differences and category results are in the accompanying CSV and Excel files."])
    if config["rating_source"] == "simulated":
        markdown.extend(["", "**SIMULATION ONLY: these outputs demonstrate software behavior and do not validate human alignment or enterprise performance.**"])
    (out / "summary.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    bins_df = pd.concat(bins_list, ignore_index=True)
    grouped_rows = []
    for (qid, category), group in test.groupby(["question_id", "category"]):
        for method in METHODS:
            grouped_rows.append({"question_id": qid, "category": category, "method": method,
                                 "n": len(group), "acceptance_rate": float(group.acceptable.mean()),
                                 "mean_score": float(group[method].mean()),
                                 "brier": float(((group[method] - group.acceptable)**2).mean())})
    grouped_df = pd.DataFrame(grouped_rows)
    category_df = grouped_df.groupby(["category", "method"]).agg(
        macro_question_brier=("brier", "mean"), questions=("question_id", "nunique")).reset_index()
    frames = {"summary": summary, "calibration_bins": bins_df, "predictions": test,
              "question_metrics": grouped_df, "category_metrics": category_df,
              "paired_differences": paired, "roc": pd.DataFrame(roc_rows), "precision_recall": pd.DataFrame(pr_rows)}
    for name, frame in frames.items():
        frame.to_csv(out / f"{name}.csv", index=False)
    with pd.ExcelWriter(out / "results.xlsx", engine="openpyxl") as writer:
        for name, frame in frames.items():
            frame.to_excel(writer, sheet_name=name[:31], index=False)
    # Separate ROC and PR plots, with undefined single-class cases made explicit.
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    fig.suptitle(f"Held-out classification ({config['rating_source']} ratings)")
    for method in METHODS:
        rr = frames["roc"]
        pp = frames["precision_recall"]
        if not rr.empty:
            r, p = rr[rr.method.eq(method)], pp[pp.method.eq(method)]
            axes[0].plot(r.fpr, r.tpr, label=method)
            axes[1].plot(p.recall, p.precision, label=method)
    for axis, title, xlabel, ylabel in zip(axes, ("ROC", "Precision-recall"), ("False positive rate", "Recall"), ("True positive rate", "Precision")):
        axis.set(title=title, xlabel=xlabel, ylabel=ylabel, xlim=(0, 1), ylim=(0, 1))
        if len(set(y)) == 2:
            axis.legend(fontsize=7)
        else:
            axis.text(.1, .5, "Undefined: one held-out class")
    fig.tight_layout(); fig.savefig(out / "discrimination.png", dpi=160); plt.close(fig)
    report = {"rating_source": config["rating_source"], "development_questions": train.question_id.nunique(),
              "test_questions": test.question_id.nunique(), "development_responses": len(train), "test_responses": len(test),
              "features_exclude_human_labels": True, "split_disjoint": True, "threshold": 0.5,
              "bootstrap": "paired question clusters; fixed development fits; percentile 95% CI",
              "single_class_test": len(set(y)) < 2}
    write_json(out / "analysis_manifest.json", report)
    return report
