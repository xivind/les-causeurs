"""Engine simulations: many beats in milliseconds, asserting the invariants of architecture 13."""

import json
import random
import re
from collections import Counter, defaultdict
from dataclasses import replace

import pytest
from factories import make_agent, make_salon
from fakes import (
    EveryoneDirector,
    FakeClock,
    FakeModelClient,
    RecordingHub,
    agent_name,
    is_listen_request,
)
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import GiveFloor, Post
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import Mode, SalonState, StreamKind
from causeurs.hub import Toast
from causeurs.llm.client import ModelCallError
from causeurs.modes import PRESETS
from causeurs.rules.floor import RulesDirector
from causeurs.store.agents import Agent
from causeurs.store.salon import (
    Message,
    Report,
    Salon,
    agent_tokens,
    get_salon,
    salon_tokens,
)
from causeurs.store.streams import entries_of_kind


def speakers_by_beat(salon: Salon) -> dict[int, list[int]]:
    beats: dict[int, list[int]] = defaultdict(list)
    for message in Message.select().where(Message.salon == salon).order_by(Message.seq):
        if message.author is not None:
            beats[message.beat].append(message.author.id)
    return beats


def cast_with_intensities(*intensities: int) -> list[Agent]:
    return [make_agent(f"Agent {i}", intensity=value) for i, value in enumerate(intensities)]


def engine_for(
    salon: Salon,
    client: FakeModelClient,
    director: RulesDirector | EveryoneDirector,
    options: EngineOptions | None = None,
    hub: RecordingHub | None = None,
) -> SalonEngine:
    deps = EngineDeps(
        hub=hub or RecordingHub(), clock=FakeClock(), client=client, director=director
    )
    return SalonEngine(salon.id, deps, options)


@pytest.mark.parametrize("seed", range(3))
async def test_no_one_holds_the_floor(db: SqliteDatabase, seed: int) -> None:
    agents = cast_with_intensities(1, 4, 7, 10)
    salon = make_salon(*agents)
    engine = engine_for(salon, FakeModelClient(), RulesDirector(random.Random(seed)))

    await engine.run(max_beats=60)

    beats = speakers_by_beat(salon)
    assert len(beats) == 60
    for beat in range(2, 61):
        assert not set(beats[beat]) & set(beats[beat - 1]), f"beat {beat}"
    for start in range(1, 61 - 8):
        window = {a for beat in range(start, start + 8) for a in beats[beat]}
        assert window == {a.id for a in agents}, f"beats {start}-{start + 7}"
    counts = Counter(a for speakers in beats.values() for a in speakers)
    assert max(counts.values()) <= 2 * min(counts.values())
    assert all(len(speakers) <= 3 for speakers in beats.values())
    bursts = sum(1 for speakers in beats.values() if len(speakers) > 1)
    assert bursts <= 20


async def test_a_mentioned_agent_answers_next(db: SqliteDatabase) -> None:
    sally, tom, ida = cast_with_intensities(10, 0, 0)
    salon = make_salon(sally, tom, ida)
    mention = json.dumps({"message": "What do you think, @Agent 2?", "mentions": ["Agent 2"]})
    client = FakeModelClient([mention])
    engine = engine_for(salon, client, RulesDirector(random.Random(1)))

    await engine.run(max_beats=2)

    beats = speakers_by_beat(salon)
    assert beats[1] == [sally.id]
    assert beats[2][0] == ida.id


class TaggingClient(FakeModelClient):
    """The Chair names an agent while that agent's first speaking call is under way."""

    def __init__(self, script: list[str | Exception], name: str) -> None:
        super().__init__(script)
        self.engine: SalonEngine | None = None
        self._name = name

    async def chat(self, request: ChatRequest) -> ChatResult:
        if self.engine is not None and not is_listen_request(request):
            engine, self.engine = self.engine, None
            assert agent_name(request) == self._name
            assert engine.apply(Post(f"@{self._name}, keep it short")).ok
        return await super().chat(request)


@pytest.mark.parametrize("moment", ["writing", "just spoke"])
@pytest.mark.parametrize("seed", range(3))
async def test_a_tag_is_answered_whenever_it_comes(
    db: SqliteDatabase, seed: int, moment: str
) -> None:
    agents = cast_with_intensities(10, 5, 5, 5, 5)
    salon = make_salon(*agents)
    client = TaggingClient([], "Agent 0")
    engine = engine_for(salon, client, RulesDirector(random.Random(seed)))
    client.engine = engine if moment == "writing" else None

    assert await engine.run_beat() == [agents[0].id]
    if moment == "just spoke":
        assert engine.apply(Post("@Agent 0, keep it short")).ok
    picked = [await engine.run_beat() for _ in range(2)]

    assert any(agents[0].id in beat for beat in picked)


async def test_a_turn_that_fails_still_uses_up_the_tag(db: SqliteDatabase) -> None:
    sally, tom = cast_with_intensities(5, 5)
    salon = make_salon(sally, tom, mode=Mode.TOWN_HALL.value)
    client = FakeModelClient([ModelCallError("down")])
    engine = engine_for(salon, client, RulesDirector(random.Random(0)))
    assert engine.apply(Post("@Agent 1?")).ok

    assert await engine.run_beat() == [tom.id]
    assert await engine.run_beat() == [sally.id]


@pytest.mark.parametrize("seed", range(2))
async def test_chair_led_never_bursts_and_waits_for_the_chair(
    db: SqliteDatabase, seed: int
) -> None:
    agents = cast_with_intensities(2, 5, 8, 10)
    salon = make_salon(*agents, mode=Mode.CHAIR_LED.value)
    mention_all = json.dumps(
        {"message": "Everyone?", "mentions": [a.name for a in agents], "hand": "up"}
    )
    client = FakeModelClient([mention_all] * 40)
    engine = engine_for(salon, client, RulesDirector(random.Random(seed)))

    for beat in range(1, 21):
        if beat % 2:
            engine.apply(GiveFloor(agents[beat % 4].id))
        await engine.run_beat()

    beats = speakers_by_beat(salon)
    for beat in range(1, 21):
        if beat % 2:
            assert beats[beat] == [agents[beat % 4].id]
        else:
            assert beats.get(beat, []) == []


@pytest.mark.parametrize("seed", range(2))
async def test_town_hall_has_one_speaker_at_a_time(db: SqliteDatabase, seed: int) -> None:
    agents = cast_with_intensities(3, 6, 9)
    salon = make_salon(*agents, mode=Mode.TOWN_HALL.value)
    rng = random.Random(seed)
    script = [
        json.dumps({"message": f"Point {n}", "hand": rng.choice(["up", None])}) for n in range(40)
    ]
    engine = engine_for(salon, FakeModelClient(script), RulesDirector(random.Random(seed)))

    await engine.run(max_beats=40)

    beats = speakers_by_beat(salon)
    assert all(len(speakers) == 1 for speakers in beats.values())
    assert len(beats) == 40


async def test_the_salon_cap_winds_the_salon_down(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5, 5)
    salon = make_salon(*agents, token_cap=20_000)
    hub = RecordingHub()
    engine = engine_for(salon, FakeModelClient(), EveryoneDirector(), hub=hub)

    await engine.run(max_beats=100)

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert 0 < salon_tokens(salon.id) <= 20_000
    cap = "The triangle of meaning paused: the salon's token cap is reached."
    assert Toast("warning", cap) in hub.published


async def test_the_cap_holds_with_calls_in_flight(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5)
    salon = make_salon(*agents, token_cap=7_000)
    hub = RecordingHub()
    client = FakeModelClient(prompt_tokens=2_700, completion_tokens=300)
    engine = engine_for(salon, client, EveryoneDirector(), EngineOptions(ceiling=3), hub=hub)

    await engine.run(max_beats=1)

    assert salon_tokens(salon.id) <= 7_000
    assert get_salon(salon.id).state == SalonState.PAUSED
    cap = "The triangle of meaning paused: the salon's token cap is reached."
    assert Toast("warning", cap) in hub.published


async def test_spent_agents_are_never_picked_again(db: SqliteDatabase) -> None:
    sally, tom, ida = cast_with_intensities(5, 5, 5)
    sally.token_cap = 250
    sally.save()
    salon = make_salon(sally, tom, ida)
    engine = engine_for(salon, FakeModelClient(), RulesDirector(random.Random(2)))

    await engine.run(max_beats=30)

    spoke = [m.beat for m in Message.select().where(Message.author == sally)]
    assert len(spoke) == 1
    assert agent_tokens(salon.id, sally.id) == 360


@pytest.mark.parametrize("ceiling", [1, 2, 3])
async def test_the_ceiling_on_calls_in_flight_is_never_exceeded(
    db: SqliteDatabase, ceiling: int
) -> None:
    salon = make_salon(*cast_with_intensities(5, 5, 5, 5, 5))
    client = FakeModelClient()
    engine = engine_for(salon, client, EveryoneDirector(), EngineOptions(ceiling=ceiling))

    await engine.run(max_beats=4)

    assert client.max_in_flight == ceiling
    assert len(client.requests) == 20


async def test_the_ceiling_holds_with_listening(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5, 5, 5)
    salon = make_salon(*agents)
    client = FakeModelClient()
    engine = engine_for(salon, client, EveryoneDirector(), EngineOptions(ceiling=2))

    await engine.run(max_beats=20)

    assert client.max_in_flight <= 2
    for message in Message.select().where(Message.salon == salon).order_by(Message.seq):
        author_id = message.author.id if message.author is not None else None
        reporters = {
            report.agent.id for report in Report.select().where(Report.message_seq == message.seq)
        }
        assert reporters == {agent.id for agent in agents if agent.id != author_id}


class ProvokedClient(FakeModelClient):
    """Every listen reply reports every message heard as a disagreement."""

    def _next_listen(self, request: ChatRequest) -> str:
        found = re.search(r"New: ([^.]*)\.", request.messages[2].content)
        seqs = [int(seq) for seq in re.findall(r"#(\d+)", found.group(1) if found else "")]
        reports = [
            {
                "message": seq,
                "relevance": 9,
                "challenged": True,
                "stance": "disagree",
                "thread": "answers",
                "moved": False,
                "tone": "calm",
            }
            for seq in seqs
        ]
        return json.dumps({"reports": reports})


async def test_the_ceiling_holds_with_interruptions(db: SqliteDatabase) -> None:
    agents = [
        make_agent("Agent 0", politeness=2, contrarianism=8),
        make_agent("Agent 1", politeness=2, contrarianism=8),
        make_agent("Agent 2"),
        make_agent("Agent 3"),
        make_agent("Agent 4"),
    ]
    salon = make_salon(*agents)
    client = ProvokedClient()
    preset = PRESETS[Mode.FREE_FLOOR]
    options = EngineOptions(
        presets={
            **PRESETS,
            Mode.FREE_FLOOR: replace(
                preset,
                director=replace(preset.director, interjection_max=1, outburst_max=3),
            ),
        },
        ceiling=2,
    )
    engine = engine_for(salon, client, RulesDirector(random.Random(3)), options)

    await engine.run(max_beats=10)

    assert client.max_in_flight <= 2
    assert entries_of_kind(salon.id, StreamKind.INTERJECTED)
    assert entries_of_kind(salon.id, StreamKind.BURST_OUT)


class FailingListenClient(FakeModelClient):
    """Every listen call fails; speaking calls behave as usual."""

    def _next_listen(self, request: ChatRequest) -> Exception:
        return ModelCallError("HTTP 500")


async def test_listeners_that_always_fail_never_stall_the_salon(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5)
    salon = make_salon(*agents)
    client = FailingListenClient()
    hub = RecordingHub()
    engine = engine_for(salon, client, EveryoneDirector(), hub=hub)

    await engine.run(max_beats=10)

    warnings = [
        item
        for item in hub.published
        if isinstance(item, Toast) and item.level == "warning" and " missed " in item.text
    ]
    assert client.listen_requests
    assert len(warnings) == len(client.listen_requests)
    assert get_salon(salon.id).beat == 10


async def test_a_budget_error_pauses_the_salon_at_once(db: SqliteDatabase) -> None:
    agents = cast_with_intensities(5, 5, 5)
    salon = make_salon(*agents)
    client = FakeModelClient([ModelCallError("HTTP 402 (budget)", budget=True)] * 3)
    hub = RecordingHub()
    engine = engine_for(salon, client, EveryoneDirector(), EngineOptions(ceiling=2), hub=hub)

    await engine.run(max_beats=5)

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert [item for item in hub.published if isinstance(item, Toast)] == [
        Toast(
            "error",
            "The triangle of meaning paused: the model endpoint says the budget is spent.",
        )
    ]
    assert len(client.all_requests) == 2
