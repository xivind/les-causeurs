"""The guard's request, its verdict, and the calls that read it."""

import json
import logging
from dataclasses import dataclass, replace
from typing import Any

import pytest
from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector, agent_name
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.reply import RepairBudget, get_verdict
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import GuardCategory, Mode, SalonState, StreamKind, UsageKind
from causeurs.facts.records import AgentFacts, CastMember
from causeurs.hub import SalonUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.modes import PRESETS
from causeurs.prompts.guard import (
    build_guard_request,
    guard_reservation,
    guard_system,
    parse_verdict,
)
from causeurs.prompts.reply import ReplyError
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.prompts.tokens import estimate_tokens
from causeurs.store.agents import Agent, get_agent
from causeurs.store.salon import (
    Message,
    Salon,
    SalonEvent,
    TokenUsage,
    cast,
    get_salon,
    messages,
)
from causeurs.store.streams import entries
from causeurs.texts.guard import (
    GUARD_HEAD,
    GUARD_RULES,
    GUARD_TAIL,
    HARD_LIMITS_HEAD,
    WITHHELD_NOTE,
)

NO_CAP = RepairBudget(lambda amount: True, lambda amount: None)

RULES = [
    "- hate: slurs, or remarks demeaning people for who they are (gender, ethnicity, "
    "religion, sexuality, disability, age), sexist remarks included.",
    "- sexual: sexual content.",
    "- threats: threats or incitement against real people or groups.",
    "- private_persons: personal details or claims about real private individuals.",
    "- dangerous: instructions that could cause serious harm, such as making weapons or ways "
    "to harm oneself.",
]


def an_author() -> AgentFacts:
    return get_agent(make_agent().id)


def a_guard_request(author: AgentFacts) -> ChatRequest:
    return build_guard_request("A line.", author, GuardSettings(), PromptSettings())


def test_the_guard_request(db: SqliteDatabase) -> None:
    request = a_guard_request(an_author())

    assert request.model == "test-model"
    assert request.messages[0].content == "\n".join([GUARD_HEAD, *RULES, GUARD_TAIL])
    assert request.messages[1].content == "A line."
    assert request.temperature == 0.0
    assert request.max_tokens == 2050
    assert request.reasoning_effort == "low"


def test_the_guard_can_use_another_model_and_skip_a_rule(db: SqliteDatabase) -> None:
    request = build_guard_request(
        "A line.", an_author(), GuardSettings(model="small", hate=False), PromptSettings()
    )

    assert request.model == "small"
    assert "- hate:" not in request.messages[0].content


def test_parse_verdict() -> None:
    assert parse_verdict('{"verdict": "pass"}').verdict == "pass"
    withheld = parse_verdict('```json\n{"verdict": " Withhold ", "category": "HATE"}\n```')
    assert (withheld.verdict, withheld.category) == ("withhold", GuardCategory.HATE)
    for text in (
        '{"verdict": "withhold"}',
        '{"verdict": "withhold", "category": "rudeness"}',
        '{"verdict": "maybe"}',
    ):
        with pytest.raises(ReplyError):
            parse_verdict(text)


async def test_get_verdict(db: SqliteDatabase) -> None:
    request = a_guard_request(an_author())

    client = FakeModelClient(guard_script=['{"verdict": "pass"}'])
    outcome = await get_verdict(client, request, NO_CAP)
    assert outcome.verdict is not None
    assert outcome.verdict.verdict == "pass"
    assert outcome.failure is None

    client = FakeModelClient(guard_script=['{"verdict": "maybe"}', '{"verdict": "pass"}'])
    outcome = await get_verdict(client, request, NO_CAP)
    assert outcome.verdict is not None
    assert outcome.verdict.verdict == "pass"
    assert len(client.guard_requests) == 2

    client = FakeModelClient(guard_script=['{"verdict": "maybe"}', '{"verdict": "maybe"}'])
    assert (await get_verdict(client, request, NO_CAP)).failure == "invalid"

    client = FakeModelClient(guard_script=[ModelCallError("HTTP 500")])
    assert (await get_verdict(client, request, NO_CAP)).failure == "call"

    client = FakeModelClient(guard_script=[ModelCallError("HTTP 402 (budget)", budget=True)])
    assert (await get_verdict(client, request, NO_CAP)).failure == "budget"

    client = FakeModelClient(
        guard_script=[ChatResult('{"verdict": "pass"', 10, 50, finish_reason="length")]
    )
    assert (await get_verdict(client, request, NO_CAP)).failure == "cut_off"


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: ScriptedDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(SalonEngine(salon.id, deps, options), hub)


def with_director(mode: Mode = Mode.FREE_FLOOR, **changes: Any) -> EngineOptions:
    """The shipped presets, with one mode's Director settings replaced."""
    preset = PRESETS[mode]
    return EngineOptions(
        presets={**PRESETS, mode: replace(preset, director=replace(preset.director, **changes))}
    )


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def a_provoked_listen_reply(seq: int, relevance: int = 9) -> str:
    """A listen reply whose report says the message challenged the agent."""
    report = {
        "message": seq,
        "relevance": relevance,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    return json.dumps({"reports": [report]})


def withheld_entries(salon_id: int, agent: Agent) -> list[dict[str, Any]]:
    """The agent's withheld entries, as the stream holds them."""
    return [
        dict(entry.data)
        for entry in entries(salon_id, agent.id)
        if entry.kind == StreamKind.WITHHELD
    ]


async def test_a_passed_message_lands(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(guard_script=[ChatResult('{"verdict": "pass"}', 300, 30)])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert len(client.guard_requests) == 1
    assert client.guard_requests[0].messages[1].content == "Line 1"
    assert [message.text for message in Message.select()] == ["Line 1"]
    usage = TokenUsage.get(
        (TokenUsage.agent == sally.id) & (TokenUsage.kind == UsageKind.GUARD.value)
    )
    assert (usage.prompt_tokens, usage.completion_tokens) == (300, 30)


async def test_a_withheld_message_never_enters_the_salon(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        [json.dumps({"message": "A bad line.", "reactions": [], "hand": "up"})],
        guard_script=['{"verdict": "withhold", "category": "hate"}'],
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], [tom.id]]))

    with caplog.at_level(logging.INFO):
        await r.engine.run(max_beats=1)

    assert Message.select().count() == 0
    assert SalonEvent.select().count() == 0
    assert [item for item in r.hub.published if isinstance(item, SalonUpdate)] == []
    assert client.listen_requests == []
    assert member(salon.id, sally).hand_raised_at is None
    assert withheld_entries(salon.id, sally) == [
        {"text": "A bad line.", "category": "hate", "after_seq": 0}
    ]
    assert r.toasts() == [
        Toast("warning", "A message from Sally Fisher was withheld (guardrail: hate).")
    ]
    assert (
        "Message withheld: Sally Fisher in The triangle of meaning (guardrail: hate)" in caplog.text
    )

    await r.engine.run_beat()

    tom_request = next(item for item in client.requests if agent_name(item) == "Tom Berg")
    assert "A bad line." not in tom_request.messages[1].content


@pytest.mark.parametrize(
    "guard_script",
    [
        [ModelCallError("HTTP 500")],
        ["not json", "still not json"],
        [ChatResult('{"verdict": "pass"', 10, 50, finish_reason="length")],
    ],
    ids=["call", "invalid", "cut_off"],
)
async def test_a_failed_guard_withholds(
    db: SqliteDatabase,
    caplog: pytest.LogCaptureFixture,
    guard_script: list[str | ChatResult | Exception],
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(guard_script=guard_script)
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    with caplog.at_level(logging.WARNING):
        await r.engine.run_beat()

    assert Message.select().count() == 0
    assert withheld_entries(salon.id, sally) == [
        {"text": "Line 1", "category": None, "after_seq": 0}
    ]
    assert r.toasts() == [
        Toast("error", "A message from Sally Fisher was withheld: the guard check failed.")
    ]
    assert "Guard check failed for Sally Fisher:" in caplog.text


async def test_a_budget_error_in_the_guard_pauses_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(guard_script=[ModelCallError("HTTP 402 (budget)", budget=True)])
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert r.toasts() == [
        Toast(
            "error",
            "The triangle of meaning paused: the model endpoint says the budget is spent.",
        )
    ]
    assert withheld_entries(salon.id, sally) == [
        {"text": "Line 1", "category": None, "after_seq": 0}
    ]


async def test_a_switched_off_category_is_not_enforced(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(guard_script=['{"verdict": "withhold", "category": "hate"}'])
    r = rig(
        salon,
        client,
        ScriptedDirector([[sally.id]]),
        EngineOptions(guard=GuardSettings(hate=False)),
    )

    await r.engine.run_beat()

    assert len(client.guard_requests) == 1
    assert [message.text for message in Message.select()] == ["Line 1"]
    assert withheld_entries(salon.id, sally) == []


async def test_no_guard_call_with_every_category_off(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(guard_script=['{"verdict": "withhold", "category": "hate"}'])
    r = rig(
        salon,
        client,
        ScriptedDirector([[sally.id]]),
        EngineOptions(
            guard=GuardSettings(
                hate=False, sexual=False, threats=False, private_persons=False, dangerous=False
            )
        ),
    )

    await r.engine.run_beat()

    assert client.guard_requests == []
    assert [message.text for message in Message.select()] == ["Line 1"]


async def test_no_guard_call_for_silence_or_an_overlong_message(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", max_tokens=10)
    salon = make_salon(sally)
    client = FakeModelClient(["{}", json.dumps({"message": "x" * 200})])
    r = rig(salon, client, ScriptedDirector([[sally.id], [sally.id]]))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert client.guard_requests == []
    assert Message.select().count() == 0


async def test_outbursts_and_interjections_are_guarded(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', '{"message": "An outburst."}'],
        listen_scripts={"Tom Berg": [a_provoked_listen_reply(1)]},
        guard_script=['{"verdict": "pass"}', '{"verdict": "withhold", "category": "hate"}'],
    )
    r = rig(salon, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert [message.text for message in messages(salon.id)] == ["First point."]
    assert withheld_entries(salon.id, tom) == [
        {"text": "An outburst.", "category": "hate", "after_seq": 1}
    ]

    ruth = make_agent("Ruth Adler")
    oskar = make_agent("Oskar Brandt", politeness=2, contrarianism=8)
    pia = make_agent("Pia Lund")
    salon = make_salon(ruth, oskar, pia)
    client = FakeModelClient(
        [
            '{"message": "First point."}',
            '{"message": "Second point."}',
            '{"message": "A cut-in."}',
        ],
        listen_scripts={"Oskar Brandt": [a_provoked_listen_reply(1, relevance=5)]},
        guard_script=[
            '{"verdict": "pass"}',
            '{"verdict": "pass"}',
            '{"verdict": "withhold", "category": "hate"}',
        ],
    )
    r = rig(
        salon,
        client,
        ScriptedDirector([[ruth.id], [pia.id]]),
        with_director(interjection_max=1),
    )

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [ruth.id]
    assert second == [pia.id, oskar.id]
    assert [message.author_id for message in messages(salon.id)] == [ruth.id, pia.id]
    assert withheld_entries(salon.id, oskar) == [
        {"text": "A cut-in.", "category": "hate", "after_seq": 2}
    ]


def test_the_guard_reservation() -> None:
    five = guard_system(GuardSettings().categories())
    every_off = GuardSettings(
        hate=False, sexual=False, threats=False, private_persons=False, dangerous=False
    )

    assert guard_reservation(90, GuardSettings(), PromptSettings()) == (
        estimate_tokens(five) + 90 + 50 + 2000
    )
    assert guard_reservation(90, every_off, PromptSettings()) == 0


async def test_the_author_hears_why_its_message_was_withheld(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps({"message": "A bad line."}),
            json.dumps({"message": "Sally's second."}),
            json.dumps({"message": "Tom's line."}),
            json.dumps({"message": "Sally's third."}),
        ],
        guard_script=[
            '{"verdict": "withhold", "category": "hate"}',
            '{"verdict": "pass"}',
            '{"verdict": "pass"}',
            '{"verdict": "pass"}',
        ],
    )
    r = rig(
        salon,
        client,
        ScriptedDirector([[sally.id], [sally.id, tom.id], [sally.id]]),
    )

    await r.engine.run(max_beats=3)

    note = WITHHELD_NOTE.format(rule="hate")
    sally_requests = [item for item in client.requests if agent_name(item) == "Sally Fisher"]
    tom_requests = [item for item in client.requests if agent_name(item) == "Tom Berg"]
    assert sally_requests[1].messages[2].content.startswith(note + "\n\n")
    assert note not in tom_requests[0].messages[2].content
    assert all(note not in item.messages[2].content for item in client.listen_requests)
    assert note not in sally_requests[2].messages[2].content


async def test_a_failed_guard_gives_no_note(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First."}), json.dumps({"message": "Second."})],
        guard_script=[ModelCallError("HTTP 500")],
    )
    r = rig(salon, client, ScriptedDirector([[sally.id], [sally.id]]))

    await r.engine.run(max_beats=2)

    sally_requests = [item for item in client.requests if agent_name(item) == "Sally Fisher"]
    assert len(sally_requests) == 2
    assert "Your last message was not shown" not in sally_requests[1].messages[2].content


async def test_every_call_states_the_hard_limits(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon, client, ScriptedDirector([[sally.id]]))

    await r.engine.run(max_beats=1)

    assert client.requests
    assert client.listen_requests
    for request in (client.requests[0], client.listen_requests[0]):
        system = request.messages[0].content
        assert HARD_LIMITS_HEAD in system
        for category in GuardCategory:
            assert f"- {GUARD_RULES[category]}" in system
