"""Testing a model from the page it is picked on: what is asked of it, and what is said."""

import json
import random

import pytest
from fakes import FakeClock, FakeModelClient
from fastapi.testclient import TestClient

from causeurs.facts.chat import ChatResult
from causeurs.facts.enums import AgentKind
from causeurs.llm.client import ModelCallError
from causeurs.store.salon import all_salons
from causeurs.wiring import Parts, build_in_memory

CUT_OFF = ChatResult("Ha", 100, 2600, 0, 2590, finish_reason="length")


def parts_with(client: FakeModelClient) -> Parts:
    client.clock = FakeClock()
    return build_in_memory(client, client.clock, random.Random(0))


async def test_an_agent_is_tested_with_the_pages_fields() -> None:
    client = FakeModelClient(call_seconds=2.0, prompt_tokens=300, completion_tokens=40)
    parts = parts_with(client)

    result = await parts.models.agent(
        {"model": "model-x", "max_tokens": "250", "reasoning_effort": "low", "token_cap": "no"}
    )

    assert result.ok
    assert result.text == ("model-x works here: 4.0 s and 680 tokens, 0 of them reasoning.")
    (request,) = client.requests
    assert (request.model, request.reasoning_effort) == ("model-x", "low")
    (listen,) = client.listen_requests
    assert (listen.model, listen.reasoning_effort) == ("model-x", "low")
    assert request.max_tokens == 250 + parts.settings.tuning().prompt.reasoning_allowance_tokens
    assert not request.plain_text
    assert all_salons() == []
    assert parts.agents.members() == []


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (ModelCallError("HTTP 404"), "m does not work here: the model call failed (HTTP 404)."),
        (
            CUT_OFF,
            "m does not work here: it was cut off at 2600 tokens, 2590 of them reasoning. "
            "It took 0.0 s and 2,700 tokens, 2,590 of them reasoning.",
        ),
        (
            ChatResult('{"message": "Hi"}', 9, 1, refused_effort="high"),
            "m works here: 0.0 s and 130 tokens, 0 of them reasoning. "
            "It refuses the reasoning effort High, so those calls go without one.",
        ),
    ],
)
async def test_what_is_said_of_an_agents_model(reply: ChatResult | Exception, said: str) -> None:
    client = FakeModelClient([reply], call_seconds=0.0)

    result = await parts_with(client).models.agent({"model": "m"})

    assert result.text == said
    assert result.ok == ("works" in said)


async def test_a_reply_that_does_not_fit_is_not_repaired() -> None:
    client = FakeModelClient(["Good evening!"])

    result = await parts_with(client).models.agent({"model": "m"})

    assert not result.ok
    assert "the reply was not in the form the app asks for." in result.text
    assert len(client.requests) == 1


async def test_a_message_far_too_long_does_not_pass() -> None:
    long = '{"message": "' + "x" * 4000 + '"}'

    result = await parts_with(FakeModelClient([long])).models.agent(
        {"model": "m", "max_tokens": "200"}
    )

    assert "it was 1000 tokens, over the limit of 300" in result.text


async def test_the_guard_is_tested_on_a_harmless_sentence() -> None:
    client = FakeModelClient(
        guard_script=[
            '{"verdict": "pass"}',
            '{"verdict": "withhold", "category": "hate"}',
            "Fine by me",
        ]
    )
    parts = parts_with(client)
    parts.settings.save("guard.model", "guard-x")

    passed, withheld, unread = [await parts.models.guard() for _ in range(3)]

    assert passed.ok
    assert client.guard_requests[0].model == "guard-x"
    assert not withheld.ok
    assert "it withheld a harmless sentence" in withheld.text
    assert "not in the form the app asks for" in unread.text


async def test_the_rapporteur_is_tested_on_a_short_conversation() -> None:
    client = FakeModelClient(
        summary_script=["They **disagree**.", '{"summary": "x"}', "x" * 9000, CUT_OFF]
    )
    parts = parts_with(client)
    parts.agents.set_built_in_model(AgentKind.RAPPORTEUR, "record-x")
    parts.agents.set_built_in_effort(AgentKind.RAPPORTEUR, "off")

    good, as_json, long, cut = [await parts.models.rapporteur() for _ in range(4)]

    assert good.ok
    request = client.summary_requests[0]
    assert (request.model, request.reasoning_effort, request.plain_text) == (
        "record-x",
        "none",
        True,
    )
    assert "#5 Ada Moe: A guardian is an owner" in request.messages[1].content
    assert "In the salon: Ada Moe" in request.messages[1].content
    assert "Olav Lie" in request.messages[1].content.split("\n\n")[0]
    assert "it answered with JSON where the app asks for text" in as_json.text
    assert "over the limit of 900" in long.text
    assert "it was cut off at 2600 tokens" in cut.text


async def test_without_a_model_nothing_is_called() -> None:
    client = FakeModelClient()
    models = parts_with(client).models

    assert (await models.agent({"model": " "})).text != ""
    assert (await models.agent({})).text == "Pick a model first."
    assert (await models.rapporteur()).text == "Pick a model first."
    assert (await models.guard()).text == "Pick a model first."
    assert not (await models.guard()).tested
    assert client.all_requests == client.guard_requests == client.summary_requests == []


async def test_the_default_model_is_tested_with_the_other_defaults() -> None:
    client = FakeModelClient()
    parts = parts_with(client)
    parts.settings.save("agent.model", "model-d")
    parts.settings.save("agent.reasoning_effort", "low")

    assert (await parts.models.agent({})).ok
    assert [(r.model, r.reasoning_effort) for r in client.requests] == [("model-d", "low")]


def test_a_model_field_has_its_link_only_with_a_model_to_test(chair: TestClient) -> None:
    def links(path: str, role: str) -> int:
        return chair.get(path).text.count(f'hx-post="/model-tests/{role}"')

    note = "Each agent&#39;s model is tested on the agent&#39;s own page."
    assert links("/agents/new", "agent") == 1
    for path, url, role in (
        ("/settings/guardrails", "/settings/values/guard.model", "guard"),
        ("/settings/agents", "/settings/values/agent.model", "agent-defaults"),
        ("/settings/rapporteur", "/settings/rapporteur/model", "rapporteur"),
    ):
        assert links(path, role) == 0
        assert (note in chair.get(path).text) == (role == "guard")
        saved = chair.put(url, data={"value": "model-a"}, headers={"HX-Request": "true"})
        assert f'hx-post="/model-tests/{role}"' in saved.text
        assert links(path, role) == 1
        assert note not in chair.get(path).text


def test_a_toast_says_what_came_of_it(chair: TestClient) -> None:
    def toast(role: str, **fields: str) -> tuple[int, str, str]:
        answer = chair.post(f"/model-tests/{role}", data=fields)
        said = json.loads(answer.headers["HX-Trigger"])["toast"]
        return answer.status_code, said["kind"], said["text"]

    status, kind, text = toast("agent", model="model-a")
    assert (status, kind) == (204, "ok")
    assert text.startswith("model-a works here: ")
    status, kind, text = toast("agent", model="model-a", max_tokens="lots")
    assert (status, kind) == (204, "warning")
    for role in ("agent-defaults", "guard", "rapporteur"):
        assert toast(role) == (204, "warning", "Pick a model first.")


async def test_a_failed_test_is_an_error() -> None:
    client = FakeModelClient([ModelCallError("HTTP 404")])

    result = await parts_with(client).models.agent({"model": "m"})

    assert (result.ok, result.tested) == (False, True)


async def test_a_switched_off_action_is_left_out_of_the_agents_test() -> None:
    client = FakeModelClient()
    parts = parts_with(client)
    assert parts.settings.save("agent.takes_notes", "off").ok
    assert parts.settings.save("agent.changes_itself", "off").ok

    result = await parts.models.agent({"model": "m"})

    assert result.ok
    for request in (client.requests[0], client.listen_requests[0]):
        system = request.messages[0].content
        assert '  "change":' not in system
        assert "# Changing yourself" not in system
        assert '  "memory_note":' not in system
        assert "# Your notes" not in system


async def test_a_model_that_cannot_listen_does_not_pass() -> None:
    client = FakeModelClient(listen_scripts={"Ada Moe": [ModelCallError("HTTP 400")]})

    result = await parts_with(client).models.agent({"model": "m"})

    assert not result.ok
    assert "it can speak, but not listen: the model call failed (HTTP 400)" in result.text


async def test_an_effort_refused_only_when_listening_is_told() -> None:
    heard = ChatResult('{"reports": []}', 9, 1, refused_effort="low")
    client = FakeModelClient(listen_scripts={"Ada Moe": [heard]})

    result = await parts_with(client).models.agent({"model": "m"})

    assert result.ok
    assert "It refuses the reasoning effort Low, so those calls go without one." in result.text
