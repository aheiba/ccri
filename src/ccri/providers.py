"""Local Ollama API adapter. No API secrets or third-party SDK required."""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class Ollama:
    """Explicit failures and bounded retries; never silently substitute mock output."""

    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def post(self, route: str, payload: dict) -> dict:
        request = Request(self.url + route, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=180) as response:
                    result = json.load(response)
                if "error" in result:
                    raise RuntimeError(result["error"])
                return result
            except (HTTPError, URLError, TimeoutError) as exc:
                if attempt == 2:
                    raise RuntimeError(f"Ollama request failed at {route}") from exc
                time.sleep(2 ** attempt)
        raise RuntimeError("Unreachable")

    def chat(self, model: str, system: str, user: str, temperature: float, seed: int,
             json_output: bool = False) -> tuple[str, dict]:
        payload = {"model": model, "stream": False,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "options": {"temperature": temperature, "seed": seed}}
        if json_output:
            payload["format"] = "json"
        result = self.post("/api/chat", payload)
        return result["message"]["content"], {k: v for k, v in result.items() if k != "message"}

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        return self.post("/api/embed", {"model": model, "input": texts})["embeddings"]

    def inventory(self) -> dict:
        """Capture installed model digests for provenance; server must be reachable."""
        with urlopen(self.url + "/api/tags", timeout=30) as response:
            return json.load(response)
