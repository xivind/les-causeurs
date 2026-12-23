"""The salons' service: creating one, running its one engine, and sending it the Chair's orders."""

import asyncio
import logging
from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field, replace

from causeurs.catalog.records import SALON_MIN_AGENTS, SalonSettings
from causeurs.catalog.values import SettingRefused, check_value
from causeurs.clock import Clock
from causeurs.engine import EngineDeps, EngineOptions, SalonEngine
from causeurs.engine.orders import (
    Close,
    Order,
    OrderResult,
    SetLength,
    SetMaxAgents,
    SetTokenCap,
    apply_order,
)
from causeurs.engine.recorder import Recorder
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentKind,
    EventKind,
    Limit,
    LineGroup,
    Mode,
    PauseReason,
    Problem,
    SalonChange,
    SalonState,
    StreamKind,
    SummaryStep,
    UsageKind,
)
from causeurs.facts.records import (
    AgentFacts,
    ChangeView,
    MessageFacts,
    MessageView,
    SalonFacts,
    SalonFigures,
    SalonStateFacts,
    SalonSummary,
    SalonView,
    Seat,
    StreamCursor,
    StreamPage,
)
from causeurs.hub import Hub
from causeurs.llm.client import ModelClient
from causeurs.rules.floor import Director
from causeurs.services import salon_stream
from causeurs.services.tuning import current_tuning
from causeurs.services.watch import Watch, watching
from causeurs.store import salon as salon_store
from causeurs.store import views
from causeurs.store.agents import built_in, find_member, members
from causeurs.store.streams import entries_of_kind
from causeurs.texts import toasts

logger = logging.getLogger(__name__)


def _last_presence(salon: SalonFacts) -> bool:
    """The Chair's presence as the agents last saw it in the current stretch."""
    for event in reversed(salon_store.events_from(salon.id, salon.stretch.start_seq)):
        if event.kind is not EventKind.SALON_CHANGE:
            continue
        change = event.data.get("change")
        if change == SalonChange.CHAIR_LEFT:
            return False
        if change == SalonChange.CHAIR_RETURNED:
            return True
    return salon.stretch.chair_present


def _pause_reason(salon_id: int) -> PauseReason | None:
    """The reason on the newest salon-state entry, or None when it has none."""
    entries = entries_of_kind(salon_id, StreamKind.SALON_STATE)
    if not entries:
        return None
    reason = entries[-1].data.get("reason")
    return None if reason is None else PauseReason(str(reason))


def _check_cast(agent_ids: Sequence[str], max_agents: int | None) -> tuple[list[int], str | None]:
    """The cast's member ids, counted once in their first order, or the refusal."""
    ids: list[int] = []
    for text in agent_ids:
        try:
            agent_id = int(text)
        except ValueError:
            return [], toasts.CAST_UNKNOWN
        if find_member(agent_id) is None:
            return [], toasts.CAST_UNKNOWN
        if agent_id not in ids:
            ids.append(agent_id)
    if len(ids) < SALON_MIN_AGENTS:
        return ids, toasts.CAST_TOO_SMALL.format(minimum=SALON_MIN_AGENTS)
    if max_agents is not None and len(ids) > max_agents:
        return ids, toasts.CAST_TOO_LARGE.format(max_agents=max_agents, count=len(ids))
    return ids, None


class SalonRefused(Exception):
    """A salon could not be created: its message is the text the user sees."""


class SalonNotFound(Exception):
    """No salon has that id."""


@dataclass(frozen=True)
class SalonResult:
    """What creating a salon did: whether it was created, the toast, the salon, and a refusal
    per field."""

    ok: bool
    message: str
    salon: SalonFacts | None = None
    errors: Mapping[str, str] = field(default_factory=dict)


class SalonService:
    """Owns at most one engine: the one salon that is running."""

    def __init__(
        self,
        hub: Hub,
        clock: Clock,
        client: ModelClient,
        director: Director,
        options: EngineOptions | None = None,
    ) -> None:
        self._hub = hub
        self._clock = clock
        self._client = client
        self._director = director
        self._options = options
        self._engine: SalonEngine | None = None
        self._task: asyncio.Task[None] | None = None
        self._running: int | None = None

    def _current_options(self) -> EngineOptions:
        """The fixed options, or the stored settings read again."""
        return (
            self._options
            if self._options is not None
            else EngineOptions.from_tuning(current_tuning())
        )

    def _salon(self, salon_id: int) -> SalonFacts:
        """The salon, or SalonNotFound when no salon has that id."""
        salon = salon_store.find_salon(salon_id)
        if salon is None:
            raise SalonNotFound(salon_id)
        return salon

    def create_salon(
        self,
        topic: str,
        mode: Mode,
        agent_ids: Sequence[int],
        goal: str = "",
        settings: SalonSettings | None = None,
    ) -> SalonFacts:
        """Store a salon, paused, with the given agents invited; a cast too large is refused."""
        chosen = settings if settings is not None else current_tuning().salon
        if len(agent_ids) > chosen.max_agents:
            raise SalonRefused(
                toasts.CAST_TOO_LARGE.format(max_agents=chosen.max_agents, count=len(agent_ids))
            )
        salon = salon_store.create_salon(topic, mode, SalonState.PAUSED, chosen, self._clock.now())
        for agent_id in agent_ids:
            salon_store.invite(salon.id, agent_id)
        if goal:
            salon_store.set_goal(salon.id, goal)
            salon_store.set_stretch(salon.id, replace(salon.stretch, goal=goal))
        return salon_store.get_salon(salon.id)

    def add(self, fields: Mapping[str, str], agent_ids: Sequence[str]) -> SalonResult:
        """Create a salon, paused, from the new-salon form; a refused field stores nothing."""
        errors: dict[str, str] = {}
        mode: Mode | None = None
        try:
            mode = Mode(fields.get("mode", ""))
        except ValueError:
            errors["mode"] = toasts.MODE_MISSING
        checked: dict[str, int] = {}
        defaults = current_tuning().salon
        for key, name in (("salon.max_agents", "max_agents"), ("salon.token_cap", "token_cap")):
            try:
                checked[name] = int(check_value(key, fields.get(name, "")))
            except SettingRefused as refused:
                errors[name] = str(refused)
        for key, name in (
            ("salon.conversation_max_tokens", "conversation_max_tokens"),
            ("salon.summary_max_tokens", "summary_max_tokens"),
        ):
            text = fields.get(name)
            if text is None:
                checked[name] = int(getattr(defaults, name))
                continue
            try:
                checked[name] = int(check_value(key, text))
            except SettingRefused as refused:
                errors[name] = str(refused)
        max_agents = checked.get("max_agents")
        token_cap = checked.get("token_cap")
        conversation_max_tokens = checked.get("conversation_max_tokens")
        summary_max_tokens = checked.get("summary_max_tokens")
        ids, cast_error = _check_cast(agent_ids, max_agents)
        if cast_error is not None:
            errors["cast"] = cast_error
        if (
            mode is None
            or token_cap is None
            or max_agents is None
            or conversation_max_tokens is None
            or summary_max_tokens is None
            or errors
        ):
            return SalonResult(False, toasts.SALON_NOT_CREATED, None, errors)
        salon = self.create_salon(
            fields.get("topic", "").strip(),
            mode,
            ids,
            fields.get("goal", "").strip(),
            SalonSettings(token_cap, max_agents, conversation_max_tokens, summary_max_tokens),
        )
        label = toasts.salon_label(salon)
        logger.info("Salon created: %s", label)
        return SalonResult(True, toasts.SALON_CREATED.format(label=label), salon)

    def summary(self, salon_id: int) -> SalonSummary:
        """The salon as the overview shows it; SalonNotFound when no salon has the id."""
        return self._summary_of(self._salon(salon_id))

    def view(self, salon_id: int) -> SalonView:
        """Everything the salon page shows; SalonNotFound when no salon has the id."""
        summary = self.summary(salon_id)
        preset = self._current_options().presets[summary.salon.mode]
        return SalonView(
            summary=summary,
            last_event=views.last_event(salon_id),
            conversation=tuple(views.conversation(salon_id)),
            seats=self.seats(salon_id),
            pause_reason=_pause_reason(salon_id),
            gives_floor=preset.floor_rule != "score",
        )

    def seats(self, salon_id: int) -> tuple[Seat, ...]:
        """The Side bar's agents, without reading the conversation."""
        tokens = views.tokens_by_agent(salon_id)
        empty = dict.fromkeys(UsageKind, 0)
        return tuple(
            Seat(member=member, tokens=tokens.get(member.agent.id, empty))
            for member in salon_store.cast(salon_id)
        )

    def entry(self, salon_id: int, event_seq: int) -> MessageView | ChangeView | None:
        """What one salon event shows in the conversation, as it is now."""
        return views.entry(salon_id, event_seq)

    def watch(self, salon_id: int, after: int) -> AbstractContextManager[Watch]:
        """Follow the salon: the events after that number, then everything as it happens."""
        self._salon(salon_id)
        return watching(self._hub, self._clock, salon_id, after)

    def overview(self) -> list[SalonSummary]:
        """The salons the overview shows, newest activity first."""
        salons = [
            salon for salon in salon_store.all_salons() if salon.state is not SalonState.ARCHIVED
        ]
        return self._summaries(salons)

    def archived(self) -> list[SalonSummary]:
        """The archived salons, newest activity first."""
        salons = [salon for salon in salon_store.all_salons() if salon.state is SalonState.ARCHIVED]
        return self._summaries(salons)

    def close(self, salon_id: int) -> OrderResult:
        """Close the salon, as the Chair asks."""
        salon = self._salon(salon_id)
        result = self.send(salon_id, Close())
        if result.ok:
            logger.info("Salon closed: %s", toasts.salon_label(salon))
        return result

    def archive(self, salon_id: int) -> OrderResult:
        """File a closed salon away."""
        salon = self._salon(salon_id)
        label = toasts.salon_label(salon)
        if salon.state is SalonState.ARCHIVED:
            return OrderResult(False, toasts.ALREADY_ARCHIVED.format(label=label))
        if salon.state is not SalonState.CLOSED:
            return OrderResult(False, toasts.ARCHIVE_NOT_CLOSED.format(label=label))
        if self._running == salon_id:
            return OrderResult(False, toasts.STILL_FINISHING.format(label=label))
        salon_store.set_state(salon_id, SalonState.ARCHIVED)
        logger.info("Salon archived: %s", label)
        return OrderResult(True, toasts.ARCHIVED.format(label=label))

    def restore(self, salon_id: int) -> OrderResult:
        """Make an archived salon closed again."""
        salon = self._salon(salon_id)
        label = toasts.salon_label(salon)
        if salon.state is not SalonState.ARCHIVED:
            return OrderResult(False, toasts.NOT_ARCHIVED.format(label=label))
        salon_store.set_state(salon_id, SalonState.CLOSED)
        logger.info("Salon restored: %s", label)
        return OrderResult(True, toasts.RESTORED.format(label=label))

    def delete(self, salon_id: int) -> OrderResult:
        """Delete a salon that is not running and whose engine is not finishing."""
        salon = self._salon(salon_id)
        label = toasts.salon_label(salon)
        if salon.state in RUNNING_STATES:
            return OrderResult(False, toasts.ALREADY_RUNNING.format(other=label))
        if self._running == salon_id:
            return OrderResult(False, toasts.STILL_FINISHING.format(label=label))
        salon_store.delete_salon(salon_id)
        logger.info("Salon deleted: %s", label)
        return OrderResult(True, toasts.SALON_DELETED.format(label=label))

    def _summary_of(self, salon: SalonFacts) -> SalonSummary:
        return SalonSummary(
            salon=salon,
            cast=tuple(member.agent for member in salon_store.cast(salon.id)),
            tokens=salon_store.salon_tokens(salon.id),
            last_activity=salon_store.last_activity(salon.id),
            closed_at=salon_stream.salon_states(salon.id).closed_at,
        )

    def _summaries(self, salons: Sequence[SalonFacts]) -> list[SalonSummary]:
        summaries = [self._summary_of(salon) for salon in salons]
        return sorted(
            summaries, key=lambda summary: (summary.last_activity, summary.salon.id), reverse=True
        )

    async def start(
        self, salon_id: int, attended: bool = True, max_beats: int | None = None
    ) -> OrderResult:
        """Store the salon running and start its engine, unless another salon runs."""
        salon = self._salon(salon_id)
        if self._running is not None:
            running = salon_store.get_salon(self._running)
            if running.state not in RUNNING_STATES:
                return OrderResult(
                    False, toasts.STILL_FINISHING.format(label=toasts.salon_label(running))
                )
            other = toasts.salon_label(running)
            return OrderResult(False, toasts.ALREADY_RUNNING.format(other=other))
        label = toasts.salon_label(salon)
        if salon.state is SalonState.CLOSED:
            return OrderResult(False, toasts.SALON_CLOSED.format(label=label))
        if salon.state is SalonState.ARCHIVED:
            return OrderResult(False, toasts.READ_ONLY.format(label=label))
        state = SalonState.RUNNING if attended else SalonState.RUNNING_UNATTENDED
        recorder = Recorder(salon_id, self._hub, self._clock)
        recorder.set_salon_state(state)
        if salon.beat > 0 and _last_presence(salon) != attended:
            change = SalonChange.CHAIR_RETURNED if attended else SalonChange.CHAIR_LEFT
            recorder.salon_change(change, "")
        engine = SalonEngine(salon_id, self._deps(), self._current_options())
        engine.refresh_stretch()
        self._engine = engine
        self._running = salon_id
        self._task = asyncio.create_task(self._run(engine, label, max_beats))
        if salon.beat == 0 and not built_in(AgentKind.RAPPORTEUR).model:
            return OrderResult(
                True, toasts.SALON_RUNNING_NO_SUMMARY.format(label=label), warning=True
            )
        return OrderResult(True, toasts.SALON_RUNNING.format(label=label))

    def send(self, salon_id: int, order: Order) -> OrderResult:
        """Send the Chair's order to the engine if it runs that salon, else to the store; an
        archived salon refuses every order."""
        salon = self._salon(salon_id)
        if salon.state is SalonState.ARCHIVED:
            return OrderResult(False, toasts.READ_ONLY.format(label=toasts.salon_label(salon)))
        if self._running == salon_id and self._engine is not None:
            return self._engine.apply(order)
        recorder = Recorder(salon_id, self._hub, self._clock)
        return apply_order(recorder, order, self._current_options().presets)

    def invitable(self, salon_id: int) -> list[AgentFacts]:
        """The agents not yet in the salon, by name: whom the Chair may invite."""
        self._salon(salon_id)
        present = {member.agent.id for member in salon_store.cast(salon_id)}
        return [agent for agent in members() if agent.id not in present]

    def set_token_cap(self, salon_id: int, text: str) -> OrderResult:
        """Change the salon's token cap to what the Chair typed."""
        self._salon(salon_id)
        try:
            token_cap = int(check_value("salon.token_cap", text))
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        return self.send(salon_id, SetTokenCap(token_cap))

    def set_max_agents(self, salon_id: int, text: str) -> OrderResult:
        """Change the salon's agent limit to what the Chair typed."""
        self._salon(salon_id)
        try:
            max_agents = int(check_value("salon.max_agents", text))
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        return self.send(salon_id, SetMaxAgents(max_agents))

    def set_conversation_length(self, salon_id: int, text: str) -> OrderResult:
        """Change how much conversation the salon keeps word for word to what the Chair typed."""
        self._salon(salon_id)
        try:
            tokens = int(check_value("salon.conversation_max_tokens", text))
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        return self.send(salon_id, SetLength(Limit.CONVERSATION_LENGTH, tokens))

    def set_summary_length(self, salon_id: int, text: str) -> OrderResult:
        """Change how long the salon's summary may be to what the Chair typed."""
        self._salon(salon_id)
        try:
            tokens = int(check_value("salon.summary_max_tokens", text))
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        return self.send(salon_id, SetLength(Limit.SUMMARY_LENGTH, tokens))

    def retune(self) -> None:
        """Give the running engine the stored settings, unless its options are fixed."""
        if self._options is None and self._engine is not None:
            self._engine.use_options(EngineOptions.from_tuning(current_tuning()))

    async def wait(self) -> None:
        """Wait until the running engine, if any, has ended."""
        task = self._task
        if task is not None:
            await task

    def pause_running_salons(self) -> list[int]:
        """Pause every stored salon left running, as start-up must; returns their ids."""
        salon_ids = salon_store.salon_ids_in_states(RUNNING_STATES)
        for salon_id in salon_ids:
            Recorder(salon_id, self._hub, self._clock).set_salon_state(
                SalonState.PAUSED, PauseReason.RESTART
            )
            logger.info(
                "Salon paused at start-up: %s",
                toasts.salon_label(salon_store.get_salon(salon_id)),
            )
        for salon in salon_store.all_salons():
            Recorder(salon.id, self._hub, self._clock).settle()
        return salon_ids

    def messages(self, salon_id: int) -> list[MessageFacts]:
        return salon_store.messages(salon_id)

    def states(self, salon_id: int) -> list[SalonStateFacts]:
        return salon_store.states(salon_id)

    def remarks(self, salon_id: int) -> list[Problem | None]:
        """What each remark was about, in order; None for the midpoint."""
        return [
            Problem(entry.data["problem"]) if entry.data["problem"] is not None else None
            for entry in entries_of_kind(salon_id, StreamKind.REMARK)
        ]

    def salon_tokens(self, salon_id: int) -> int:
        return salon_store.salon_tokens(salon_id)

    def agent_tokens(self, salon_id: int, agent_id: int) -> int:
        return salon_store.agent_tokens(salon_id, agent_id)

    def agent_tokens_by_kind(self, salon_id: int, agent_id: int) -> dict[UsageKind, int]:
        """The agent's tokens in the salon, split between speaking and listening."""
        return salon_store.agent_tokens_by_kind(salon_id, agent_id)

    def figures(self, salon_id: int) -> SalonFigures:
        """The dashboard's figures; SalonNotFound when no salon has the id."""
        salon = self._salon(salon_id)
        options = self._current_options()
        state = salon_store.last_state(salon_id)
        disagreement = None
        if state is not None and state.taking_sides >= options.arc.sides_min:
            disagreement = state.disagreement
        return SalonFigures(
            phase=None if state is None else state.phase,
            heat=None if state is None else state.heat,
            disagreement=disagreement,
            stage=salon_store.last_reported_stage(salon_id),
            ceiling=options.presets[salon.mode].arc.glasl_ceiling,
            messages=salon_store.message_count(salon_id),
            usage=salon_store.usage_totals(salon_id),
            token_cap=salon.token_cap,
        )

    def summarizing(self, salon_id: int) -> bool:
        """Whether the Rapporteur is writing the running summary now."""
        self._salon(salon_id)
        summaries = entries_of_kind(salon_id, StreamKind.SUMMARY)
        return bool(summaries) and summaries[-1].data.get("step") == SummaryStep.BEGAN.value

    def stream(
        self,
        salon_id: int,
        groups: Collection[LineGroup],
        before: StreamCursor | None = None,
    ) -> StreamPage:
        """The Salon stream's newest lines, or the ones older than a line shown; SalonNotFound when no salon has the id."""  # noqa: E501  # the plan's exact docstring
        self._salon(salon_id)
        return salon_stream.stream_page(salon_id, groups, before, older=True)

    def stream_since(
        self, salon_id: int, groups: Collection[LineGroup], after: StreamCursor
    ) -> StreamPage:
        """The lines newer than the newest one shown; when more is True the page should start over."""  # noqa: E501  # the plan's exact docstring
        self._salon(salon_id)
        return salon_stream.stream_page(salon_id, groups, after, older=False)

    def _deps(self) -> EngineDeps:
        return EngineDeps(self._hub, self._clock, self._client, self._director)

    async def _run(self, engine: SalonEngine, label: str, max_beats: int | None) -> None:
        """Run the engine; an error pauses the salon and tells the user."""
        try:
            await engine.run(max_beats)
        except Exception:
            logger.exception("Engine stopped by an error in %s", label)
            if salon_store.get_salon(engine.salon_id).state in RUNNING_STATES:
                recorder = Recorder(engine.salon_id, self._hub, self._clock)
                recorder.set_salon_state(SalonState.PAUSED, PauseReason.ERROR)
                recorder.toast("error", toasts.ENGINE_FAILED.format(label=label))
        else:
            salon = salon_store.get_salon(engine.salon_id)
            if salon.state in RUNNING_STATES:
                Recorder(engine.salon_id, self._hub, self._clock).set_salon_state(
                    SalonState.PAUSED, PauseReason.BEATS_DONE
                )
                logger.info("Salon paused after its last beat: %s", label)
        finally:
            self._engine = None
            self._running = None
            self._task = None
            Recorder(engine.salon_id, self._hub, self._clock).settle()
