"""The OpenAI-compatible model client, against a mock HTTP transport (no real calls)."""

import json
import logging
from typing import Any

import httpx2
import pytest
from fakes import FakeModelClient
from openai import AsyncOpenAI

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.llm.client import (
    ModelCallError,
    OpenAIModelClient,
)

REQUEST = ChatRequest(
    model="test-model",
    messages=(ChatMessage("system", "Be brief. JSON."), ChatMessage("user", "Hello")),
    temperature=0.8,
    max_tokens=600,
)


def completion(
    content: str | None = '{"message": "Hi"}',
    usage: bool = True,
    *,
    finish_reason: str = "stop",
    message_fields: dict[str, Any] | None = None,
    usage_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if message_fields:
        message.update(message_fields)
    body: dict[str, Any] = {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": message,
            }
        ],
    }
    if usage:
        body["usage"] = {"prompt_tokens": 50, "completion_tokens": 7, "total_tokens": 57}
        if usage_fields:
            body["usage"].update(usage_fields)
    return body


class Gateway:
    """A mock endpoint: answers each request with the next scripted response."""

    def __init__(self, *responses: httpx2.Response | Exception) -> None:
        self.responses = list(responses)
        self.bodies: list[dict[str, Any]] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def client(self) -> OpenAIModelClient:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle))
        openai_client = AsyncOpenAI(
            base_url="http://gateway/v1", api_key="k", max_retries=0, http_client=http
        )
        return OpenAIModelClient("http://gateway/v1", "k", client=openai_client)


def ok(
    content: str | None = '{"message": "Hi"}', usage: bool = True, **kwargs: Any
) -> httpx2.Response:
    return httpx2.Response(200, json=completion(content, usage, **kwargs))


def status(code: int) -> httpx2.Response:
    return httpx2.Response(code, json={"error": {"message": "nope"}})


async def test_returns_text_and_usage() -> None:
    gateway = Gateway(ok())

    result = await gateway.client().chat(REQUEST)

    assert result.text == '{"message": "Hi"}'
    assert (result.prompt_tokens, result.completion_tokens) == (50, 7)


async def test_sends_the_request_in_json_mode() -> None:
    gateway = Gateway(ok())

    await gateway.client().chat(REQUEST)

    body = gateway.bodies[0]
    assert body["model"] == "test-model"
    assert body["messages"] == [
        {"role": "system", "content": "Be brief. JSON."},
        {"role": "user", "content": "Hello"},
    ]
    assert body["temperature"] == 0.8
    assert body["max_tokens"] == 600
    assert body["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in body


async def test_sends_reasoning_effort_only_when_set() -> None:
    gateway = Gateway(ok())
    request = ChatRequest(
        model="m", messages=REQUEST.messages, temperature=0.8, max_tokens=600,
        reasoning_effort="low",
    )  # fmt: skip

    await gateway.client().chat(request)

    assert gateway.bodies[0]["reasoning_effort"] == "low"


async def test_retries_once_after_a_server_error() -> None:
    gateway = Gateway(status(503), ok())

    result = await gateway.client().chat(REQUEST)

    assert result.text == '{"message": "Hi"}'
    assert len(gateway.bodies) == 2


async def test_retries_once_after_a_timeout() -> None:
    gateway = Gateway(httpx2.ReadTimeout("slow"), ok())

    await gateway.client().chat(REQUEST)

    assert len(gateway.bodies) == 2


async def test_gives_up_after_the_second_server_error() -> None:
    gateway = Gateway(status(500), status(502))

    with pytest.raises(ModelCallError, match="HTTP 502"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 2


@pytest.mark.parametrize("code", [400, 401, 429])
async def test_never_retries_client_budget_or_rate_limit_errors(code: int) -> None:
    gateway = Gateway(status(code))

    with pytest.raises(ModelCallError, match=f"HTTP {code}"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 1


async def test_a_connection_failure_is_not_retried() -> None:
    gateway = Gateway(httpx2.ConnectError("refused"))

    with pytest.raises(ModelCallError, match="connection failed"):
        await gateway.client().chat(REQUEST)
    assert len(gateway.bodies) == 1


async def test_an_empty_response_is_a_failed_call() -> None:
    gateway = Gateway(ok(content=None))

    with pytest.raises(ModelCallError, match="empty response"):
        await gateway.client().chat(REQUEST)


async def test_missing_usage_is_estimated_from_text_length() -> None:
    gateway = Gateway(ok(content="x" * 40, usage=False))

    result = await gateway.client().chat(REQUEST)

    prompt_chars = len("Be brief. JSON.") + len("Hello")
    assert result.prompt_tokens == -(-prompt_chars // 4)
    assert result.completion_tokens == 10


async def test_fake_client_plays_its_script_then_default_lines() -> None:
    fake = FakeModelClient(['{"message": "Scripted"}', ModelCallError("timed out")])

    first = await fake.chat(REQUEST)
    with pytest.raises(ModelCallError):
        await fake.chat(REQUEST)
    third = await fake.chat(REQUEST)

    assert first.text == '{"message": "Scripted"}'
    assert third.text == '{"message": "Line 3"}'
    assert (third.prompt_tokens, third.completion_tokens) == (100, 20)
    assert len(fake.requests) == 3


async def test_cached_and_reasoning_tokens_are_read() -> None:
    gateway = Gateway(
        ok(
            usage_fields={
                "prompt_tokens_details": {"cached_tokens": 80},
                "completion_tokens_details": {"reasoning_tokens": 30},
            }
        )
    )

    result = await gateway.client().chat(REQUEST)

    assert (result.cached_tokens, result.reasoning_tokens) == (80, 30)


async def test_deepseek_cache_hits_are_read() -> None:
    gateway = Gateway(ok(usage_fields={"prompt_cache_hit_tokens": 64}))

    result = await gateway.client().chat(REQUEST)

    assert result.cached_tokens == 64


async def test_an_empty_reply_names_its_finish_reason() -> None:
    gateway = Gateway(ok(content=None, finish_reason="length"))

    with pytest.raises(ModelCallError) as error:
        await gateway.client().chat(REQUEST)

    assert str(error.value) == "empty response (finish_reason: length)"


async def test_a_cut_off_reply_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    gateway = Gateway(ok(finish_reason="length"))

    with caplog.at_level(logging.WARNING):
        await gateway.client().chat(REQUEST)

    assert caplog.messages == ["Model reply cut off at its length limit: test-model"]


async def test_reasoning_text_is_read() -> None:
    gateway = Gateway(
        ok(message_fields={"reasoning_content": "Let me think."}),
        ok(),
    )
    client = gateway.client()

    with_reasoning = await client.chat(REQUEST)
    without = await client.chat(REQUEST)

    assert with_reasoning.reasoning_text == "Let me think."
    assert without.reasoning_text == ""
