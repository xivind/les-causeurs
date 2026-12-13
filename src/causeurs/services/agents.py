"""Creating agents, with the time the service is given, and the built-in agents' models."""

from dataclasses import replace

from causeurs.catalog.records import AgentTech
from causeurs.clock import Clock
from causeurs.engine.orders import OrderResult
from causeurs.facts.enums import AgentKind
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.services.tuning import current_tuning
from causeurs.store.agents import built_in, create_agent, set_model
from causeurs.texts import toasts


class AgentService:
    """The agents' service: one way to create an agent, and the built-in agents."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def create(
        self,
        name: str,
        model: str,
        profile: AgentProfile | None = None,
        token_cap: int | None = None,
    ) -> AgentFacts:
        """Store a new agent with the given profile, the stored defaults and cap."""
        tech: AgentTech = current_tuning().agent
        if token_cap is not None:
            tech = replace(tech, token_cap=token_cap)
        return create_agent(
            name,
            model,
            profile if profile is not None else AgentProfile(),
            tech,
            self._clock.now(),
        )

    def built_ins(self) -> list[AgentFacts]:
        """The Rapporteur, then the auto Chair."""
        return [built_in(AgentKind.RAPPORTEUR), built_in(AgentKind.CHAIR)]

    def set_built_in_model(self, kind: AgentKind, model: str) -> OrderResult:
        """Give the built-in agent of that kind the model, or say one is needed."""
        agent = built_in(kind)
        stripped = model.strip()
        if not stripped:
            return OrderResult(False, toasts.MODEL_MISSING)
        set_model(agent.id, stripped)
        return OrderResult(True, toasts.BUILT_IN_MODEL_SET.format(name=agent.name, model=stripped))
