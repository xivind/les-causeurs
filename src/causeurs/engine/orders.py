"""The Chair's orders: one implementation, used by the engine and when no engine runs."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from causeurs.actions.reactions import is_emoji
from causeurs.catalog.records import SALON_MIN_AGENTS
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentState,
    Limit,
    Mode,
    PauseReason,
    SalonChange,
    SalonState,
)
from causeurs.facts.records import START_ENGAGEMENT, CastMember, SalonFacts
from causeurs.modes.preset import ModePreset
from causeurs.prompts.builder import introduced
from causeurs.rules.mentions import find_mentions
from causeurs.store import salon as salon_store
from causeurs.store.agents import find_member
from causeurs.texts import toasts
from causeurs.texts.prompt import MODE_NAMES


@dataclass(frozen=True)
class Pause:
    """Stop the salon: no new call starts."""


@dataclass(frozen=True)
class Close:
    """Close the salon for good."""


@dataclass(frozen=True)
class Leave:
    """The Chair steps out; the salon carries on unattended."""


@dataclass(frozen=True)
class Return:
    """The Chair comes back."""


@dataclass(frozen=True)
class GiveFloor:
    agent_id: int


@dataclass(frozen=True)
class Invite:
    agent_id: int


@dataclass(frozen=True)
class Snooze:
    """Bench an agent in this salon."""

    agent_id: int


@dataclass(frozen=True)
class Wake:
    """Bring a snoozed agent back."""

    agent_id: int


@dataclass(frozen=True)
class Post:
    text: str
    quote_seq: int | None = None


@dataclass(frozen=True)
class SetTopic:
    topic: str


@dataclass(frozen=True)
class SetMode:
    mode: Mode


@dataclass(frozen=True)
class SetGoal:
    goal: str


@dataclass(frozen=True)
class SetTokenCap:
    token_cap: int


@dataclass(frozen=True)
class SetMaxAgents:
    max_agents: int


@dataclass(frozen=True)
class SetLength:
    """How long the salon's conversation or summary may get, in tokens."""

    limit: Literal[Limit.CONVERSATION_LENGTH, Limit.SUMMARY_LENGTH]
    tokens: int


@dataclass(frozen=True)
class React:
    message_seq: int
    emoji: str


Order = (
    Pause
    | Close
    | Leave
    | Return
    | GiveFloor
    | Invite
    | Snooze
    | Wake
    | Post
    | SetTopic
    | SetMode
    | SetGoal
    | SetTokenCap
    | SetMaxAgents
    | SetLength
    | React
)


@dataclass(frozen=True)
class OrderResult:
    """Whether the order took effect, the words the Chair sees either way, and whether an
    order that took effect deserves a warning."""

    ok: bool
    text: str
    warning: bool = False


def apply_order(
    recorder: Recorder, order: Order, presets: Mapping[Mode, ModePreset]
) -> OrderResult:
    """Apply one order and say what happened."""
    salon = salon_store.get_salon(recorder.salon_id)
    label = toasts.salon_label(salon)
    if isinstance(order, (Pause, Close, Leave, Return)):
        return _salon_move(recorder, salon, label, order)
    if salon.state == SalonState.CLOSED:
        return OrderResult(False, toasts.SALON_CLOSED.format(label=label))
    if isinstance(order, (Post, React)) and salon.state not in RUNNING_STATES:
        return OrderResult(False, toasts.NOBODY_HEARS.format(label=label))
    return _chair_move(recorder, salon, label, presets, order)


def _salon_move(
    recorder: Recorder, salon: SalonFacts, label: str, order: Pause | Close | Leave | Return
) -> OrderResult:
    match order:
        case Pause():
            return _pause(recorder, salon, label)
        case Close():
            return _close(recorder, salon, label)
        case Leave():
            return _leave(recorder, salon, label)
        case Return():
            return _return(recorder, salon, label)
    raise AssertionError("unknown order")


def _chair_move(
    recorder: Recorder,
    salon: SalonFacts,
    label: str,
    presets: Mapping[Mode, ModePreset],
    order: GiveFloor
    | Invite
    | Snooze
    | Wake
    | Post
    | SetTopic
    | SetMode
    | SetGoal
    | SetTokenCap
    | SetMaxAgents
    | SetLength
    | React,
) -> OrderResult:
    if isinstance(order, (SetTopic, SetMode, SetGoal, SetTokenCap, SetMaxAgents, SetLength)):
        return _setting_move(recorder, salon, label, order)
    if isinstance(order, (Invite, Snooze, Wake)):
        return _cast_move(recorder, salon, label, order)
    match order:
        case GiveFloor():
            return _give_floor(recorder, salon, order)
        case Post():
            return _post(recorder, salon, presets, order)
        case React():
            return _react(recorder, order)
    raise AssertionError("unknown order")


def _cast_move(
    recorder: Recorder, salon: SalonFacts, label: str, order: Invite | Snooze | Wake
) -> OrderResult:
    match order:
        case Invite():
            return _invite(recorder, salon, label, order)
        case Snooze():
            return _snooze(recorder, salon, label, order)
        case Wake():
            return _wake(recorder, salon, label, order)
    raise AssertionError("unknown order")


def _setting_move(
    recorder: Recorder,
    salon: SalonFacts,
    label: str,
    order: SetTopic | SetMode | SetGoal | SetTokenCap | SetMaxAgents | SetLength,
) -> OrderResult:
    match order:
        case SetTopic():
            return _set_topic(recorder, salon, order.topic)
        case SetMode():
            return _set_mode(recorder, salon, label, order.mode)
        case SetGoal():
            return _set_goal(recorder, salon, order.goal)
        case SetTokenCap():
            return _set_token_cap(recorder, salon, order.token_cap)
        case SetMaxAgents():
            return _set_max_agents(recorder, salon, order.max_agents)
        case SetLength():
            return _set_length(recorder, salon, label, order)
    raise AssertionError("unknown order")


def _pause(recorder: Recorder, salon: SalonFacts, label: str) -> OrderResult:
    if salon.state not in RUNNING_STATES:
        return OrderResult(False, toasts.NOT_RUNNING.format(label=label))
    recorder.set_salon_state(SalonState.PAUSED, PauseReason.CHAIR)
    return OrderResult(True, toasts.PAUSED.format(label=label))


def _close(recorder: Recorder, salon: SalonFacts, label: str) -> OrderResult:
    if salon.state == SalonState.CLOSED:
        return OrderResult(False, toasts.ALREADY_CLOSED.format(label=label))
    recorder.set_salon_state(SalonState.CLOSED)
    return OrderResult(True, toasts.CLOSED.format(label=label))


def _leave(recorder: Recorder, salon: SalonFacts, label: str) -> OrderResult:
    if salon.state != SalonState.RUNNING:
        return OrderResult(False, toasts.NOT_IN.format(label=label))
    recorder.set_salon_state(SalonState.RUNNING_UNATTENDED)
    recorder.salon_change(SalonChange.CHAIR_LEFT, "")
    return OrderResult(True, toasts.LEFT.format(label=label))


def _return(recorder: Recorder, salon: SalonFacts, label: str) -> OrderResult:
    if salon.state != SalonState.RUNNING_UNATTENDED:
        return OrderResult(False, toasts.NOT_UNATTENDED.format(label=label))
    recorder.set_salon_state(SalonState.RUNNING)
    recorder.salon_change(SalonChange.CHAIR_RETURNED, "")
    return OrderResult(True, toasts.RETURNED.format(label=label))


def _member(salon_id: int, agent_id: int) -> CastMember | None:
    return next(
        (member for member in salon_store.cast(salon_id) if member.agent.id == agent_id), None
    )


def _refresh_dozing(recorder: Recorder, member: CastMember) -> None:
    """A dozing agent wakes refreshed; a spent one stays spent."""
    if member.state == AgentState.DOZING:
        salon_store.set_engagement(recorder.salon_id, member.agent.id, START_ENGAGEMENT, 0)
        recorder.set_agent_state(member.agent, AgentState.LISTENING)


def _cast_full(salon: SalonFacts, label: str) -> str:
    return toasts.CAST_FULL.format(label=label, max_agents=salon.max_agents)


def _invite(recorder: Recorder, salon: SalonFacts, label: str, order: Invite) -> OrderResult:
    agent = find_member(order.agent_id)
    if agent is None:
        return OrderResult(False, toasts.AGENT_GONE)
    if _member(recorder.salon_id, agent.id) is not None:
        return OrderResult(False, toasts.ALREADY_INVITED.format(name=agent.name, label=label))
    if _awake(recorder.salon_id) >= salon.max_agents:
        return OrderResult(False, _cast_full(salon, label))
    recorder.invite(agent)
    _announce(recorder, salon, SalonChange.INVITED, introduced(agent))
    return OrderResult(True, toasts.INVITED.format(name=agent.name))


def _snooze(recorder: Recorder, salon: SalonFacts, label: str, order: Snooze) -> OrderResult:
    member = _member(recorder.salon_id, order.agent_id)
    if member is None:
        return OrderResult(False, toasts.NOT_IN_THIS_SALON)
    if member.snoozed:
        return OrderResult(False, toasts.ALREADY_SNOOZED.format(name=member.agent.name))
    recorder.set_hand(member.agent, raised=False)
    if salon.floor_agent_id == member.agent.id:
        recorder.set_floor(None)
    recorder.set_snoozed(member.agent, True)
    _announce(recorder, salon, SalonChange.SNOOZED, member.agent.name)
    if _awake(recorder.salon_id) < SALON_MIN_AGENTS:
        return OrderResult(
            True,
            toasts.SNOOZED_FEW.format(
                name=member.agent.name, label=label, minimum=SALON_MIN_AGENTS
            ),
            warning=True,
        )
    return OrderResult(True, toasts.SNOOZED.format(name=member.agent.name))


def _wake(recorder: Recorder, salon: SalonFacts, label: str, order: Wake) -> OrderResult:
    member = _member(recorder.salon_id, order.agent_id)
    if member is None:
        return OrderResult(False, toasts.NOT_IN_THIS_SALON)
    if not member.snoozed:
        return OrderResult(False, toasts.NOT_SNOOZED.format(name=member.agent.name))
    if _awake(recorder.salon_id) >= salon.max_agents:
        return OrderResult(False, _cast_full(salon, label))
    last_seq = salon_store.last_seq(recorder.salon_id)
    salon_store.set_heard(recorder.salon_id, member.agent.id, last_seq)
    salon_store.set_turn(recorder.salon_id, member.agent.id, last_seq)
    _refresh_dozing(recorder, member)
    recorder.set_snoozed(member.agent, False)
    _announce(recorder, salon, SalonChange.WOKEN, member.agent.name)
    return OrderResult(True, toasts.WOKEN.format(name=member.agent.name))


def _give_floor(recorder: Recorder, salon: SalonFacts, order: GiveFloor) -> OrderResult:
    member = _member(recorder.salon_id, order.agent_id)
    if member is None or member.snoozed:
        return OrderResult(False, toasts.NOT_IN_THIS_SALON)
    if salon_store.agent_tokens(recorder.salon_id, member.agent.id) >= member.agent.token_cap:
        return OrderResult(False, toasts.FLOOR_SPENT.format(name=member.agent.name))
    _refresh_dozing(recorder, member)
    if member.state == AgentState.SPENT:
        recorder.set_agent_state(member.agent, AgentState.LISTENING)
    recorder.set_floor(order.agent_id)
    return OrderResult(True, toasts.FLOOR_GIVEN.format(name=member.agent.name))


def _post(
    recorder: Recorder,
    salon: SalonFacts,
    presets: Mapping[Mode, ModePreset],
    order: Post,
) -> OrderResult:
    text = order.text.strip()
    if not text:
        return OrderResult(False, toasts.WRITE_FIRST)
    quoted = (
        salon_store.find_message(recorder.salon_id, order.quote_seq)
        if order.quote_seq is not None
        else None
    )
    cast = tuple(
        member.agent for member in salon_store.cast(recorder.salon_id) if not member.snoozed
    )
    named = {agent_id for span in find_mentions(text, cast) for agent_id in span.agent_ids}
    found = [agent for agent in cast if agent.id in named]
    recorder.post_message(
        None,
        text,
        quote_seq=quoted.seq if quoted is not None else None,
        mention_ids=[agent.id for agent in found],
        beat=salon.beat,
    )
    if presets[salon.mode].mention_raises_hand:
        for agent in found:
            recorder.set_hand(agent, raised=True)
    return OrderResult(True, toasts.POSTED)


def _announce(recorder: Recorder, salon: SalonFacts, change: SalonChange, value: str) -> None:
    """Tell the agents of a change; before the salon has started there is nobody to tell."""
    if (
        salon.state in RUNNING_STATES
        or salon.beat > 0
        or salon_store.last_seq(recorder.salon_id) > 0
    ):
        recorder.salon_change(change, value)


def _set_topic(recorder: Recorder, salon: SalonFacts, topic: str) -> OrderResult:
    topic = topic.strip()
    if topic == salon.topic:
        return OrderResult(False, toasts.TOPIC_SAME)
    salon_store.set_topic(recorder.salon_id, topic)
    recorder.settings_changed()
    _announce(recorder, salon, SalonChange.TOPIC, topic)
    if not topic:
        return OrderResult(True, toasts.TOPIC_CLEARED_RESULT)
    return OrderResult(True, toasts.TOPIC_SET)


def _set_mode(recorder: Recorder, salon: SalonFacts, label: str, mode: Mode) -> OrderResult:
    if mode == salon.mode:
        return OrderResult(False, toasts.MODE_SAME.format(label=label, mode=MODE_NAMES[mode]))
    salon_store.set_mode(recorder.salon_id, mode)
    recorder.settings_changed()
    _announce(recorder, salon, SalonChange.MODE, mode.value)
    return OrderResult(True, toasts.MODE_SET.format(mode=MODE_NAMES[mode]))


def _set_goal(recorder: Recorder, salon: SalonFacts, goal: str) -> OrderResult:
    goal = goal.strip()
    if goal == salon.goal:
        return OrderResult(False, toasts.GOAL_SAME)
    salon_store.set_goal(recorder.salon_id, goal)
    recorder.settings_changed()
    _announce(recorder, salon, SalonChange.GOAL, goal)
    if not goal:
        return OrderResult(True, toasts.GOAL_CLEARED_RESULT)
    return OrderResult(True, toasts.GOAL_SET)


def _awake(salon_id: int) -> int:
    """How many of the cast are not snoozed: what the salon's agent limit counts."""
    return sum(1 for member in salon_store.cast(salon_id) if not member.snoozed)


def _set_token_cap(recorder: Recorder, salon: SalonFacts, token_cap: int) -> OrderResult:
    label = toasts.salon_label(salon)
    if token_cap == salon.token_cap:
        return OrderResult(False, toasts.TOKEN_CAP_SAME.format(label=label))
    spent = salon_store.salon_tokens(recorder.salon_id)
    if token_cap <= spent:
        return OrderResult(False, toasts.TOKEN_CAP_SPENT.format(label=label, tokens=f"{spent:,}"))
    salon_store.set_token_cap(recorder.salon_id, token_cap)
    recorder.limit_changed(Limit.TOKEN_CAP, salon.token_cap, token_cap)
    return OrderResult(True, toasts.TOKEN_CAP_SET.format(label=label, cap=f"{token_cap:,}"))


def _set_max_agents(recorder: Recorder, salon: SalonFacts, max_agents: int) -> OrderResult:
    label = toasts.salon_label(salon)
    if max_agents == salon.max_agents:
        return OrderResult(False, toasts.MAX_AGENTS_SAME.format(label=label))
    count = _awake(recorder.salon_id)
    if max_agents < count:
        return OrderResult(False, toasts.MAX_AGENTS_FEWER.format(label=label, count=count))
    salon_store.set_max_agents(recorder.salon_id, max_agents)
    recorder.limit_changed(Limit.MAX_AGENTS, salon.max_agents, max_agents)
    return OrderResult(True, toasts.MAX_AGENTS_SET.format(label=label, max_agents=max_agents))


def _set_length(recorder: Recorder, salon: SalonFacts, label: str, order: SetLength) -> OrderResult:
    if order.limit is Limit.CONVERSATION_LENGTH:
        before = salon.conversation_max_tokens
        if order.tokens == before:
            return OrderResult(False, toasts.CONVERSATION_LENGTH_SAME.format(label=label))
        salon_store.set_conversation_max_tokens(recorder.salon_id, order.tokens)
        recorder.limit_changed(Limit.CONVERSATION_LENGTH, before, order.tokens)
        return OrderResult(
            True,
            toasts.CONVERSATION_LENGTH_SET.format(label=label, tokens=f"{order.tokens:,}"),
        )
    before = salon.summary_max_tokens
    if order.tokens == before:
        return OrderResult(False, toasts.SUMMARY_LENGTH_SAME.format(label=label))
    salon_store.set_summary_max_tokens(recorder.salon_id, order.tokens)
    recorder.limit_changed(Limit.SUMMARY_LENGTH, before, order.tokens)
    return OrderResult(
        True, toasts.SUMMARY_LENGTH_SET.format(label=label, tokens=f"{order.tokens:,}")
    )


def _react(recorder: Recorder, order: React) -> OrderResult:
    emoji = order.emoji.strip()
    if salon_store.find_message(recorder.salon_id, order.message_seq) is None:
        return OrderResult(False, toasts.MESSAGE_UNKNOWN)
    if not is_emoji(emoji):
        return OrderResult(False, toasts.NOT_AN_EMOJI)
    if not recorder.add_reaction(order.message_seq, None, emoji):
        return OrderResult(False, toasts.ALREADY_REACTED.format(emoji=emoji))
    return OrderResult(True, toasts.REACTED)
