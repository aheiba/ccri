"""DeepSeek adapter contract tests against an in-process HTTP stub.

No real API calls are made and no API key is needed: the stub records the
requests it receives and answers with canned payloads. These tests pin the
behaviours the live run depends on: the key comes from the environment, the
thinking mode is sent in the body, empty-content replies are errors, only
transient HTTP statuses are retried, and JSON mode sets response_format.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri.deepseek import DeepSeek


class Stub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"   # close each connection, so no socket outlives the test
    requests = []
    plan = []  # list of (status, body) consumed one per request

    def do_POST(self):  # noqa: N802 - stdlib naming
        length = int(self.headers.get("Content-Length", 0))
        Stub.requests.append({"path": self.path,
                              "authorization": self.headers.get("Authorization"),
                              "body": json.loads(self.rfile.read(length) or b"{}")})
        status, payload = Stub.plan.pop(0)
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def completion(content: str, reasoning: str | None = None) -> dict:
    message = {"content": content}
    if reasoning is not None:
        message["reasoning_content"] = reasoning
    return {"model": "deepseek-flash", "choices": [{"message": message}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}}


class DeepSeekTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Stub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()   # release the listening socket before the interpreter exits

    def setUp(self):
        Stub.requests, Stub.plan = [], []
        os.environ["DEEPSEEK_TEST_KEY"] = "test-key-not-a-secret"
        self.config = {"backend": "deepseek", "model": "deepseek-flash", "base_url": self.url,
                       "api_key_env": "DEEPSEEK_TEST_KEY", "thinking": "disabled",
                       "temperature": 0.0, "max_tokens": 300, "timeout": 10, "retries": 3}
        self.client = DeepSeek(self.config)

    def tearDown(self):
        os.environ.pop("DEEPSEEK_TEST_KEY", None)

    def chat(self, **kwargs):
        return self.client.chat("deepseek-flash", "system", "user", 0.0, 123, **kwargs)

    def test_sends_key_thinking_and_usage_metadata(self):
        Stub.plan = [(200, completion("answer text"))]
        content, metadata = self.chat()
        self.assertEqual(content, "answer text")
        sent = Stub.requests[0]
        self.assertEqual(sent["path"], "/chat/completions")
        self.assertEqual(sent["authorization"], "Bearer test-key-not-a-secret")
        self.assertEqual(sent["body"]["thinking"], {"type": "disabled"})
        self.assertEqual(sent["body"]["temperature"], 0.0)
        self.assertNotIn("seed", sent["body"])
        self.assertEqual(metadata["provider"], "deepseek")
        self.assertEqual(metadata["model_returned"], "deepseek-flash")
        self.assertIsNone(metadata["seed"])
        self.assertEqual(metadata["total_tokens"], 18)

    def test_json_mode_sets_response_format(self):
        Stub.plan = [(200, completion('{"correctness": 1}'))]
        self.chat(json_output=True)
        self.assertEqual(Stub.requests[0]["body"]["response_format"], {"type": "json_object"})

    def test_empty_content_with_reasoning_is_an_error(self):
        Stub.plan = [(200, completion("", reasoning="long chain"))]
        with self.assertRaisesRegex(RuntimeError, "reasoning only"):
            self.chat()

    def test_auth_failure_is_not_retried(self):
        Stub.plan = [(401, {"error": "bad key"})]
        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            self.chat()
        self.assertEqual(len(Stub.requests), 1)

    def test_transient_status_is_retried(self):
        Stub.plan = [(429, {"error": "slow down"}), (200, completion("ok"))]
        content, metadata = self.chat()
        self.assertEqual(content, "ok")
        self.assertEqual(metadata["attempt"], 2)

    def test_missing_env_key_names_the_variable(self):
        del os.environ["DEEPSEEK_TEST_KEY"]
        with self.assertRaisesRegex(RuntimeError, "DEEPSEEK_TEST_KEY"):
            self.chat()
        self.assertEqual(len(Stub.requests), 0)

    def test_adapter_transports_and_the_judge_validates(self):
        # The adapter returns the body verbatim; structured-output validation
        # happens in judge.validate_quality and the consistency relation check.
        Stub.plan = [(200, completion('not json'))]
        content, _ = self.chat(json_output=True)
        self.assertEqual(content, "not json")


if __name__ == "__main__":
    unittest.main()
