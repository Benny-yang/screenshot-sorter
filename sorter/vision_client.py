"""Talk to a local Ollama server running a vision model."""

import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

from sorter.categories import build_response_schema

DEFAULT_MODEL = "qwen3-vl:8b-instruct"
DEFAULT_BASE_URL = "http://localhost:11434"


class OllamaUnavailableError(RuntimeError):
    """Ollama is not running or the model is not installed; the whole run must stop."""


class OllamaRequestError(RuntimeError):
    """One recognition request failed; other images can still be tried."""


class VisionClient(Protocol):
    def recognize(self, image_bytes: bytes, prompt: str) -> str:
        """Return the model's raw text answer for one image."""


@dataclass
class OllamaVisionClient:
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = 300.0
    _schema: dict = field(default_factory=build_response_schema, init=False, repr=False)

    def check_ready(self) -> None:
        try:
            tags = self._request_json("GET", "/api/tags", timeout_seconds=10)
        except (urllib.error.URLError, OSError) as error:
            raise OllamaUnavailableError(
                f"連不到 Ollama（{self.base_url}）。請先執行：brew services start ollama"
            ) from error
        installed = {model.get("name") for model in tags.get("models", [])}
        if self.model not in installed:
            raise OllamaUnavailableError(
                f"Ollama 裡沒有模型 {self.model}。請先執行：ollama pull {self.model}"
            )

    def recognize(self, image_bytes: bytes, prompt: str) -> str:
        message = {
            "role": "user",
            "content": prompt,
            "images": [base64.b64encode(image_bytes).decode("ascii")],
        }
        return self._chat(message, self._schema)

    def complete_json(self, prompt: str, schema: dict) -> str:
        """Text-only request; used when the needed information was already extracted."""
        return self._chat({"role": "user", "content": prompt}, schema)

    def _chat(self, message: dict, schema: dict) -> str:
        body = {
            "model": self.model,
            "messages": [message],
            "format": schema,
            "stream": False,
            "think": False,
            # The answer is a short JSON object; the cap stops a runaway generation early.
            "options": {"temperature": 0, "num_predict": 512},
        }
        try:
            reply = self._request_json("POST", "/api/chat", body, self.timeout_seconds)
        except urllib.error.HTTPError as error:
            error.close()
            raise OllamaRequestError(f"Ollama 回應 HTTP {error.code}") from error
        except (urllib.error.URLError, OSError) as error:
            raise OllamaRequestError(f"Ollama 請求失敗：{error}") from error
        try:
            return reply["message"]["content"]
        except (KeyError, TypeError) as error:
            raise OllamaRequestError("Ollama 回應缺少 message.content") from error

    def _request_json(
        self, method: str, path: str, body: dict | None = None, timeout_seconds: float = 10
    ) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return json.loads(response.read())
