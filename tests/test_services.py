"""The services: creating salons, running the one engine, and sending the Chair's orders."""

import logging

import pytest
from factories import make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine import EngineOptions
from causeurs.engine.orders import OrderResult, Pause, SetTopic
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import SalonState
from causeurs.hub import Toast
from causeurs.rules.floor import Director
from causeurs.services.salons import SalonService
from causeurs.store.salon import Message, get_salon


def service(
    client: FakeModelClient | None = None,
    director: Director | None = None,
    options: EngineOptions | None = None,
) -> tuple[SalonService, RecordingHub, FakeClock]:
    hub, clock = RecordingHub(), FakeClock()
    return (
        SalonService(
            hub,
            clock,
            client if client is not None else FakeModelClient(),
            director if director is not None else ScriptedDirector([[]]),
            options,
        ),
        hub,
        clock,
    )


class PausingClient(FakeModelClient):
    """Pauses its salon through the service after the first call, as the Chair would."""

    def __init__(self) -> None:
        super().__init__()
        self.salons: SalonService | None = None
        self.salon_id = 0

    async def chat(self, request: ChatRequest) -> ChatResult:
        result = await super().chat(request)
        if len(self.requests) == 1 and self.salons is not None:
            self.salons.send(self.salon_id, Pause())
        return result


async def test_start_refuses_a_second_running_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally, state=SalonState.PAUSED.value, topic="The first topic")
    second = make_salon(tom, state=SalonState.PAUSED.value, topic="A second topic")
    salons, _, _ = service(director=ScriptedDirector([[sally.id]]))

    await salons.start(first.id)
    result = await salons.start(second.id)
    salons.send(first.id, Pause())
    await salons.wait()

    assert result == OrderResult(False, "The first topic is running. Pause or close it first.")
    assert get_salon(second.id).state is SalonState.PAUSED


async def test_start_refuses_a_closed_salon(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.CLOSED.value)
    salons, _, _ = service()

    result = await salons.start(salon.id)

    assert result == OrderResult(False, "The triangle of meaning is closed.")
    assert salons.running_salon_id() is None
    assert get_salon(salon.id).state is SalonState.CLOSED


async def test_a_salon_runs_until_paused(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = PausingClient()
    salons, _, _ = service(client=client, director=ScriptedDirector([[sally.id]]))
    client.salons, client.salon_id = salons, salon.id

    result = await salons.start(salon.id)
    await salons.wait()

    assert result == OrderResult(True, "The triangle of meaning is running.")
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert salons.running_salon_id() is None
    assert [message.text for message in Message.select()] == ["Line 1"]


def test_send_without_an_engine_uses_the_store(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    salons, hub, _ = service()

    result = salons.send(salon.id, SetTopic("A new topic"))

    assert result == OrderResult(True, "The topic is set.")
    assert get_salon(salon.id).topic == "A new topic"
    assert hub.published


def test_pause_running_salons(db: SqliteDatabase, caplog: pytest.LogCaptureFixture) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    first = make_salon(sally)
    second = make_salon(tom, topic="A second topic", state=SalonState.RUNNING_UNATTENDED.value)
    salons, _, _ = service()

    with caplog.at_level(logging.INFO, logger="causeurs.services.salons"):
        paused = salons.pause_running_salons()

    assert paused == [first.id, second.id]
    assert get_salon(first.id).state is SalonState.PAUSED
    assert get_salon(second.id).state is SalonState.PAUSED
    assert [record.getMessage() for record in caplog.records] == [
        "Salon paused at start-up: The triangle of meaning",
        "Salon paused at start-up: A second topic",
    ]


async def test_an_engine_error_pauses_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally, state=SalonState.PAUSED.value)
    client = FakeModelClient([RuntimeError("boom")])
    salons, hub, _ = service(client=client, director=ScriptedDirector([[sally.id]]))

    result = await salons.start(salon.id)
    await salons.wait()

    assert result == OrderResult(True, "The triangle of meaning is running.")
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert salons.running_salon_id() is None
    assert Toast("error", "The triangle of meaning paused: something went wrong.") in hub.published
