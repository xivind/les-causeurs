"""Creating agents, with the time the service is given."""

from causeurs.clock import Clock
from causeurs.facts.records import AgentFacts, AgentProfile
from causeurs.store.agents import create_agent


class AgentService:
    """The agents' service: one way to create an agent."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def create(
        self,
        name: str,
        model: str,
        profile: AgentProfile | None = None,
        token_cap: int | None = None,
    ) -> AgentFacts:
        """Store a new agent with the given profile and cap; None leaves the defaults."""
        return create_agent(
            name,
            model,
            profile if profile is not None else AgentProfile(),
            self._clock.now(),
            token_cap,
        )
