"""Minimal LLM client for API mode — stdlib only, no vendor SDKs.

Providers (config.yaml → llm):
- anthropic : Anthropic Messages API (optionally with the web-search server tool for research)
- openai    : any OpenAI-compatible /chat/completions endpoint (OpenAI, Gemini, OpenRouter, Ollama, vLLM, ...)
- mock      : canned responses, for tests and offline demos

Security:
- API keys come only from the environment variable named in config (`api_key_env`) or the git-ignored `.env`;
  they are sent only in request headers and redacted from error messages.
- Endpoints must be HTTPS (plain HTTP only to localhost); TLS certificates are verified (urllib default).
- `llm.max_calls_per_run` caps API calls per pipeline run (cost / runaway-loop guard).
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from common import ROOT, setting


def load_dotenv(path=None) -> None:
    """KEY=value lines from .env into os.environ (existing variables win)."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class LLMError(RuntimeError):
    pass


LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def check_endpoint(base_url: str) -> str:
    """Only HTTPS, except plain HTTP to this machine (e.g. Ollama). Returns the host."""
    u = urllib.parse.urlparse(base_url)
    host = (u.hostname or "").lower()
    if not host:
        raise LLMError(f"Invalid base_url {base_url!r}")
    if u.scheme == "https" or (u.scheme == "http" and host in LOOPBACK):
        return host
    raise LLMError(f"Refusing {base_url!r}: API keys and your profile are only sent over HTTPS "
                   "(plain HTTP is allowed for localhost only).")


class LLM:
    """`complete(system, user, stage=..., web_search=False) -> str`."""

    def __init__(self, provider: str | None = None, model: str | None = None):
        load_dotenv()
        self.provider = provider or setting("llm.provider", "anthropic")
        self.cfg = dict(setting(f"llm.providers.{self.provider}", {}) or {})
        self.model = model or self.cfg.get("model")
        self.max_tokens = int(setting("llm.max_tokens", 8000))
        self.temperature = setting("llm.temperature", None)
        self.timeout = int(setting("llm.timeout_s", 300))
        self.max_calls = int(setting("llm.max_calls_per_run", 25))
        self.calls = 0
        if self.provider not in ("anthropic", "openai"):
            raise LLMError(f"Unknown provider {self.provider!r}. Use anthropic or openai (any OpenAI-compatible API).")
        if not self.model:
            raise LLMError(f"No model set for provider {self.provider!r} (config llm.providers.{self.provider}.model)")
        default_base = "https://api.anthropic.com/v1" if self.provider == "anthropic" else "https://api.openai.com/v1"
        self.base_url = self.cfg.get("base_url", default_base)
        self.host = check_endpoint(self.base_url)
        key_env = self.cfg.get("api_key_env", "")
        self.api_key = os.environ.get(key_env, "") if key_env else ""
        if not self.api_key and self.host in LOOPBACK:
            self.api_key = "local"  # local servers (Ollama, vLLM) ignore the key
        if not self.api_key:
            raise LLMError(f"Set the {key_env or 'API key'} environment variable (or put it in .env).")

    # ------------------------------------------------------------------ public
    def complete(self, system: str, user: str, stage: str = "", web_search: bool = False) -> str:
        self.calls += 1
        if self.calls > self.max_calls:
            raise LLMError(f"Stopped: more than llm.max_calls_per_run ({self.max_calls}) API calls in one run.")
        if self.provider == "anthropic":
            return self._anthropic(system, user, web_search and bool(self.cfg.get("web_search", True)))
        return self._openai(system, user)

    def describe(self) -> str:
        return f"{self.provider}:{self.model} @ {self.host}"

    def _redact(self, text: str) -> str:
        return text.replace(self.api_key, "***") if self.api_key and len(self.api_key) > 4 else text

    # ------------------------------------------------------------------ providers
    def _post(self, url: str, body: dict, headers: dict) -> dict:
        data = json.dumps(body).encode()
        for attempt in range(4):
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                detail = self._redact(e.read().decode("utf-8", "replace")[:500])
                if e.code in (429, 500, 502, 503, 504, 529) and attempt < 3:
                    time.sleep(2 ** attempt * 3)
                    continue
                raise LLMError(f"{self.provider} HTTP {e.code}: {detail}") from None
            except urllib.error.URLError as e:
                if attempt < 3:
                    time.sleep(2 ** attempt * 3)
                    continue
                raise LLMError(self._redact(f"{self.provider} unreachable: {e.reason}")) from None
        raise LLMError("unreachable")

    def _anthropic(self, system: str, user: str, web_search: bool) -> str:
        url = self.base_url.rstrip("/") + "/messages"
        headers = {"x-api-key": self.api_key, "anthropic-version": self.cfg.get("api_version", "2023-06-01")}
        messages = [{"role": "user", "content": user}]
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": system, "messages": messages}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if web_search:
            body["tools"] = [{"type": self.cfg.get("web_search_tool", "web_search_20250305"), "name": "web_search",
                              "max_uses": int(self.cfg.get("web_search_max_uses", 8))}]
        texts: list[str] = []
        for _ in range(6):  # server tools may pause a long turn; continue it
            resp = self._post(url, body, headers)
            texts += [b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text"]
            if resp.get("stop_reason") != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp["content"]}]
            body["messages"] = messages
        return "".join(texts).strip()

    def _openai(self, system: str, user: str) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        body = {"model": self.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                self.cfg.get("token_param", "max_tokens"): self.max_tokens}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        resp = self._post(url, body, {"Authorization": f"Bearer {self.api_key}"})
        try:
            return (resp["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError) as e:
            raise LLMError(f"Unexpected response shape: {str(resp)[:300]}") from e


class MockLLM:
    """Offline stand-in: `responder(stage, system, user) -> str`."""

    provider = "mock"
    model = "mock"

    def __init__(self, responder: Callable[[str, str, str], str]):
        self.responder = responder
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str, stage: str = "", web_search: bool = False) -> str:
        self.calls.append((stage, user))
        return self.responder(stage, system, user)

    def describe(self) -> str:
        return "mock"


# ---------------------------------------------------------------------- output parsing

def extract_block(text: str, langs: tuple[str, ...]) -> str | None:
    """Content of the first ```lang fenced block (lang in langs), else None."""
    for lang in langs:
        m = re.search(rf"```{lang}[^\n]*\n(.*?)```", text, re.S | re.I)
        if m:
            return m.group(1).strip()
    return None


def extract_json(text: str):
    block = extract_block(text, ("json",))
    candidates = [block] if block else []
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        candidates.append(m.group(0))
    for c in candidates:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
    raise LLMError("Model did not return valid JSON.")
