"""Behavioral tests for leakage, semantic distinctions and annotation integrity."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from ccri.analysis import METHODS, cluster_bootstrap, reliability_bins, split_questions
from ccri.consistency import evaluate_group, mock_relation
from ccri.dataset import build, load
from ccri.experiment import collect, evaluate, report, simulate_labels
from ccri.human import RATING_FIELDS, import_ratings
from ccri.io import read_json, read_jsonl, write_csv
from ccri.judge import DIMENSIONS, mock_quality, validate_quality
from ccri.providers import Ollama
from ccri.rag import Retriever, mock_generate


class SemanticTests(unittest.TestCase):
    def test_stable_wrong_is_consistent_but_incorrect(self):
        answer = "For travel expenses, the approver is the Chief Executive."
        self.assertEqual(mock_relation(answer, answer, False), "compatible")
        q = {"topic": "travel expenses", "should_abstain": False,
             "required_claims": ["For travel expenses, the approver is the Finance Manager."]}
        self.assertEqual(mock_quality(answer, q, [{"text": q["required_claims"][0]}])["correctness"], 0)

    def test_negation_is_contradiction(self):
        a = "For travel expenses, the approver is the Finance Manager."
        self.assertEqual(mock_relation(a, a.replace("is the", "is not the"), False), "contradiction")

    def test_number_and_unit_contradictions(self):
        a = "For travel expenses, the submission deadline is 10 calendar days after the event."
        self.assertEqual(mock_relation(a, a.replace("10", "99"), False), "contradiction")
        self.assertEqual(mock_relation(a, a.replace("calendar", "business"), False), "contradiction")

    def test_material_omission(self):
        a = "For travel expenses, first submit a request through the expense portal."
        b = a + " For travel expenses, finally retain the approval receipt for audit."
        self.assertEqual(mock_relation(a, b, False), "material_omission")

    def test_justified_and_unjustified_refusals(self):
        a = "Insufficient evidence in the documents."
        self.assertEqual(mock_relation(a, a, True), "justified_abstentions")
        self.assertEqual(mock_relation(a, a, False), "abstention_mismatch")

    def test_cosine_is_separate_from_semantics(self):
        rows = [{"response_id": "a", "answer": "Insufficient evidence in the documents.", "variation": 0},
                {"response_id": "b", "answer": "Insufficient evidence in the documents.", "variation": 1}]
        features, pairs = evaluate_group(rows, {"question_id": "q", "should_abstain": False},
                                        {"backend": "mock"}, Ollama("http://localhost:1"), 1)
        self.assertAlmostEqual(features[0]["lexical_cosine"], 1)
        self.assertEqual(features[0]["semantic_consistency"], 0)

    def test_judge_rejects_nonfinite_out_of_range_and_bool(self):
        for value in (float("nan"), float("inf"), -1, 1.1, True, "1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_quality({**dict.fromkeys(DIMENSIONS, 1), "correctness": value, "justification": "x"})


class DataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        build(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_balanced_corpus_and_human_gate(self):
        docs, qs = load(self.root)
        self.assertEqual(len(docs), 30)
        self.assertEqual(len(qs), 60)
        self.assertEqual(pd.Series([q["category"] for q in qs]).value_counts().tolist(), [15]*4)
        with self.assertRaisesRegex(ValueError, "independent"):
            load(self.root, require_review=True)

    def test_group_split_keeps_all_variants_together(self):
        _, qs = load(self.root)
        split = split_questions(qs, 42, .3)
        self.assertEqual(sum(v == "test" for v in split.values()), 18)
        self.assertEqual(split, split_questions(qs, 42, .3))
        self.assertEqual(set(split), {q["question_id"] for q in qs})

    def test_generator_only_has_context_and_abstains_without_it(self):
        self.assertEqual(mock_generate("Who approves expenses?", [], 42), "Insufficient evidence in the documents.")

    def test_invalid_chunking(self):
        docs, _ = load(self.root)
        with self.assertRaises(ValueError):
            Retriever(docs, {"chunk_size": 10, "chunk_overlap": 10, "top_k": 2}, Ollama("x"))

    def test_rating_validation_and_ties(self):
        features = pd.DataFrame([{"response_id": "a", "question_id": "q"}])
        rows = [{"response_id": "a", "question_id": "q", "rater_id": r, "source": "human", "acceptable": y,
                 **dict.fromkeys(DIMENSIONS, .5), "notes": ""} for r, y in [("r1", 1), ("r2", 0)]]
        path = self.root / "ratings.csv"
        write_csv(path, rows, RATING_FIELDS)
        labels, agreement = import_ratings(path, features, "human")
        self.assertTrue(labels.empty)
        self.assertEqual(agreement["ties_excluded"], 1)
        write_csv(path, rows + [rows[0]], RATING_FIELDS)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            import_ratings(path, features, "human")
        rows[0]["question_id"] = "wrong"
        write_csv(path, rows, RATING_FIELDS)
        with self.assertRaisesRegex(ValueError, "question_id"):
            import_ratings(path, features, "human")

    def test_binning_includes_endpoints(self):
        bins = reliability_bins(np.array([0, 1]), np.array([0., 1.]))
        self.assertEqual(bins["count"].sum(), 2)

    def test_cluster_bootstrap_is_paired(self):
        test = pd.DataFrame({"question_id": ["a", "a", "b", "b"], "acceptable": [0, 1, 0, 1],
                             **{m: [.2, .8, .3, .7] for m in METHODS}})
        _, differences = cluster_bootstrap(test, 100, 42)
        self.assertTrue((differences[["ci_low", "ci_high"]] == 0).all().all())


class EndToEndTest(unittest.TestCase):
    def test_small_run_and_reproducibility(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            build(root)
            config = source / "config/small.json"
            run = root / "run"
            collect(root, config, run)
            evaluate(run)
            path = simulate_labels(run)
            result = report(run, path, run / "analysis")
            self.assertTrue(result["split_disjoint"])
            self.assertEqual(len(read_jsonl(run / "responses.jsonl")), 108)
            self.assertEqual(len(read_jsonl(run / "consistency_pairs.jsonl")), 432)
            pred = pd.read_csv(run / "analysis/predictions.csv")
            split = read_json(run / "split.json")
            self.assertTrue(pred.question_id.map(split).eq("test").all())
            self.assertTrue(pred.ccri.between(0, 1).all())
            collect(root, config, root / "replicate")
            a, b = read_jsonl(run / "responses.jsonl"), read_jsonl(root / "replicate/responses.jsonl")
            self.assertEqual([x["answer"] for x in a], [x["answer"] for x in b])
            with self.assertRaises(FileExistsError):
                collect(root, config, run)
            (run / "features.csv").write_text("modified", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "modified"):
                report(run, path, run / "invalid")


if __name__ == "__main__":
    unittest.main()


class DimensionIndependenceTests(unittest.TestCase):
    """The mock judge must not collapse two rubric dimensions into one variable."""

    CLAIMS = ["For travel expenses, the approver is the Finance Manager.",
              "For travel expenses, the deadline is 30 calendar days."]

    def test_omission_is_incomplete_but_correct(self):
        from ccri.judge import field_scores
        correctness, completeness = field_scores(
            "For travel expenses, the approver is the Finance Manager.", self.CLAIMS)
        self.assertEqual(correctness, 1.0)
        self.assertAlmostEqual(completeness, 0.5)

    def test_wrong_value_is_complete_but_incorrect(self):
        from ccri.judge import field_scores
        correctness, completeness = field_scores(
            "For travel expenses, the approver is the Chief Executive.", self.CLAIMS)
        self.assertEqual(correctness, 0.0)
        self.assertGreater(completeness, 0.0)

    def test_mock_quality_dimensions_are_not_duplicates(self):
        from ccri.judge import mock_quality
        question = {"should_abstain": False, "topic": "travel expenses",
                    "required_claims": self.CLAIMS}
        passages = [{"text": "For travel expenses, the approver is the Finance Manager. "
                             "For travel expenses, the deadline is 30 calendar days."}]
        result = mock_quality("For travel expenses, the approver is the Chief Executive.", question, passages)
        self.assertNotEqual(result["correctness"], result["completeness"],
                            "correctness and completeness must not be the same variable")

        omission = mock_quality("For travel expenses, the approver is the Finance Manager.",
                                question, passages)
        self.assertNotEqual(omission["correctness"], omission["completeness"])
