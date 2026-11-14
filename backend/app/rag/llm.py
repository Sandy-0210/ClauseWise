"""
Step 5.4 — the LLM layer: one small interface, several providers (decision D1).

    llm = get_llm()                                    LLM_PROVIDER = ollama (default) | gemini | fake
    text = llm.generate(system, messages)              the whole answer at once
    for piece in llm.stream(system, messages): ...     the answer as it is written (chat, step 5.5)

`messages` are [{"role": "user" | "assistant", "content": "..."}], oldest first.
`json_schema` (generate only, step 6.2): the reply must be JSON matching this schema — Ollama and Gemini
enforce it while generating, so the reply always parses and enum fields only hold allowed values.

- Ollama (default): a local model server (http://localhost:11434). Free, works offline, and the
  contract text never leaves the machine. Models are pulled once: `ollama pull llama3.2`.
- Gemini (optional): Google's API. Needs GEMINI_API_KEY in .env, internet, and sends the passages
  to Google — only use it for documents you're allowed to share.
- Fake: scripted answers for tests, so the test suite never calls a real model.

Every failure becomes an LLMError with a code and a message that is safe to show the user; the
details (URLs, status codes, bodies) go to the log only. API keys are never logged.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Protocol

import httpx2 as httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class LLM(Protocol):
    name: str

    def generate(self, system: str, messages: list[dict], json_schema: dict | None = None) -> str: ...

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]: ...


def _unavailable(provider: str, exc: Exception) -> LLMError:
    logger.warning("%s is unreachable: %s", provider, exc)
    if provider == "Ollama":
        return LLMError("LLM_UNAVAILABLE", "The local AI model isn't running. Start Ollama (`ollama serve`) and try again.")
    return LLMError("LLM_UNAVAILABLE", "The AI service can't be reached right now. Try again in a moment.")


def _timeout(seconds: float) -> LLMError:
    return LLMError("LLM_TIMEOUT", f"The AI model took longer than {seconds:.0f} s to answer. Try a shorter question or try again.")


# ---------- Ollama ----------


class OllamaLLM:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.name = f"ollama:{settings.llm_model}"
        self.model, self.settings = settings.llm_model, settings
        self.client = client or httpx.Client(base_url=settings.ollama_base_url, timeout=settings.llm_timeout_seconds)

    def _body(self, system: str, messages: list[dict], stream: bool, json_schema: dict | None = None) -> dict:
        s = self.settings
        body = {"model": self.model, "stream": stream, "keep_alive": "30m",  # stay loaded: the first load takes seconds
                "messages": [{"role": "system", "content": system}, *messages],
                "options": {"temperature": 0 if json_schema else s.llm_temperature, "num_predict": s.llm_max_tokens,
                            "num_ctx": s.llm_context_tokens}}
        if json_schema:
            body["format"] = json_schema
        return body

    def _check(self, response: httpx.Response) -> None:
        if response.status_code == 404:
            raise LLMError("LLM_MODEL_MISSING", f"The AI model '{self.model}' isn't downloaded. Run: ollama pull {self.model}")
        if response.status_code >= 400:
            logger.error("Ollama answered %s: %s", response.status_code, response.text[:300])
            raise LLMError("LLM_ERROR", "The AI model could not answer. Try again.")

    def generate(self, system: str, messages: list[dict], json_schema: dict | None = None) -> str:
        try:
            response = self.client.post("/api/chat", json=self._body(system, messages, stream=False, json_schema=json_schema))
        except httpx.TimeoutException:
            raise _timeout(self.settings.llm_timeout_seconds) from None
        except httpx.TransportError as exc:
            raise _unavailable("Ollama", exc) from None
        self._check(response)
        return response.json()["message"]["content"]

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        try:
            with self.client.stream("POST", "/api/chat", json=self._body(system, messages, stream=True)) as response:
                if response.status_code >= 400:
                    response.read()
                    self._check(response)
                for line in response.iter_lines():  # one JSON object per line
                    if line.strip():
                        part = json.loads(line)
                        if part.get("error"):
                            logger.error("Ollama stream error: %s", part["error"])
                            raise LLMError("LLM_ERROR", "The AI model stopped with an error. Try again.")
                        if text := part.get("message", {}).get("content"):
                            yield text
        except httpx.TimeoutException:
            raise _timeout(self.settings.llm_timeout_seconds) from None
        except httpx.TransportError as exc:
            raise _unavailable("Ollama", exc) from None


# ---------- Gemini ----------


class GeminiLLM:
    """Google's Generative Language REST API. The key goes in a header, never in the URL (URLs end up in logs)."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
            raise LLMError("LLM_NOT_CONFIGURED", "LLM_PROVIDER is gemini, but GEMINI_API_KEY is not set in backend/.env.")
        self.name = f"gemini:{settings.gemini_model}"
        self.model, self.settings = settings.gemini_model, settings
        self.client = client or httpx.Client(base_url=self.BASE_URL, timeout=settings.llm_timeout_seconds,
                                             headers={"x-goog-api-key": settings.gemini_api_key.get_secret_value()})

    def _body(self, system: str, messages: list[dict], json_schema: dict | None = None) -> dict:
        s = self.settings
        config = {"temperature": 0 if json_schema else s.llm_temperature, "maxOutputTokens": s.llm_max_tokens}
        if json_schema:
            config |= {"responseMimeType": "application/json", "responseSchema": json_schema}
        return {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                             for m in messages],
                "generationConfig": config}

    def _check(self, response: httpx.Response) -> None:
        if response.status_code in (401, 403):
            raise LLMError("LLM_NOT_CONFIGURED", "The Gemini API key was refused. Check GEMINI_API_KEY in backend/.env.")
        if response.status_code == 429:
            raise LLMError("LLM_BUSY", "The AI service's free quota is used up for now. Try again later.")
        if response.status_code >= 400:
            logger.error("Gemini answered %s: %s", response.status_code, response.text[:300])
            raise LLMError("LLM_ERROR", "The AI service could not answer. Try again.")

    @staticmethod
    def _text(data: dict) -> str:
        candidates = data.get("candidates") or [{}]
        return "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))

    def generate(self, system: str, messages: list[dict], json_schema: dict | None = None) -> str:
        try:
            response = self.client.post(f"/models/{self.model}:generateContent", json=self._body(system, messages, json_schema))
        except httpx.TimeoutException:
            raise _timeout(self.settings.llm_timeout_seconds) from None
        except httpx.TransportError as exc:
            raise _unavailable("Gemini", exc) from None
        self._check(response)
        return self._text(response.json())

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        try:
            with self.client.stream("POST", f"/models/{self.model}:streamGenerateContent", params={"alt": "sse"},
                                    json=self._body(system, messages)) as response:
                if response.status_code >= 400:
                    response.read()
                    self._check(response)
                for line in response.iter_lines():  # Server-Sent Events: "data: {...}"
                    if line.startswith("data:"):
                        if text := self._text(json.loads(line[5:])):
                            yield text
        except httpx.TimeoutException:
            raise _timeout(self.settings.llm_timeout_seconds) from None
        except httpx.TransportError as exc:
            raise _unavailable("Gemini", exc) from None


# ---------- Fake (tests) ----------


class FakeLLM:
    """Answers from a script, and remembers every prompt it was given."""

    def __init__(self, answers: list[str] | None = None, error: LLMError | None = None):
        self.name = "fake"
        self.answers, self.error, self.calls = list(answers or ["The notice period is two (2) months [1]."]), error, []

    def generate(self, system: str, messages: list[dict], json_schema: dict | None = None) -> str:
        self.calls.append({"system": system, "messages": messages, "json_schema": json_schema})
        if self.error:
            raise self.error
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        text = self.generate(system, messages)
        for i in range(0, len(text), 8):
            yield text[i:i + 8]


def get_llm(settings: Settings | None = None) -> LLM:
    s = settings or get_settings()
    if s.llm_provider == "ollama":
        return OllamaLLM(s)
    if s.llm_provider == "gemini":
        return GeminiLLM(s)
    if s.llm_provider == "fake":
        return FakeLLM()
    raise LLMError("LLM_NOT_CONFIGURED", f"Unknown LLM_PROVIDER '{s.llm_provider}' (use ollama, gemini or fake).")
