"""The OpenAI-compatible model client, against a mock HTTP transport (no real calls)."""

import json
import logging
from dataclasses import replace
from typing import Any

import httpx2
import pytest
from fakes import FakeModelClient, is_outburst_request
from openai import AsyncOpenAI

from causeurs.facts.chat import ChatMessage, ChatRequest
from causeurs.llm.client import (
    ModelCallError,
    OpenAIModelClient,
    is_budget_error,
)
from causeurs.texts.guard import GUARD_HEAD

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
        self.requests: list[tuple[str, str]] = []
        self.timeouts: list[Any] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append((request.method, str(request.url)))
        self.timeouts.append(request.extensions.get("timeout"))
        if request.content:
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


def status(code: int, body: dict[str, Any] | None = None) -> httpx2.Response:
    return httpx2.Response(code, json=body or {"error": {"message": "nope"}})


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


async def test_a_request_for_plain_text_does_not_ask_for_json() -> None:
    gateway = Gateway(ok("The summary."))

    result = await gateway.client().chat(replace(REQUEST, plain_text=True))

    assert result.text == "The summary."
    assert "response_format" not in gateway.bodies[0]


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


async def test_an_empty_response_is_returned_with_its_tokens() -> None:
    gateway = Gateway(ok(content=None))

    result = await gateway.client().chat(REQUEST)

    assert result.text == ""
    assert (result.prompt_tokens, result.completion_tokens) == (50, 7)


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


async def test_an_empty_reply_keeps_its_finish_reason() -> None:
    gateway = Gateway(ok(content=None, finish_reason="length"))

    result = await gateway.client().chat(REQUEST)

    assert result.finish_reason == "length"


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


def reasoning_request(model: str = "test-model") -> ChatRequest:
    return ChatRequest(
        model=model,
        messages=REQUEST.messages,
        temperature=0.8,
        max_tokens=600,
        reasoning_effort="low",
    )


async def test_a_litellm_budget_error_is_a_budget_error() -> None:
    gateway = Gateway(
        status(
            400,
            body={
                "error": {
                    "message": "Budget has been exceeded! Current cost: 5.0123, Max budget: 5.0",
                    "type": "budget_exceeded",
                    "code": "400",
                }
            },
        )
    )

    with pytest.raises(ModelCallError) as info:
        await gateway.client().chat(REQUEST)

    assert info.value.budget is True
    assert str(info.value) == "HTTP 400 (budget)"
    assert len(gateway.bodies) == 1


async def test_payment_required_is_a_budget_error() -> None:
    gateway = Gateway(status(402, body={"error": {"message": "Insufficient credits", "code": 402}}))

    with pytest.raises(ModelCallError) as info:
        await gateway.client().chat(REQUEST)

    assert info.value.budget is True
    assert str(info.value) == "HTTP 402 (budget)"


async def test_a_rate_limit_is_not_a_budget_error() -> None:
    gateway = Gateway(
        status(429, body={"error": {"message": "Rate limit exceeded: 100 requests per minute"}})
    )

    with pytest.raises(ModelCallError) as info:
        await gateway.client().chat(REQUEST)

    assert info.value.budget is False
    assert str(info.value) == "HTTP 429"


def test_is_budget_error() -> None:
    assert is_budget_error(400, "Your CREDIT balance is too low")
    assert not is_budget_error(500, "upstream error")


async def test_a_connection_failure_names_its_cause() -> None:
    gateway = Gateway(httpx2.ConnectError("[Errno 111] Connection refused"))

    with pytest.raises(ModelCallError) as info:
        await gateway.client().chat(REQUEST)

    assert str(info.value) == "connection failed ([Errno 111] Connection refused)"


async def test_a_refused_reasoning_field_is_dropped_and_remembered(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway = Gateway(
        status(
            400,
            body={"error": {"message": "reasoning_effort is not supported for this model"}},
        ),
        ok(),
        ok(),
    )
    client = gateway.client()

    with caplog.at_level(logging.INFO, logger="causeurs.llm.client"):
        first = await client.chat(reasoning_request())
        second = await client.chat(reasoning_request())

    assert len(gateway.bodies) == 3
    assert gateway.bodies[0]["reasoning_effort"] == "low"
    assert "reasoning_effort" not in gateway.bodies[1]
    assert "reasoning_effort" not in gateway.bodies[2]
    assert first.reasoning_dropped is True
    assert second.reasoning_dropped is True
    assert caplog.messages == [
        "Model refuses reasoning_effort low, sent without it from now: test-model"
    ]


async def test_another_effort_is_still_sent() -> None:
    gateway = Gateway(
        status(400, body={"error": {"message": "reasoning_effort none is not supported"}}),
        ok(),
        ok(),
    )
    client = gateway.client()

    await client.chat(replace(reasoning_request(), reasoning_effort="none"))
    low = await client.chat(reasoning_request())

    assert gateway.bodies[2]["reasoning_effort"] == "low"
    assert low.reasoning_dropped is False


async def test_another_model_still_gets_the_field() -> None:
    gateway = Gateway(
        status(
            400,
            body={"error": {"message": "reasoning_effort is not supported for this model"}},
        ),
        ok(),
        ok(),
    )
    client = gateway.client()

    await client.chat(reasoning_request())
    await client.chat(reasoning_request("other"))

    assert gateway.bodies[2]["reasoning_effort"] == "low"


async def test_a_400_about_something_else_is_a_failed_call() -> None:
    gateway = Gateway(status(400))

    with pytest.raises(ModelCallError, match="HTTP 400"):
        await gateway.client().chat(reasoning_request())

    assert len(gateway.bodies) == 1


def listen_request(ending: str | None = None) -> ChatRequest:
    return ChatRequest(
        model="test-model",
        messages=(
            ChatMessage("system", "# Who you are\nName: Sally Fisher"),
            ChatMessage("user", "# The conversation so far\n#1 Tom Berg: Hi."),
            ChatMessage(
                "user",
                ending
                or "You are listening, Sally Fisher. New: #3, #4. "
                "Reply with the listening JSON object.",
            ),
        ),
        temperature=0.8,
        max_tokens=2400,
    )


async def test_fake_client_tells_outburst_requests() -> None:
    fake = FakeModelClient()
    outburst = listen_request(
        "#4 provoked you, Sally Fisher. You may burst out of turn with one short line, at most "
        "60 tokens, or stay silent with an empty object. Reply with the JSON object."
    )

    await fake.chat(outburst)
    await fake.chat(REQUEST)

    assert fake.requests == [outburst, REQUEST]
    assert fake.listen_requests == []
    assert is_outburst_request(outburst) is True
    assert is_outburst_request(REQUEST) is False


async def test_fake_client_answers_listen_calls_apart() -> None:
    fake = FakeModelClient()
    request = listen_request()

    result = await fake.chat(request)

    assert json.loads(result.text) == {
        "reports": [
            {
                "message": seq,
                "relevance": 5,
                "challenged": False,
                "stance": "neither",
                "thread": "answers",
                "moved": False,
                "tone": "calm",
            }
            for seq in (3, 4)
        ]
    }
    assert (result.prompt_tokens, result.completion_tokens, result.cached_tokens) == (100, 20, 0)
    assert fake.requests == []
    assert fake.listen_requests == [request]
    assert fake.all_requests == [request]

    repair = ChatRequest(
        model=request.model,
        messages=(
            *request.messages,
            ChatMessage("assistant", "not json"),
            ChatMessage("user", "Your reply was not valid. Reply again."),
        ),
        temperature=request.temperature,
        max_tokens=request.max_tokens,
    )
    await fake.chat(repair)

    assert fake.requests == []
    assert fake.listen_requests == [request, repair]
    assert fake.all_requests == [request, repair]


async def test_fake_client_answers_guard_requests() -> None:
    fake = FakeModelClient()
    guard = ChatRequest(
        model="m",
        messages=(ChatMessage("system", GUARD_HEAD), ChatMessage("user", "A line.")),
        temperature=0.0,
        max_tokens=50,
    )

    result = await fake.chat(guard)
    speaking = await fake.chat(REQUEST)

    assert result.text == '{"verdict": "pass"}'
    assert (result.prompt_tokens, result.completion_tokens) == (0, 0)
    assert fake.guard_requests == [guard]
    assert fake.requests == [REQUEST]
    assert fake.all_requests == [REQUEST]
    assert json.loads(speaking.text) == {"message": "Line 1"}


MODEL_LIST = {
    "object": "list",
    "data": [
        {"id": "vmodel-b", "object": "model", "created": 0, "owned_by": "x"},
        {"id": "Vmodel-c", "object": "model", "created": 0, "owned_by": "x"},
        {"id": "vmodel-a", "object": "model", "created": 0, "owned_by": "x"},
    ],
}


async def test_lists_the_models_sorted() -> None:
    gateway = Gateway(httpx2.Response(200, json=MODEL_LIST))

    models = await gateway.client().models()

    assert models == ["vmodel-a", "vmodel-b", "Vmodel-c"]
    assert gateway.requests == [("GET", "http://gateway/v1/models")]


async def test_the_model_list_waits_ten_seconds() -> None:
    gateway = Gateway(httpx2.Response(200, json=MODEL_LIST))

    await gateway.client().models()

    assert gateway.timeouts == [{"connect": 10.0, "read": 10.0, "write": 10.0, "pool": 10.0}]


async def test_a_slow_model_list_times_out() -> None:
    gateway = Gateway(httpx2.ReadTimeout("slow"))

    with pytest.raises(ModelCallError) as info:
        await gateway.client().models()

    assert str(info.value) == "timed out"
    assert len(gateway.requests) == 1


async def test_a_refused_model_list_is_a_model_call_error() -> None:
    gateway = Gateway(status(401))

    with pytest.raises(ModelCallError) as info:
        await gateway.client().models()

    assert str(info.value) == "HTTP 401"
    assert len(gateway.requests) == 1


async def test_an_unreachable_model_list_is_a_model_call_error() -> None:
    gateway = Gateway(httpx2.ConnectError("refused"))

    with pytest.raises(ModelCallError) as info:
        await gateway.client().models()

    assert str(info.value).startswith("connection failed (")
