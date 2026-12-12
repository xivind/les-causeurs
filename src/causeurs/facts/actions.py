"""The spec an action gives the prompt and the reply schema."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ActionSpec:
    name: str
    shape_lines: tuple[str, ...]
