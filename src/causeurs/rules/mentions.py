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


def find_mentions(text: str, agents: Sequence[AgentFacts]) -> list[MentionSpan]:
    """Every @ followed by a full name or a first name, ignoring case; a full name goes first."""
    by_name: dict[str, list[int]] = {}
    names: set[str] = set()
    for agent in agents:
        first = agent.name.split(" ", 1)[0]
        for name in (agent.name, first):
            names.add(name)
            ids = by_name.setdefault(name.casefold(), [])
            if agent.id not in ids:
                ids.append(agent.id)
    if not names:
        return []
    alternatives = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    pattern = re.compile(rf"(?<!\w)@({alternatives})(?!\w)", re.IGNORECASE)
    return [
        MentionSpan(
            match.start(),
            match.end(),
            tuple(by_name[match.group(1).casefold()]),
        )
        for match in pattern.finditer(text)
    ]
