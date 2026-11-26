"""CivicActions corpus conversion tests on a temporary markdown tree.

convert_tree is a pure function of a checkout directory, so these tests need
neither git nor network. They pin the schema the pipeline consumes: doc_id is
filename-safe, the pinned commit becomes the version, front matter is stripped
and tiny files are skipped.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri import civic
from ccri.civic import clean_markdown, convert_tree, title_of

COMMIT = "b4f02535699245144704584e427086b3524f1c29"
BODY = ("The approver for travel expenses is the Finance Manager. " * 12).strip()


class ConvertTreeTests(unittest.TestCase):
    def build_tree(self, root: Path) -> None:
        policies = root / "company-policies"
        policies.mkdir(parents=True)
        (policies / "travel.md").write_text("---\ntitle: Travel\n---\n# Travel\n\n" + BODY,
                                            encoding="utf-8")
        nested = policies / "sub"
        nested.mkdir()
        (nested / "lodging.md").write_text("# Lodging\n\n" + BODY, encoding="utf-8")
        (policies / "tiny.md").write_text("# Tiny\n\nToo short.", encoding="utf-8")

    def test_schema_and_pinning(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.build_tree(base)
            docs = convert_tree(base, ["company-policies"], COMMIT)
        self.assertEqual(len(docs), 2)  # tiny.md skipped
        by_id = {d["doc_id"]: d for d in docs}
        self.assertIn("company-policies__travel", by_id)
        self.assertIn("company-policies__sub__lodging", by_id)
        doc = by_id["company-policies__travel"]
        self.assertEqual(doc["version"], COMMIT)
        self.assertEqual(doc["title"], "Travel")
        self.assertNotIn("---", doc["text"])
        self.assertEqual(doc["source_path"], "company-policies/travel.md")
        self.assertEqual(len(doc["sha256"]), 64)

    def test_missing_directory_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                convert_tree(Path(tmp), ["no-such-dir"], COMMIT)

    def test_front_matter_and_attribute_stripping(self):
        raw = "---\nkey: value\n---\n# Title\n\nText {#anchor .class}\n\n\n\nMore"
        cleaned = clean_markdown(raw)
        self.assertTrue(cleaned.startswith("# Title"))
        self.assertNotIn("key: value", cleaned)
        self.assertNotIn("{#anchor .class}", cleaned)
        self.assertNotIn("\n\n\n", cleaned)


class TitleAndWarningTests(unittest.TestCase):
    """Titles and configured directories, which is where a corpus silently surprises you."""

    def test_title_falls_back_to_a_readable_stem(self):
        self.assertEqual(title_of("no heading here", "ai-usage-policy"), "Ai Usage Policy")
        self.assertEqual(title_of("no heading here", "on_call_stipend"), "On Call Stipend")

    def test_a_heading_wins_over_the_stem(self):
        self.assertEqual(title_of("# Travel and Expenses\n\ntext", "expenses"), "Travel and Expenses")

    def test_an_empty_directory_is_reported_not_silently_dropped(self):
        seen = []
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "company-policies").mkdir()
            (base / "company-policies" / "travel.md").write_text("# Travel\n\n" + BODY, encoding="utf-8")
            (base / "admin").mkdir()                       # exists, holds nothing
            docs = convert_tree(base, ["company-policies", "admin"], COMMIT, warn=seen.append)
        self.assertEqual(len(docs), 1)
        self.assertEqual(len(seen), 1)
        self.assertIn("admin/", seen[0])


class GitExecutableTests(unittest.TestCase):
    """The git lookup must survive a PATH entry that cannot be spawned."""

    def setUp(self):
        civic._GIT_CACHE.clear()

    def tearDown(self):
        civic._GIT_CACHE.clear()

    def test_the_override_is_tried_before_path(self):
        with mock.patch.dict(os.environ, {"GIT_EXECUTABLE": sys.executable}):
            self.assertEqual(civic.git_executable(), sys.executable)

    def test_the_failure_names_the_variable_to_set(self):
        with mock.patch.dict(os.environ, {"GIT_EXECUTABLE": ""}), \
                mock.patch.object(civic.shutil, "which", return_value=None), \
                mock.patch.object(civic, "_FALLBACK_GIT", ()):
            with self.assertRaisesRegex(RuntimeError, "GIT_EXECUTABLE"):
                civic.git_executable()


if __name__ == "__main__":
    unittest.main()
