"""Ollama HTTP contract checks against a local stub, without language-model claims."""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ccri.judge import DIMENSIONS, quality
from ccri.providers import Ollama
from ccri.rag import Retriever, generate


class Handler(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *_):
        pass

    def reply(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply({"models": [{"name": "stub", "digest": "test-digest"}]})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, payload))
        if self.path == "/api/embed":
            self.reply({"embeddings": [[1., 0.] for _ in payload["input"]]})
        elif self.path == "/api/chat":
            content = (json.dumps({**dict.fromkeys(DIMENSIONS, .75), "justification": "test"})
                       if payload.get("format") == "json" else "A context-based answer.")
            self.reply({"model": payload["model"], "message": {"content": content}, "done": True})
        else:
            self.send_error(404)


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.client = Ollama(f"http://127.0.0.1:{cls.server.server_port}")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def test_dense_retrieval_and_generation_contract(self):
        docs = [{"doc_id": "d", "version": "1", "text": "A synthetic enterprise procedure."}]
        retriever = Retriever(docs, {"embedding": "ollama", "model": "stub-embed", "chunk_size": 30,
                                     "chunk_overlap": 0, "top_k": 1}, self.client)
        passages = retriever.retrieve("procedure?")
        answer, metadata = generate("procedure?", passages,
                                    {"backend": "ollama", "model": "stub-generator", "temperature": .4}, self.client, 17)
        self.assertEqual(answer, "A context-based answer.")
        self.assertEqual(metadata["model"], "stub-generator")
        call = Handler.requests[-1][1]
        self.assertFalse(call["stream"])
        self.assertEqual(call["options"]["seed"], 17)
        self.assertNotIn("required_claims", call["messages"][1]["content"])
        self.assertEqual(self.client.inventory()["models"][0]["digest"], "test-digest")

    def test_structured_quality_contract(self):
        q = {"variations": ["question"], "required_claims": ["claim"], "should_abstain": False}
        result = quality("answer", q, [], {"backend": "ollama", "model": "stub-judge", "temperature": 0}, self.client, 5)
        self.assertEqual(result["correctness"], .75)
        self.assertEqual(Handler.requests[-1][1]["format"], "json")


if __name__ == "__main__":
    unittest.main()
