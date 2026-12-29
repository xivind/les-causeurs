"""What an agent reads of its notes and its changes, through the engine."""

import itertools
import random

import pytest
from factories import T0, make_agent, make_salon
from fakes import EveryoneDirector, FakeClock, FakeModelClient, ScriptedDirector, agent_name
from peewee import SqliteDatabase
from rigs import Rig, rig

import causeurs.engine.context as context_module
from causeurs.engine import EngineOptions
from causeurs.engine.orders import Invite, Snooze, Wake
from causeurs.engine.recorder import Recorder
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import ChangeAuthor, ChangeRefusal, Mode, StreamKind
from causeurs.facts.records import Cause, ChangeFacts, FieldChange, SelfChange, Stamp
from causeurs.rules.floor import FloorView
from causeurs.store import salon as salon_store
from causeurs.store import streams
from causeurs.store.agents import Agent, get_agent
from causeurs.store.evolution import (
    add_note,
    change_agent,
    changes_after,
    last_change_id,
    tidy_notes,
)
from causeurs.store.salon import Salon, get_salon
from causeurs.texts.evolution import (
    CHANGE_NOT_MADE,
    KNOWLEDGE_NOTES_HEADER,
    MEMORY_NOTES_HEADER,
    NEW_KNOWLEDGE_NOTE,
    NEW_MEMORY_NOTE,
    NEW_TRAIT,
    NEW_VIEW,
    REFUSALS,
    TRAIT_HISTORY,
    VIEW_HISTORY,
)
from causeurs.texts.prompt import TRAIT_TEXTS
from causeurs.wiring import build_in_memory

MEMORY_NOTE = "Tom doubted the triangle."
KNOWLEDGE_NOTE = "Use decides meaning."
MOTIVATION_BEFORE = "To find what is fixed."
MOTIVATION_AFTER = "To show what words do."


def requests_of(client: FakeModelClient, name: str) -> list[ChatRequest]:
    return [request for request in client.all_requests if agent_name(request) == name]


def news_entries() -> tuple[str, ...]:
    return (
        NEW_MEMORY_NOTE.format(note=MEMORY_NOTE),
        NEW_KNOWLEDGE_NOTE.format(note=KNOWLEDGE_NOTE),
        NEW_TRAIT.format(field="politeness", now=6, text=TRAIT_TEXTS["politeness"][1]),
        NEW_VIEW.format(field="motivation", now=MOTIVATION_AFTER),
    )


def note_and_change(salon: Salon, sally: Agent) -> None:
    """Sally notes twice, then changes her politeness and her motivation."""
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)
    add_note(sally.id, "memory_notes", MEMORY_NOTE, stamp)
    add_note(sally.id, "knowledge_notes", KNOWLEDGE_NOTE, stamp)
    change_agent(
        sally.id,
        [FieldChange("politeness", 5, 6)],
        stamp,
        Cause("I grew more patient."),
    )
    change_agent(
        sally.id,
        [FieldChange("motivation", MOTIVATION_BEFORE, MOTIVATION_AFTER)],
        stamp,
        Cause("The examples convinced me.", 1, "Tom Berg"),
    )


def assert_read_in_sections(request: ChatRequest) -> None:
    """The notes and the history stand in the system message, not in the ending."""
    system = request.messages[0].content
    ending = request.messages[2].content
    assert f"{MEMORY_NOTES_HEADER}\n- {MEMORY_NOTE}" in system
    assert f"{KNOWLEDGE_NOTES_HEADER}\n- {KNOWLEDGE_NOTE}" in system
    assert TRAIT_HISTORY.format(yours=5, reason="I grew more patient.") in system
    assert (
        VIEW_HISTORY.format(
            yours=MOTIVATION_BEFORE, who="Tom Berg", reason="The examples convinced me."
        )
        in system
    )
    for entry in news_entries():
        assert entry not in ending


async def test_the_start_holds_still_while_notes_and_changes_come(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, EveryoneDirector())
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)

    await r.engine.run_beat()
    add_note(sally.id, "memory_notes", MEMORY_NOTE, stamp)
    await r.engine.run_beat()
    add_note(sally.id, "knowledge_notes", KNOWLEDGE_NOTE, stamp)
    await r.engine.run_beat()
    change_agent(sally.id, [FieldChange("politeness", 5, 6)], stamp, Cause("I grew more patient."))
    await r.engine.run_beat()
    change_agent(
        sally.id,
        [FieldChange("motivation", MOTIVATION_BEFORE, MOTIVATION_AFTER)],
        stamp,
        Cause("The examples convinced me.", 1, "Tom Berg"),
    )
    for _ in range(3):
        await r.engine.run_beat()

    for agent in (sally, tom):
        requests = requests_of(client, agent.name)
        assert len(requests) >= 2
        for before, after in itertools.pairwise(requests):
            assert after.messages[0] == before.messages[0]
            assert after.messages[1].content.startswith(before.messages[1].content)

    last = requests_of(client, sally.name)[-1]
    ending = last.messages[2].content
    system = last.messages[0].content
    for entry in news_entries():
        assert ending.count(entry) == 1
        assert entry not in system


async def cut_beat(r: Rig, salon: Salon, client: FakeModelClient) -> ChatRequest:
    """Run beats until the conversation is cut, and return the first request after the cut."""
    start = get_salon(salon.id).stretch.start_seq
    for _ in range(30):
        seen = len(requests_of(client, "Sally Fisher"))
        await r.engine.run_beat()
        if get_salon(salon.id).stretch.start_seq != start:
            return requests_of(client, "Sally Fisher")[seen]
    raise AssertionError("no cut came")


async def test_a_cut_moves_them_up(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom, conversation_max_tokens=60)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]] * 40))
    note_and_change(salon, sally)

    after = await cut_beat(r, salon, client)

    assert_read_in_sections(after)


async def test_a_new_engine_reads_them_at_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    note_and_change(salon, sally)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))

    await r.engine.run_beat()

    after = requests_of(client, sally.name)[0]
    assert_read_in_sections(after)


async def test_a_snooze_and_a_wake_move_them_up(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]] * 10))
    await r.engine.run_beat()
    note_and_change(salon, sally)
    r.engine.apply(Snooze(agent_id=sally.id))
    await r.engine.run_beat()
    r.engine.apply(Wake(agent_id=sally.id))
    seen = len(requests_of(client, sally.name))

    await r.engine.run_beat()

    assert len(requests_of(client, sally.name)) > seen
    assert_read_in_sections(requests_of(client, sally.name)[seen])


async def test_an_invite_reads_them_at_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[tom.id], [sally.id]]))
    await r.engine.run_beat()
    note_and_change(salon, sally)
    r.engine.apply(Invite(agent_id=sally.id))

    await r.engine.run_beat()

    after = requests_of(client, sally.name)[0]
    assert_read_in_sections(after)


async def test_prompt_input_reads_standing_and_fresh_records_only(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    sally = make_agent("Sally Fisher", positions="- A")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)
    change_agent(sally.id, [FieldChange("positions", "- A", "- B")], stamp, Cause("First."))
    add_note(sally.id, "memory_notes", MEMORY_NOTE, stamp)
    current = get_agent(sally.id)
    assert tidy_notes(
        sally.id,
        [FieldChange("memory_notes", current.memory_notes, "- Tidied.")],
        stamp,
    )
    woke_id = last_change_id()
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[]]))
    change_agent(sally.id, [FieldChange("politeness", 5, 6)], stamp, Cause("Second."))
    change_agent(sally.id, [FieldChange("positions", "- B", "- C")], stamp, Cause("Third."))

    read: list[int] = []

    def reading(agent_id: int, change_id: int) -> list[ChangeFacts]:
        read.append(change_id)
        return changes_after(agent_id, change_id)

    monkeypatch.setattr(context_module, "changes_after", reading)

    prompt = r.engine.context.prompt_input(get_agent(sally.id))

    assert read == [woke_id]
    assert [record.field for record in prompt.news] == ["politeness", "positions"]
    assert prompt.history == (SelfChange("positions", "- A", "- B", Cause("First.")),)
    assert (prompt.agent.profile.positions, prompt.agent.profile.politeness) == ("- B", 5)


async def test_an_edit_by_the_user_is_read_at_the_next_call(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 4))
    stamp = Stamp(ChangeAuthor.AGENT, T0, salon.id)
    add_note(sally.id, "memory_notes", MEMORY_NOTE, stamp)
    await r.engine.run_beat()
    change_agent(
        sally.id,
        [FieldChange("memory_notes", f"- {MEMORY_NOTE}", "- The triangle is a habit.")],
        Stamp(ChangeAuthor.YOU, T0, salon.id),
    )
    seen = len(requests_of(client, sally.name))

    await r.engine.run_beat()

    after = requests_of(client, sally.name)[seen]
    system = after.messages[0].content
    ending = after.messages[2].content
    assert f"{MEMORY_NOTES_HEADER}\n- The triangle is a habit." in system
    assert all(MEMORY_NOTE not in message.content for message in after.messages)
    assert NEW_MEMORY_NOTE.format(note=MEMORY_NOTE) not in ending
    assert NEW_MEMORY_NOTE.format(note="The triangle is a habit.") not in ending


async def test_an_agent_read_before_an_edit_is_read_again(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    before = get_agent(sally.id)
    change_agent(
        sally.id,
        [FieldChange("positions", "", "- Meaning lives in use.")],
        Stamp(ChangeAuthor.YOU, T0, salon.id),
    )

    prompt = r.engine.context.prompt_input(before)

    assert prompt.agent == get_agent(sally.id)
    assert prompt.agent.profile.positions == "- Meaning lives in use."
    assert prompt.news == ()


async def test_a_change_counts_at_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    director = ScriptedDirector([[sally.id], [sally.id]])
    r = rig(salon.id, client, director)
    await r.engine.run_beat()

    change_agent(
        sally.id,
        [FieldChange("intensity", 5, 6)],
        Stamp(ChangeAuthor.AGENT, T0, salon.id),
        Cause("The talk sharpened me."),
    )
    await r.engine.run_beat()

    def intensity(view: FloorView) -> int:
        return next(c.intensity for c in view.candidates if c.agent_id == sally.id)

    assert [intensity(view) for view in director.views] == [5, 6]


async def test_a_refused_change_is_told_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id]] * 4))
    streams.add_entry(
        salon.id,
        sally.id,
        StreamKind.CHANGE_REFUSED,
        {"why": ChangeRefusal.NO_REASON.value, "after_seq": salon_store.last_seq(salon.id)},
        T0,
    )
    sentence = CHANGE_NOT_MADE.format(why=REFUSALS[ChangeRefusal.NO_REASON])

    await r.engine.run_beat()

    told = requests_of(client, sally.name)[-1]
    assert told.messages[2].content.startswith(sentence)

    seen = len(requests_of(client, sally.name))
    await r.engine.run_beat()

    later = requests_of(client, sally.name)[seen]
    assert sentence not in later.messages[2].content


async def test_a_refusal_belongs_to_its_agent_and_only_the_newest_is_told(
    db: SqliteDatabase,
) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[]]))
    recorder = Recorder(salon.id, r.hub, r.clock)
    streams.add_entry(
        salon.id,
        sally.id,
        StreamKind.CHANGE_REFUSED,
        {"why": ChangeRefusal.NO_REASON.value, "after_seq": salon_store.last_seq(salon.id)},
        T0,
    )
    streams.add_entry(
        salon.id,
        tom.id,
        StreamKind.CHANGE_REFUSED,
        {"why": ChangeRefusal.TOO_LONG.value, "after_seq": salon_store.last_seq(salon.id)},
        T0,
    )

    assert r.engine.context.prompt_input(get_agent(sally.id)).refused is ChangeRefusal.NO_REASON

    recorder.post_message(get_agent(tom.id), "Not Sally's line.", None, (), 1)
    assert r.engine.context.prompt_input(get_agent(sally.id)).refused is ChangeRefusal.NO_REASON

    streams.add_entry(
        salon.id,
        sally.id,
        StreamKind.CHANGE_REFUSED,
        {
            "why": ChangeRefusal.NO_SUCH_LINE.value,
            "after_seq": salon_store.last_seq(salon.id),
        },
        T0,
    )
    assert r.engine.context.prompt_input(get_agent(sally.id)).refused is ChangeRefusal.NO_SUCH_LINE


async def test_a_woken_agent_reads_a_new_note_in_its_section_after_a_cut(
    db: SqliteDatabase,
) -> None:
    sally = make_agent("Sally Fisher", motivation=MOTIVATION_BEFORE)
    tom = make_agent("Tom Berg")
    salon = make_salon(sally, tom, conversation_max_tokens=60)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id, tom.id]] * 40))
    r.engine.apply(Snooze(agent_id=sally.id))
    r.engine.apply(Wake(agent_id=sally.id))
    add_note(sally.id, "memory_notes", MEMORY_NOTE, Stamp(ChangeAuthor.AGENT, T0, salon.id))

    after = await cut_beat(r, salon, client)

    assert f"{MEMORY_NOTES_HEADER}\n- {MEMORY_NOTE}" in after.messages[0].content
    assert NEW_MEMORY_NOTE.format(note=MEMORY_NOTE) not in after.messages[2].content


async def test_a_refused_wake_leaves_news_in_the_ending(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]))
    add_note(sally.id, "memory_notes", MEMORY_NOTE, Stamp(ChangeAuthor.AGENT, T0, salon.id))

    result = r.engine.apply(Wake(agent_id=sally.id))
    await r.engine.run_beat()

    request = requests_of(client, sally.name)[0]
    assert not result.ok
    assert NEW_MEMORY_NOTE.format(note=MEMORY_NOTE) in request.messages[2].content
    assert f"{MEMORY_NOTES_HEADER}\n- {MEMORY_NOTE}" not in request.messages[0].content


async def test_a_saved_trait_step_reaches_the_engine_prompt(db: SqliteDatabase) -> None:
    client = FakeModelClient()
    parts = build_in_memory(client, FakeClock(), random.Random(0))
    assert parts.settings.save("evolution.trait_step", "4").ok
    sally = parts.agents.create("Sally Fisher", "m")
    salon = parts.salons.create_salon("The triangle of meaning", Mode.FREE_FLOOR, [sally.id])

    await parts.salons.start(salon.id, max_beats=1)
    await parts.salons.wait()

    assert EngineOptions.from_tuning(parts.settings.tuning()).evolution.trait_step == 4
    request = client.requests[0]
    assert "at most 4 away from the present one." in request.messages[0].content
