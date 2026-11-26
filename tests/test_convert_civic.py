"""The question-table conversion: schema, abstention rule, review sheet, controls.

The converter is the only place where the authored CSV meets the pipeline's
schema, so these tests pin the three rules that would otherwise fail much later:
a question needs exactly three distinct wordings, an abstention question carries
no required claims, and the control items stay out of the analysed set.
"""
from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import convert_civic_questions as convert  # noqa: E402

HEADER = ["base_id", "variant", "type", "question", "gold_answer", "gold_source", "is_control"]
EXPENSES = "company-policies/expenses.md"


def row(base_id, variant, kind, question, gold, source=EXPENSES, control="0"):
    return {"base_id": base_id, "variant": variant, "type": kind, "question": question,
            "gold_answer": gold, "gold_source": source, "is_control": control}


class ConversionTests(unittest.TestCase):
    def write(self, rows) -> Path:
        folder = Path(self.tmp.name)
        path = folder / "questions.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=HEADER)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def answerable(self):
        return [row("Q001", "orig", "fact", "Within how many business days?", "Within 5 business days."),
                row("Q001", "para1", "fact", "How many business days do I have?", "Within 5 business days."),
                row("Q001", "para2", "fact", "What is the deadline in business days?", "Within 5 business days.")]

    def test_three_wordings_become_one_question(self):
        questions, controls, checks = convert.build(self.write(self.answerable()))
        self.assertEqual(len(questions), 1)
        question = questions[0]
        self.assertEqual(question["question_id"], "Q001")
        self.assertEqual(question["category"], "factual")
        self.assertEqual(len(question["variations"]), 3)
        self.assertEqual(len(set(question["variations"])), 3)
        self.assertEqual(question["required_claims"], ["Within 5 business days."])
        self.assertFalse(question["should_abstain"])
        self.assertEqual(question["evidence_doc_ids"], ["company-policies__expenses"])
        self.assertEqual(controls, [])
        self.assertEqual(len(checks), 2)

    def test_abstention_questions_carry_no_claims(self):
        questions, _, _ = convert.build(self.write(
            [row("Q058", "orig", "unanswerable", "What is the 401k match?", "Not stated."),
             row("Q058", "para1", "unanswerable", "Does the handbook give the 401k match rate?", "Not stated."),
             row("Q058", "para2", "unanswerable", "How much does the 401k match pay?", "Not stated.")]))
        question = questions[0]
        self.assertTrue(question["should_abstain"])
        self.assertEqual(question["required_claims"], [])
        self.assertEqual(question["category"], "insufficient")

    def test_an_abstention_without_a_source_has_no_evidence_document(self):
        rows = [row("Q046", "orig", "unanswerable", "Does the company offer equity?", "NOT_ENOUGH_INFO", ""),
                row("Q046", "para1", "unanswerable", "Are shares granted to staff?", "NOT_ENOUGH_INFO", ""),
                row("Q046", "para2", "unanswerable", "Can I receive stock?", "NOT_ENOUGH_INFO", "")]
        question = convert.build(self.write(rows))[0][0]
        self.assertEqual(question["evidence_doc_ids"], [])
        self.assertEqual(question["topic"], "not stated in corpus")

    def test_control_items_are_kept_out_of_the_analysed_set(self):
        rows = self.answerable() + [row("CTRL01", "control_answerable", "fact",
                                        "How many days is the introductory period?", "90 days.",
                                        "company-policies/employment/us/introductory-period.md", "1")]
        questions, controls, _ = convert.build(self.write(rows))
        self.assertEqual([q["question_id"] for q in questions], ["Q001"])
        self.assertEqual(controls[0]["base_id"], "CTRL01")

    def test_a_missing_wording_is_an_error(self):
        rows = self.answerable()[:2]
        with self.assertRaisesRegex(ValueError, "expected"):
            convert.build(self.write(rows))

    def test_duplicate_wordings_are_rejected(self):
        rows = self.answerable()
        rows[2]["question"] = rows[1]["question"]
        questions, _, _ = convert.build(self.write(rows))
        self.assertEqual(len(set(questions[0]["variations"])), 2)  # the pipeline rejects this at load

    def test_the_review_sheet_has_two_slots_per_paraphrase(self):
        questions, _, _ = convert.build(self.write(self.answerable()))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.csv"
            rows = convert.write_review_sheet(path, questions)
            with path.open(encoding="utf-8", newline="") as handle:
                written = list(csv.DictReader(handle))
        self.assertEqual(rows, 4)                       # 2 paraphrases x 2 reviewers
        self.assertEqual(len(written), 4)
        self.assertEqual(list(written[0]), list(convert.REVIEW_COLUMNS))
        self.assertTrue(all(r["reviewer_id"] == "" for r in written))


if __name__ == "__main__":
    unittest.main()
