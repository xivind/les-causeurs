"""The Chair's moves, applied as orders: the state, the salon events and the exact result text."""

from factories import T0, make_agent, make_salon
from fakes import FakeClock, FakeModelClient, RecordingHub, ScriptedDirector
from peewee import SqliteDatabase

from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import (
    Close,
    GiveFloor,
    Leave,
    Order,
    OrderResult,
    Pause,
    Post,
    Return,
    SetGoal,
    SetMode,
    SetTopic,
    apply_order,
)
from causeurs.engine.recorder import Recorder
from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.facts.enums import AgentState, Mode, SalonState, UsageKind
from causeurs.facts.records import START_ENGAGEMENT
from causeurs.hub import Toast
from causeurs.modes import PRESETS
from causeurs.store.salon import (
    Mention,
    Message,
    NewUsage,
    Salon,
    cast,
    events_from,
    get_salon,
    record_usage,
    set_agent_state,
    set_engagement,
)


def apply_to(salon: Salon, order: Order) -> tuple[OrderResult, RecordingHub]:
    hub = RecordingHub()
    recorder = Recorder(salon.id, hub, FakeClock())
    return apply_order(recorder, order, PRESETS), hub


def changes(salon: Salon) -> list[tuple[str, dict[str, object]]]:
    return [(event.kind.value, dict(event.data)) for event in events_from(salon.id, 1)]


def test_pause_a_running_salon(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, hub = apply_to(salon, Pause())

    assert result == OrderResult(True, "The triangle of meaning paused.")
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert hub.published
    assert not [item for item in hub.published if isinstance(item, Toast)]


def test_pause_a_salon_that_is_not_running(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)

    result, _ = apply_to(salon, Pause())

    assert result == OrderResult(False, "The triangle of meaning is not running.")
    assert get_salon(salon.id).state is SalonState.PAUSED


def test_close_a_salon(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, Close())

    assert result == OrderResult(True, "The triangle of meaning closed.")
    assert get_salon(salon.id).state is SalonState.CLOSED


def test_close_a_closed_salon(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.CLOSED.value)

    result, _ = apply_to(salon, Close())

    assert result == OrderResult(False, "The triangle of meaning is already closed.")
    assert get_salon(salon.id).state is SalonState.CLOSED


def test_leave(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, Leave())

    assert result == OrderResult(
        True, "You left The triangle of meaning; it carries on without you."
    )
    assert get_salon(salon.id).state is SalonState.RUNNING_UNATTENDED
    assert changes(salon) == [("salon_change", {"change": "chair_left", "value": ""})]


def test_leave_when_the_salon_is_not_running(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)

    result, _ = apply_to(salon, Leave())

    assert result == OrderResult(False, "You are not in The triangle of meaning.")
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert changes(salon) == []


def test_return(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.RUNNING_UNATTENDED.value)

    result, _ = apply_to(salon, Return())

    assert result == OrderResult(True, "You are back in The triangle of meaning.")
    assert get_salon(salon.id).state is SalonState.RUNNING
    assert changes(salon) == [("salon_change", {"change": "chair_returned", "value": ""})]


def test_return_when_the_salon_is_not_unattended(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, Return())

    assert result == OrderResult(False, "The triangle of meaning is not running without you.")
    assert get_salon(salon.id).state is SalonState.RUNNING
    assert changes(salon) == []


def test_give_floor(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)

    result, _ = apply_to(salon, GiveFloor(tom.id))

    assert result == OrderResult(True, "Tom Berg has the floor next.")
    assert get_salon(salon.id).floor_agent_id == tom.id


def test_give_floor_to_someone_not_in_the_salon(db: SqliteDatabase) -> None:
    sally = make_agent("Sally Fisher")
    salon = make_salon(sally)
    outsider = make_agent("Ida Holm")

    result, _ = apply_to(salon, GiveFloor(outsider.id))

    assert result == OrderResult(False, "That agent is not in this salon.")
    assert get_salon(salon.id).floor_agent_id is None


def test_the_floor_wakes_a_dozing_agent(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    set_engagement(salon.id, tom.id, 0.5, 3)
    set_agent_state(salon.id, tom.id, AgentState.DOZING)

    result, _ = apply_to(salon, GiveFloor(tom.id))

    assert result == OrderResult(True, "Tom Berg has the floor next.")
    member = next(member for member in cast(salon.id) if member.agent.id == tom.id)
    assert member.state == AgentState.LISTENING
    assert member.engagement == START_ENGAGEMENT
    assert member.low_streak == 0
    assert get_salon(salon.id).floor_agent_id == tom.id


def test_the_floor_is_not_given_to_a_spent_agent(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    record_usage(salon.id, NewUsage(tom.id, UsageKind.SPEAKING, tom.token_cap, 0, 0, T0))
    set_agent_state(salon.id, tom.id, AgentState.SPENT)

    result, _ = apply_to(salon, GiveFloor(tom.id))

    assert result == OrderResult(False, "Tom Berg is spent: raise the agent's token cap first.")
    assert get_salon(salon.id).floor_agent_id is None


def test_a_raised_cap_lets_a_spent_agent_take_the_floor(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    set_agent_state(salon.id, tom.id, AgentState.SPENT)

    result, _ = apply_to(salon, GiveFloor(tom.id))

    assert result == OrderResult(True, "Tom Berg has the floor next.")
    assert get_salon(salon.id).floor_agent_id == tom.id
    assert next(member for member in cast(salon.id) if member.agent.id == tom.id).state == (
        AgentState.LISTENING
    )


def test_the_floor_is_not_given_in_a_closed_salon(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, state=SalonState.CLOSED.value)

    result, _ = apply_to(salon, GiveFloor(tom.id))

    assert result == OrderResult(False, "The triangle of meaning is closed.")
    assert get_salon(salon.id).floor_agent_id is None


def test_post_a_message(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, Post("  Hello, everyone.  "))

    assert result == OrderResult(True, "Your message is posted.")
    message = Message.get()
    assert message.text == "Hello, everyone."
    assert message.author is None
    assert message.quote_seq is None
    assert message.beat == 0


def test_post_keeps_the_quote_and_resolves_mentions(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    apply_to(salon, Post("A first line."))

    result, _ = apply_to(salon, Post("As @Tom said.", quote_seq=1, mentions=("Tom",)))

    assert result == OrderResult(True, "Your message is posted.")
    message = Message.get(Message.seq == 2)
    assert message.quote_seq == 1
    assert [
        mention.agent.name for mention in Mention.select().where(Mention.message == message)
    ] == ["Tom Berg"]


def test_post_drops_a_quote_that_does_not_exist(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    apply_to(salon, Post("A reply to nothing.", quote_seq=99))

    assert Message.get().quote_seq is None


def test_post_raises_hands_in_chair_led(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom, mode=Mode.CHAIR_LED.value)

    apply_to(salon, Post("What do you think, @Tom?", mentions=("Tom",)))

    assert get_salon(salon.id).state is SalonState.RUNNING
    assert next(member for member in cast(salon.id) if member.agent.id == tom.id).hand_raised_at


def test_post_a_blank_message(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, Post("   "))

    assert result == OrderResult(False, "Write a message first.")
    assert Message.select().count() == 0


def test_set_topic(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, SetTopic("  A new topic  "))

    assert result == OrderResult(True, "The topic is set.")
    assert get_salon(salon.id).topic == "A new topic"
    assert changes(salon) == [("salon_change", {"change": "topic", "value": "A new topic"})]


def test_set_the_same_topic(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, SetTopic("The triangle of meaning"))

    assert result == OrderResult(False, "The topic is already set to that.")
    assert changes(salon) == []


def test_set_mode(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, SetMode(Mode.TOWN_HALL))

    assert result == OrderResult(True, "The mode is now Town hall.")
    assert get_salon(salon.id).mode is Mode.TOWN_HALL
    assert changes(salon) == [("salon_change", {"change": "mode", "value": "town_hall"})]


def test_set_the_same_mode(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, SetMode(Mode.FREE_FLOOR))

    assert result == OrderResult(False, "The triangle of meaning is already in Free floor.")
    assert changes(salon) == []


def test_set_goal(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent())

    result, _ = apply_to(salon, SetGoal("  Agree on one example  "))

    assert result == OrderResult(True, "The goal is set.")
    assert get_salon(salon.id).goal == "Agree on one example"
    assert changes(salon) == [("salon_change", {"change": "goal", "value": "Agree on one example"})]


def test_set_the_same_goal(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), goal="Agree on one example")

    result, _ = apply_to(salon, SetGoal(" Agree on one example "))

    assert result == OrderResult(False, "The goal is already set to that.")
    assert changes(salon) == []


def test_clear_the_goal(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), goal="Agree on one example")

    result, _ = apply_to(salon, SetGoal("   "))

    assert result == OrderResult(True, "The goal is cleared.")
    assert get_salon(salon.id).goal == ""
    assert changes(salon) == [("salon_change", {"change": "goal", "value": ""})]


class PausingClient(FakeModelClient):
    """Applies Pause through the engine when the second call arrives."""

    def __init__(self) -> None:
        super().__init__()
        self.engine: SalonEngine | None = None
        self.results: list[OrderResult] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        if len(self.requests) == 1 and self.engine is not None:
            self.results.append(self.engine.apply(Pause()))
        return await super().chat(request)


async def test_a_pause_lets_calls_in_flight_land(db: SqliteDatabase) -> None:
    sally, tom = make_agent("Sally Fisher"), make_agent("Tom Berg")
    salon = make_salon(sally, tom)
    client = PausingClient()
    hub, clock = RecordingHub(), FakeClock()
    deps = EngineDeps(
        hub=hub, clock=clock, client=client, director=ScriptedDirector([[sally.id, tom.id]])
    )
    engine = SalonEngine(salon.id, deps, EngineOptions(ceiling=2))
    client.engine = engine

    await engine.run()

    assert client.results == [OrderResult(True, "The triangle of meaning paused.")]
    assert [message.text for message in Message.select()] == ["Line 1", "Line 2"]
    assert get_salon(salon.id).state is SalonState.PAUSED
    assert not [item for item in hub.published if isinstance(item, Toast)]


def test_orders_on_a_salon_without_an_engine(db: SqliteDatabase) -> None:
    salon = make_salon(make_agent(), state=SalonState.PAUSED.value)
    recorder = Recorder(salon.id, RecordingHub(), FakeClock())

    pause = apply_order(recorder, Pause(), PRESETS)
    topic = apply_order(recorder, SetTopic("A new topic"), PRESETS)

    assert pause == OrderResult(False, "The triangle of meaning is not running.")
    assert topic == OrderResult(True, "The topic is set.")
    assert get_salon(salon.id).topic == "A new topic"
