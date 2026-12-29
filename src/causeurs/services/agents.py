"""The agents' service: the list, the builder, the log and the built-in agents."""

import logging
import random
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from causeurs.catalog.blueprint import (
    apply_fields,
    blueprint_changes,
    blueprint_of,
    least_used_hue,
)
from causeurs.catalog.records import AgentTech
from causeurs.catalog.values import SettingRefused, check_value, format_value
from causeurs.clock import Clock
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentKind,
    ChangeAuthor,
    ReasoningEffort,
    SalonState,
)
from causeurs.facts.records import (
    NOTE_FIELDS,
    AgentFacts,
    AgentProfile,
    AgentSummary,
    Blueprint,
    FieldChange,
    LogPage,
    SalonFacts,
    SelfChange,
    Stamp,
)
from causeurs.llm.client import ModelCallError, ModelClient
from causeurs.names import generate_name
from causeurs.rules.evolution import (
    OWN_FIELDS,
    value_of,
    yours,
)
from causeurs.rules.evolution import (
    self_changes as agent_self_changes,
)
from causeurs.services.salons import SalonService
from causeurs.services.tuning import current_tuning
from causeurs.store import agents as agent_store
from causeurs.store import evolution as evolution_store
from causeurs.store import salon as salon_store
from causeurs.texts import toasts
from causeurs.texts.agents import EFFORT_LABELS, FIELD_LABELS

logger = logging.getLogger(__name__)

OPEN_STATES = (*RUNNING_STATES, SalonState.PAUSED)
LOG_PAGE = 50
MEMORY_FIELDS = ("memory", *NOTE_FIELDS)


def _overtaken(
    current: AgentFacts, fields: Mapping[str, str], seen: Mapping[str, str]
) -> dict[str, str]:
    """The fields an agent may change that hold neither what the user saw nor what they sent,
    with what they hold now. White space is no difference: a page and a form write it their way."""
    newer = {}
    for name in (*OWN_FIELDS, *NOTE_FIELDS):
        if name in fields and name in seen:
            now = str(value_of(current, name))
            if now.split() not in (seen[name].split(), fields[name].split()):
                newer[name] = now
    return newer


def _cleared_notes(agent: AgentFacts, hard: bool) -> list[FieldChange]:
    """The notes a reset removes: stored knowledge always, stored memories too when hard."""
    fields = NOTE_FIELDS if hard else NOTE_FIELDS[1:]
    return [
        FieldChange(field, str(getattr(agent, field)), "")
        for field in fields
        if str(getattr(agent, field))
    ]


class AgentNotFound(Exception):
    """No member has that id."""


@dataclass(frozen=True)
class AgentResult:
    """What saving an agent did: whether it was saved, the toast, the agent, a refusal per
    field, what a field holds now when it changed first, and which of those the agent changed."""

    ok: bool
    message: str
    agent: AgentFacts | None = None
    errors: Mapping[str, str] = field(default_factory=dict)
    newer: Mapping[str, str] = field(default_factory=dict)
    by_agent: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ModelChoices:
    """The models the endpoint offers, or why there are none."""

    models: tuple[str, ...]
    problem: str


class AgentService:
    """The agents' service: the list, the builder, the log and the built-in agents."""

    def __init__(
        self, clock: Clock, client: ModelClient, rng: random.Random, salons: SalonService
    ) -> None:
        self._clock = clock
        self._client = client
        self._rng = rng
        self._salons = salons

    def create(
        self,
        name: str,
        model: str,
        profile: AgentProfile | None = None,
        token_cap: int | None = None,
    ) -> AgentFacts:
        """Store a new member with the given profile, the stored defaults and cap."""
        tech: AgentTech = current_tuning().agent
        if token_cap is not None:
            tech = replace(tech, token_cap=token_cap)
        blueprint = Blueprint(
            name=name,
            hue=least_used_hue(agent_store.member_hue_counts()),
            profile=profile if profile is not None else AgentProfile(),
            model=model,
            temperature=tech.temperature,
            max_tokens=tech.max_tokens,
            reasoning_effort=tech.reasoning_effort,
            token_cap=tech.token_cap,
            takes_notes=tech.takes_notes,
            changes_itself=tech.changes_itself,
        )
        return evolution_store.add_agent(blueprint, self._stamp(None))

    def members(self) -> list[AgentSummary]:
        """Every member, with the number of salons it is in."""
        counts = salon_store.invitation_counts()
        return [
            AgentSummary(agent=agent, salons=counts.get(agent.id, 0))
            for agent in agent_store.members()
        ]

    def member(self, agent_id: int) -> AgentFacts | None:
        """The member with that id, or None for no agent and for a built-in."""
        return agent_store.find_member(agent_id)

    def draft(self) -> Blueprint:
        """A new agent's blueprint before the user changes it."""
        tech: AgentTech = current_tuning().agent
        return Blueprint(
            name=generate_name(self._rng, avoid=[agent.name for agent in agent_store.members()]),
            hue=least_used_hue(agent_store.member_hue_counts()),
            profile=AgentProfile(),
            model=tech.model,
            temperature=tech.temperature,
            max_tokens=tech.max_tokens,
            reasoning_effort=tech.reasoning_effort,
            token_cap=tech.token_cap,
            takes_notes=tech.takes_notes,
            changes_itself=tech.changes_itself,
        )

    def add(self, fields: Mapping[str, str]) -> AgentResult:
        """Store a new member from the builder's fields, unless a field is refused."""
        blueprint, errors = apply_fields(self.draft(), fields)
        self._refuse_a_taken_name(fields, errors)
        if errors:
            return AgentResult(False, toasts.AGENT_NOT_SAVED, None, errors)
        facts = evolution_store.add_agent(blueprint, self._stamp(None))
        logger.info("Agent created: %s", facts.name)
        return AgentResult(True, toasts.AGENT_CREATED.format(name=facts.name), facts)

    def save(
        self,
        agent_id: int,
        fields: Mapping[str, str],
        salon_id: int | None = None,
        seen: Mapping[str, str] | None = None,
    ) -> AgentResult:
        """Store the changed fields of a member, one record per field, unless one is refused.
        seen is what the user had before them, by field: a field that has changed since is
        refused, so that no text of the agent's goes unread."""
        current = self._member(agent_id)
        newer = _overtaken(current, fields, seen or {})
        if newer:
            by_agent = frozenset(
                name
                for name in newer
                if evolution_store.last_author(agent_id, name) is ChangeAuthor.AGENT
            )
            first_name = current.name.split()[0]
            errors = {
                name: toasts.FIELD_OVERTAKEN_BY.format(name=first_name)
                if name in by_agent
                else toasts.FIELD_OVERTAKEN
                for name in newer
            }
            return AgentResult(False, toasts.AGENT_NOT_SAVED, None, errors, newer, by_agent)
        blueprint, errors = apply_fields(blueprint_of(current), fields)
        self._refuse_a_taken_name(fields, errors, agent_id)
        if "name" not in errors and blueprint.name != current.name:
            lock = self.name_lock(agent_id)
            if lock is not None:
                errors["name"] = lock
        if errors:
            return AgentResult(False, toasts.AGENT_NOT_SAVED, None, errors)
        changes = blueprint_changes(blueprint_of(current), blueprint)
        for memory_field in MEMORY_FIELDS:
            if memory_field not in fields:
                continue
            after = fields[memory_field].strip()
            before = getattr(current, memory_field)
            if after != before:
                changes.append(FieldChange(memory_field, before, after))
        if not changes:
            return AgentResult(True, toasts.AGENT_UNCHANGED.format(name=current.name), current)
        facts = evolution_store.change_agent(agent_id, changes, self._stamp(salon_id))
        logger.info("Agent saved: %s (%d changes)", facts.name, len(changes))
        self._salons.caps_changed()
        template = (
            toasts.AGENT_SAVED_LIVE
            if salon_store.salons_of(agent_id, RUNNING_STATES)
            else toasts.AGENT_SAVED
        )
        return AgentResult(True, template.format(name=facts.name), facts)

    def name_lock(self, agent_id: int) -> str | None:
        """Why the agent cannot be renamed now, or None: an open salon has started."""
        salon = self._locked_salon(agent_id)
        if salon is None:
            return None
        return toasts.NAME_LOCKED.format(label=toasts.salon_label(salon))

    def reset(
        self, agent_id: int, salon_id: int | None = None, *, hard: bool = False
    ) -> OrderResult:
        """Return the member to the blueprint of its first record, and clear its stored knowledge;
        hard clears its stored memories too."""
        current = self._member(agent_id)
        first = evolution_store.first_blueprint(agent_id)
        cleared = _cleared_notes(current, hard)
        if blueprint_of(current) == first and not cleared:
            return OrderResult(False, toasts.AGENT_ALREADY_FIRST.format(name=current.name))
        if first.name != current.name:
            salon = self._locked_salon(agent_id)
            if salon is not None:
                return OrderResult(
                    False,
                    toasts.RESET_NAME_LOCKED.format(
                        name=current.name, label=toasts.salon_label(salon)
                    ),
                )
        facts = evolution_store.reset_agent(agent_id, first, cleared, self._stamp(salon_id))
        logger.info("Agent reset: %s", facts.name)
        self._salons.caps_changed()
        return OrderResult(True, toasts.AGENT_RESET.format(name=facts.name))

    def duplicate(self, agent_id: int) -> AgentResult:
        """Store a new member from the blueprint of the member's first record."""
        current = self._member(agent_id)
        blueprint = replace(
            evolution_store.first_blueprint(agent_id),
            name=generate_name(self._rng, avoid=[agent.name for agent in agent_store.members()]),
            hue=least_used_hue(agent_store.member_hue_counts()),
        )
        facts = evolution_store.add_agent(blueprint, self._stamp(None))
        logger.info("Agent duplicated: %s from %s", facts.name, current.name)
        return AgentResult(
            True,
            toasts.AGENT_DUPLICATED.format(new=facts.name, original=current.name),
            facts,
        )

    def delete(self, agent_id: int) -> OrderResult:
        """Delete the member, unless it is in a salon."""
        current = self._member(agent_id)
        count = salon_store.invitation_counts().get(agent_id, 0)
        if count == 1:
            return OrderResult(False, toasts.AGENT_IN_ONE_SALON.format(name=current.name))
        if count > 1:
            return OrderResult(False, toasts.AGENT_IN_SALONS.format(name=current.name, count=count))
        agent_store.delete_agent(agent_id)
        logger.info("Agent deleted: %s", current.name)
        return OrderResult(True, toasts.AGENT_DELETED.format(name=current.name))

    def log_page(
        self,
        agent_id: int,
        author: ChangeAuthor | None = None,
        before: int | None = None,
    ) -> LogPage:
        """The member's records older than that one, newest first, a page at a time."""
        self._member(agent_id)
        return evolution_store.changes_page(agent_id, author, before, LOG_PAGE)

    def self_changes(self, agent_id: int) -> tuple[SelfChange, ...]:
        """What the agent holds otherwise than the user wrote it."""
        agent = self._member(agent_id)
        return agent_self_changes(agent, evolution_store.standing_changes(agent_id))

    def undo(self, agent_id: int, field: str, salon_id: int | None = None) -> OrderResult:
        """Put a field the agent has changed back to what the user last wrote."""
        current = self._member(agent_id)
        if field not in OWN_FIELDS:
            return OrderResult(False, toasts.NOTHING_TO_UNDO.format(name=current.name))
        records = evolution_store.standing_changes(agent_id)
        now = value_of(current, field)
        written = yours(records, field)
        if now == written:
            return OrderResult(False, toasts.NOTHING_TO_UNDO.format(name=current.name))
        evolution_store.change_agent(
            agent_id,
            [FieldChange(field, now, written)],
            self._stamp(salon_id),
        )
        logger.info("Agent undone: %s (%s)", current.name, field)
        return OrderResult(
            True,
            toasts.AGENT_UNDONE.format(name=current.name, field=FIELD_LABELS[field].lower()),
        )

    async def available_models(self) -> ModelChoices:
        """The models the endpoint offers, or the reason there are none."""
        try:
            return ModelChoices(tuple(await self._client.models()), "")
        except ModelCallError as error:
            logger.warning("Model list failed: %s", error)
            return ModelChoices((), toasts.MODELS_UNAVAILABLE.format(reason=str(error)))

    def built_ins(self) -> list[AgentFacts]:
        """The Rapporteur, then the auto Chair."""
        return [agent_store.built_in(AgentKind.RAPPORTEUR), agent_store.built_in(AgentKind.CHAIR)]

    def set_built_in_model(self, kind: AgentKind, model: str) -> OrderResult:
        """Give the built-in agent of that kind the model, or say one is needed."""
        agent = agent_store.built_in(kind)
        stripped = model.strip()
        if not stripped:
            return OrderResult(False, toasts.MODEL_MISSING)
        agent_store.set_model(agent.id, stripped)
        return OrderResult(True, toasts.BUILT_IN_MODEL_SET.format(name=agent.name, model=stripped))

    def set_built_in_effort(self, kind: AgentKind, text: str) -> OrderResult:
        """Give the built-in agent of that kind the reasoning effort, or say what is wrong."""
        agent = agent_store.built_in(kind)
        try:
            value = check_value("agent.reasoning_effort", text)
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        effort = ReasoningEffort(str(value))
        agent_store.set_reasoning_effort(agent.id, effort)
        return OrderResult(
            True,
            toasts.BUILT_IN_EFFORT_SET.format(
                name=agent.name, effort=EFFORT_LABELS[effort.value].lower()
            ),
        )

    def set_built_in_temperature(self, kind: AgentKind, text: str) -> OrderResult:
        """Give the built-in agent of that kind the temperature, or say what is wrong."""
        agent = agent_store.built_in(kind)
        try:
            temperature = float(check_value("agent.temperature", text))
        except SettingRefused as refused:
            return OrderResult(False, str(refused))
        agent_store.set_temperature(agent.id, temperature)
        return OrderResult(
            True,
            toasts.BUILT_IN_TEMPERATURE_SET.format(
                name=agent.name, temperature=format_value(temperature)
            ),
        )

    def _stamp(self, salon_id: int | None) -> Stamp:
        """The user's stamp: now, and the salon the change was made from."""
        return Stamp(ChangeAuthor.YOU, self._clock.now(), salon_id)

    def _refuse_a_taken_name(
        self, fields: Mapping[str, str], errors: dict[str, str], own_id: int | None = None
    ) -> None:
        """Add the name's refusal when another agent already has that name."""
        if "name" not in fields or "name" in errors:
            return
        name = fields["name"].strip()
        for agent_id, other in agent_store.agent_names().items():
            if agent_id != own_id and other.casefold() == name.casefold():
                errors["name"] = toasts.NAME_TAKEN.format(name=name)
                return

    def _member(self, agent_id: int) -> AgentFacts:
        """The member with that id; AgentNotFound for no agent and for a built-in."""
        facts = agent_store.find_member(agent_id)
        if facts is None:
            raise AgentNotFound(agent_id)
        return facts

    def _locked_salon(self, agent_id: int) -> SalonFacts | None:
        """The first open salon, by id, whose beat or message locks the agent's name."""
        for salon in salon_store.salons_of(agent_id, OPEN_STATES):
            if salon.beat > 0 or salon_store.last_seq(salon.id) > 0:
                return salon
        return None
