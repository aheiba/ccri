"""Tests for the deployment layer: conformal sets, drift monitoring, frozen artifacts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from ccri import conformal, drift, serving


def synthetic_rows(n_questions: int = 40, per_question: int = 6, seed: int = 0) -> list[dict]:
    rng = np.random.default_rng(seed)
    rows = []
    for q in range(n_questions):
        offset = rng.normal()
        for k in range(per_question):
            quality = float(np.clip(0.5 + 0.25 * offset + rng.normal(0, 0.18), 0, 1))
            row = {
                "response_id": f"Q{q:02d}-v{k % 3}-r{k // 3}",
                "question_id": f"Q{q:02d}",
                "split": "development" if q < int(n_questions * 0.7) else "test",
                "correctness": quality,
                "groundedness": float(np.clip(quality + rng.normal(0, 0.1), 0, 1)),
                "completeness": float(np.clip(quality + rng.normal(0, 0.1), 0, 1)),
                "relevance": float(np.clip(quality + rng.normal(0, 0.1), 0, 1)),
                "semantic_consistency": float(np.clip(quality + rng.normal(0, 0.15), 0, 1)),
                "contradiction_rate": float(np.clip(1 - quality + rng.normal(0, 0.15), 0, 1)),
                "material_omission_rate": float(np.clip(1 - quality + rng.normal(0, 0.15), 0, 1)),
                "abstention_mismatch_rate": float(np.clip(1 - quality + rng.normal(0, 0.15), 0, 1)),
                "lexical_cosine": float(np.clip(quality + rng.normal(0, 0.2), 0, 1)),
            }
            row["acceptable"] = int(quality + rng.normal(0, 0.12) > 0.55)
            rows.append(row)
    return rows


class ConformalTests(unittest.TestCase):
    def test_quantile_within_range_and_monotone(self):
        scores = np.linspace(0.01, 0.99, 200)
        tight = conformal.quantile(scores, 0.05)
        loose = conformal.quantile(scores, 0.20)
        self.assertGreater(tight, loose)
        self.assertTrue(0.0 <= loose <= tight <= 1.0)

    def test_quantile_finite_sample_correction(self):
        scores = [1.0] * 9
        self.assertEqual(conformal.quantile(scores, 0.10), 1.0)

    def test_prediction_set_never_empty_when_threshold_covers_half(self):
        for p in np.linspace(0, 1, 21):
            self.assertGreaterEqual(len(conformal.prediction_set(float(p), 0.5)), 1)

    def test_prediction_set_can_escalate(self):
        self.assertEqual(conformal.prediction_set(0.5, 0.6), [1, 0])

    def test_coverage_report_counts_correctly(self):
        probabilities = [0.9, 0.9, 0.1, 0.1]
        labels = [1, 0, 0, 1]
        report = conformal.coverage_report(probabilities, labels, 0.5)
        self.assertEqual(report["n"], 4)
        self.assertEqual(report["coverage"], 0.5)
        self.assertEqual(report["mean_set_size"], 1.0)
        self.assertEqual(report["empty_sets"], 0)


class DriftTests(unittest.TestCase):
    def test_psi_identical_is_small(self):
        rng = np.random.default_rng(1)
        a = rng.normal(0, 1, 500)
        b = rng.normal(0, 1, 500)
        self.assertLess(drift.population_stability_index(a, b), drift.PSI_MODERATE)

    def test_psi_shift_is_large(self):
        rng = np.random.default_rng(2)
        a = rng.normal(0, 1, 500)
        b = rng.normal(3, 1, 500)
        self.assertGreater(drift.population_stability_index(a, b), drift.PSI_MAJOR)

    def test_compare_verdict_escalates_to_recalibrate(self):
        reference = [{"f": float(v)} for v in np.random.default_rng(3).normal(0, 1, 300)]
        current = [{"f": float(v)} for v in np.random.default_rng(4).normal(4, 1, 300)]
        report = drift.compare(reference, current, ["f"])
        self.assertEqual(report["verdict"], "recalibrate")
        self.assertEqual(report["worst"]["status"], "major")

    def test_compare_ok_for_the_same_batch(self):
        # PSI is a sampling statistic: two independent draws can differ by more
        # than 0.10 at n=300. The stable case is the batch compared with itself.
        values = np.random.default_rng(5).normal(0, 1, 400)
        rows = [{"f": float(v)} for v in values]
        report = drift.compare(rows, rows, ["f"])
        self.assertEqual(report["verdict"], "ok")
        self.assertLess(report["worst"]["psi"], drift.PSI_MODERATE)


class ServingTests(unittest.TestCase):
    def test_freeze_predict_and_roundtrip(self):
        rows = synthetic_rows()
        artifact = serving.freeze(rows, mode="quality", n_boot=15, seed=3)
        self.assertEqual(artifact["mode"], "quality")
        self.assertEqual(len(artifact["features"]), 4)

        result = serving.predict(artifact, rows[0])
        self.assertTrue(0.0 <= result["p_accept"] <= 1.0)
        self.assertLessEqual(result["interval_low"], result["interval_high"])
        self.assertGreaterEqual(len(result["conformal_set"]), 1)

        with tempfile.TemporaryDirectory() as tmp:
            path = serving.save(artifact, Path(tmp) / "a.json")
            again = serving.load(path)
            self.assertEqual(serving.predict(again, rows[0]), result)

    def test_full_mode_uses_consistency_features(self):
        rows = synthetic_rows()
        artifact = serving.freeze(rows, mode="full", n_boot=5, seed=4)
        self.assertEqual(len(artifact["features"]), 9)
        self.assertIn("semantic_consistency", artifact["features"])

    def test_artifact_is_plain_json(self):
        rows = synthetic_rows()
        artifact = serving.freeze(rows, mode="quality", n_boot=5, seed=5)
        with tempfile.TemporaryDirectory() as tmp:
            path = serving.save(artifact, Path(tmp) / "a.json")
            text = path.read_text()
            payload = json.loads(text)
        self.assertIn("coef", payload)
        self.assertNotIn("pickle", text.lower())

    def test_held_out_report_is_bounded(self):
        rows = synthetic_rows()
        artifact = serving.freeze(rows, mode="quality", n_boot=5, seed=6)
        report = serving.evaluate_artifact(artifact, rows, partition="test")
        self.assertTrue(0.0 <= report["coverage"] <= 1.0)
        self.assertTrue(0.0 <= report["brier"] <= 1.0)
        self.assertGreater(report["n_questions"], 0)


if __name__ == "__main__":
    unittest.main()
