"""The recorder: each write is stored before it is published; salon events hold only what
agents see, while status updates and stream entries stay out of them.
"""

import json

from factories import make_agent, make_salon
from fakes import FakeClock
from peewee import SqliteDatabase

from causeurs.engine.recorder import Recorder
from causeurs.engine.reply import UsageNumbers
from causeurs.facts.enums import (
    AgentKind,
    AgentState,
    AuthorKind,
    GuardCategory,
    PauseReason,
    Phase,
    Problem,
    SalonChange,
    SalonState,
    Stance,
    StreamKind,
    Thread,
    Tone,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, CastMember, ReportFacts, SalonStateFacts
from causeurs.hub import Hub, HubItem, SalonUpdate, StatusUpdate
from causeurs.rules.arc import ArcChange, Remark
from causeurs.store.agents import Agent, built_in, get_agent
from causeurs.store.salon import (
    Message,
    Salon,
    SalonEvent,
    agent_tokens,
    cast,
    get_salon,
    last_state,
    salon_tokens,
    start_beat,
)
from causeurs.store.streams import entries
from causeurs.texts.toasts import salon_label


class CheckingHub(Hub):
    """Records what is published, and asserts that each salon event is already stored."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[HubItem] = []

    def publish(self, item: HubItem) -> None:
        if isinstance(item, SalonUpdate):
            stored = SalonEvent.get(SalonEvent.salon == item.salon_id, SalonEvent.seq == item.seq)
            assert stored.kind == item.kind
            assert json.loads(stored.payload) == item.payload
        self.published.append(item)
        super().publish(item)


def facts(agent: Agent) -> AgentFacts:
    return get_agent(agent.id)


def recorder_for(salon: Salon) -> tuple[Recorder, FakeClock, CheckingHub]:
    hub, clock = CheckingHub(), FakeClock()
    return Recorder(salon.id, hub, clock), clock, hub


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def test_post_message_stores_then_publishes(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, hub = recorder_for(salon)

    first = recorder.post_message(facts(sally), "Hello.", quote_seq=None, mention_ids=(), beat=1)
    second = recorder.post_message(
        facts(tom), "@Sally Fisher yes.", quote_seq=1, mention_ids=(sally.id,), beat=1
    )

    assert (first.seq, second.seq) == (1, 2)
    assert second.quote_seq == 1
    assert [(u.seq, u.kind) for u in hub.published if isinstance(u, SalonUpdate)] == [
        (1, "message"),
        (2, "message"),
    ]
    published = hub.published[1]
    assert isinstance(published, SalonUpdate)
    assert published.payload == {
        "seq": 2,
        "author_kind": "agent",
        "author_id": tom.id,
        "author_name": "Tom Berg",
        "text": "@Sally Fisher yes.",
        "quote_seq": 1,
        "quote_author": "Sally Fisher",
        "quote_text": "Hello.",
        "mention_ids": [sally.id],
        "beat": 1,
    }


def test_sequences_are_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon_a = make_salon(sally)
    salon_b = make_salon(sally)
    recorder_a, _, _ = recorder_for(salon_a)
    recorder_b, _, _ = recorder_for(salon_b)

    recorder_a.post_message(facts(sally), "A", quote_seq=None, mention_ids=(), beat=1)

    assert recorder_b.post_message(facts(sally), "B", None, (), 1).seq == 1
    assert SalonEvent.select().where(SalonEvent.salon == salon_b.id).count() == 1


def test_a_reaction_is_stored_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, hub = recorder_for(salon)
    recorder.post_message(facts(sally), "Hello.", quote_seq=None, mention_ids=(), beat=1)

    assert recorder.add_reaction(1, facts(tom), "👍") is True
    assert recorder.add_reaction(1, facts(tom), "👍") is False

    assert [u.kind for u in hub.published if isinstance(u, SalonUpdate)] == ["message", "reaction"]
    published = hub.published[1]
    assert isinstance(published, SalonUpdate)
    assert published.payload == {
        "message_seq": 1,
        "message_author": "Sally Fisher",
        "message_text": "Hello.",
        "author_id": tom.id,
        "author_name": "Tom Berg",
        "emoji": "👍",
    }


def test_hands_go_up_and_down_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, clock, hub = recorder_for(salon)

    recorder.set_hand(facts(sally), raised=True)
    recorder.set_hand(facts(sally), raised=True)
    raised_at = member(salon.id, sally).hand_raised_at
    recorder.set_hand(facts(sally), raised=False)

    assert raised_at == clock.now()
    assert member(salon.id, sally).hand_raised_at is None
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": True},
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "raised": False},
    ]
    assert [entry.kind for entry in entries(salon.id)] == [StreamKind.HAND, StreamKind.HAND]
    assert [dict(entry.data) for entry in entries(salon.id)] == [
        {"raised": True},
        {"raised": False},
    ]


def test_agent_state_changes_are_published_once(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.set_agent_state(facts(sally), AgentState.COMPOSING)
    recorder.set_agent_state(facts(sally), AgentState.COMPOSING)

    assert member(salon.id, sally).state == AgentState.COMPOSING
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "state": "composing"}
    ]


def test_usage_adds_up_per_agent_and_per_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, hub = recorder_for(salon)

    recorder.record_usage(facts(sally), UsageKind.SPEAKING, UsageNumbers(100, 0, 20), 0.0)
    recorder.record_usage(facts(tom), UsageKind.SPEAKING, UsageNumbers(50, 0, 5), 0.0)
    recorder.record_usage(facts(sally), UsageKind.SPEAKING, UsageNumbers(10, 0, 2), 0.0)

    assert agent_tokens(salon.id, sally.id) == 132
    assert agent_tokens(salon.id, tom.id) == 55
    assert salon_tokens(salon.id) == 187
    published = hub.published[-1]
    assert isinstance(published, StatusUpdate)
    assert published.payload == {
        "agent_id": sally.id,
        "agent_name": "Sally Fisher",
        "kind": "speaking",
        "prompt_tokens": 10,
        "cached_tokens": 0,
        "completion_tokens": 2,
        "reasoning_tokens": 0,
        "seconds": 0.0,
        "agent_tokens": 132,
        "salon_tokens": 187,
    }


def test_tokens_are_counted_per_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon_a = make_salon(sally)
    salon_b = make_salon(sally)
    recorder_a, _, _ = recorder_for(salon_a)

    recorder_a.record_usage(facts(sally), UsageKind.SPEAKING, UsageNumbers(100, 0, 20), 0.0)

    assert agent_tokens(salon_b.id, sally.id) == 0
    assert salon_tokens(salon_b.id) == 0


def test_salon_state_floor_and_beat(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.set_salon_state(SalonState.PAUSED)
    recorder.set_floor(sally.id)
    beat = start_beat(salon.id)

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert get_salon(salon.id).floor_agent_id == sally.id
    assert beat == 1
    assert get_salon(salon.id).beat == 1
    assert [(u.kind, u.payload) for u in hub.published if isinstance(u, StatusUpdate)] == [
        ("salon_state", {"state": "paused"}),
        ("floor", {"agent_id": sally.id}),
    ]
    assert [entry.kind for entry in entries(salon.id)] == [
        StreamKind.SALON_STATE,
        StreamKind.FLOOR,
    ]
    assert [dict(entry.data) for entry in entries(salon.id)] == [
        {"state": "paused"},
        {"agent_id": sally.id},
    ]


def test_a_pause_reason_is_published(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.set_salon_state(SalonState.PAUSED, PauseReason.CHAIR)

    assert [(u.kind, u.payload) for u in hub.published if isinstance(u, StatusUpdate)] == [
        ("salon_state", {"state": "paused", "reason": "chair"})
    ]


def test_mark_picked_notes_the_beat_lowers_the_hand_and_uses_up_the_floor(
    db: SqliteDatabase,
) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)
    recorder.set_hand(facts(sally), raised=True)
    recorder.set_floor(sally.id)

    recorder.mark_picked(facts(sally), beat=4)

    assert member(salon.id, sally).last_picked_beat == 4
    assert member(salon.id, sally).hand_raised_at is None
    assert get_salon(salon.id).floor_agent_id is None
    assert [u.kind for u in hub.published if isinstance(u, StatusUpdate)][-2:] == ["hand", "floor"]


def test_salon_events_hold_only_what_agents_see(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, _ = recorder_for(salon)

    recorder.post_message(facts(sally), "Hello.", quote_seq=None, mention_ids=(tom.id,), beat=1)
    recorder.add_reaction(1, facts(tom), "👍")
    recorder.set_hand(facts(sally), raised=True)
    recorder.set_agent_state(facts(sally), AgentState.COMPOSING)
    recorder.record_usage(facts(sally), UsageKind.SPEAKING, UsageNumbers(10, 0, 2), 0.0)
    recorder.set_salon_state(SalonState.PAUSED)
    recorder.set_floor(sally.id)

    stored = SalonEvent.select().where(SalonEvent.salon == salon.id).order_by(SalonEvent.seq)
    assert [event.kind for event in stored] == ["message", "reaction"]
    assert [entry.kind for entry in entries(salon.id)] == [
        StreamKind.HAND,
        StreamKind.STATE,
        StreamKind.SALON_STATE,
        StreamKind.FLOOR,
    ]


def test_interjections_and_outbursts_go_to_the_stream_and_the_hub_not_the_salon(
    db: SqliteDatabase,
) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.interjected(facts(sally), message_seq=3, beat=2)
    recorder.burst_out(facts(sally), message_seq=4, beat=2)

    assert [(entry.kind, dict(entry.data)) for entry in entries(salon.id)] == [
        (StreamKind.INTERJECTED, {"beat": 2, "message_seq": 3}),
        (StreamKind.BURST_OUT, {"message_seq": 4, "beat": 2}),
    ]
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "beat": 2, "message_seq": 3},
        {"agent_id": sally.id, "agent_name": "Sally Fisher", "message_seq": 4},
    ]
    assert [u for u in hub.published if isinstance(u, SalonUpdate)] == []


def test_message_too_long_keeps_its_limit(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, _ = recorder_for(salon)

    recorder.message_too_long(facts(sally), "a line", tokens=75, limit=60, outburst=True)

    assert [dict(entry.data) for entry in entries(salon.id)] == [
        {"text": "a line", "tokens": 75, "limit": 60, "outburst": True}
    ]


def test_a_failed_turn_is_noted_in_the_agents_stream(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.turn_failed(facts(sally), "cut_off", outburst=False, tokens=400, reasoning=380)

    assert [(entry.kind, dict(entry.data)) for entry in entries(salon.id, sally.id)] == [
        (
            StreamKind.FAILED,
            {"failure": "cut_off", "outburst": False, "tokens": 400, "reasoning": 380},
        )
    ]
    assert hub.published == []


def test_no_report_is_noted(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.no_report(facts(sally), [1, 2], [3])

    assert [(entry.kind, dict(entry.data)) for entry in entries(salon.id, sally.id)] == [
        (StreamKind.NO_REPORT, {"message_seqs": [1, 2], "reported_on": [3]})
    ]
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {
            "agent_id": sally.id,
            "agent_name": "Sally Fisher",
            "message_seqs": [1, 2],
            "reported_on": [3],
        }
    ]
    assert [u for u in hub.published if isinstance(u, SalonUpdate)] == []


def test_a_report_goes_to_the_stream_and_the_hub_not_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)
    report = ReportFacts(
        message_seq=3,
        agent_id=sally.id,
        relevance=7,
        challenged=True,
        stance=Stance.DISAGREE,
        thread=Thread.FORKS,
        moved=False,
        tone=Tone.SHARP,
    )

    recorder.add_report(facts(sally), report)

    payload = {
        "message_seq": 3,
        "relevance": 7,
        "challenged": True,
        "stance": "disagree",
        "thread": "forks",
        "moved": False,
        "tone": "sharp",
    }
    assert [entry.kind for entry in entries(salon.id)] == [StreamKind.REPORT]
    assert [dict(entry.data) for entry in entries(salon.id)] == [payload]
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {"agent_id": sally.id, "agent_name": "Sally Fisher", **payload}
    ]
    assert [u for u in hub.published if isinstance(u, SalonUpdate)] == []


def test_every_write_is_stored_before_it_is_published(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, hub = recorder_for(salon)

    recorder.post_message(facts(sally), "Hello.", quote_seq=None, mention_ids=(), beat=1)
    recorder.add_reaction(1, facts(tom), "👍")
    recorder.salon_change(SalonChange.TOPIC, "A new topic")

    assert len(hub.published) == 3


def test_salon_label_is_the_topic_or_the_id(db: SqliteDatabase) -> None:
    agent = make_agent()

    assert salon_label(get_salon(make_salon(agent).id)) == "The triangle of meaning"
    untitled = make_salon(agent, topic="")
    assert salon_label(get_salon(untitled.id)) == f"Salon {untitled.id}"


async def test_timestamps_come_from_the_clock(db: SqliteDatabase) -> None:
    sally = make_agent()
    salon = make_salon(sally)
    recorder, clock, _ = recorder_for(salon)
    await clock.sleep(3600)

    message = recorder.post_message(facts(sally), "Hello.", quote_seq=None, mention_ids=(), beat=1)

    row = Message.get((Message.salon == salon.id) & (Message.seq == message.seq))
    assert row.created_at == clock.now()


def test_withheld_is_noted_in_the_stream(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)

    recorder.withheld(facts(sally), "A bad line.", GuardCategory.HATE, 3)

    assert [(entry.kind, dict(entry.data)) for entry in entries(salon.id, sally.id)] == [
        (StreamKind.WITHHELD, {"text": "A bad line.", "category": "hate", "after_seq": 3})
    ]
    assert [item for item in hub.published if isinstance(item, (SalonUpdate, StatusUpdate))] == []


def test_a_state_and_its_changes_are_noted(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)
    state = SalonStateFacts(
        message_seq=4,
        phase=Phase.DEBATE,
        taking_sides=0.75,
        disagreement=0.5,
        heat=0.4,
        stage=2,
        moved_since_debate=True,
        answers=0.5,
        forks=0.25,
        repeats=0.25,
        ignores=0.0,
        servile=1,
        episodes=(),
    )

    recorder.add_state(state, ArcChange(Phase.DEBATE, (Problem.CIRCLING,), (Problem.SCATTERING,)))

    assert last_state(salon.id) == state
    assert [dict(entry.data) for entry in entries(salon.id) if entry.agent_id is None] == [
        {"phase": "debate", "message_seq": 4},
        {"problem": "circling", "began": True, "message_seq": 4},
        {"problem": "scattering", "began": False, "message_seq": 4},
    ]
    assert [u.kind for u in hub.published if isinstance(u, StatusUpdate)] == [
        "phase",
        "problem",
        "problem",
    ]
    assert [u.payload for u in hub.published if isinstance(u, StatusUpdate)] == [
        {"phase": "debate", "message_seq": 4},
        {"problem": "circling", "began": True, "message_seq": 4},
        {"problem": "scattering", "began": False, "message_seq": 4},
    ]
    assert [u for u in hub.published if isinstance(u, SalonUpdate)] == []


def test_a_remark_is_a_message_and_an_entry(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    recorder, _, hub = recorder_for(salon)
    rapporteur = built_in(AgentKind.RAPPORTEUR)

    message = recorder.remark(rapporteur, Remark(Problem.CIRCLING, 4), "A remark.", 3)

    assert (message.seq, message.author_kind, message.author_id, message.beat) == (
        1,
        AuthorKind.RAPPORTEUR,
        rapporteur.id,
        3,
    )
    assert [(u.seq, u.kind) for u in hub.published if isinstance(u, SalonUpdate)] == [
        (1, "message")
    ]
    assert [(entry.agent_id, entry.kind, dict(entry.data)) for entry in entries(salon.id)] == [
        (None, StreamKind.REMARK, {"problem": "circling", "episode_start": 4, "message_seq": 1})
    ]

    recorder.remark(rapporteur, Remark(None, None), "Half our time is gone.", 3)

    assert dict(entries(salon.id)[-1].data) == {
        "problem": None,
        "episode_start": None,
        "message_seq": 2,
    }


def test_settle_returns_the_composing_to_listening(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    recorder, _, _ = recorder_for(salon)
    recorder.set_agent_state(facts(sally), AgentState.COMPOSING)
    recorder.set_agent_state(facts(tom), AgentState.SPENT)

    recorder.settle()

    assert member(salon.id, sally).state == AgentState.LISTENING
    assert member(salon.id, tom).state == AgentState.SPENT
