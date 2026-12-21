"""Interruptions in the engine: who cuts in at the pick, who bursts out while listening."""

import asyncio
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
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

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import Pause
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, Mode, StreamKind, UsageKind
from causeurs.facts.records import CastMember
from causeurs.hub import StatusUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.modes import PRESETS
from causeurs.prompts.tokens import estimate_tokens
from causeurs.rules.floor import FloorView
from causeurs.store.agents import Agent
from causeurs.store.salon import Reaction, Report, TokenUsage, cast, messages
from causeurs.store.streams import add_entry, entries, entries_of_kind
from causeurs.texts.prompt import CEILING_LINES


@dataclass
class Rig:
    engine: SalonEngine
    hub: RecordingHub
    clock: FakeClock

    def toasts(self) -> list[Toast]:
        return [item for item in self.hub.published if isinstance(item, Toast)]


def rig(
    salon_id: int,
    client: FakeModelClient,
    director: ScriptedDirector,
    options: EngineOptions | None = None,
) -> Rig:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return Rig(SalonEngine(salon_id, deps, options), hub, clock)


def member(salon_id: int, agent: Agent) -> CastMember:
    return next(m for m in cast(salon_id) if m.agent.id == agent.id)


def with_director(mode: Mode = Mode.FREE_FLOOR, **changes: Any) -> EngineOptions:
    """The shipped presets, with one mode's Director settings replaced."""
    preset = PRESETS[mode]
    return EngineOptions(
        presets={**PRESETS, mode: replace(preset, director=replace(preset.director, **changes))}
    )


def provoked_report(seq: int, relevance: int = 9) -> dict[str, Any]:
    """A report saying the message challenged the agent."""
    return {
        "message": seq,
        "relevance": relevance,
        "challenged": True,
        "stance": "neither",
        "thread": "answers",
        "moved": False,
        "tone": "calm",
    }


def provoked(seq: int, relevance: int = 9) -> str:
    """A listen reply whose report says the message challenged the agent."""
    return json.dumps({"reports": [provoked_report(seq, relevance)]})


def report_keys() -> set[tuple[int, int]]:
    return {(report.message_seq, report.agent.id) for report in Report.select()}


def requests_of(client: FakeModelClient, name: str) -> list[str]:
    """The endings of the speaking requests made for that agent."""
    return [
        request.messages[2].content for request in client.requests if agent_name(request) == name
    ]


async def test_a_provoked_blunt_contrarian_cuts_in(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1, relevance=5)]}
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id]]),
        with_director(interjection_max=1),
    )

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [sally.id]
    assert second == [ida.id, tom.id]
    assert requests_of(client, "Ida Holm") == [
        f"{CEILING_LINES[4]}\n\nYou have the floor, Ida Holm. Reply with the JSON object."
    ]
    assert requests_of(client, "Tom Berg") == [
        f"{CEILING_LINES[4]}\n\n"
        "You cut in on #2, Tom Berg, before anyone else has the floor. Reply with the JSON object."
    ]
    lines = {message.author_id: message.text for message in messages(salon.id) if message.beat == 2}
    ida_request = next(item for item in client.requests if agent_name(item) == "Ida Holm")
    tom_request = next(item for item in client.requests if agent_name(item) == "Tom Berg")
    assert lines[tom.id] not in ida_request.messages[1].content
    assert lines[ida.id] in tom_request.messages[1].content
    assert member(salon.id, tom).last_picked_beat == 2
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == [{"beat": 2, "message_seq": 2}]
    assert (
        StatusUpdate(
            salon.id,
            "interjected",
            {"agent_id": tom.id, "agent_name": "Tom Berg", "beat": 2, "message_seq": 2},
        )
        in r.hub.published
    )


class CutInErrorThenSlowClient(FakeModelClient):
    """Raises at once for Tom Berg's cut-in; delays Ida Holm's cut-in."""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if not is_listen_request(request) and agent_name(request) == "Tom Berg":
            raise RuntimeError("boom")
        if not is_listen_request(request) and agent_name(request) == "Ida Holm":
            for _ in range(50):
                await asyncio.sleep(0)
        return await super().chat(request)


async def test_a_failed_cut_in_raises_after_the_slow_cut_in_lands(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm", politeness=2, contrarianism=8)
    salon = make_salon(sally, tom, ida)
    client = CutInErrorThenSlowClient(
        ['{"message": "First point."}'],
        listen_scripts={
            "Tom Berg": [provoked(1, relevance=5)],
            "Ida Holm": [provoked(1, relevance=5)],
        },
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [sally.id]]),
        with_director(interjection_max=2),
    )

    await r.engine.run_beat()
    with pytest.raises(RuntimeError, match="boom"):
        await r.engine.run_beat()

    assert [
        message.author_id for message in messages(salon.id) if message.author_id in (tom.id, ida.id)
    ] == [ida.id]


async def test_the_cooldown_counts_from_the_message_cut_in_on(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(report_for=lambda seq: provoked_report(seq, relevance=5))
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id], [sally.id], [ida.id], [sally.id]]),
        with_director(interjection_max=1, interjection_cooldown=3),
    )

    beats = [await r.engine.run_beat() for _ in range(5)]

    assert beats == [[sally.id], [ida.id, tom.id], [sally.id], [ida.id], [sally.id, tom.id]]
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == [{"beat": 2, "message_seq": 2}, {"beat": 5, "message_seq": 6}]


async def test_an_agent_cools_down_from_its_own_cut_in_only(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    add_entry(salon.id, tom.id, StreamKind.INTERJECTED, {"beat": 1}, T0)
    add_entry(salon.id, ida.id, StreamKind.INTERJECTED, {"beat": 1, "message_seq": 1}, T0)
    client = FakeModelClient(report_for=lambda seq: provoked_report(seq, relevance=5))
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id]]),
        with_director(interjection_max=1, interjection_cooldown=5),
    )

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [sally.id]
    assert second == [ida.id, tom.id]


async def test_a_cut_in_on_a_burst_counts_from_its_newest_message(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(report_for=lambda seq: provoked_report(seq, relevance=5))
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id, sally.id]]),
        with_director(interjection_max=1),
    )

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id, sally.id, tom.id]
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == [{"beat": 2, "message_seq": 3}]


async def test_an_agent_who_cuts_in_sees_what_it_cuts_into(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1, relevance=5)]}
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id]]),
        with_director(interjection_max=1),
    )

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [sally.id]
    assert second == [ida.id, tom.id]
    assert requests_of(client, "Tom Berg") == [
        f"{CEILING_LINES[4]}\n\n"
        "You cut in on #2, Tom Berg, before anyone else has the floor. Reply with the JSON object."
    ]
    ida_message = next(message for message in messages(salon.id) if message.author_id == ida.id)
    tom_request = next(item for item in client.requests if agent_name(item) == "Tom Berg")
    assert ida_message.text in tom_request.messages[1].content
    tom_message = next(message for message in messages(salon.id) if message.author_id == tom.id)
    assert tom_message.seq > ida_message.seq


async def test_no_one_cuts_in_on_silence(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', "{}"],
        listen_scripts={"Tom Berg": [provoked(1, relevance=5)]},
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id]]),
        with_director(interjection_max=1),
    )

    first = await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert first == [sally.id]
    assert second == [ida.id]
    assert requests_of(client, "Tom Berg") == []
    assert [
        entry for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == []
    assert not any(
        isinstance(item, StatusUpdate) and item.kind == "interjected" for item in r.hub.published
    )
    assert member(salon.id, tom).last_picked_beat == 0
    assert r.engine._busy == set()


async def test_a_polite_agent_does_not_cut_in(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=5, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1, relevance=5)]}
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [ida.id]]),
        with_director(interjection_max=1),
    )

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id]
    assert [agent_name(request) for request in client.requests] == ["Sally Fisher", "Ida Holm"]


async def test_no_one_cuts_in_where_the_mode_has_none(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg", politeness=2, contrarianism=8)
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida, mode=Mode.TOWN_HALL.value)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1, relevance=5)]}
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id], [ida.id]]))

    await r.engine.run_beat()
    second = await r.engine.run_beat()

    assert second == [ida.id]
    assert [agent_name(request) for request in client.requests] == ["Sally Fisher", "Ida Holm"]


async def test_a_provoked_listener_bursts_out(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1)]}
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    outbursts = [request for request in client.requests if is_outburst_request(request)]
    assert len(outbursts) == 1
    assert (
        outbursts[0]
        .messages[2]
        .content.startswith(f"{CEILING_LINES[4]}\n\n#1 provoked you, Tom Berg.")
    )
    assert outbursts[0].max_tokens == 2060
    assert outbursts[0].reasoning_effort == "low"
    lines = messages(salon.id)
    assert (lines[1].seq, lines[1].author_id, lines[1].beat) == (2, tom.id, 1)
    assert {(2, sally.id), (2, ida.id)} <= report_keys()
    burst_outs = entries_of_kind(salon.id, StreamKind.BURST_OUT)
    assert [entry.agent_id for entry in burst_outs] == [tom.id]
    assert [(entry.data["message_seq"], entry.data["beat"]) for entry in burst_outs] == [(1, 1)]
    assert (
        StatusUpdate(
            salon.id,
            "burst_out",
            {"agent_id": tom.id, "agent_name": "Tom Berg", "message_seq": 1},
        )
        in r.hub.published
    )
    assert member(salon.id, tom).last_picked_beat == 0


@pytest.mark.parametrize(("rest", "expected"), [(0, [1, 2]), (1, [1])])
async def test_the_set_rest_holds_in_an_outburst(
    db: SqliteDatabase, rest: int, expected: list[int]
) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    reactions = [{"message": seq, "emoji": "👍"} for seq in (1, 2)]
    client = FakeModelClient(
        [
            '{"message": "One."}',
            '{"message": "Two."}',
            '{"message": "Three."}',
            json.dumps({"message": "Ha!", "reactions": reactions}),
        ],
        listen_scripts={"Tom Berg": ['{"reports": []}', '{"reports": []}', provoked(3)]},
    )
    options = replace(with_director(outburst_max=1), reaction_rest=rest)

    await rig(salon.id, client, ScriptedDirector([[sally.id]] * 3), options).engine.run(max_beats=3)

    assert len([item for item in client.requests if is_outburst_request(item)]) == 1
    assert [row.message.seq for row in Reaction.select().order_by(Reaction.id)] == expected


async def test_an_outburst_answers_the_mentions_it_has_read(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "Well, @Tom?", "mentions": ["Tom Berg"]}'],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert member(salon.id, tom).turn_seq == 1


async def test_one_outburst_per_beat_in_free_floor(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'],
        listen_scripts={"Tom Berg": [provoked(1)], "Ida Holm": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert len(entries_of_kind(salon.id, StreamKind.BURST_OUT)) == 1
    assert len([request for request in client.requests if is_outburst_request(request)]) == 1


class ProvokedListenClient(FakeModelClient):
    """Listen replies report every message heard as a challenge, for the first 40 listen calls.

    After that every report is plain, so a broken cap ends the chain instead of spinning.
    """

    def __init__(self) -> None:
        super().__init__()
        self._listens = 0

    def _next_listen(self, request: ChatRequest) -> str | ChatResult | Exception:
        self._listens += 1
        if self._listens > 40:
            return super()._next_listen(request)
        found = re.search(r"New: ([^.]*)\.", request.messages[2].content)
        seqs = [int(seq) for seq in re.findall(r"#(\d+)", found.group(1) if found else "")]
        return json.dumps({"reports": [provoked_report(seq) for seq in seqs]})


async def test_provoked_agents_never_chain_outbursts(db: SqliteDatabase) -> None:
    agents = [make_agent(f"Agent {number}") for number in range(5)]
    salon = make_salon(*agents)
    client = ProvokedListenClient()
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[agents[0].id], [agents[0].id]]),
        with_director(outburst_max=3),
    )

    await r.engine.run(max_beats=2)

    burst_outs = entries_of_kind(salon.id, StreamKind.BURST_OUT)
    assert burst_outs
    per_beat = Counter(entry.data["beat"] for entry in burst_outs)
    assert max(per_beat.values()) <= 3


async def test_the_cooldown_holds_off_a_second_outburst(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', '{"message": "Second point."}'],
        listen_scripts={"Tom Berg": [provoked(1), provoked(3)]},
    )
    r = rig(
        salon.id,
        client,
        ScriptedDirector([[sally.id], [sally.id]]),
        with_director(outburst_max=1),
    )

    await r.engine.run(max_beats=2)

    assert len(entries_of_kind(salon.id, StreamKind.BURST_OUT)) == 1
    assert len([request for request in client.requests if is_outburst_request(request)]) == 1


async def test_an_agent_who_stays_silent_says_nothing(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', "{}"], listen_scripts={"Tom Berg": [provoked(1)]}
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert not [message for message in messages(salon.id) if message.author_id == tom.id]
    speaking = TokenUsage.select().where(
        (TokenUsage.agent == tom.id) & (TokenUsage.kind == UsageKind.SPEAKING.value)
    )
    assert speaking.count() == 1
    assert len(entries_of_kind(salon.id, StreamKind.BURST_OUT)) == 1


class MessagesAtPick(ScriptedDirector):
    """Records the messages stored each time the Director is asked to pick."""

    def __init__(self, salon_id: int, picks: list[list[int]]) -> None:
        super().__init__(picks)
        self.salon_id = salon_id
        self.lines: list[list[tuple[int, int | None]]] = []

    def pick(self, view: FloorView) -> list[int]:
        self.lines.append([(message.seq, message.author_id) for message in messages(self.salon_id)])
        return super().pick(view)


async def test_the_next_pick_waits_for_an_outburst(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1)]}
    )
    director = MessagesAtPick(salon.id, [[sally.id], [ida.id]])
    r = rig(salon.id, client, director, with_director(outburst_max=1))

    await r.engine.run_beat()
    await r.engine.run_beat()

    assert (2, tom.id) in director.lines[1]


class WaitingListenClient(FakeModelClient):
    """Ida's listen calls wait for the test's release event."""

    release: asyncio.Event

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_listen_request(request) and agent_name(request) == "Ida Holm":
            await self.release.wait()
        return await super().chat(request)


async def test_a_pause_stops_an_outburst_waiting_for_its_slot(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = WaitingListenClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1)]}
    )
    client.release = asyncio.Event()
    options = replace(with_director(outburst_max=1), ceiling=1)
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), options)

    task = asyncio.create_task(r.engine.run(max_beats=1))
    for _ in range(100):
        if entries_of_kind(salon.id, StreamKind.BURST_OUT):
            break
        await asyncio.sleep(0)
    else:
        raise AssertionError("Tom never burst out")
    assert r.engine.apply(Pause()).ok
    client.release.set()
    await task

    assert not [request for request in client.all_requests if is_outburst_request(request)]
    assert r.engine._listeners == {}
    assert member(salon.id, tom).state != AgentState.COMPOSING


async def test_an_overlong_outburst_is_not_shown(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    text = "x" * 400
    client = FakeModelClient(
        ['{"message": "First point."}', json.dumps({"message": text})],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert not [message for message in messages(salon.id) if message.author_id == tom.id]
    too_long = [entry for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.TOO_LONG]
    tokens = estimate_tokens(text)
    assert [entry.data for entry in too_long] == [
        {"text": text, "tokens": tokens, "limit": 90, "outburst": True}
    ]
    assert (
        Toast(
            "warning",
            f"Tom Berg's outburst was not shown: it was {tokens} tokens, "
            "over the outburst length of 90.",
        )
        in r.toasts()
    )


async def test_an_outburst_within_the_slack_is_shown(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    text = "x" * 276
    client = FakeModelClient(
        ['{"message": "First point."}', json.dumps({"message": text})],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert [message.text for message in messages(salon.id) if message.author_id == tom.id] == [text]
    assert not [entry for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.TOO_LONG]


async def test_a_failed_outburst_says_so(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}', ModelCallError("HTTP 500")],
        listen_scripts={"Tom Berg": [provoked(1)]},
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert Toast("error", "Tom Berg's outburst was lost: the model call failed.") in r.toasts()
    assert not [message for message in messages(salon.id) if message.author_id == tom.id]
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.FAILED
    ] == [{"failure": "call", "outburst": True, "tokens": 0, "reasoning": 0}]


async def test_a_spent_listener_does_not_burst_out(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    tom.token_cap = 50
    tom.save()
    ida = make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        ['{"message": "First point."}'], listen_scripts={"Tom Berg": [provoked(1)]}
    )
    r = rig(salon.id, client, ScriptedDirector([[sally.id]]), with_director(outburst_max=1))

    await r.engine.run(max_beats=1)

    assert member(salon.id, tom).state == AgentState.SPENT
    assert not [request for request in client.all_requests if is_outburst_request(request)]
