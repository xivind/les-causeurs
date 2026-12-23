"""The summary's services: the salon's lengths, and the Rapporteur's effort."""

import random

from factories import make_agent
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.catalog.records import SALON_SUMMARY_MAX_TOKENS
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import AgentKind, LineGroup, Mode, ReasoningEffort
from causeurs.services.agents import AgentService
from causeurs.services.salons import SalonService
from causeurs.services.settings import SettingsService
from causeurs.store.salon import get_salon

FIELDS = {
    "topic": "Who owns a river?",
    "goal": "",
    "mode": "town_hall",
    "max_agents": "6",
    "token_cap": "200000",
}


def service() -> tuple[SalonService, FakeClock]:
    hub, clock = RecordingHub(), FakeClock()
    return (
        SalonService(hub, clock, FakeModelClient(), ScriptedDirector([[]])),
        clock,
    )


def test_a_new_salon_copies_the_lengths_or_takes_its_own(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, clock = service()
    settings = SettingsService(clock, salons)
    settings.save("salon.conversation_max_tokens", "4000")

    copied = salons.add(FIELDS, [str(sally.id), str(tom.id)])
    assert copied.salon is not None
    stored = get_salon(copied.salon.id)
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
    assert get_salon(copied.salon.id).conversation_max_tokens == 4_000
    assert get_salon(chosen.salon.id).conversation_max_tokens == 8_000

    refused = salons.add(
        {**FIELDS, "conversation_max_tokens": "1999"}, [str(sally.id), str(tom.id)]
    )
    assert refused.errors == {
        "conversation_max_tokens": "Conversation length must be from 2,000 to 8,000."
    }


def test_the_lengths_change_per_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salons, _ = service()
    first = salons.create_salon("Who owns a river?", Mode.TOWN_HALL, [sally.id, tom.id])
    second = salons.create_salon("Rivers", Mode.TOWN_HALL, [sally.id, tom.id])

    assert salons.set_conversation_length(first.id, "2000") == OrderResult(
        True, "Who owns a river? now keeps at most 2,000 tokens of conversation word for word."
    )
    assert salons.set_summary_length(first.id, "1000") == OrderResult(
        True, "Who owns a river?'s summary may now take 1,000 tokens."
    )
    assert (
        get_salon(first.id).conversation_max_tokens,
        get_salon(first.id).summary_max_tokens,
    ) == (2_000, 1_000)
    assert salons.set_conversation_length(first.id, "2000") == OrderResult(
        False, "Who owns a river? already has that conversation length."
    )
    assert salons.set_summary_length(first.id, "2001") == OrderResult(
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
    agents = AgentService(FakeClock(), FakeModelClient(), random.Random(0))

    assert agents.set_built_in_effort(AgentKind.RAPPORTEUR, "low") == OrderResult(
        True, "The Rapporteur now reasons at: low."
    )
    assert agents.built_ins()[0].reasoning_effort is ReasoningEffort.LOW
    assert agents.set_built_in_effort(AgentKind.RAPPORTEUR, "huge") == OrderResult(
        False, "Reasoning effort must be one of: model_default, off, low, medium, high."
    )
    assert agents.built_ins()[0].reasoning_effort is ReasoningEffort.LOW
