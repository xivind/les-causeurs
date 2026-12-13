"""Pins decision 13: each prompt starts with the one before, except once per jump."""

import json
from dataclasses import replace
from itertools import pairwise

from factories import T0, make_agent, make_salon
from fakes import (
    EveryoneDirector,
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_listen_request,
)
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.facts.chat import ChatRequest
from causeurs.facts.enums import Mode, SalonChange
from causeurs.modes import PRESETS
from causeurs.prompts.settings import PromptSettings
from causeurs.rules.floor import Director
from causeurs.store.salon import Salon, add_salon_change, get_salon
from causeurs.texts.prompt import EARLIER_OMITTED


def rig(
    salon: Salon,
    client: FakeModelClient,
    director: Director,
    options: EngineOptions | None = None,
) -> SalonEngine:
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=director)
    return SalonEngine(salon.id, deps, options)


def requests_of(client: FakeModelClient, name: str) -> list[ChatRequest]:
    return [
        request for request in client.requests if f"Name: {name}\n" in request.messages[0].content
    ]


async def test_each_prompt_starts_with_the_one_before(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        [
            '{"message": "First point."}',
            '{"message": "Second point."}',
            '{"message": "Third point."}',
            '{"message": "Fourth point.", "quote": 1}',
            '{"reactions": [{"message": 1, "emoji": "👍"}]}',
            '{"message": "Sixth point.", "hand": "up"}',
        ]
    )
    engine = rig(salon, client, EveryoneDirector())

    for beat in range(1, 11):
        await engine.run_beat()
        if beat == 3:
            add_salon_change(salon.id, SalonChange.TOPIC, "A new topic", T0)
        if beat == 5:
            add_salon_change(salon.id, SalonChange.CHAIR_LEFT, "", T0)

    for agent in (sally, tom, ida):
        requests = requests_of(client, agent.name)
        assert len(requests) >= 2
        for before, after in pairwise(requests):
            assert after.messages[0] == before.messages[0]
            assert after.messages[1].content.startswith(before.messages[1].content)


async def test_listen_and_speaking_prompts_share_the_prefix(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    client = FakeModelClient(
        [
            '{"message": "First point."}',
            '{"message": "Second point."}',
            '{"message": "Third point."}',
            '{"message": "Fourth point.", "quote": 1}',
            '{"reactions": [{"message": 1, "emoji": "👍"}]}',
            '{"message": "Sixth point.", "hand": "up"}',
        ]
    )
    engine = rig(salon, client, EveryoneDirector())

    for beat in range(1, 11):
        await engine.run_beat()
        if beat == 3:
            add_salon_change(salon.id, SalonChange.TOPIC, "A new topic", T0)
        if beat == 5:
            add_salon_change(salon.id, SalonChange.CHAIR_LEFT, "", T0)

    for agent in (sally, tom, ida):
        requests = [request for request in client.all_requests if agent_name(request) == agent.name]
        assert len(requests) >= 2
        assert any(is_listen_request(request) for request in requests)
        for before, after in pairwise(requests):
            assert after.messages[0] == before.messages[0]
            assert after.messages[1].content.startswith(before.messages[1].content)


async def test_a_jump_restarts_the_prompt_once(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = FakeModelClient()
    options = EngineOptions(
        prompt=PromptSettings(conversation_max_tokens=60, conversation_keep_tokens=30)
    )
    engine = rig(salon, client, ScriptedDirector([[sally.id, tom.id]] * 12), options)

    starts = [1]
    for _ in range(12):
        await engine.run_beat()
        starts.append(get_salon(salon.id).stretch.start_seq)
    jumps = sum(1 for before, after in pairwise(starts) if before != after)

    breaks = []
    for agent in (sally, tom):
        for before, after in pairwise(requests_of(client, agent.name)):
            if not after.messages[1].content.startswith(before.messages[1].content):
                breaks.append(after)

    assert jumps >= 1
    assert len(breaks) == 2 * jumps
    assert all(EARLIER_OMITTED in request.messages[1].content for request in breaks)
    assert get_salon(salon.id).stretch.start_seq > 1


async def test_an_outburst_shares_the_prefix(db: SqliteDatabase) -> None:
    sally, tom, ida = make_agent("Sally Fisher"), make_agent("Tom Berg"), make_agent("Ida Holm")
    salon = make_salon(sally, tom, ida)
    provoked = json.dumps(
        {
            "reports": [
                {
                    "message": 1,
                    "relevance": 9,
                    "challenged": True,
                    "stance": "neither",
                    "thread": "answers",
                    "moved": False,
                    "tone": "calm",
                }
            ]
        }
    )
    client = FakeModelClient(
        ['{"message": "First point."}', '{"message": "Second point."}'],
        listen_scripts={"Tom Berg": [provoked]},
    )
    preset = PRESETS[Mode.FREE_FLOOR]
    options = EngineOptions(
        presets={
            **PRESETS,
            Mode.FREE_FLOOR: replace(preset, director=replace(preset.director, outburst_max=1)),
        }
    )
    engine = rig(salon, client, ScriptedDirector([[sally.id], [ida.id]]), options)

    await engine.run(max_beats=2)

    requests = [request for request in client.all_requests if agent_name(request) == "Tom Berg"]
    assert len(requests) >= 2
    for before, after in pairwise(requests):
        assert after.messages[0] == before.messages[0]
        assert after.messages[1].content.startswith(before.messages[1].content)
