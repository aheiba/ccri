"""DeepSeek adapter: OpenAI-compatible chat completions over stdlib HTTP.

Same contract as the Ollama adapter: explicit failures, bounded retries, and
never a silent substitution of mock output. The API key is read from the
environment variable named by ``api_key_env``; it is never logged, never
written to a run manifest and never sent anywhere except the configured
``base_url``.

Two provider behaviours this adapter is written around:

* A thinking-capable model must be asked to answer directly
  (``thinking: {"type": "disabled"}``), otherwise the reply can arrive with
  empty ``content`` and the reasoning in a separate ``reasoning_content``
  field. An empty answer is an error here, not an abstention.
* DeepSeek accepts no seed. A run is reproducible in design and inputs, not
  bit-for-bit. ``chat`` keeps the Ollama signature (including ``seed``) so the
  pipeline code is provider-agnostic; the seed is recorded as null in the
  returned metadata and temperature is the declared source of variation.
"""
from __future__ import annotations

import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class DeepSeek:
    """One adapter instance per generator/judge configuration section."""

    def __init__(self, config: dict):
        self.model = config["model"]
        self.base_url = config.get("base_url", "https://api.deepseek.com").rstrip("/")
        self.api_key_env = config.get("api_key_env", "DEEPSEEK_API_KEY")
        self.thinking = str(config.get("thinking", "disabled")).lower()
        self.max_tokens = int(config.get("max_tokens", 400))
        self.timeout = int(config.get("timeout", 120))
        self.retries = int(config.get("retries", 4))

    def _key(self) -> str:
        key = os.environ.get(self.api_key_env, "")
        if not key:
            raise RuntimeError(
                f"Set {self.api_key_env} in the environment before using the deepseek backend")
        return key

    def chat(self, model: str, system: str, user: str, temperature: float, seed: int,
             json_output: bool = False) -> tuple[str, dict]:
        """Same signature as Ollama.chat; ``model`` overrides the configured model.

        ``seed`` is accepted for signature compatibility only: DeepSeek does not
        accept one. The returned metadata records it as null.
        """
        payload = {"model": model or self.model, "stream": False,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": user}],
                   "temperature": temperature, "max_tokens": self.max_tokens}
        if self.thinking in ("disabled", "enabled"):
            # DeepSeek reads this from the request body.
            payload["thinking"] = {"type": self.thinking}
        if json_output:
            payload["response_format"] = {"type": "json_object"}
        body = json.dumps(payload).encode()
        started = time.time()
        attempt, delay, last = 0, 2.0, None
        while attempt < self.retries:
            attempt += 1
            request = Request(self.base_url + "/chat/completions", body,
                              {"Content-Type": "application/json",
                               "Accept-Encoding": "identity",
                               "Authorization": f"Bearer {self._key()}"})
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    result = json.load(response)
                break
            except HTTPError as exc:
                last = exc
                # A 400 or 401 is a bug or a bad key, not weather: do not retry it.
                if exc.code not in RETRY_STATUS or attempt == self.retries:
                    raise RuntimeError(
                        f"DeepSeek request failed with HTTP {exc.code} at /chat/completions") from exc
            except (URLError, TimeoutError) as exc:
                last = exc
                if attempt == self.retries:
                    raise RuntimeError("DeepSeek request failed at /chat/completions") from exc
            time.sleep(delay)
            delay *= 2
        else:  # pragma: no cover - the loop either breaks or raises
            raise RuntimeError(f"DeepSeek request failed after {self.retries} attempts: {last}")
        message = result["choices"][0]["message"]
        content = message.get("content") or ""
        if not content.strip():
            reasoning = message.get("reasoning_content")
            raise RuntimeError(
                "DeepSeek returned no answer content"
                + (" (reasoning only; check that thinking is disabled)" if reasoning else ""))
        usage = result.get("usage") or {}
        metadata = {"provider": "deepseek", "model_requested": payload["model"],
                    "model_returned": result.get("model") or payload["model"],
                    "thinking": self.thinking, "seed": None, "attempt": attempt,
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "total_tokens": usage.get("total_tokens"),
                    "seconds": round(time.time() - started, 2)}
        return content, metadata


def client_for(section: dict, ollama_url: str):
    """Return the provider client for a generator/judge config section.

    Mock sections get the Ollama client as a harmless placeholder: the mock
    code paths never call it, and constructing it performs no network access,
    so offline demonstrations keep working exactly as before.
    """
    from .providers import Ollama
    if section.get("backend") == "deepseek":
        return DeepSeek(section)
    return Ollama(ollama_url)
