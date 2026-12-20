"""Which agents a text addresses with @, and where."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from causeurs.facts.records import AgentFacts


@dataclass(frozen=True)
class MentionSpan:
    """Where a text names agents with @: text[start:end], and the agents it may mean."""

    start: int
    end: int
    agent_ids: tuple[int, ...]


def _names(agent: AgentFacts) -> tuple[str, str]:
    """The full name and the first name."""
    return agent.name, agent.name.split(" ", 1)[0]


def _same(name: str, found: str) -> bool:
    """Equal as the pattern below sees it: to casefold(), the Turkish İ is another letter than i."""
    return re.fullmatch(re.escape(name), found, re.IGNORECASE) is not None


def find_mentions(text: str, agents: Sequence[AgentFacts]) -> list[MentionSpan]:
    """Every @ followed by a full name or a first name, ignoring case; a full name goes first."""
    names = sorted({name for agent in agents for name in _names(agent)}, key=len, reverse=True)
    if not names:
        return []
    alternatives = "|".join(re.escape(name) for name in names)
    pattern = re.compile(rf"(?<!\w)@({alternatives})(?!\w)", re.IGNORECASE)
    return [
        MentionSpan(
            match.start(),
            match.end(),
            tuple(
                agent.id
                for agent in agents
                if any(_same(name, match.group(1)) for name in _names(agent))
            ),
        )
        for match in pattern.finditer(text)
    ]
