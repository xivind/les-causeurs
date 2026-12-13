"""Interruptions in the engine: who cuts in at the pick, who bursts out while listening."""

import json
from dataclasses import dataclass, replace
from typing import Any

from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector, agent_name
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.facts.enums import Mode, StreamKind
from causeurs.facts.records import CastMember
from causeurs.hub import StatusUpdate, Toast
from causeurs.modes import PRESETS
from causeurs.store.agents import Agent
from causeurs.store.salon import cast, messages
from causeurs.store.streams import entries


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


def provoked(seq: int, relevance: int = 9) -> str:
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
        "You have the floor, Ida Holm. Reply with the JSON object."
    ]
    assert requests_of(client, "Tom Berg") == [
        "You cut in, Tom Berg: someone else has the floor and is speaking now. "
        "Reply with the JSON object."
    ]
    lines = {message.author_id: message.text for message in messages(salon.id) if message.beat == 2}
    ida_request = next(item for item in client.requests if agent_name(item) == "Ida Holm")
    tom_request = next(item for item in client.requests if agent_name(item) == "Tom Berg")
    assert lines[tom.id] not in ida_request.messages[1].content
    assert lines[ida.id] not in tom_request.messages[1].content
    assert member(salon.id, tom).last_picked_beat == 2
    assert [
        entry.data for entry in entries(salon.id, tom.id) if entry.kind == StreamKind.INTERJECTED
    ] == [{"beat": 2}]
    assert (
        StatusUpdate(
            salon.id,
            "interjected",
            {"agent_id": tom.id, "agent_name": "Tom Berg", "beat": 2},
        )
        in r.hub.published
    )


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
