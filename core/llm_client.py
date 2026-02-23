"""LLM client — simplified from Reg2Req_Excel_Pipeline.

Supports OpenAI (GPT-4.1-mini) and Gemini (2.5-flash) via OpenAI-compatible API.
Both use structured outputs with Pydantic models.
"""
import collections
import json
import logging
import os
import threading
import time
from typing import Optional, Type

from pydantic import BaseModel

logger = logging.getLogger(__name__)


def _get_secret(key: str) -> str:
    """Get secret from st.secrets (Streamlit Cloud) or os.environ (.env local)."""
    # Try Streamlit secrets first (works on Community Cloud)
    try:
        import streamlit as st
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    # Fallback to environment variable
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    return os.environ.get(key, "")


# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------

class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(self, max_rpm: int = 450):
        self.max_rpm = max_rpm
        self.window = 60.0
        self._timestamps: collections.deque = collections.deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._timestamps and self._timestamps[0] <= now - self.window:
                    self._timestamps.popleft()
                if len(self._timestamps) < self.max_rpm:
                    self._timestamps.append(now)
                    return
                wait = self._timestamps[0] - (now - self.window) + 0.05
            time.sleep(wait)


# ---------------------------------------------------------------------------
# OpenAI client
# ---------------------------------------------------------------------------

class OpenAIClient:
    """Client for OpenAI API (GPT-4.1-mini etc.)."""

    def __init__(self, api_key: str | None = None, model: str = "gpt-4.1-mini",
                 max_tokens: int = 4096, temperature: float = 0.0, max_rpm: int = 450):
        self.api_key = api_key or _get_secret("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY not set")

        import openai
        self._client = openai.OpenAI(api_key=self.api_key)
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._rate_limiter = SlidingWindowRateLimiter(max_rpm=max_rpm)
        logger.info("OpenAI client ready: model=%s", self._model)

    @property
    def model(self) -> str:
        return self._model

    def chat(self, system_prompt: str, user_prompt: str,
             response_schema: Optional[Type[BaseModel]] = None,
             max_tokens: Optional[int] = None) -> dict:
        tokens = max_tokens or self._max_tokens
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        self._rate_limiter.acquire()

        for attempt in range(5):
            try:
                if response_schema is not None:
                    response = self._client.beta.chat.completions.parse(
                        model=self._model, messages=messages,
                        max_tokens=tokens, temperature=self._temperature,
                        response_format=response_schema,
                    )
                    msg = response.choices[0].message
                    if msg.refusal:
                        return {}
                    return msg.parsed.model_dump() if msg.parsed else {}
                else:
                    response = self._client.chat.completions.create(
                        model=self._model, messages=messages,
                        max_tokens=tokens, temperature=self._temperature,
                        response_format={"type": "json_object"},
                    )
                    return json.loads(response.choices[0].message.content)
            except json.JSONDecodeError:
                if attempt < 4:
                    time.sleep(1)
                    continue
                return {}
            except Exception as e:
                err = str(e).lower()
                if ("rate" in err or "429" in err) and attempt < 4:
                    time.sleep(min(5 * (3 ** attempt), 60))
                    continue
                if ("timeout" in err or "502" in err or "503" in err) and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise


# ---------------------------------------------------------------------------
# Gemini client (via OpenAI-compatible endpoint)
# ---------------------------------------------------------------------------

class GeminiClient:
    """Client for Gemini via OpenAI-compatible API.

    Supports 1M token context window for long-context extraction.
    """

    def __init__(self, api_key: str | None = None, model: str = "gemini-2.5-flash",
                 max_tokens: int = 8192, temperature: float = 0.0, max_rpm: int = 250):
        self.api_key = api_key or _get_secret("GEMINI_API_KEY")
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY not set")

        import openai
        self._client = openai.OpenAI(
            api_key=self.api_key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        )
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._rate_limiter = SlidingWindowRateLimiter(max_rpm=max_rpm)
        logger.info("Gemini client ready: model=%s", self._model)

    @property
    def model(self) -> str:
        return self._model

    def chat(self, system_prompt: str, user_prompt: str,
             response_schema: Optional[Type[BaseModel]] = None,
             max_tokens: Optional[int] = None) -> dict:
        tokens = max_tokens or self._max_tokens
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        self._rate_limiter.acquire()

        for attempt in range(5):
            try:
                # Gemini: skip structured outputs, use JSON mode directly
                # (structured outputs often truncate with thinking models)
                response = self._client.chat.completions.create(
                    model=self._model, messages=messages,
                    max_tokens=tokens, temperature=self._temperature,
                    response_format={"type": "json_object"},
                )
                content = response.choices[0].message.content
                if content:
                    return json.loads(content)
                return {}
            except json.JSONDecodeError:
                if attempt < 4:
                    time.sleep(1)
                    continue
                return {}
            except Exception as e:
                err = str(e).lower()
                if "length limit" in err:
                    logger.warning("Response truncated: %s", e)
                    return {}
                if ("rate" in err or "429" in err) and attempt < 4:
                    import re
                    m = re.search(r"retry in (\d+(?:\.\d+)?)s", err)
                    wait = int(float(m.group(1))) + 2 if m else min(15 * (2 ** attempt), 90)
                    time.sleep(wait)
                    continue
                if ("timeout" in err or "502" in err or "503" in err) and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_client(provider: str = "gemini", **kwargs):
    """Create LLM client by provider name."""
    if provider == "openai":
        return OpenAIClient(**kwargs)
    elif provider == "gemini":
        return GeminiClient(**kwargs)
    else:
        raise ValueError(f"Unknown provider: {provider!r}. Use 'openai' or 'gemini'.")
