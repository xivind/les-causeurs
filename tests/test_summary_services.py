"""The summary's services: the salon's lengths, and the Rapporteur's effort."""

import random

from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.catalog.records import SALON_SUMMARY_MAX_TOKENS
from causeurs.engine.orders import OrderResult
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    AgentKind,
    EventKind,
    Limit,
    LineGroup,
    Mode,
    ReasoningEffort,
    SalonState,
    SummaryStep,
)
from causeurs.facts.records import ChangeView, SummaryView
from causeurs.services.agents import AgentService
from causeurs.services.salons import SalonService
from causeurs.services.settings import SettingsService
from causeurs.store.agents import agent_facts, built_in, set_model
from causeurs.store.salon import events_from, get_salon

FIELDS = {
    "topic": "Who owns a river?",
    "goal": "",
    "mode": "town_hall",
    "max_agents": "6",
    "token_cap": "200000",
    "conversation_max_tokens": "3000",
    "summary_max_tokens": "600",
}


def service() -> tuple[SalonService, FakeClock]:
    hub, clock = RecordingHub(), FakeClock()
    return (
        SalonService(hub, clock, FakeModelClient(), ScriptedDirector([[]])),
        clock,
    )


def test_a_new_salon_keeps_the_lengths_it_was_given(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, clock = service()
    settings = SettingsService(clock, salons)
    settings.save("salon.conversation_max_tokens", "4000")

    copied = salons.create_salon("Rivers", Mode.TOWN_HALL, [sally.id, tom.id])
    stored = get_salon(copied.id)
    assert (stored.conversation_max_tokens, stored.summary_max_tokens) == (
        4_000,
        SALON_SUMMARY_MAX_TOKENS,
    )

    chosen = salons.add(
        {**FIELDS, "conversation_max_tokens": "8000", "summary_max_tokens": "200"},
        [str(sally.id), str(tom.id)],
    )
    assert chosen.salon is not None
    stored = get_salon(chosen.salon.id)
    assert (stored.conversation_max_tokens, stored.summary_max_tokens) == (8_000, 200)

    settings.save("salon.conversation_max_tokens", "5000")
    assert get_salon(copied.id).conversation_max_tokens == 4_000
    assert get_salon(chosen.salon.id).conversation_max_tokens == 8_000

    refused = salons.add(
        {**FIELDS, "conversation_max_tokens": "1999"}, [str(sally.id), str(tom.id)]
    )
    assert refused.errors == {
        "conversation_max_tokens": "Conversation length must be from 2,000 to 8,000."
    }
    empty = salons.add({**FIELDS, "summary_max_tokens": ""}, [str(sally.id), str(tom.id)])
    assert list(empty.errors) == ["summary_max_tokens"]


def test_the_lengths_change_per_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _ = service()
    first = salons.create_salon("Who owns a river?", Mode.TOWN_HALL, [sally.id, tom.id])
    second = salons.create_salon("Rivers", Mode.TOWN_HALL, [sally.id, tom.id])

    assert salons.set_limit(first.id, Limit.CONVERSATION_LENGTH, "2000") == OrderResult(
        True, "Who owns a river? now keeps at most 2,000 tokens of conversation word for word."
    )
    assert salons.set_limit(first.id, Limit.SUMMARY_LENGTH, "1000") == OrderResult(
        True, "Who owns a river?'s summary may now take 1,000 tokens."
    )
    assert (
        get_salon(first.id).conversation_max_tokens,
        get_salon(first.id).summary_max_tokens,
    ) == (2_000, 1_000)
    assert salons.set_limit(first.id, Limit.CONVERSATION_LENGTH, "2000") == OrderResult(
        False, "Who owns a river? already has that conversation length."
    )
    assert salons.set_limit(first.id, Limit.SUMMARY_LENGTH, "1000") == OrderResult(
        False, "Who owns a river? already has that summary length."
    )
    assert salons.set_limit(first.id, Limit.CONVERSATION_LENGTH, "1999") == OrderResult(
        False, "Conversation length must be from 2,000 to 8,000."
    )
    assert salons.set_limit(first.id, Limit.SUMMARY_LENGTH, "2001") == OrderResult(
        False, "Summary length must be from 200 to 2,000."
    )
    assert (
        get_salon(second.id).conversation_max_tokens,
        get_salon(second.id).summary_max_tokens,
    ) == (3_000, 600)

    page = salons.stream(first.id, [LineGroup.CHANGES])
    assert [line.text for line in page.lines] == [
        "You changed the summary length from 600 to 1,000.",
        "You changed the conversation length from 3,000 to 2,000.",
    ]


def test_the_rapporteurs_effort(db: SqliteDatabase) -> None:
    salons, clock = service()
    agents = AgentService(clock, FakeModelClient(), random.Random(0), salons)

    assert agents.set_built_in_effort(AgentKind.RAPPORTEUR, "low") == OrderResult(
        True, "The Rapporteur now reasons at: low."
    )
    assert agents.built_ins()[0].reasoning_effort is ReasoningEffort.LOW
    assert agents.set_built_in_effort(AgentKind.RAPPORTEUR, "huge") == OrderResult(
        False, "Reasoning effort must be one of: model_default, off, low, medium, high."
    )
    assert agents.built_ins()[0].reasoning_effort is ReasoningEffort.LOW


async def test_a_first_start_without_a_rapporteur_warns_once(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, _ = service()

    first = await salons.start(salon.id, max_beats=1)
    await salons.wait()
    second = await salons.start(salon.id, max_beats=0)
    await salons.wait()

    assert first == OrderResult(
        True,
        "The triangle of meaning is running. The Rapporteur has no model, "
        "so a long conversation gets no summary.",
        warning=True,
    )
    assert second == OrderResult(True, "The triangle of meaning is running.")
    assert first.ok
    assert second.ok


def test_a_summary_stands_after_the_last_event_it_covers(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    salons, clock = service()
    recorder = Recorder(salon.id, RecordingHub(), clock)
    for text in ("One", "Two", "Three"):
        recorder.post_message(agent_facts(sally), text, None, (), 1)

    recorder.summary(SummaryStep.BEGAN, 2)
    recorder.summary(SummaryStep.WRITTEN, 2, "They **counted**.")
    recorder.summary(SummaryStep.WRITTEN, 1)
    recorder.summary(SummaryStep.FAILED, 3)
    recorder.summary(SummaryStep.WRITTEN, 3, "To three.")

    shown = [
        entry.text if isinstance(entry, SummaryView) else entry.message.text
        for entry in salons.view(salon.id).conversation
        if not isinstance(entry, ChangeView)
    ]
    assert shown == ["One", "Two", "They **counted**.", "Three", "To three."]
    assert [event.kind for event in events_from(salon.id, 1)] == [EventKind.MESSAGE] * 3


async def test_a_first_start_with_a_rapporteur_does_not_warn(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    set_model(built_in(AgentKind.RAPPORTEUR).id, "test-model")
    salons, _ = service()

    result = await salons.start(salon.id, max_beats=0)
    await salons.wait()

    assert result == OrderResult(True, "The triangle of meaning is running.")


def test_the_lines_and_whether_it_writes_now(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent("Sally Fisher"), state=SalonState.PAUSED.value)
    salons, clock = service()
    recorder = Recorder(salon.id, RecordingHub(), clock)
    assert salons.summarizing(salon.id) is False

    recorder.summary(SummaryStep.BEGAN, 4)
    assert salons.summarizing(salon.id) is True
    recorder.summary(SummaryStep.WRITTEN, 4)
    assert salons.summarizing(salon.id) is False
    for step in (SummaryStep.WITHHELD, SummaryStep.FAILED):
        recorder.summary(step, 4)

    page = salons.stream(salon.id, [LineGroup.STATUS])
    assert [line.text for line in page.lines] == [
        "The Rapporteur's summary was lost.",
        "The Rapporteur's summary was withheld by a guardrail.",
        "The Rapporteur summed up the earlier conversation.",
    ]
