"""Testing a model from the page it is picked on: what is asked of it, and what is said."""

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
    assert result.text == ("model-x works here: 2.0 s and 340 tokens, 0 of them reasoning.")
    (request,) = client.requests
    assert (request.model, request.reasoning_effort) == ("model-x", "low")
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
            ChatResult('{"message": "Hi"}', 9, 1, reasoning_dropped=True),
            "m works here: 0.0 s and 10 tokens, 0 of them reasoning. "
            "It refuses the reasoning setting, so its calls go without one.",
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
    assert "its reply was not in the form the app asks for (" in result.text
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

    good, json, long, cut = [await parts.models.rapporteur() for _ in range(4)]

    assert good.ok
    request = client.summary_requests[0]
    assert (request.model, request.reasoning_effort, request.plain_text) == (
        "record-x",
        "none",
        True,
    )
    assert "#5 Ada Moe: A guardian is an owner" in request.messages[1].content
    assert "it answered with JSON where the app asks for text" in json.text
    assert "over the limit of 900" in long.text
    assert "it was cut off at 2600 tokens" in cut.text


async def test_without_a_model_nothing_is_called() -> None:
    client = FakeModelClient()
    models = parts_with(client).models

    assert (await models.agent({"model": " "})).text != ""
    assert (await models.agent({})).text == "Pick a model first."
    assert (await models.rapporteur()).text == "Pick a model first."
    assert (await models.guard()).text == (
        "The guard uses each agent's own model. Test it on the agent's page."
    )
    assert client.all_requests == client.guard_requests == client.summary_requests == []


def test_every_model_field_has_its_button(chair: TestClient) -> None:
    for path, role in (
        ("/agents/new", "agent"),
        ("/settings/models", "guard"),
        ("/settings/rapporteur", "rapporteur"),
    ):
        text = chair.get(path).text
        assert text.count(f'hx-post="/model-tests/{role}"') == 1
        # The new-agent form picks #main out of its answers, which would leave this one empty.
        assert text.count('hx-target="next .model-said" hx-select="unset"') == 1


def test_the_page_is_told_what_came_of_it(chair: TestClient) -> None:
    good = chair.post("/model-tests/agent", data={"model": "<b>m</b>"}).text
    bad = chair.post("/model-tests/rapporteur").text

    assert 'class="works small"' in good
    assert "&lt;b&gt;m&lt;/b&gt; works here" in good
    assert 'class="warn small"' in bad
