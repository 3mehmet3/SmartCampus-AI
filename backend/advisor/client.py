import logging
import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Protocol

import httpx

log = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "google/gemma-4-26b-a4b-it:free"
TEMPERATURE = 0.2
MAX_TOKENS = 1500


@dataclass(frozen=True)
class LLMResult:
    text: str | None
    used_model: str | None
    status: str
    error: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int | None
    cached: bool


class LLMClient(Protocol):
    async def complete(self, system: str, user: str, context_hash: str) -> LLMResult: ...


class OpenRouterClient:
    def __init__(
        self,
        api_key: str | None,
        model: str,
        fallback_models: Sequence[str],
        timeout_s: float,
        daily_budget: int,
        today: Callable[[], date],
    ) -> None:
        self._api_key = api_key or None
        self.model = model
        self.fallback_models = tuple(fallback_models)
        self.timeout_s = timeout_s
        self.daily_budget = daily_budget
        self._today = today
        self._cache: dict[str, LLMResult] = {}
        self._day: date | None = None
        self._used = 0

    def __repr__(self) -> str:
        key = "set" if self._api_key else "missing"
        return (
            f"OpenRouterClient(model={self.model!r}, "
            f"fallbacks={self.fallback_models!r}, key={key})"
        )

    async def complete(self, system: str, user: str, context_hash: str) -> LLMResult:
        if self._api_key is None:
            return _failed("disabled", "no OPENROUTER_API_KEY")
        if context_hash in self._cache:
            return replace(self._cache[context_hash], cached=True)
        if self._day != self._today():
            self._day, self._used = self._today(), 0
        if self._used >= self.daily_budget:
            log.info("llm daily budget of %d requests used up", self.daily_budget)
            return _failed("budget_exceeded", f"daily budget of {self.daily_budget} used up")
        self._used += 1

        payload: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "usage": {"include": True},
        }
        if self.fallback_models:
            payload["models"] = [self.model, *self.fallback_models]

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as http:
                response = await http.post(
                    OPENROUTER_URL,
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                )
        except httpx.TimeoutException:
            log.warning("llm request timed out after %.0f s", self.timeout_s)
            return _failed("timeout", f"no answer in {self.timeout_s} s", started)
        except httpx.HTTPError as exc:
            log.warning("llm request failed: %s", type(exc).__name__)
            return _failed("http_error", type(exc).__name__, started)

        if response.status_code == 429:
            return _failed("rate_limited", "HTTP 429", started)
        if response.status_code >= 400:
            log.warning("llm request returned HTTP %d", response.status_code)
            return _failed("http_error", f"HTTP {response.status_code}", started)
        try:
            body = response.json()
            text = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return _failed("http_error", "unexpected response body", started)

        usage = body.get("usage") or {}
        result = LLMResult(
            text=text,
            used_model=body.get("model"),
            status="success",
            error=None,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            latency_ms=_elapsed_ms(started),
            cached=False,
        )
        self._cache[context_hash] = result
        return result


def client_from_env() -> OpenRouterClient:
    fallbacks = os.environ.get("LLM_FALLBACK_MODELS", "")
    return OpenRouterClient(
        api_key=os.environ.get("OPENROUTER_API_KEY"),
        model=os.environ.get("LLM_MODEL") or DEFAULT_MODEL,
        fallback_models=[m.strip() for m in fallbacks.split(",") if m.strip()],
        timeout_s=float(os.environ.get("LLM_TIMEOUT_SECONDS") or 30),
        daily_budget=int(os.environ.get("LLM_DAILY_REQUEST_BUDGET") or 40),
        today=lambda: datetime.now(UTC).date(),
    )


def _failed(status: str, error: str, started: float | None = None) -> LLMResult:
    return LLMResult(
        text=None,
        used_model=None,
        status=status,
        error=error,
        prompt_tokens=None,
        completion_tokens=None,
        latency_ms=_elapsed_ms(started) if started is not None else None,
        cached=False,
    )


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
