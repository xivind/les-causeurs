"""The Rapporteur writes the running summary when the conversation is cut."""

import asyncio
import re
from contextlib import AbstractAsyncContextManager
from typing import Any

import pytest
from factories import make_agent, make_salon
from fakes import (
    FakeClock,
    FakeModelClient,
    RecordingHub,
    ScriptedDirector,
    agent_name,
    is_guard_request,
    is_listen_request,
    is_summary_request,
)
from peewee import SqliteDatabase
from rigs import Rig, rig

from causeurs.engine import EngineDeps, SalonEngine
from causeurs.engine.ceiling import CallPriority
from causeurs.engine.orders import Pause, Post, SetLimit, SetTopic, Snooze
from causeurs.facts.chat import ChatMessage, ChatRequest, ChatResult
from causeurs.facts.enums import (
    AgentKind,
    Limit,
    SalonState,
    StreamKind,
    SummaryStep,
    UsageKind,
)
from causeurs.hub import StatusUpdate, Toast
from causeurs.llm.client import ModelCallError
from causeurs.prompts.conversation import jump_start, oldest_within, render_entry
from causeurs.prompts.guard import guard_reservation
from causeurs.prompts.settings import PromptSettings
from causeurs.prompts.summary import build_summary_request
from causeurs.prompts.tokens import estimate_tokens, reservation
from causeurs.store import agents as agent_store
from causeurs.store import salon as salon_store
from causeurs.store import views
from causeurs.store.salon import Message, Salon, get_salon
from causeurs.store.streams import entries_of_kind
from causeurs.texts.summary import SUMMARY_IN_PROMPT, SUMMARY_SHORTEN
from causeurs.texts.toasts import (
    BUDGET_PAUSED,
    SALON_CAP,
    SUMMARY_FAILED,
    SUMMARY_LET_GO,
    SUMMARY_PUBLISHED,
    SUMMARY_WITHHELD,
)

SETTINGS = PromptSettings()


def a_salon(*, model: str = "record-model", **fields: Any) -> tuple[Any, Any, Any]:
    """Sally and Tom in a salon whose conversation fits 60 tokens, with the Rapporteur."""
    sally = make_agent("Sally Fisher")
    tom = make_agent("Tom Berg")
    fields.setdefault("conversation_max_tokens", 60)
    salon = make_salon(sally, tom, **fields)
    if model:
        rapporteur = agent_store.built_in(AgentKind.RAPPORTEUR)
        agent_store.set_model(rapporteur.id, model)
    return salon, sally, tom


def a_director(sally: Any, tom: Any) -> ScriptedDirector:
    """Both speak every beat."""
    return ScriptedDirector([[sally.id, tom.id]] * 40)


def summary_steps(salon_id: int) -> list[str]:
    return [str(entry.data["step"]) for entry in entries_of_kind(salon_id, StreamKind.SUMMARY)]


def numbered_lines(request: ChatRequest) -> list[str]:
    """The conversation lines the request holds, in order."""
    return [line for line in request.messages[1].content.splitlines() if re.match(r"^#\d+ ", line)]


async def beats_until_stretch_moves(
    r: Rig, salon_id: int, times: int, *, max_beats: int = 30
) -> None:
    """Run beats until the stretch has moved that many times; fail if it takes too long."""
    moved = 0
    for _ in range(max_beats):
        before = get_salon(salon_id).stretch.start_seq
        await r.engine.run_beat()
        if get_salon(salon_id).stretch.start_seq != before:
            moved += 1
            if moved >= times:
                return
    pytest.fail(f"the stretch moved only {moved} times")


async def stop_before_cut(r: Rig, salon_id: int) -> int:
    """Run beats and wait for the listeners until the next beat would cut."""
    for _ in range(30):
        await r.engine.run_beat()
        await r.engine.listening.wait()
        salon = get_salon(salon_id)
        events = salon_store.events_from(salon_id, salon.stretch.start_seq)
        jump = jump_start(events, salon.conversation_max_tokens, r.engine.context.options.prompt)
        if jump is not None and jump != salon.stretch.start_seq:
            return jump
    pytest.fail("no cut came")


CUT_OFF = ChatResult("Half", 10, 7, finish_reason="length")


class HoldingClient(FakeModelClient):
    """Holds the engine so a test can act while the summary call is in flight."""

    engine: SalonEngine | None = None

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.seen_free: int | None = None

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_summary_request(request):
            assert self.engine is not None
            await self.during_summary(request)
        return await super().chat(request)

    async def during_summary(self, request: ChatRequest) -> None:
        """A hook: what happens while the summary call is in flight."""


class PausingSummaryClient(HoldingClient):
    async def during_summary(self, request: ChatRequest) -> None:
        assert self.engine is not None
        self.engine.apply(Pause())


class TopicChangingClient(HoldingClient):
    async def during_summary(self, request: ChatRequest) -> None:
        assert self.engine is not None
        self.seen_free = self.engine.context.ceiling._free
        self.engine.apply(SetTopic("A new topic"))


class PostingClient(HoldingClient):
    """Posts while the summary is written, and makes listen calls take 20 turns."""

    overlap = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.active: set[str] = set()

    async def during_summary(self, request: ChatRequest) -> None:
        assert self.engine is not None
        self.engine.apply(Post("A new point"))

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_guard_request(request) or is_summary_request(request):
            return await super().chat(request)
        name = agent_name(request)
        if name in self.active:
            self.overlap = True
        self.active.add(name)
        try:
            if is_listen_request(request):
                for _ in range(20):
                    await asyncio.sleep(0)
            return await super().chat(request)
        finally:
            self.active.discard(name)


class WithholdingGuardClient(FakeModelClient):
    """Withholds the guard's verdict for one named text."""

    withhold_text = ""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_guard_request(request) and request.messages[1].content == self.withhold_text:
            self.guard_requests.append(request)
            return ChatResult('{"verdict": "withhold", "category": "hate"}', 0, 0)
        return await super().chat(request)


class FailingGuardClient(FakeModelClient):
    """The guard's call fails for one named text."""

    fail_text = ""

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_guard_request(request) and request.messages[1].content == self.fail_text:
            raise ModelCallError("HTTP 500")
        return await super().chat(request)


class FailingFirstPartClient(FakeModelClient):
    """Sums up no part that holds the first event: every such reply is cut off, or as given."""

    fails: ChatResult | ModelCallError = CUT_OFF

    async def _summary_chat(self, request: ChatRequest) -> ChatResult:
        if re.search(r"^#1 ", request.messages[1].content, re.MULTILINE):
            if isinstance(self.fails, ModelCallError):
                raise self.fails
            return self.fails
        return await super()._summary_chat(request)


class ReadingHub(RecordingHub):
    """Reads the stored summary as the written entry is published."""

    salon_id = 0
    seen: list[str]

    def __init__(self) -> None:
        super().__init__()
        self.seen = []

    def publish(self, item: Any) -> None:
        if (
            isinstance(item, StatusUpdate)
            and item.kind == "summary"
            and item.payload.get("step") == "written"
        ):
            self.seen.append(get_salon(self.salon_id).stretch.summary)
        super().publish(item)


async def test_written_at_the_cut_and_read_by_all(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    stored = get_salon(salon.id)
    assert stored.stretch.summary == "Summary 1"
    assert stored.stretch.summary_seq == stored.stretch.start_seq - 1
    speaking = client.requests[-1]
    assert speaking.messages[0].content.endswith(f"{SUMMARY_IN_PROMPT}\n{stored.stretch.summary}")
    kept = salon_store.events_from(salon.id, stored.stretch.start_seq)
    read = client.summary_requests[-1]
    for event in kept:
        assert render_entry(event, SETTINGS) not in read.messages[1].content
    assert summary_steps(salon.id) == ["began", "written"]


async def test_the_next_reads_the_old_and_only_what_is_new(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 2)

    first, second = client.summary_requests
    assert "Summary 1" in second.messages[1].content
    assert set(numbered_lines(first)).isdisjoint(numbered_lines(second))


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        (ModelCallError("HTTP 429"), "the model call failed (HTTP 429)"),
        ("x" * 5000, "it was 1250 tokens, over the limit of 900"),
        ("   ", "an empty reply, finish reason: None"),
        ('{"summary": "x"}', "it answered with JSON where the app asks for text"),
        (
            ChatResult("Half", 100, 2600, finish_reason="length", reasoning_tokens=2590),
            "it was cut off at 2600 tokens, 2590 of them reasoning",
        ),
    ],
    ids=["failed call", "too long", "blank", "json", "cut off"],
)
async def test_a_lost_summary_keeps_the_old_and_the_next_covers_the_gap(
    db: SqliteDatabase,
    caplog: pytest.LogCaptureFixture,
    bad: str | ChatResult | Exception,
    why: str,
) -> None:
    salon, sally, tom = a_salon()
    tries = 2 if why.startswith("it was 1250") else 1  # one that is too long goes back once
    client = FakeModelClient(summary_script=["Summary 1", *[bad] * tries])
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)
    old = get_salon(salon.id).stretch
    await beats_until_stretch_moves(r, salon.id, 1)

    lost = get_salon(salon.id).stretch
    assert lost.summary == "Summary 1"
    assert lost.summary_seq == old.summary_seq
    assert summary_steps(salon.id)[-1] == "failed"
    assert r.toasts() == [
        Toast("success", SUMMARY_PUBLISHED),
        Toast("warning", SUMMARY_FAILED.format(why=why)),
    ]
    assert f"Summary lost in The triangle of meaning: {why}\n" in caplog.text
    lost_request = client.summary_requests[1]

    await beats_until_stretch_moves(r, salon.id, 1)
    await r.engine.listening.wait()

    later = client.summary_requests[1 + tries :]
    held = set(numbered_lines(lost_request))
    assert held
    assert held <= {line for request in later for line in numbered_lines(request)}
    final = get_salon(salon.id).stretch
    assert final.summary_seq == final.start_seq - 1
    assert r.engine._budget._reserved == 0


async def test_a_withheld_summary_reaches_no_prompt(
    db: SqliteDatabase, caplog: pytest.LogCaptureFixture
) -> None:
    salon, sally, tom = a_salon()
    client = WithholdingGuardClient(summary_script=["A bad summary"])
    client.withhold_text = "A bad summary"
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    assert summary_steps(salon.id) == ["began", "withheld"]
    assert r.toasts() == [Toast("warning", SUMMARY_WITHHELD, "Stopped by guardrail")]
    assert "Summary lost in The triangle of meaning: a guardrail withheld it" in caplog.text
    assert get_salon(salon.id).stretch.summary == ""
    for request in client.all_requests:
        for message in request.messages:
            assert "A bad summary" not in message.content


async def test_without_a_model_the_cut_is_as_before(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(model="")
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    stored = get_salon(salon.id)
    assert stored.stretch.start_seq > 1
    assert client.summary_requests == []
    assert entries_of_kind(salon.id, StreamKind.SUMMARY) == []
    assert stored.stretch.summary == ""
    assert all(SUMMARY_IN_PROMPT not in request.messages[0].content for request in client.requests)


async def test_a_pause_while_it_is_written(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = PausingSummaryClient()
    r = rig(salon.id, client, a_director(sally, tom))
    client.engine = r.engine
    await stop_before_cut(r, salon.id)
    before_beat = get_salon(salon.id).beat
    before_requests = len(client.requests)
    before_messages = Message.select().count()

    await r.engine.run_beat()

    assert get_salon(salon.id).stretch.summary == "Summary 1"
    assert len(client.requests) == before_requests
    assert Message.select().count() == before_messages
    assert get_salon(salon.id).beat == before_beat


async def test_a_summary_over_the_cap_pauses_the_salon(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    await stop_before_cut(r, salon.id)
    spent = salon_store.salon_tokens(salon.id)
    salon_store.set_limit(salon.id, Limit.TOKEN_CAP, spent + 1200)

    await r.engine.run_beat()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert client.summary_requests == []
    assert get_salon(salon.id).stretch.start_seq == 1
    assert r.toasts() == [Toast("warning", SALON_CAP.format(label="The triangle of meaning"))]


async def test_the_stretch_takes_what_changed_while_it_was_written(
    db: SqliteDatabase,
) -> None:
    salon, sally, tom = a_salon()
    client = TopicChangingClient()
    r = rig(salon.id, client, a_director(sally, tom))
    client.engine = r.engine
    await stop_before_cut(r, salon.id)

    await r.engine.run_beat()

    assert get_salon(salon.id).stretch.topic == "A new topic"
    assert client.seen_free == r.engine.context.options.ceiling - 1


def line_seqs(request: ChatRequest) -> list[int]:
    return [int(line[1:].split(" ", 1)[0]) for line in numbered_lines(request)]


async def test_a_long_gap_is_read_whole_a_window_at_a_time(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(model="")
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    await beats_until_stretch_moves(r, salon.id, 3)
    rapporteur = agent_store.built_in(AgentKind.RAPPORTEUR)
    agent_store.set_model(rapporteur.id, "record-model")

    await beats_until_stretch_moves(r, salon.id, 1)

    cut = get_salon(salon.id).stretch.start_seq
    assert len(client.summary_requests) > 1
    seen = [seq for request in client.summary_requests for seq in line_seqs(request)]
    assert sorted(seen) == list(range(1, cut))
    assert "Summary 1" in client.summary_requests[1].messages[1].content
    assert r.toasts() == [Toast("success", SUMMARY_PUBLISHED)]


async def test_a_gap_half_read_goes_on_at_the_next_cut(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(model="")
    client = FakeModelClient(summary_script=["Summary 1", ModelCallError("HTTP 500")])
    r = rig(salon.id, client, a_director(sally, tom))
    await beats_until_stretch_moves(r, salon.id, 3)
    rapporteur = agent_store.built_in(AgentKind.RAPPORTEUR)
    agent_store.set_model(rapporteur.id, "record-model")

    await beats_until_stretch_moves(r, salon.id, 1)

    assert len(client.summary_requests) == 2
    failed = client.summary_requests[1]
    stored = get_salon(salon.id)
    assert stored.stretch.summary == "Summary 1"
    assert stored.stretch.summary_seq == line_seqs(failed)[0] - 1

    await beats_until_stretch_moves(r, salon.id, 1)

    next_request = client.summary_requests[2]
    assert numbered_lines(next_request) == numbered_lines(failed)


async def test_a_post_while_it_is_written_is_heard_before_the_pick(
    db: SqliteDatabase,
) -> None:
    salon, sally, tom = a_salon()
    client = PostingClient()
    r = rig(salon.id, client, a_director(sally, tom))
    client.engine = r.engine
    await stop_before_cut(r, salon.id)
    before = len(client.all_requests)

    await r.engine.run_beat()
    await r.engine.listening.wait()

    after = client.all_requests[before:]
    assert len(after) >= 2
    assert [is_listen_request(request) for request in after[:2]] == [True, True]
    assert not client.overlap


async def test_a_part_lost_twice_is_let_go(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FailingFirstPartClient()
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)
    assert get_salon(salon.id).stretch.summary_seq == 0
    await beats_until_stretch_moves(r, salon.id, 1)

    let_go = get_salon(salon.id)
    assert let_go.stretch.summary_seq > 0
    assert let_go.stretch.summary == ""
    why = "it was cut off at 7 tokens, 0 of them reasoning"
    assert r.toasts() == [
        Toast("warning", SUMMARY_FAILED.format(why=why)),
        Toast("warning", SUMMARY_LET_GO.format(why=why)),
    ]
    assert len(client.summary_requests) == 2

    await beats_until_stretch_moves(r, salon.id, 1)

    third = client.summary_requests[2]
    assert line_seqs(third)[0] == let_go.stretch.summary_seq + 1
    stored = get_salon(salon.id).stretch
    assert stored.summary != ""
    assert stored.summary_seq == stored.start_seq - 1


async def test_a_part_is_not_let_go_because_calls_fail(db: SqliteDatabase) -> None:
    """A rate limit says nothing about the part: it is read as soon as a call gets through."""
    salon, sally, tom = a_salon()
    client = FailingFirstPartClient()
    client.fails = ModelCallError("HTTP 429")
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 3)

    assert get_salon(salon.id).stretch.summary_seq == 0
    lost = Toast("warning", SUMMARY_FAILED.format(why="the model call failed (HTTP 429)"))
    assert r.toasts() == [lost] * 3
    client.fails = ChatResult("Read at last", 10, 7)
    await beats_until_stretch_moves(r, salon.id, 1)
    assert line_seqs(client.summary_requests[3])[0] == 1
    stored = get_salon(salon.id).stretch
    assert stored.summary_seq == stored.start_seq - 1
    assert r.toasts()[3:] == [Toast("success", SUMMARY_PUBLISHED)]


async def test_a_part_is_not_let_go_because_the_guards_calls_fail(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FailingGuardClient(summary_script=["Unchecked"] * 3)
    client.fail_text = "Unchecked"
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 3)

    assert get_salon(salon.id).stretch.summary_seq == 0


async def test_the_summary_and_its_record_are_stored_together(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    salon, _, _ = a_salon()
    r = rig(salon.id, FakeModelClient(), ScriptedDirector([]))

    def broken(*args: Any) -> None:
        raise RuntimeError("the app died")

    monkeypatch.setattr("causeurs.store.streams.add_entry", broken)
    with pytest.raises(RuntimeError):
        r.engine.context.recorder.summary(SummaryStep.WRITTEN, 5, "Summary 1")

    assert get_salon(salon.id).stretch.summary == ""
    assert get_salon(salon.id).stretch.summary_seq == 0


async def test_the_guards_share_is_reserved_with_the_call(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    jump = await stop_before_cut(r, salon.id)
    stored = get_salon(salon.id)
    events = [
        event
        for event in salon_store.events_from(salon.id, stored.stretch.summary_seq + 1)
        if event.seq < jump
    ]
    window = oldest_within(events, stored.conversation_max_tokens, SETTINGS)
    rapporteur = agent_store.built_in(AgentKind.RAPPORTEUR)
    cast = [member.agent for member in salon_store.cast(salon.id)]
    request = build_summary_request(rapporteur, stored, cast, window, SETTINGS)
    part = guard_reservation(
        r.engine.context.length_limit(stored.summary_max_tokens),
        r.engine.context.options.guard,
        r.engine.context.options.prompt,
    )
    spent = salon_store.salon_tokens(salon.id)
    salon_store.set_limit(salon.id, Limit.TOKEN_CAP, spent + reservation(request) + part // 2)

    await r.engine.run_beat()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert client.summary_requests == []


async def test_a_snoozed_agent_is_named_to_the_rapporteur(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    await stop_before_cut(r, salon.id)
    r.engine.apply(Snooze(agent_id=tom.id))

    await r.engine.run_beat()

    cast_line = next(
        line
        for line in client.summary_requests[0].messages[1].content.splitlines()
        if line.startswith("In the salon: ")
    )
    assert "Tom Berg" in cast_line


async def test_a_new_stretch_keeps_the_summary(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    await beats_until_stretch_moves(r, salon.id, 1)
    before = get_salon(salon.id).stretch
    assert before.summary == "Summary 1"
    assert before.summary_seq > 0

    r.engine.refresh_stretch()

    after = get_salon(salon.id).stretch
    assert after.summary == before.summary
    assert after.summary_seq == before.summary_seq


async def test_settling_ends_a_summary_left_begun(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    r = rig(salon.id, FakeModelClient(), a_director(sally, tom))
    r.engine.context.recorder.summary(SummaryStep.BEGAN, 5)

    r.engine.context.recorder.settle()
    r.engine.context.recorder.settle()

    assert summary_steps(salon.id) == ["began", "failed"]


async def test_the_summary_is_stored_before_it_is_announced(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    hub = ReadingHub()
    hub.salon_id = salon.id
    client = FakeModelClient()
    clock = FakeClock()
    deps = EngineDeps(hub=hub, clock=clock, client=client, director=a_director(sally, tom))
    r = Rig(SalonEngine(salon.id, deps), hub, clock)

    await beats_until_stretch_moves(r, salon.id, 1)

    assert hub.seen == ["Summary 1"]


async def test_a_budget_error_pauses_the_salon(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient(summary_script=[ModelCallError("HTTP 402 (budget)", budget=True)])
    r = rig(salon.id, client, a_director(sally, tom))
    await stop_before_cut(r, salon.id)

    await r.engine.run_beat()

    assert get_salon(salon.id).state == SalonState.PAUSED
    assert get_salon(salon.id).stretch.start_seq == 1
    assert r.toasts() == [Toast("error", BUDGET_PAUSED.format(label="The triangle of meaning"))]


async def test_a_length_changed_while_it_runs_holds_from_the_next_cut(
    db: SqliteDatabase,
) -> None:
    salon, sally, tom = a_salon(conversation_max_tokens=8000)
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    for _ in range(10):
        await r.engine.run_beat()
        await r.engine.listening.wait()
    assert get_salon(salon.id).stretch.start_seq == 1
    assert client.summary_requests == []

    r.engine.apply(SetLimit(Limit.CONVERSATION_LENGTH, 60))
    r.engine.apply(SetLimit(Limit.SUMMARY_LENGTH, 300))
    await r.engine.run_beat()

    cut = get_salon(salon.id).stretch.start_seq
    assert cut > 1
    seen = [seq for request in client.summary_requests for seq in line_seqs(request)]
    assert sorted(seen) == list(range(1, cut))
    first = client.summary_requests[0]
    assert "at most 200 words" in first.messages[0].content
    assert first.max_tokens == 300 + SETTINGS.reasoning_allowance_tokens


async def test_too_long_is_measured_by_the_salons_own_length(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(summary_max_tokens=200)
    client = FakeModelClient(summary_script=["x" * 2000, "x" * 1280])
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    assert summary_steps(salon.id) == ["began", "failed"]
    assert get_salon(salon.id).stretch.summary == ""
    assert r.toasts() == [
        Toast("warning", SUMMARY_FAILED.format(why="it was 320 tokens, over the limit of 300"))
    ]


async def test_the_prompt_only_grows_between_cuts(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 2)

    for name in ("Sally Fisher", "Tom Berg"):
        systems = {
            request.messages[0].content
            for request in client.requests
            if agent_name(request) == name
        }
        assert len(systems) == 3


async def test_a_summary_whose_guard_call_fails_is_lost_not_withheld(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    client = FailingGuardClient(summary_script=["Unchecked"])
    client.fail_text = "Unchecked"
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    assert summary_steps(salon.id) == ["began", "failed"]
    assert get_salon(salon.id).stretch.summary == ""
    assert r.toasts() == [
        Toast(
            "warning",
            SUMMARY_FAILED.format(why="the guard check failed: the model call failed (HTTP 500)"),
        )
    ]


async def test_a_loss_while_the_salon_is_stopped_does_not_count(db: SqliteDatabase) -> None:
    """Paused by a budget error, resumed, then lost once: the part is kept for one more try."""
    salon, sally, tom = a_salon()
    script: list[ChatResult | Exception] = [
        ModelCallError("HTTP 402 (budget)", budget=True),
        CUT_OFF,
    ]
    r = rig(salon.id, FakeModelClient(summary_script=script), a_director(sally, tom))
    await stop_before_cut(r, salon.id)
    await r.engine.run_beat()
    r.engine.context.recorder.set_salon_state(SalonState.RUNNING)

    await r.engine.run_beat()

    assert get_salon(salon.id).stretch.summary_seq == 0
    assert r.toasts()[-1] == Toast(
        "warning", SUMMARY_FAILED.format(why="it was cut off at 7 tokens, 0 of them reasoning")
    )


async def test_letting_a_part_go_keeps_the_summary_so_far(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    lost = CUT_OFF
    client = FakeModelClient(summary_script=["Summary 1", lost, lost])
    r = rig(salon.id, client, a_director(sally, tom))
    await beats_until_stretch_moves(r, salon.id, 1)
    first = get_salon(salon.id).stretch

    await beats_until_stretch_moves(r, salon.id, 2)

    let_go = get_salon(salon.id).stretch
    assert let_go.summary == "Summary 1"
    assert let_go.summary_seq > first.summary_seq


async def test_the_call_is_counted_and_its_reasoning_kept(db: SqliteDatabase) -> None:
    """Also for a call whose text was cut off: it cost as much."""
    salon, sally, tom = a_salon()
    rapporteur = agent_store.built_in(AgentKind.RAPPORTEUR)
    good = ChatResult(" Summary 1 \n", 100, 20, reasoning_text="Who said what?")
    cut_off = ChatResult("Half", 50, 7, finish_reason="length", reasoning_text="Too long?")
    client = FakeModelClient(summary_script=[good, cut_off])
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 2)

    assert get_salon(salon.id).stretch.summary == "Summary 1"
    spent = views.tokens_by_agent(salon.id)[rapporteur.id]
    assert spent == {UsageKind.LISTENING: 0, UsageKind.SPEAKING: 177, UsageKind.GUARD: 0}
    thoughts = [
        entry.data
        for entry in entries_of_kind(salon.id, StreamKind.REASONING)
        if entry.agent_id == rapporteur.id
    ]
    assert len(thoughts) == 2


async def test_each_step_is_told_to_the_browsers(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    r = rig(salon.id, FakeModelClient(), a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    upto_seq = get_salon(salon.id).stretch.summary_seq
    told = [
        item.payload
        for item in r.hub.published
        if isinstance(item, StatusUpdate) and item.kind == "summary"
    ]
    assert told == [
        {"step": "began", "upto_seq": upto_seq},
        {"step": "written", "upto_seq": upto_seq},
    ]
    kept = entries_of_kind(salon.id, StreamKind.SUMMARY)[-1]
    assert kept.data["text"] == get_salon(salon.id).stretch.summary


async def test_a_second_loss_as_the_salon_stops_lets_nothing_go(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon()
    script: list[ChatResult | Exception] = [
        CUT_OFF,
        ModelCallError("HTTP 402 (budget)", budget=True),
    ]
    r = rig(salon.id, FakeModelClient(summary_script=script), a_director(sally, tom))
    await beats_until_stretch_moves(r, salon.id, 1)
    await stop_before_cut(r, salon.id)

    await r.engine.run_beat()

    stopped = get_salon(salon.id)
    assert stopped.state == SalonState.PAUSED
    assert stopped.stretch.summary_seq == 0
    assert summary_steps(salon.id) == ["began", "failed"] * 2


async def test_the_summary_goes_before_the_listeners(
    db: SqliteDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The floor waits for it, so its call takes a slot as a speaker's does."""
    salon, sally, tom = a_salon()
    client = PausingSummaryClient()
    r = rig(salon.id, client, a_director(sally, tom))
    client.engine = r.engine
    await stop_before_cut(r, salon.id)
    ceiling = r.engine.context.ceiling
    slot = ceiling.slot
    asked: list[CallPriority] = []

    def noted(priority: CallPriority) -> AbstractAsyncContextManager[None]:
        asked.append(priority)
        return slot(priority)

    monkeypatch.setattr(ceiling, "slot", noted)

    await r.engine.run_beat()

    assert asked == [CallPriority.SPEAKING]


async def test_a_window_is_as_long_as_the_salons_conversation(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(conversation_max_tokens=8000)
    client = FakeModelClient()
    r = rig(salon.id, client, a_director(sally, tom))
    for _ in range(12):
        await r.engine.run_beat()
        await r.engine.listening.wait()
    r.engine.apply(SetLimit(Limit.CONVERSATION_LENGTH, 100))

    await r.engine.run_beat()

    first = client.summary_requests[0]
    read = [
        event for event in salon_store.events_from(salon.id, 1) if event.seq in line_seqs(first)
    ]
    following = salon_store.events_from(salon.id, read[-1].seq + 1)[0]
    size = sum(estimate_tokens(render_entry(event, SETTINGS)) for event in read)
    assert size <= 100 < size + estimate_tokens(render_entry(following, SETTINGS))


async def test_a_summary_that_is_too_long_goes_back_once(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(summary_max_tokens=200)
    long = "word " * 260
    client = FakeModelClient(summary_script=[long, "Shorter."])
    r = rig(salon.id, client, a_director(sally, tom))

    await beats_until_stretch_moves(r, salon.id, 1)

    first, again = client.summary_requests
    assert again.messages[:2] == first.messages
    assert again.messages[2:] == (
        ChatMessage("assistant", long.strip()),
        ChatMessage("user", SUMMARY_SHORTEN.format(words=260, max_words=133)),
    )
    assert (again.max_tokens, again.plain_text) == (first.max_tokens, True)
    assert get_salon(salon.id).stretch.summary == "Shorter."
    assert summary_steps(salon.id) == ["began", "written"]
    assert r.toasts() == [Toast("success", SUMMARY_PUBLISHED)]
    await r.engine.listening.wait()
    assert r.engine._budget._reserved == 0


async def test_a_summary_is_not_sent_back_past_the_cap(db: SqliteDatabase) -> None:
    salon, sally, tom = a_salon(summary_max_tokens=200)

    class CapClient(HoldingClient):
        async def during_summary(self, request: ChatRequest) -> None:
            Salon.update(token_cap=1).where(Salon.id == salon.id).execute()

    client = CapClient(summary_script=["word " * 260, "Shorter."])
    r = rig(salon.id, client, a_director(sally, tom))
    client.engine = r.engine

    for _ in range(30):
        await r.engine.run_beat()
        if client.summary_requests:
            break
    await r.engine.listening.wait()

    assert len(client.summary_requests) == 1
    assert get_salon(salon.id).stretch.summary == ""
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert r.engine._budget._reserved == 0
