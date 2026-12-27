"""The spec an action gives the prompt and the reply schema."""

from dataclasses import dataclass

from causeurs.facts.enums import UsageKind


@dataclass(frozen=True)
class ActionSpec:
    name: str
    shape_lines: tuple[str, ...]
    calls: frozenset[UsageKind] = frozenset({UsageKind.SPEAKING})
    switch: str = ""
    guide: str = ""
