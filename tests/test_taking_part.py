"""The Chair takes part: reactions, mentions in the text, the cast and the limits, as orders."""

import pytest
from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine.orders import Order, OrderResult, React, apply_order
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import SalonState
from causeurs.facts.records import MessageView, ReactionFacts
from causeurs.hub import SalonUpdate
from causeurs.modes import PRESETS
from causeurs.services.salons import SalonService
from causeurs.store.agents import agent_facts
from causeurs.store.salon import NewMessage, Salon, add_message, add_reaction


def send(salon: Salon, order: Order) -> tuple[OrderResult, RecordingHub]:
    hub = RecordingHub()
    recorder = Recorder(salon.id, hub, FakeClock())
    return apply_order(recorder, order, PRESETS), hub


@pytest.mark.parametrize("state", [SalonState.RUNNING, SalonState.PAUSED])
def test_the_chair_reacts(db: SqliteDatabase, state: SalonState) -> None:
    sally = make_agent("Sally Fisher")
    first = make_salon(sally, state=state.value)
    second = make_salon(sally, state=state.value)
    for salon in (first, second):
        add_message(
            salon.id,
            NewMessage(agent_facts(sally), "Words point at thoughts.", None, (), 0, T0),
        )
    add_reaction(first.id, 1, agent_facts(sally), "👏", T0)
    salons = SalonService(RecordingHub(), FakeClock(), FakeModelClient(), ScriptedDirector([]))

    result, hub = send(first, React(1, " 👏 "))

    assert result == OrderResult(True, "Your reaction is added.")
    assert [update.kind for update in hub.published if isinstance(update, SalonUpdate)] == [
        "reaction"
    ]
    first_view = salons.view(first.id).conversation[0]
    second_view = salons.view(second.id).conversation[0]
    assert isinstance(first_view, MessageView)
    assert isinstance(second_view, MessageView)
    assert first_view.reactions == (ReactionFacts("👏", ("Sally Fisher", "The Chair")),)
    assert second_view.reactions == ()

    assert send(first, React(1, "👏"))[0] == OrderResult(False, "You already gave that message 👏.")
    assert send(first, React(1, "🔥"))[0] == OrderResult(True, "Your reaction is added.")
    assert send(first, React(1, "yes"))[0] == OrderResult(False, "Pick an emoji.")
    assert send(first, React(9, "yes"))[0] == OrderResult(
        False, "That message is not in this salon."
    )
