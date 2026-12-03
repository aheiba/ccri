"""GUI request boundaries, annotation preservation and graphical job execution."""
import json
import sys
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from shutil import copytree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri.dataset import build
from ccri.gui import Application, Server


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        build(self.root)
        copytree(Path(__file__).resolve().parents[1] / "config", self.root / "config")
        self.app = Application(self.root)
        self.server = Server(self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        deadline = time.monotonic() + 20
        while self.app.job["state"] == "running" and time.monotonic() < deadline:
            time.sleep(.03)
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.temporary.cleanup()

    def post(self, payload, token=True, origin=None, path="/api/start"):
        headers = {"Content-Type": "application/json", "Origin": origin or self.address}
        if token:
            headers["X-CCRI-Token"] = self.app.token
        request = Request(self.address + path, json.dumps(payload).encode(), headers)
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    def test_session_token_and_same_origin_required(self):
        for kwargs in ({"token": False}, {"origin": "http://unrelated.example"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(HTTPError) as error:
                self.post({"action": "small"}, **kwargs)
            self.assertEqual(error.exception.code, 403)
        self.assertEqual(self.app.job["state"], "idle")

    def test_browser_page_and_dataset(self):
        with urlopen(self.address) as response:
            html = response.read().decode()
            self.assertIn(self.app.token, html)
            self.assertIn("Run small demo", html)
            self.assertIn('name="ccri-token"', html)
            self.assertIn('src="/app.js"', html)
        with urlopen(self.address + "/app.js") as response:
            javascript = response.read().decode()
            self.assertIn("/api/start", javascript)
            self.assertIn("X-CCRI-Token", javascript)
        with urlopen(self.address + "/api/dataset") as response:
            self.assertEqual(len(json.load(response)["questions"]), 60)

    def test_run_paths_reject_traversal(self):
        for name in ("../config", "a/b", "..", "C:\\Windows", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.app.run_path(name)

    def test_distinct_reviewers_and_backups(self):
        payload = {"question_id": "Q01-factual", "variation": 1, "reviewer_id": "person-A", "decision": "1"}
        self.post(payload, path="/api/review")
        self.post(payload, path="/api/review")
        self.assertEqual(self.app.review_progress()["approved"], 0)
        self.post({**payload, "reviewer_id": "person-B"}, path="/api/review")
        self.assertEqual(self.app.review_progress()["approved"], 1)
        self.assertEqual(len(list(self.app.work.glob("paraphrase-review-before-*.csv"))), 3)

    def test_live_collection_requires_actual_approvals(self):
        with self.assertRaisesRegex(ValueError, "approvals missing"):
            self.app.start("collect", {"generator": "g", "judge": "j"})
        self.assertEqual(self.app.job["state"], "idle")

    def test_no_second_concurrent_job_or_shutdown(self):
        self.app.job["state"] = "running"
        try:
            with self.assertRaisesRegex(ValueError, "already running"):
                self.app.start("small", {})
            with self.assertRaises(HTTPError) as error:
                self.post({}, path="/api/shutdown")
            self.assertEqual(error.exception.code, 400)
        finally:
            self.app.job["state"] = "idle"

    def test_gui_small_demo_produces_downloadable_results(self):
        name = self.post({"action": "small"})["run"]
        deadline = time.monotonic() + 30
        while self.app.job["state"] == "running" and time.monotonic() < deadline:
            time.sleep(.03)
        self.assertEqual(self.app.job["state"], "complete", self.app.job)
        detail = self.app.details(name)
        self.assertEqual(len(detail["answers"]), 108)
        self.assertEqual(len(detail["summary"]), 4)
        self.assertIn("retrieved_passages", detail["answers"][0])
        with urlopen(self.address + f"/file?run={name}&path=analysis/results.xlsx") as response:
            self.assertEqual(response.read()[:2], b"PK")
        with self.assertRaises(HTTPError):
            urlopen(self.address + f"/file?run={name}&path=../../../config/demo.json")


class LiveStudyTests(unittest.TestCase):
    """The live CivicActions path: status, validation, and the key staying in memory."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        build(self.root)
        copytree(Path(__file__).resolve().parents[1] / "config", self.root / "config")
        self.app = Application(self.root)
        os.environ.pop("DEEPSEEK_API_KEY", None)

    def tearDown(self):
        os.environ.pop("DEEPSEEK_API_KEY", None)
        self.temporary.cleanup()

    def fake_dataset(self, questions=60):
        folder = self.root / "data-civic"
        folder.mkdir(exist_ok=True)
        (folder / "documents.json").write_text("[]", encoding="utf-8")
        (folder / "questions.json").write_text("[]" if questions == 0 else "[{}] * 0", encoding="utf-8")
        (folder / "paraphrase_review.csv").write_text(
            "question_id,variation,review_slot,reviewer_id,meaning_preserved,notes\n", encoding="utf-8")

    def test_status_is_empty_before_the_corpus_is_fetched(self):
        status = self.app.live_status()
        self.assertEqual(status["documents"], 0)
        self.assertEqual(status["questions"], 0)
        self.assertEqual(status["approved"], 0)
        self.assertEqual(status["key"], "missing")

    def test_a_run_needs_a_key(self):
        with self.assertRaisesRegex(ValueError, "API key"):
            self.app.live_config({"model": "deepseek-flash", "limit": "8"}, "run-a")

    def test_a_pasted_key_stays_in_memory_only(self):
        self.fake_dataset()
        self.app.live_config({"model": "deepseek-flash", "limit": "8", "api_key": "sk-" + "a" * 32}, "run-b")
        self.assertIn("DEEPSEEK_API_KEY", os.environ)
        written = (self.root / "work/gui/run-b.json").read_text(encoding="utf-8")
        self.assertNotIn("sk-", written)
        self.assertEqual(self.app.live_status()["key"], "environment")

    def test_a_run_needs_the_dataset(self):
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "b" * 32
        with self.assertRaisesRegex(ValueError, "corpus and the question set"):
            self.app.live_config({"model": "deepseek-flash", "limit": "8"}, "run-c")

    def test_limits_and_parallelism_are_validated(self):
        os.environ["DEEPSEEK_API_KEY"] = "sk-" + "c" * 32
        self.fake_dataset()
        for payload, message in (({"limit": "3"}, "between 8 and 60"),
                                 ({"runs": "5"}, "2 or 3"),
                                 ({"concurrency": "40"}, "between 1 and 16")):
            with self.assertRaisesRegex(ValueError, message):
                self.app.live_config({"model": "deepseek-flash", **payload}, "run-d")

    def test_a_closed_tab_is_not_a_server_error(self):
        import contextlib
        import io
        from ccri.gui import Server

        server = Server(self.app, 0)
        try:
            buffer = io.StringIO()
            with contextlib.redirect_stderr(buffer):
                try:
                    raise ConnectionAbortedError(10053, "aborted by the host")
                except ConnectionAbortedError:
                    server.handle_error(None, ("127.0.0.1", 1))
            self.assertEqual(buffer.getvalue(), "")
        finally:
            server.server_close()

    def test_a_smoke_run_is_labelled_as_such(self):
        folder = self.root / "data/outputs/civic-smoke"
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({
            "status": "evaluated", "rating_source": "human", "simulation": False,
            "smoke_test": True, "gate_bypassed": True, "responses": 8,
            "started_at": "2026-12-03T10:00:00+00:00", "started": "2026-12-03T10:00:00+00:00",
        }), encoding="utf-8")
        listed = next(r for r in self.app.inventory() if r["name"] == "civic-smoke")
        self.assertTrue(listed["smoke"])
        self.assertFalse(listed["simulation"])

    def test_fetching_an_existing_corpus_is_not_an_error(self):
        self.fake_dataset()
        (self.root / "data-civic/documents.json").write_text(
            '[{"doc_id": "d", "version": "b4f02535699245144704584e427086b3524f1c29"}]', encoding="utf-8")
        self.app._live_worker("live-corpus", {}, "")
        self.assertEqual(self.app.job["state"], "complete")
        self.assertIn("already in place", self.app.job["message"])
        self.assertIsNone(self.app.job.get("error"))

    def test_the_frozen_config_records_the_overrides(self):
        self.fake_dataset()
        path = self.app.live_config({"model": "deepseek-flash", "limit": "8", "runs": "2",
                                     "concurrency": "8", "api_key": "sk-" + "d" * 32}, "run-e")
        frozen = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(frozen["dataset_dir"], "data-civic")
        self.assertEqual(frozen["question_limit"], 8)
        self.assertEqual(frozen["runs"], 2)
        self.assertEqual(frozen["concurrency"], 8)
        self.assertEqual(frozen["generator"]["model"], "deepseek-flash")
        self.assertEqual(frozen["judge"]["backend"], "deepseek")
        self.assertNotIn("api_key", frozen["generator"])


if __name__ == "__main__":
    unittest.main()
