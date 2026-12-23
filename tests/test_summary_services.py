"""The summary's services: the salon's lengths, and the Rapporteur's effort."""

from factories import make_agent
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.catalog.records import SALON_SUMMARY_MAX_TOKENS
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
