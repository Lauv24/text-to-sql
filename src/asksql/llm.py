"""Minimal OpenAI-compatible chat client for the local gateways (FreeLLMAPI, OmniRoute) and Google AI Studio.

No SDK: one POST to {base_url}/chat/completions with the standard library. Keys are never stored in the
project: an endpoint names the *environment variable* that holds its key, and on Windows the user-level
variable is read from the registry if this process started before the variable was set.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class Endpoint:
    name: str
    base_url: str
    key_env: str  # name of the environment variable that holds the API key


ENDPOINTS = {
    "freellmapi": Endpoint("freellmapi", "http://127.0.0.1:31415/v1", "FREELLMAPI_KEY"),
    "omniroute": Endpoint("omniroute", "http://localhost:20128/v1", "OMNIROUTE_API_KEY"),
    "aistudio": Endpoint("aistudio", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "groq": Endpoint("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "xai": Endpoint("xai", "https://api.x.ai/v1", "XAI_API_KEY"),
    "nvidia": Endpoint("nvidia", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
}


def _api_key(var: str) -> str:
    val = os.environ.get(var)
    if not val and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                val = winreg.QueryValueEx(k, var)[0]
        except OSError:
            val = None
    if not val:
        raise RuntimeError(f"environment variable {var} is not set")
    return val


@dataclass
class ChatResult:
    text: str
    model_requested: str
    model_served: str  # what the gateway says it actually used (routers can substitute)
    endpoint: str
    seconds: float
    usage: dict


class LLMError(RuntimeError):
    pass


def chat(messages: list[dict], model: str, endpoint: str = "freellmapi", temperature: float = 0.0,
         max_tokens: int = 1024, timeout: float = 120, retries: int = 4) -> ChatResult:
    """One chat completion. Retries 429/5xx and timeouts with exponential backoff (2, 4, 8, 16 s)."""
    ep = ENDPOINTS[endpoint]
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature,
                       "max_tokens": max_tokens}).encode("utf-8")
    req = urllib.request.Request(f"{ep.base_url}/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          # Groq's Cloudflare front rejects urllib's default agent (error 1010)
                                          "User-Agent": "text-to-sql/0.1",
                                          "Authorization": f"Bearer {_api_key(ep.key_env)}"})
    last = None
    for attempt in range(retries + 1):
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            msg = data["choices"][0]["message"]
            text = msg.get("content") or ""
            return ChatResult(text.strip(), model, data.get("model", model), endpoint,
                              time.perf_counter() - t0, data.get("usage") or {})
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300]!r}"
            if e.code not in (408, 429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError) as e:
            last = f"{type(e).__name__}: {e}"
        if attempt < retries:
            time.sleep(2 ** (attempt + 1))
    raise LLMError(f"{endpoint}/{model} failed: {last}")
