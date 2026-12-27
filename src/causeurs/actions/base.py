"""What an action needs to apply a reply, and the action itself: a spec and an apply."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from causeurs.facts.actions import ActionSpec
from causeurs.facts.records import AgentFacts, SalonFacts
from causeurs.prompts.reply import Reply
from causeurs.rules.evolution import EvolutionSettings

if TYPE_CHECKING:
    from causeurs.engine.recorder import Recorder


@dataclass(frozen=True)
class ActionContext:
    """One agent's turn: where to write, the salon as it was, and who is in the salon."""

    recorder: Recorder
    salon: SalonFacts
    preset_raises_hand: bool
    cast: tuple[AgentFacts, ...]
    agent: AgentFacts
    beat: int
    reaction_rest: int
    evolution: EvolutionSettings
    notes_limit: int
    heard: tuple[int, ...] = ()


@dataclass(frozen=True)
class Action:
    spec: ActionSpec
    apply: Callable[[ActionContext, Reply], None]
