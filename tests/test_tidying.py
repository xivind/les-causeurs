"""An agent tidying its notes when a note takes them past their size."""

import asyncio
import json
import logging
from dataclasses import replace
from typing import Any

import pytest
from factories import T0, make_agent, make_salon, member
from fakes import (
    FakeModelClient,
    ScriptedDirector,
    agent_name,
    is_guard_request,
    is_listen_request,
    is_tidy_request,
)
from peewee import SqliteDatabase
from rigs import Rig, rig, with_director

from causeurs.actions import specs_for
from causeurs.engine import EngineOptions, SalonEngine
from causeurs.engine.orders import GiveFloor, Pause, Post, Snooze
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import (
    AgentState,
    ChangeAuthor,
    ChangeKind,
    Limit,
    ReasoningEffort,
    SalonState,
    StreamKind,
    UsageKind,
)
from causeurs.facts.records import FieldChange, Stamp
from causeurs.hub import Toast
from causeurs.llm.client import ModelCallError
from causeurs.prompts.builder import build_request
from causeurs.prompts.reply import ReplyError
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.prompts.tidying import Tidied, build_tidy_request, parse_tidied
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.rules.evolution import EvolutionSettings
from causeurs.rules.floor import FloorView
from causeurs.store import salon as salon_store
from causeurs.store.agents import Agent, get_agent
from causeurs.store.evolution import change_agent, changes_after
from causeurs.store.salon import (
    TokenUsage,
    agent_tokens,
    agent_tokens_by_kind,
    get_salon,
    messages,
    salon_tokens,
    set_limit,
)
from causeurs.store.streams import entries, entries_of_kind
from causeurs.texts.evolution import (
    TIDY_KNOWLEDGE,
    TIDY_MEMORY,
    TIDY_NONE,
    TIDY_SYSTEM,
    TIDY_YOURS,
)
from causeurs.texts.failures import CALL_FAILED, NOT_VALID, NOTHING_WRITTEN, TOO_LONG
from causeurs.texts.prompt import MESSAGE_LIMIT
from causeurs.texts.toasts import AGENT_SPENT, SALON_CAP, TIDY_FAILED

NO_GUARD = GuardSettings(
    hate=False, sexual=False, threats=False, private_persons=False, dangerous=False
)
MEMORY_SIZE = 20
NOTE = "x" * 100
SHORT_NOTE = "y" * 40
TIDIED_REPLY = json.dumps({"memory": "- Short.", "knowledge": ""})
EVOLUTION = EvolutionSettings(memory_max_tokens=MEMORY_SIZE)


def options() -> EngineOptions:
    return EngineOptions(guard=NO_GUARD, evolution=EVOLUTION)


def states(salon_id: int, agent_id: int) -> list[str]:
    return [
        str(entry.data["state"])
        for entry in entries(salon_id, agent_id)
        if entry.kind is StreamKind.STATE
    ]


def kinds(agent_id: int) -> list[ChangeKind]:
    return [record.kind for record in reversed(changes_after(agent_id, 0))]


def low_report(seq: int) -> dict[str, Any]:
    return {
        "message": seq,
        "relevance": 0,
        "challenged": False,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }


def provoked_report(seq: int) -> dict[str, Any]:
    return {
        "message": seq,
        "relevance": 9,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }


def provoked(seq: int) -> str:
    return json.dumps({"reports": [provoked_report(seq)]})


def assert_tidied(salon_id: int, agent_id: int, r: Rig) -> None:
    agent_now = get_agent(agent_id)
    assert agent_now.memory_notes == "- Short."
    assert agent_now.knowledge_notes == ""
    records = list(reversed(changes_after(agent_id, 0)))
    assert [record.kind for record in records] == [
        ChangeKind.CREATED,
        ChangeKind.NOTED,
        ChangeKind.TIDIED,
    ]
    tidied = records[-1]
    assert (tidied.field, tidied.before, tidied.after, tidied.author) == (
        "memory_notes",
        f"- {NOTE}",
        "- Short.",
        ChangeAuthor.AGENT,
    )
    assert states(salon_id, agent_id)[-2:] == ["updating_memory", "listening"]
    assert r.kinds().count("agent_changed") == 2


async def _tidies_when_speaking() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert len(client.tidy_requests) == 1
    assert_tidied(salon.id, sally.id, r)


async def _tidies_when_listening() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point."})],
        listen_scripts={"Tom Berg": [json.dumps({"note": {"kind": "memory", "text": NOTE}})]},
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert len(client.tidy_requests) == 1
    assert_tidied(salon.id, tom.id, r)


async def _tidies_in_an_outburst() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps({"message": "First point."}),
            json.dumps({"message": "I object.", "note": {"kind": "memory", "text": NOTE}}),
        ],
        listen_scripts={"Tom Berg": [provoked(1)]},
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]]),
        replace(with_director(outburst_max=1), guard=NO_GUARD, evolution=EVOLUTION),
    )

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert len(client.tidy_requests) == 1
    assert_tidied(salon.id, tom.id, r)


async def test_the_note_that_fills_the_memory_sets_it_off(db: SqliteDatabase) -> None:
    await _tidies_when_speaking()
    await _tidies_when_listening()
    await _tidies_in_an_outburst()


class OverlapClient(FakeModelClient):
    """Records whether another agent's listen call starts while a tidying call runs."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.tidy_running = False
        self.tidy_calls = 0
        self.listen_during_tidy = False

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_tidy_request(request):
            self.tidy_calls += 1
            self.tidy_running = True
            try:
                return await super().chat(request)
            finally:
                self.tidy_running = False
        if is_listen_request(request) and self.tidy_running:
            self.listen_during_tidy = True
        return await super().chat(request)


async def test_the_others_hear_while_it_tidies(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = OverlapClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert client.tidy_calls == 1
    assert client.listen_during_tidy
    assert any(agent_name(request) == "Tom Berg" for request in client.listen_requests)


async def test_an_outburst_and_its_listen_reply_make_one_try(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps({"message": "First point."}),
            json.dumps({"message": "I object.", "note": {"kind": "knowledge", "text": SHORT_NOTE}}),
        ],
        listen_scripts={
            "Tom Berg": [
                json.dumps(
                    {
                        "reports": [provoked_report(1)],
                        "note": {"kind": "memory", "text": SHORT_NOTE},
                    }
                )
            ]
        },
        tidy_script=["nonsense", "still nonsense"],
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]]),
        replace(with_director(outburst_max=1), guard=NO_GUARD, evolution=EVOLUTION),
    )

    await r.engine.run_beat()
    await r.engine.listening.wait()

    tom_now = get_agent(tom.id)
    assert tom_now.memory_notes == f"- {SHORT_NOTE}"
    assert tom_now.knowledge_notes == f"- {SHORT_NOTE}"
    assert len(client.tidy_requests) == 2
    assert r.toasts() == [
        Toast("warning", TIDY_FAILED.format(name="Tom Berg", why=NOT_VALID)),
    ]


class ChairPostsClient(FakeModelClient):
    """The Chair posts while Sally tidies; records any breach of the floor's wait."""

    engine: SalonEngine | None = None
    tidy_name: str = ""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.tidy_running = False
        self.tidy_started = False
        self.violations: list[str] = []
        self.active: dict[str, int] = {}

    async def chat(self, request: ChatRequest) -> ChatResult:
        tidy = is_tidy_request(request)
        name = self.tidy_name if tidy else agent_name(request)
        if self.tidy_running and not tidy:
            if is_listen_request(request) and name == self.tidy_name:
                self.violations.append(f"{name} heard meanwhile")
            elif not is_listen_request(request) and not is_guard_request(request):
                self.violations.append(f"a turn began meanwhile: {name}")
        self.active[name] = self.active.get(name, 0) + 1
        if self.active[name] > 1:
            self.violations.append(f"two calls in flight for {name}")
        try:
            if tidy:
                self.tidy_started = True
                self.tidy_running = True
                try:
                    assert self.engine is not None
                    assert self.engine.apply(Post("A chair line.")).ok
                    return await super().chat(request)
                finally:
                    self.tidy_running = False
            return await super().chat(request)
        finally:
            self.active[name] -= 1


async def test_the_floor_waits_and_the_agent_hears_nothing_meanwhile(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = ChairPostsClient(
        [
            json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}}),
            json.dumps({"message": "Second point."}),
        ],
        tidy_script=[TIDIED_REPLY],
    )
    client.tidy_name = "Sally Fisher"
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [sally.id]]), options())
    client.engine = r.engine

    await r.engine.run(max_beats=2)

    assert client.tidy_started
    assert client.violations == []
    assert len(client.tidy_requests) == 1
    assert "A chair line." in [message.text for message in messages(salon.id)]
    assert any(
        agent_name(request) == "Sally Fisher" and "#2 from The Chair" in request.messages[2].content
        for request in client.listen_requests
    )


class EditDuringTidyClient(FakeModelClient):
    """The user edits the notes while the agent tidies them."""

    agent_id: int = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_tidy_request(request):
            current = get_agent(self.agent_id)
            change_agent(
                self.agent_id,
                [FieldChange("memory_notes", current.memory_notes, "What the user wrote.")],
                Stamp(ChangeAuthor.YOU, T0, None),
            )
        return await super().chat(request)


async def test_an_edit_by_the_user_meanwhile_stays(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = EditDuringTidyClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    client.agent_id = sally.id
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    sally_now = get_agent(sally.id)
    assert sally_now.memory_notes == "What the user wrote."
    assert sally_now.knowledge_notes == ""
    assert kinds(sally.id) == [ChangeKind.CREATED, ChangeKind.NOTED, ChangeKind.CHANGED]
    assert ChangeKind.TIDIED not in kinds(sally.id)
    assert r.toasts() == []
    assert r.kinds().count("agent_changed") == 1
    assert states(salon.id, sally.id)[-2:] == ["updating_memory", "listening"]


async def test_a_failed_tidying_keeps_the_old_and_the_next_note_tries_again(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    over = json.dumps({"memory": "- " + "z" * 100, "knowledge": ""})
    scenarios: list[tuple[list[str | Exception], str, int]] = [
        ([ModelCallError("HTTP 500")], CALL_FAILED.format(detail="HTTP 500"), 1),
        (["nonsense", "still nonsense"], NOT_VALID, 2),
        ([json.dumps({"memory": "", "knowledge": ""})], NOTHING_WRITTEN, 1),
        ([over], TOO_LONG.format(tokens=estimate_tokens("- " + "z" * 100), limit=MEMORY_SIZE), 1),
    ]
    for failure, why, failed_calls in scenarios:
        sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
        salon = make_salon(sally, tom)
        client = FakeModelClient(
            [
                json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}}),
                json.dumps({"message": "No note here."}),
                json.dumps({"message": "A small one.", "note": {"kind": "memory", "text": "a"}}),
            ],
            tidy_script=[*failure, TIDIED_REPLY],
        )
        r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 3), options())
        caplog.clear()

        with caplog.at_level(logging.WARNING):
            await r.engine.run_beat()
        await r.engine.listening.wait()

        assert get_agent(sally.id).memory_notes == f"- {NOTE}"
        assert get_agent(sally.id).knowledge_notes == ""
        assert kinds(sally.id) == [ChangeKind.CREATED, ChangeKind.NOTED]
        assert len(client.tidy_requests) == failed_calls
        assert r.toasts() == [
            Toast("warning", TIDY_FAILED.format(name="Sally Fisher", why=why)),
        ]
        assert f"Notes not tidied for Sally Fisher: {why}" in caplog.text

        await r.engine.run_beat()
        await r.engine.listening.wait()

        assert len(client.tidy_requests) == failed_calls
        assert get_agent(sally.id).memory_notes == f"- {NOTE}"
        assert r.toasts() == [
            Toast("warning", TIDY_FAILED.format(name="Sally Fisher", why=why)),
        ]

        await r.engine.run_beat()
        await r.engine.listening.wait()

        assert len(client.tidy_requests) == failed_calls + 1
        assert get_agent(sally.id).memory_notes == "- Short."
        assert get_agent(sally.id).knowledge_notes == ""
        assert r.toasts() == [
            Toast("warning", TIDY_FAILED.format(name="Sally Fisher", why=why)),
        ]
        assert r.engine._budget._reserved == 0


async def test_a_tidying_that_shortens_is_kept_though_still_over_the_size(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    shorter = "- " + "z" * 90
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[json.dumps({"memory": shorter, "knowledge": ""})],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert estimate_tokens(shorter) > MEMORY_SIZE
    assert get_agent(sally.id).memory_notes == shorter
    assert kinds(sally.id) == [ChangeKind.CREATED, ChangeKind.NOTED, ChangeKind.TIDIED]
    assert r.toasts() == []


class RefusesOffClient(FakeModelClient):
    """A model that cannot stop reasoning, so its call went without the effort asked for."""

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if not is_tidy_request(request):
            return result
        return replace(result, refused_effort=request.reasoning_effort)


async def test_a_model_that_cannot_stop_reasoning_tidies_all_the_same(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = RefusesOffClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert client.tidy_requests[0].reasoning_effort == "none"
    assert get_agent(sally.id).memory_notes == "- Short."
    assert r.toasts() == []


async def test_a_kind_left_empty_is_cleared_and_stays_in_the_log(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", knowledge_notes="- A fact.")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[json.dumps({"memory": "- a", "knowledge": None})],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    sally_now = get_agent(sally.id)
    assert (sally_now.memory_notes, sally_now.knowledge_notes) == ("- a", "")
    records = changes_after(sally.id, 0)
    assert [(record.kind, record.field, record.before, record.after) for record in records[:2]] == [
        (ChangeKind.TIDIED, "knowledge_notes", "- A fact.", ""),
        (ChangeKind.TIDIED, "memory_notes", f"- {NOTE}", "- a"),
    ]


async def test_a_kind_left_out_is_asked_for_again(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=['{"memory": "- a"}', '{"memory": "- a"}'],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    sally_now = get_agent(sally.id)
    assert (sally_now.memory_notes, sally_now.knowledge_notes) == (f"- {NOTE}", "")
    assert kinds(sally.id) == [ChangeKind.CREATED, ChangeKind.NOTED]
    assert len(client.tidy_requests) == 2
    assert len(client.tidy_requests[1].messages) == 4
    assert r.toasts() == [
        Toast("warning", TIDY_FAILED.format(name="Sally Fisher", why=NOT_VALID)),
    ]


class StateAtTidyClient(FakeModelClient):
    """Records the agent's state just before and after the tidying call."""

    salon_id: int = 0
    agent: Agent | None = None

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.seen: list[AgentState] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_tidy_request(request):
            assert self.agent is not None
            self.seen.append(member(self.salon_id, self.agent).state)
            result = await super().chat(request)
            self.seen.append(member(self.salon_id, self.agent).state)
            return result
        return await super().chat(request)


class FloorDuringTidyClient(FakeModelClient):
    """The Chair gives the floor to the agent while it tidies."""

    engine: SalonEngine | None = None
    floor_agent_id: int = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_tidy_request(request):
            assert self.engine is not None
            assert self.engine.apply(GiveFloor(agent_id=self.floor_agent_id)).ok
        return await super().chat(request)


class FloorFirstDirector(ScriptedDirector):
    """Picks the floor holder when the Chair gave the floor, else the scripted picks."""

    def pick(self, view: FloorView) -> list[int]:
        if view.floor_agent_id is not None:
            self.views.append(view)
            return [view.floor_agent_id]
        return super().pick(view)


class HoldTomClient(FakeModelClient):
    """Holds Tom's speaking call until the test lets it go."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.release = asyncio.Event()
        self.tom_started = asyncio.Event()

    async def chat(self, request: ChatRequest) -> ChatResult:
        if (
            not is_listen_request(request)
            and not is_tidy_request(request)
            and agent_name(request) == "Tom Berg"
        ):
            self.tom_started.set()
            await self.release.wait()
        return await super().chat(request)


class PauseDuringTidyClient(FakeModelClient):
    """The Chair pauses the salon while the agent tidies."""

    engine: SalonEngine | None = None

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_tidy_request(request):
            assert self.engine is not None
            assert self.engine.apply(Pause()).ok
        return await super().chat(request)


async def _at_its_cap_makes_no_call() -> None:
    sally, tom = make_agent("Sally Fisher", token_cap=100), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "A point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run(max_beats=1)

    assert client.tidy_requests == []
    assert member(salon.id, sally).state is AgentState.SPENT
    assert get_agent(sally.id).memory_notes == f"- {NOTE}"
    assert any(
        toast == Toast("warning", AGENT_SPENT.format(name="Sally Fisher")) for toast in r.toasts()
    )


async def _over_the_salons_cap_pauses_without_a_call() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "A point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
        prompt_tokens=10_000,
        completion_tokens=0,
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())
    agent = get_agent(sally.id)
    speaking = build_request(
        r.engine.context.prompt_input(agent), specs_for(agent), PromptSettings()
    )
    speaking_reserved = reservation(speaking)
    tidy_reserved = reservation(build_tidy_request(agent, EVOLUTION, PromptSettings()))
    set_limit(
        salon.id,
        Limit.TOKEN_CAP,
        max(10_000, speaking_reserved) + tidy_reserved - 1,
    )

    await r.engine.run(max_beats=1)

    assert client.tidy_requests == []
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert any(
        toast == Toast("warning", SALON_CAP.format(label="The triangle of meaning"))
        for toast in r.toasts()
    )


async def _dozing_stays_dozing() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    ida, nils = make_agent("Ida Holm", curiosity=0), make_agent("Nils Ek")
    salon = make_salon(sally, tom, ida, nils)
    salon_store.set_engagement(salon.id, ida.id, 0.0, 3)
    client = StateAtTidyClient(
        [json.dumps({"message": "First point."})],
        listen_scripts={
            "Ida Holm": [
                json.dumps({"reports": [low_report(1)], "note": {"kind": "memory", "text": NOTE}}),
            ]
        },
        tidy_script=[TIDIED_REPLY],
    )
    client.salon_id = salon.id
    client.agent = ida
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run(max_beats=1)

    assert client.seen == [AgentState.DOZING, AgentState.DOZING]
    assert len(client.tidy_requests) == 1
    assert get_agent(ida.id).memory_notes == "- Short."
    assert member(salon.id, ida).state is AgentState.DOZING
    assert "updating_memory" not in states(salon.id, ida.id)
    assert (
        len(
            [
                entry
                for entry in entries_of_kind(salon.id, StreamKind.DOZED)
                if entry.agent_id == ida.id
            ]
        )
        == 1
    )
    assert [
        entry for entry in entries_of_kind(salon.id, StreamKind.WOKE) if entry.agent_id == ida.id
    ] == []


async def _dozing_with_the_floor_given_stays_awake() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    ida, nils = make_agent("Ida Holm", curiosity=0), make_agent("Nils Ek")
    salon = make_salon(sally, tom, ida, nils)
    salon_store.set_engagement(salon.id, ida.id, 0.0, 3)
    client = FloorDuringTidyClient(
        [
            json.dumps({"message": "First point."}),
            json.dumps({"message": "I have the floor."}),
        ],
        listen_scripts={
            "Ida Holm": [
                json.dumps({"reports": [low_report(1)], "note": {"kind": "memory", "text": NOTE}}),
            ]
        },
        tidy_script=[TIDIED_REPLY],
    )
    client.floor_agent_id = ida.id
    director = FloorFirstDirector([[sally.id]])
    r = rig(salon.id, client, director, options())
    client.engine = r.engine

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert get_agent(ida.id).memory_notes == "- Short."
    assert member(salon.id, ida).state is AgentState.LISTENING

    picked = await r.engine.run_beat()

    assert picked == [ida.id]
    assert member(salon.id, ida).state is not AgentState.DOZING
    assert director.views[-1].floor_agent_id == ida.id


async def _snoozed_while_waiting_makes_no_call() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = HoldTomClient(
        [
            json.dumps({"message": "Sally's point.", "note": {"kind": "memory", "text": NOTE}}),
            json.dumps({"message": "Tom's point."}),
        ],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id, tom.id]]),
        replace(options(), ceiling=1),
    )

    task = asyncio.create_task(r.engine.run_beat())
    await client.tom_started.wait()
    assert r.engine.apply(Snooze(agent_id=sally.id)).ok
    client.release.set()
    await task
    await r.engine.listening.wait()

    assert client.tidy_requests == []
    assert get_agent(sally.id).memory_notes == f"- {NOTE}"
    assert "updating_memory" not in states(salon.id, sally.id)
    assert member(salon.id, sally).snoozed


async def _paused_during_the_call_stores_and_stops() -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = PauseDuringTidyClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())
    client.engine = r.engine

    await r.engine.run(max_beats=1)

    assert get_agent(sally.id).memory_notes == "- Short."
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert len(client.requests) == 1
    assert len(client.tidy_requests) == 1

    assert await r.engine.run_beat() == []
    assert len(client.requests) == 1


async def test_left_as_it_was(db: SqliteDatabase) -> None:
    await _at_its_cap_makes_no_call()
    await _over_the_salons_cap_pauses_without_a_call()
    await _dozing_stays_dozing()
    await _dozing_with_the_floor_given_stays_awake()
    await _snoozed_while_waiting_makes_no_call()
    await _paused_during_the_call_stores_and_stops()


async def test_notes_exactly_at_their_size_make_no_call(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    exact_note = "x" * 78
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": exact_note}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert estimate_tokens(f"- {exact_note}") == MEMORY_SIZE
    assert get_agent(sally.id).memory_notes == f"- {exact_note}"
    assert client.tidy_requests == []


class SwitchOffWhileComposingClient(FakeModelClient):
    """The user switches off taking notes while Sally composes."""

    agent_id: int = 0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.switched = False

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not self.switched and agent_name(request) == "Sally Fisher":
            self.switched = True
            change_agent(
                self.agent_id,
                [FieldChange("takes_notes", True, False)],
                Stamp(ChangeAuthor.YOU, T0, None),
            )
        return await super().chat(request)


async def test_taking_notes_switched_off_meanwhile_keeps_the_note_without_tidying(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = SwitchOffWhileComposingClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    client.agent_id = sally.id
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert not get_agent(sally.id).takes_notes
    assert get_agent(sally.id).memory_notes == f"- {NOTE}"
    assert client.tidy_requests == []


async def test_a_pause_during_a_failed_tidy_logs_without_a_toast(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = PauseDuringTidyClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=["nonsense"],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())
    client.engine = r.engine

    with caplog.at_level(logging.WARNING):
        await r.engine.run(max_beats=1)

    assert get_salon(salon.id).state is SalonState.PAUSED
    assert f"Notes not tidied for Sally Fisher: {NOT_VALID}" in caplog.text
    assert r.toasts() == []


async def test_a_tidying_that_takes_the_agent_to_its_cap_spends_it(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher", token_cap=240), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
        prompt_tokens=100,
        completion_tokens=20,
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert len(client.tidy_requests) == 1
    assert get_agent(sally.id).memory_notes == "- Short."
    assert agent_tokens(salon.id, sally.id) == 240
    assert member(salon.id, sally).state is AgentState.SPENT
    assert any(
        toast == Toast("warning", AGENT_SPENT.format(name="Sally Fisher")) for toast in r.toasts()
    )


async def test_settle_puts_back_an_agent_left_updating_memory(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([[]]))
    recorder = r.engine.context.recorder
    recorder.set_agent_state(get_agent(sally.id), AgentState.UPDATING_MEMORY)

    recorder.settle()

    assert member(salon.id, sally).state is AgentState.LISTENING


class TidyBeforeListenClient(FakeModelClient):
    """Holds Ida's listen call while Tom's tidying and Nils's listen call wait."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.ida_started = asyncio.Event()
        self.release = asyncio.Event()
        self.order: list[str] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_listen_request(request) and agent_name(request) == "Ida Holm":
            self.ida_started.set()
            await self.release.wait()
        if is_tidy_request(request):
            self.order.append("tidy")
        elif is_listen_request(request) and agent_name(request) == "Nils Ek":
            self.order.append("nils")
        return await super().chat(request)


async def test_a_waiting_tidying_goes_before_a_waiting_listen_call(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    ida, nils = make_agent("Ida Holm"), make_agent("Nils Ek")
    salon = make_salon(sally, tom, ida, nils)
    client = TidyBeforeListenClient(
        [json.dumps({"message": "First point."})],
        listen_scripts={"Tom Berg": [json.dumps({"note": {"kind": "memory", "text": NOTE}})]},
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]]),
        replace(options(), ceiling=1),
    )

    task = asyncio.create_task(r.engine.run_beat())
    await client.ida_started.wait()
    for _ in range(100):
        waiting = r.engine.context.ceiling._waiting  # the queue is what the test checks
        if len(waiting) >= 2 and any(int(entry[0]) == 1 for entry in waiting):
            break
        await asyncio.sleep(0)
    else:
        raise AssertionError("tidying never waited for a slot")
    client.release.set()
    await task
    await r.engine.listening.wait()

    assert client.order == ["tidy", "nils"]


async def test_a_lost_reply_sets_off_nothing(db: SqliteDatabase) -> None:
    existing = "- " + "z" * 100
    sally = make_agent("Sally Fisher", memory_notes=existing, max_tokens=10)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "x" * 200, "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run_beat()
    await r.engine.listening.wait()

    assert get_agent(sally.id).memory_notes == existing
    assert kinds(sally.id) == [ChangeKind.CREATED]
    assert client.tidy_requests == []


def test_what_it_reads(db: SqliteDatabase) -> None:
    sally = make_agent(
        "Sally Fisher",
        role="semiotician",
        company="The Sign Shop",
        memory="I was told the triangle matters.",
        positions="- Meaning is in the sign.",
        motivation="To find what is fixed.",
        assumptions="- Signs are arbitrary.",
        memory_notes="- Tom doubted the triangle.",
        knowledge_notes="- Use decides meaning.",
        reasoning_effort=ReasoningEffort.MEDIUM.value,
    )
    agent = get_agent(sally.id)
    evolution = EvolutionSettings()
    settings = PromptSettings()

    request = build_tidy_request(agent, evolution, settings)

    assert request.model == agent.model
    assert request.temperature == agent.temperature
    assert request.reasoning_effort == "none"
    assert request.max_tokens == evolution.memory_max_tokens + settings.reasoning_allowance_tokens
    assert len(request.messages) == 2
    assert request.messages[0].role == "system"
    assert request.messages[0].content == TIDY_SYSTEM.format(name="Sally Fisher", lines=5)
    user = request.messages[1].content
    assert "Name: Sally Fisher" in user
    assert "Role: semiotician" in user
    assert "Company: The Sign Shop" in user
    assert MESSAGE_LIMIT.format(max_tokens=agent.max_tokens) not in "\n".join(
        message.content for message in request.messages
    )
    assert TIDY_YOURS in user
    assert "I was told the triangle matters." in user
    assert f"{TIDY_MEMORY}\n- Tom doubted the triangle." in user
    assert f"{TIDY_KNOWLEDGE}\n- Use decides meaning." in user
    assert "- Meaning is in the sign." in user
    assert "To find what is fixed." in user
    assert "- Signs are arbitrary." in user

    empty = get_agent(make_agent("Tom Berg").id)
    empty_request = build_tidy_request(empty, evolution, settings)
    assert TIDY_NONE in empty_request.messages[1].content
    assert parse_tidied('{"memory": "- a", "knowledge": null}') == Tidied(
        memory="- a", knowledge=""
    )
    with pytest.raises(ReplyError):
        parse_tidied('{"memory": "- a"}')


async def test_its_tokens_count_for_the_agent_and_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": NOTE}})],
        tidy_script=[TIDIED_REPLY],
        prompt_tokens=100,
        completion_tokens=20,
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options())

    await r.engine.run(max_beats=1)

    usages = list(TokenUsage.select().where(TokenUsage.agent == sally.id).order_by(TokenUsage.id))
    assert [usage.kind for usage in usages] == [
        UsageKind.SPEAKING.value,
        UsageKind.SPEAKING.value,
    ]
    assert sum(usage.prompt_tokens for usage in usages) == 200
    assert sum(usage.completion_tokens for usage in usages) == 40
    assert agent_tokens(salon.id, sally.id) == 240
    assert salon_tokens(salon.id) == 240
    assert agent_tokens_by_kind(salon.id, sally.id)[UsageKind.SPEAKING] == 240
    assert agent_tokens_by_kind(salon.id, sally.id)[UsageKind.LISTENING] == 0
    assert r.engine._budget._reserved == 0


@pytest.mark.parametrize(("size", "lines"), [(200, 2), (600, 5), (2000, 17)])
def test_the_length_is_asked_in_lines_never_as_a_count_of_words(
    db: SqliteDatabase, size: int, lines: int
) -> None:
    evolution = EvolutionSettings(memory_max_tokens=size)
    tom = get_agent(make_agent("Tom Berg").id)
    asked = build_tidy_request(tom, evolution, PromptSettings()).messages[0].content

    assert f"about {lines} lines in all" in asked
    assert "Do not count words" in asked
    assert "thrown away" not in asked
