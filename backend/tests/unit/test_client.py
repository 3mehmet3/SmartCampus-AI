import json
import logging
from datetime import date

import httpx
import pytest

from advisor import client as client_module
from advisor.client import OpenRouterClient, client_from_env

KEY = "sk-or-test-secret"


class FakeOpenRouter:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.respond = lambda request: httpx.Response(200, json=ok_body("{}"))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.respond(request)


@pytest.fixture
def server(monkeypatch) -> FakeOpenRouter:
    fake = FakeOpenRouter()
    real = httpx.AsyncClient
    monkeypatch.setattr(
        client_module.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(fake), **kw),
    )
    return fake


def ok_body(text: str) -> dict:
    return {
        "model": "google/gemma-4-26b-a4b-it:free",
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3},
    }


def make(budget=5, fallbacks=("meta-llama/llama-3.3-70b-instruct:free",)) -> OpenRouterClient:
    return OpenRouterClient(
        api_key=KEY,
        model="google/gemma-4-26b-a4b-it:free",
        fallback_models=fallbacks,
        timeout_s=2,
        daily_budget=budget,
        today=lambda: date(2026, 12, 16),
    )


async def test_payload_has_model_and_fallbacks(server):
    result = await make().complete("sistem", "kullanıcı", "h1")
    [request] = server.requests
    payload = json.loads(request.content)
    assert payload["model"] == "google/gemma-4-26b-a4b-it:free"
    assert payload["models"] == [
        "google/gemma-4-26b-a4b-it:free",
        "meta-llama/llama-3.3-70b-instruct:free",
    ]
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert (result.status, result.text, result.cached) == ("success", "{}", False)
    assert (result.prompt_tokens, result.completion_tokens) == (12, 3)
    assert result.used_model == "google/gemma-4-26b-a4b-it:free"

    await make(fallbacks=()).complete("s", "u", "h2")
    assert "models" not in json.loads(server.requests[1].content)


async def test_timeout_maps_to_status(server):
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    server.respond = timeout
    result = await make().complete("s", "u", "h")
    assert (result.status, result.text) == ("timeout", None)

    server.respond = lambda request: httpx.Response(429)
    assert (await make().complete("s", "u", "h")).status == "rate_limited"
    server.respond = lambda request: httpx.Response(502)
    assert (await make().complete("s", "u", "h")).status == "http_error"


async def test_budget_exhausted_no_request(server):
    client = make(budget=2)
    assert (await client.complete("s", "u", "a")).status == "success"
    assert (await client.complete("s", "u", "b")).status == "success"
    result = await client.complete("s", "u", "c")
    assert result.status == "budget_exceeded"
    assert len(server.requests) == 2


async def test_cache_hit_no_second_request(server):
    client = make(budget=1)
    first = await client.complete("s", "u", "same")
    second = await client.complete("s", "u", "same")
    assert len(server.requests) == 1
    assert (first.cached, second.cached) == (False, True)
    assert second.text == first.text


async def test_api_key_not_in_repr_or_logs(server, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)
    client = make(budget=1)
    server.respond = lambda request: httpx.Response(401, text=f"bad key {KEY}")
    result = await client.complete("s", "u", "x")
    await client.complete("s", "u", "y")
    assert KEY not in repr(client)
    assert KEY not in str(result)
    assert KEY not in caplog.text

    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    monkeypatch.setenv("LLM_FALLBACK_MODELS", "a/b:free, c/d:free")
    env_client = client_from_env()
    assert KEY not in repr(env_client)
    assert env_client.fallback_models == ("a/b:free", "c/d:free")

    monkeypatch.delenv("OPENROUTER_API_KEY")
    disabled = await client_from_env().complete("s", "u", "z")
    assert disabled.status == "disabled"
