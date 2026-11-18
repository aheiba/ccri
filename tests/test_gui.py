"""GUI request boundaries, annotation preservation and graphical job execution."""
import json
import sys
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


if __name__ == "__main__":
    unittest.main()
