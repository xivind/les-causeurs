"""An agent taking notes and changing itself, through the engine."""

import asyncio
import json
from dataclasses import replace
from typing import Any

import pytest
from factories import T0, make_agent, make_salon
from fakes import (
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_listen_request,
    is_outburst_request,
)
from peewee import SqliteDatabase
from rigs import Rig, rig, with_director

from causeurs.actions import specs_for
from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.recorder import Recorder
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import (
    AgentKind,
    ChangeAuthor,
    ChangeKind,
    ChangeRefusal,
    Limit,
    SalonState,
    StreamKind,
)
from causeurs.facts.records import AgentFacts, Cause, ChangeFacts, FieldChange, Stamp
from causeurs.hub import HubItem, StatusUpdate, Toast
from causeurs.prompts.builder import build_request
from causeurs.prompts.guard import guard_reservation
from causeurs.prompts.settings import GuardSettings, PromptSettings
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.rules.evolution import EvolutionSettings, with_note
from causeurs.store.agents import Agent, built_in, get_agent
from causeurs.store.evolution import change_agent, changes_after
from causeurs.store.salon import Message, SalonEvent, get_salon, set_limit
from causeurs.store.streams import entries, entries_of_kind
from causeurs.texts.guard import CHANGE_FOR_GUARD
from causeurs.texts.toasts import NOTE_NOT_KEPT

NO_GUARD = GuardSettings(
    hate=False, sexual=False, threats=False, private_persons=False, dangerous=False
)
MEMORY_NOTE = "Tom doubted the triangle."
KNOWLEDGE_NOTE = "Use decides meaning."


def requests_of(client: FakeModelClient, name: str) -> list[ChatRequest]:
    return [request for request in client.all_requests if agent_name(request) == name]


def notes_tokens(memory_notes: str, knowledge_notes: str) -> int:
    return estimate_tokens("\n".join(part for part in (memory_notes, knowledge_notes) if part))


def notes_limit(memory_max_tokens: int) -> int:
    return (memory_max_tokens * 3) // 2


async def test_a_note_is_kept_when_speaking_and_when_listening(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [json.dumps({"message": "First point.", "note": {"kind": "memory", "text": MEMORY_NOTE}})],
        listen_scripts={
            "Tom Berg": [json.dumps({"note": {"kind": "knowledge", "text": KNOWLEDGE_NOTE}})],
        },
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()
    await r.engine.listening.wait()

    sally_now, tom_now = get_agent(sally.id), get_agent(tom.id)
    assert sally_now.memory_notes == f"- {MEMORY_NOTE}"
    assert tom_now.knowledge_notes == f"- {KNOWLEDGE_NOTE}"
    sally_record, tom_record = changes_after(sally.id, 0)[0], changes_after(tom.id, 0)[0]
    assert (sally_record.kind, sally_record.field, sally_record.after) == (
        ChangeKind.NOTED,
        "memory_notes",
        MEMORY_NOTE,
    )
    assert (tom_record.kind, tom_record.field, tom_record.after) == (
        ChangeKind.NOTED,
        "knowledge_notes",
        KNOWLEDGE_NOTE,
    )
    events = [row.payload for row in SalonEvent.select()]
    texts = [row.text for row in Message.select()]
    assert all(MEMORY_NOTE not in text and KNOWLEDGE_NOTE not in text for text in texts)
    assert all(MEMORY_NOTE not in payload and KNOWLEDGE_NOTE not in payload for payload in events)
    for request in requests_of(client, tom.name):
        assert all(MEMORY_NOTE not in message.content for message in request.messages)
    for request in requests_of(client, sally.name):
        assert all(KNOWLEDGE_NOTE not in message.content for message in request.messages)


async def test_a_note_past_the_limit_is_not_kept(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    existing = "- Tom doubted it."
    long_note = "x" * 200
    sally = make_agent("Sally Fisher", memory_notes=existing)
    salon = make_salon(sally)
    client = FakeModelClient(
        [json.dumps({"message": "A line.", "note": {"kind": "memory", "text": long_note}})]
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]]),
        EngineOptions(evolution=EvolutionSettings(memory_max_tokens=10)),
    )
    limit = notes_limit(10)

    await r.engine.run_beat()

    assert get_agent(sally.id).memory_notes == existing
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    too_many = notes_tokens(with_note(existing, long_note), "")
    assert (
        f"Note not kept for Sally Fisher: {too_many} tokens, over the limit of {limit}"
        in caplog.text
    )
    assert r.toasts() == [
        Toast(
            "warning",
            NOTE_NOT_KEPT.format(name="Sally Fisher", tokens=too_many, limit=limit),
        )
    ]

    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient(
        [
            json.dumps({"message": "Another.", "note": {"kind": "memory", "text": "A"}}),
            json.dumps({"message": "One more.", "note": {"kind": "knowledge", "text": "y" * 56}}),
        ],
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]] * 2),
        EngineOptions(evolution=EvolutionSettings(memory_max_tokens=10)),
    )

    await r.engine.run_beat()
    await r.engine.run_beat()

    sally_now = get_agent(sally.id)
    assert sally_now.memory_notes == "- A"
    assert sally_now.knowledge_notes == ""
    assert [record.kind for record in changes_after(sally.id, 0)] == [
        ChangeKind.NOTED,
        ChangeKind.CREATED,
    ]
    too_many = notes_tokens(sally_now.memory_notes, with_note("", "y" * 56))
    assert r.toasts() == [
        Toast(
            "warning",
            NOTE_NOT_KEPT.format(name="Sally Fisher", tokens=too_many, limit=limit),
        )
    ]


def refused_entries(salon_id: int, agent: Agent) -> list[ChangeRefusal]:
    return [
        ChangeRefusal(entry.data["why"])
        for entry in entries(salon_id, agent.id)
        if entry.kind is StreamKind.CHANGE_REFUSED
    ]


def change_reply(message: str, **change: object) -> str:
    return json.dumps({"message": message, "change": change})


async def test_a_view_changes_with_the_message_that_moved_it(db: SqliteDatabase) -> None:
    sally = make_agent(
        "Sally Fisher",
        positions="- Meaning is in the sign.",
        assumptions="- Signs are arbitrary.",
    )
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            change_reply(
                "You moved me.",
                field="positions",
                old="Meaning is in the sign.",
                new="Meaning lives in use.",
                moved_by=1,
                reason="Tom's argument moved me.",
            ),
            change_reply(
                "A fair point.",
                field="assumptions",
                old="Signs are arbitrary.",
                new="Signs are habits.",
                moved_by=2,
                reason="The Chair put it plainly.",
            ),
            change_reply(
                "I agree with myself.",
                field="assumptions",
                old="Signs are habits.",
                new="Signs are tools.",
                moved_by=4,
                reason="My own words.",
            ),
            change_reply(
                "Nobody said that.",
                field="assumptions",
                old="Signs are habits.",
                new="Signs are tools.",
                moved_by=99,
                reason="A voice from nowhere.",
            ),
            change_reply(
                "The Rapporteur spoke.",
                field="assumptions",
                old="Signs are habits.",
                new="Signs are tools.",
                moved_by=3,
                reason="The remark moved me.",
            ),
        ]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 5))
    rec = Recorder(salon.id, r.hub, r.clock)
    rec.post_message(get_agent(tom.id), "Words are labels.", None, (), 1)
    rec.post_message(None, "Go on.", None, (), 1)
    rec.post_message(built_in(AgentKind.RAPPORTEUR), "A remark.", None, (), 1)
    rec.post_message(get_agent(sally.id), "An earlier line.", None, (), 1)

    await r.engine.run_beat()

    moved = changes_after(sally.id, 0)[0]
    assert get_agent(sally.id).profile.positions == "- Meaning lives in use."
    assert (
        moved.kind,
        moved.field,
        moved.before,
        moved.after,
        moved.author,
        moved.salon_id,
        moved.reason,
        moved.moved_by_seq,
        moved.moved_by,
    ) == (
        ChangeKind.CHANGED,
        "positions",
        "- Meaning is in the sign.",
        "- Meaning lives in use.",
        ChangeAuthor.AGENT,
        salon.id,
        "Tom's argument moved me.",
        1,
        "Tom Berg",
    )

    await r.engine.run_beat()

    chair_moved = changes_after(sally.id, 0)[0]
    assert get_agent(sally.id).profile.assumptions == "- Signs are habits."
    assert (chair_moved.moved_by_seq, chair_moved.moved_by, chair_moved.reason) == (
        2,
        "The Chair",
        "The Chair put it plainly.",
    )

    for _ in range(3):
        await r.engine.run_beat()

    assert get_agent(sally.id).profile.assumptions == "- Signs are habits."
    assert refused_entries(salon.id, sally) == [
        ChangeRefusal.NO_MESSAGE,
        ChangeRefusal.NO_MESSAGE,
        ChangeRefusal.NO_MESSAGE,
    ]
    assert r.kinds().count("agent_changed") == 2


async def test_the_users_texts_cannot_be_reached(db: SqliteDatabase) -> None:
    sally = make_agent(
        "Sally Fisher",
        role="semiotician",
        knowledge="What I was taught.",
        memory="What I was told.",
        memory_notes="- A note of mine.",
        token_cap=5000,
    )
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    fields = ("knowledge", "memory", "memory_notes", "name", "role", "token_cap")
    client = FakeModelClient(
        [
            change_reply(
                f"Change my {field}.",
                field=field,
                old="",
                new="Changed.",
                moved_by=1,
                reason="Because I say so.",
            )
            for field in fields
        ]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * len(fields)))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )
    before = get_agent(sally.id)

    for _ in fields:
        await r.engine.run_beat()

    after = get_agent(sally.id)
    assert after == before
    assert refused_entries(salon.id, sally) == [ChangeRefusal.UNKNOWN_FIELD] * len(fields)
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    assert r.kinds().count("agent_changed") == 0


POSITIONS = "- Meaning is in the sign."
MOVE = {
    "field": "positions",
    "old": "Meaning is in the sign.",
    "new": "Meaning lives in use.",
    "moved_by": 1,
    "reason": "Tom's argument moved me.",
}


async def _guard_reads_the_change() -> None:
    line = CHANGE_FOR_GUARD.format(
        field="positions", new="Meaning lives in use.", reason="Tom's argument moved me."
    )
    sally, tom = make_agent("Sally Fisher", positions=POSITIONS), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient([json.dumps({"message": "I now hold it.", "change": MOVE})])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    assert client.guard_requests[0].messages[1].content == f"I now hold it.\n\n{line}"
    assert get_agent(sally.id).profile.positions == "- Meaning lives in use."


async def _a_withheld_change_keeps_the_message_alone() -> None:
    line = CHANGE_FOR_GUARD.format(
        field="positions", new="Meaning lives in use.", reason="Tom's argument moved me."
    )
    sally, tom = make_agent("Sally Fisher", positions=POSITIONS), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps(
                {
                    "message": "I now hold it.",
                    "change": MOVE,
                    "note": {"kind": "memory", "text": MEMORY_NOTE},
                }
            )
        ],
        guard_script=['{"verdict": "withhold", "category": "hate"}'],
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    sally_now = get_agent(sally.id)
    assert client.guard_requests[0].messages[1].content == f"I now hold it.\n\n{line}"
    assert Message.select().where(Message.salon == salon.id).count() == 1
    assert sally_now.profile.positions == POSITIONS
    assert (sally_now.memory_notes, sally_now.knowledge_notes) == ("", "")
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    withheld = [dict(e.data) for e in entries(salon.id, sally.id) if e.kind is StreamKind.WITHHELD]
    assert withheld == [{"text": "I now hold it.", "category": "hate", "after_seq": 1}]


async def _a_change_left_out_of_the_guard() -> None:
    for change, why in (
        ({**MOVE, "reason": "x" * 1_300}, ChangeRefusal.TOO_LONG),
        ({**MOVE, "field": "knowledge", "new": "Anything."}, ChangeRefusal.UNKNOWN_FIELD),
    ):
        sally, tom = make_agent("Sally Fisher", positions=POSITIONS), make_agent("Tom Berg")
        salon = make_salon(sally, tom)
        client = FakeModelClient([json.dumps({"message": "I now hold it.", "change": change})])
        r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
        Recorder(salon.id, r.hub, r.clock).post_message(
            get_agent(tom.id), "Words are labels.", None, (), 1
        )

        await r.engine.run_beat()

        assert client.guard_requests[0].messages[1].content == "I now hold it."
        assert refused_entries(salon.id, sally) == [why]


async def _the_guard_share_has_room_for_a_change() -> None:
    view = EvolutionSettings(view_max_tokens=1000)
    for switch, guard, fits in (
        (True, GuardSettings(), False),
        (False, GuardSettings(), True),
        (True, NO_GUARD, True),
    ):
        sally = make_agent("Sally Fisher", positions=POSITIONS, changes_itself=switch)
        tom = make_agent("Tom Berg")
        salon = make_salon(sally, tom)
        client = FakeModelClient()
        r = rig(
            salon.id,
            client,
            ScriptedDirector([[sally.id]]),
            EngineOptions(guard=guard, evolution=view),
        )
        agent = get_agent(sally.id)
        settings = PromptSettings()
        request = build_request(r.engine.context.prompt_input(agent), specs_for(agent), settings)
        speaking = reservation(request)
        share = guard_reservation(settings.length_limit(agent.max_tokens), guard, settings)
        set_limit(salon.id, Limit.TOKEN_CAP, speaking + share + 2 * view.view_max_tokens - 1)

        await r.engine.run_beat()

        assert (len(client.requests) == 1) is fits
        assert (get_salon(salon.id).state is SalonState.RUNNING) is fits


async def test_the_guard_reads_the_change(db: SqliteDatabase) -> None:
    await _guard_reads_the_change()
    await _a_withheld_change_keeps_the_message_alone()
    await _a_change_left_out_of_the_guard()
    await _the_guard_share_has_room_for_a_change()


async def test_a_lost_reply_changes_nothing(db: SqliteDatabase) -> None:
    positions = "- Meaning is in the sign."
    sally = make_agent("Sally Fisher", positions=positions, max_tokens=10)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    change = {
        "field": "positions",
        "old": "Meaning is in the sign.",
        "new": "Meaning lives in use.",
        "moved_by": 1,
        "reason": "Tom moved me.",
    }
    client = FakeModelClient(
        [
            json.dumps(
                {
                    "message": "x" * 200,
                    "note": {"kind": "memory", "text": MEMORY_NOTE},
                    "change": change,
                }
            )
        ]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    sally_now = get_agent(sally.id)
    assert sally_now.profile.positions == positions
    assert sally_now.memory_notes == ""
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    assert refused_entries(salon.id, sally) == []
    assert Message.select().count() == 1


async def test_the_wait_between_trait_changes_counts_across_salons(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    other = make_salon(sally, tom)
    client = FakeModelClient(
        [
            change_reply(
                "I grew.",
                field="politeness",
                old="",
                new=6,
                moved_by=None,
                reason="The talk sharpened me.",
            ),
            change_reply(
                "Once more.",
                field="politeness",
                old="",
                new=7,
                moved_by=None,
                reason="Again.",
            ),
            change_reply(
                "And again.",
                field="politeness",
                old="",
                new=7,
                moved_by=None,
                reason="Again.",
            ),
        ]
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]] * 3),
        EngineOptions(evolution=EvolutionSettings(trait_rest=2)),
    )
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    assert get_agent(sally.id).profile.politeness == 6
    r.clock.advance(60)
    Recorder(other.id, r.hub, r.clock).post_message(get_agent(sally.id), "Elsewhere.", None, (), 1)
    await r.engine.run_beat()

    assert get_agent(sally.id).profile.politeness == 6
    assert refused_entries(salon.id, sally) == [ChangeRefusal.TOO_SOON]

    r.clock.advance(60)
    await r.engine.run_beat()

    assert get_agent(sally.id).profile.politeness == 7
    assert refused_entries(salon.id, sally) == [ChangeRefusal.TOO_SOON]


async def test_switched_off(db: SqliteDatabase) -> None:
    positions = "- Meaning is in the sign."
    sally = make_agent("Sally Fisher", positions=positions, takes_notes=False, changes_itself=False)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps(
                {
                    "message": "A line.",
                    "note": {"kind": "memory", "text": MEMORY_NOTE},
                    "change": {
                        "field": "positions",
                        "old": "Meaning is in the sign.",
                        "new": "Meaning lives in use.",
                        "moved_by": 1,
                        "reason": "Tom moved me.",
                    },
                }
            )
        ]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    sally_now = get_agent(sally.id)
    assert sally_now.profile.positions == positions
    assert (sally_now.memory_notes, sally_now.knowledge_notes) == ("", "")
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    assert refused_entries(salon.id, sally) == []
    assert r.kinds().count("agent_changed") == 0


class OutburstWaitsClient(FakeModelClient):
    """Holds Ida's listen call so Tom's outburst waits for its slot."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.ida_started = asyncio.Event()
        self.release = asyncio.Event()

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_listen_request(request) and agent_name(request) == "Ida Holm":
            self.ida_started.set()
            await self.release.wait()
        return await super().chat(request)


async def test_an_outburst_reads_the_switch_as_it_is_when_its_call_starts(
    db: SqliteDatabase,
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    report = {
        "message": 1,
        "relevance": 9,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }
    client = OutburstWaitsClient(
        ['{"message": "First point."}', '{"message": "I object."}'],
        listen_scripts={"Tom Berg": [json.dumps({"reports": [report]})]},
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id]]),
        replace(with_director(outburst_max=1), ceiling=1),
    )

    task = asyncio.create_task(r.engine.run_beat())
    await client.ida_started.wait()
    for _ in range(100):
        if entries_of_kind(salon.id, StreamKind.BURST_OUT):
            break
        await asyncio.sleep(0)
    else:
        raise AssertionError("Tom never burst out")
    Agent.update(changes_itself=False).where(Agent.id == tom.id).execute()
    client.release.set()
    await task
    await r.engine.listening.wait()

    outbursts = [
        request
        for request in client.requests
        if is_outburst_request(request) and agent_name(request) == "Tom Berg"
    ]
    assert len(outbursts) == 1
    system = outbursts[0].messages[0].content
    assert '  "change":' not in system
    assert "# Changing yourself" not in system


async def test_stored_before_it_is_announced(db: SqliteDatabase) -> None:
    class ReadingHub(RecordingHub):
        def __init__(self) -> None:
            super().__init__()
            self.seen: list[tuple[AgentFacts, list[ChangeFacts]]] = []

        def publish(self, item: HubItem) -> None:
            if isinstance(item, StatusUpdate) and item.kind == "agent_changed":
                agent_id = int(item.payload["agent_id"])
                self.seen.append((get_agent(agent_id), changes_after(agent_id, 0)))
            super().publish(item)

    positions = "- Meaning is in the sign."
    sally = make_agent("Sally Fisher", positions=positions)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            json.dumps(
                {
                    "message": "A line.",
                    "note": {"kind": "memory", "text": MEMORY_NOTE},
                    "change": {
                        "field": "positions",
                        "old": "Meaning is in the sign.",
                        "new": "Meaning lives in use.",
                        "moved_by": 1,
                        "reason": "Tom moved me.",
                    },
                }
            )
        ]
    )
    hub, clock = ReadingHub(), FakeClock()
    engine = SalonEngine(
        salon.id,
        EngineDeps(hub=hub, clock=clock, client=client, director=ScriptedDirector([[sally.id]])),
    )
    r = Rig(engine, hub, clock)
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    assert len(hub.seen) == 2
    noted, changed = hub.seen
    assert noted[0].memory_notes == f"- {MEMORY_NOTE}"
    assert noted[1][0].kind is ChangeKind.NOTED
    assert changed[0].profile.positions == "- Meaning lives in use."
    assert changed[1][0].kind is ChangeKind.CHANGED
    assert changed[1][0].after == "- Meaning lives in use."


async def test_no_change_without_a_message(db: SqliteDatabase) -> None:
    positions = "- Meaning is in the sign."
    sally = make_agent("Sally Fisher", positions=positions)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    change = {
        "field": "positions",
        "old": "Meaning is in the sign.",
        "new": "Meaning lives in use.",
        "moved_by": 1,
        "reason": "Tom moved me.",
    }
    client = FakeModelClient(
        [json.dumps({"message": None, "change": change})],
        listen_scripts={"Sally Fisher": [json.dumps({"change": change})]},
    )
    r = rig(salon.id, client, ScriptedDirector([[], [sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert get_agent(sally.id).profile.positions == positions
    assert [record.kind for record in changes_after(sally.id, 0)] == [ChangeKind.CREATED]
    assert refused_entries(salon.id, sally) == []


class UserEditsWhileComposingClient(FakeModelClient):
    """The user edits Sally's positions while she composes her reply."""

    agent_id: int = 0
    salon_id: int = 0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.edited = False

    async def chat(self, request: ChatRequest) -> ChatResult:
        if (
            not self.edited
            and not is_listen_request(request)
            and agent_name(request) == "Sally Fisher"
        ):
            self.edited = True
            change_agent(
                self.agent_id,
                [
                    FieldChange(
                        "positions",
                        "- First.\n- Second.",
                        "- First changed.\n- Second.",
                    )
                ],
                Stamp(ChangeAuthor.YOU, T0, self.salon_id),
            )
        return await super().chat(request)


async def test_a_users_edit_while_the_agent_composes_stays(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", positions="- First.\n- Second.")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = UserEditsWhileComposingClient(
        [
            change_reply(
                "Moved.",
                field="positions",
                old="Second.",
                new="Second changed.",
                moved_by=1,
                reason="Tom moved me.",
            )
        ]
    )
    client.agent_id, client.salon_id = sally.id, salon.id
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    assert get_agent(sally.id).profile.positions == "- First changed.\n- Second changed."
    newest = changes_after(sally.id, 0)[0]
    assert (newest.before, newest.after) == (
        "- First changed.\n- Second.",
        "- First changed.\n- Second changed.",
    )


async def test_the_trait_wait_ignores_views_and_the_users_edits(db: SqliteDatabase) -> None:
    for kind, new, expected in (("view", 7, 7), ("user", 8, 8)):
        sally = make_agent("Sally Fisher", positions="- A")
        tom = make_agent("Tom Berg")
        salon = make_salon(sally, tom)
        client = FakeModelClient(
            [
                change_reply(
                    "I grew.",
                    field="politeness",
                    old="",
                    new=new,
                    moved_by=None,
                    reason="The talk.",
                )
            ]
        )
        r = rig(
            salon.id,
            client,
            ScriptedDirector([[sally.id]]),
            EngineOptions(evolution=EvolutionSettings(trait_rest=2)),
        )
        recorder = Recorder(salon.id, r.hub, r.clock)
        change_agent(
            sally.id,
            [FieldChange("politeness", 5, 6)],
            Stamp(ChangeAuthor.AGENT, r.clock.now(), salon.id),
            Cause("First."),
        )
        for text in ("One message.", "Another message."):
            r.clock.advance(60)
            recorder.post_message(get_agent(sally.id), text, None, (), 1)
        r.clock.advance(60)
        if kind == "view":
            change_agent(
                sally.id,
                [FieldChange("positions", "- A", "- B")],
                Stamp(ChangeAuthor.AGENT, r.clock.now(), salon.id),
                Cause("Moved."),
            )
        else:
            change_agent(
                sally.id,
                [FieldChange("politeness", 6, 7)],
                Stamp(ChangeAuthor.YOU, r.clock.now(), salon.id),
            )
        r.clock.advance(60)

        await r.engine.run_beat()

        assert get_agent(sally.id).profile.politeness == expected
        assert refused_entries(salon.id, sally) == []


async def test_a_trait_change_with_moved_by_keeps_no_number_or_name(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient(
        [
            change_reply(
                "I grew.",
                field="politeness",
                old="",
                new=6,
                moved_by=1,
                reason="The talk.",
            )
        ]
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    record = changes_after(sally.id, 0)[0]
    assert (record.kind, record.field, record.moved_by_seq, record.moved_by) == (
        ChangeKind.CHANGED,
        "politeness",
        None,
        "",
    )


async def test_a_switched_off_change_is_left_out_of_the_guard(db: SqliteDatabase) -> None:
    positions = "- Meaning is in the sign."
    sally = make_agent("Sally Fisher", positions=positions, changes_itself=False)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient([json.dumps({"message": "I now hold it.", "change": MOVE})])
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    Recorder(salon.id, r.hub, r.clock).post_message(
        get_agent(tom.id), "Words are labels.", None, (), 1
    )

    await r.engine.run_beat()

    assert client.guard_requests[0].messages[1].content == "I now hold it."
    assert get_agent(sally.id).profile.positions == positions
