"""The Director hands out the floor. Phase 1 has the rules only; the decision model comes later."""

import random
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from causeurs.facts.enums import Mode


@dataclass(frozen=True)
class DirectorSettings:
    """The numbers that shape the group's dynamics. Phase 2 stores them in global settings.

    The defaults were checked by simulation (./causeurs.sh simulate). They depend on each
    other: the penalty for having just spoken must stay larger than what intensity, a raised
    hand and jitter can add together, or one agent can hold the floor.
    """

    wait_weight: float = 1.0
    intensity_weight: float = 2.0
    hand_bonus: float = 1.5
    mention_bonus: float = 20.0
    just_spoke_penalty: float = 10.0
    jitter: float = 1.0
    burst_margin: float = 0.25
    burst_max: int = 3


@dataclass(frozen=True)
class Candidate:
    """An agent who could take the floor: invited, not snoozed, not spent."""

    agent_id: int
    intensity: int
    waited: int
    hand_raised_at: datetime | None
    mentioned: bool
    just_spoke: bool


@dataclass(frozen=True)
class RoomView:
    mode: Mode
    candidates: tuple[Candidate, ...]
    floor_agent_id: int | None


class Director(Protocol):
    def pick(self, view: RoomView) -> list[int]: ...


class RulesDirector:
    """Picks speakers from waiting time, intensity, hands, @-mentions and the mode."""

    def __init__(self, rng: random.Random, settings: DirectorSettings | None = None) -> None:
        self._rng = rng
        self.settings = settings or DirectorSettings()

    def score(self, candidate: Candidate) -> float:
        settings = self.settings
        score = settings.wait_weight * candidate.waited
        score += settings.intensity_weight * candidate.intensity / 10
        if candidate.hand_raised_at is not None:
            score += settings.hand_bonus
        if candidate.mentioned:
            score += settings.mention_bonus
        if candidate.just_spoke:
            score -= settings.just_spoke_penalty
        score += self._rng.uniform(0, settings.jitter)
        return score

    def pick(self, view: RoomView) -> list[int]:
        candidates = sorted(view.candidates, key=lambda candidate: candidate.agent_id)
        scores = {candidate.agent_id: self.score(candidate) for candidate in candidates}
        if view.floor_agent_id is not None and any(
            candidate.agent_id == view.floor_agent_id for candidate in candidates
        ):
            return [view.floor_agent_id]
        if view.mode is Mode.CHAIR_LED or not candidates:
            return []
        ranking = sorted(
            candidates, key=lambda candidate: (-scores[candidate.agent_id], candidate.agent_id)
        )
        if view.mode is Mode.TOWN_HALL:
            mentioned = [candidate for candidate in ranking if candidate.mentioned]
            if mentioned:
                return [mentioned[0].agent_id]
            hands = [candidate for candidate in candidates if candidate.hand_raised_at is not None]
            if hands:
                earliest = min(
                    hands, key=lambda candidate: (candidate.hand_raised_at, candidate.agent_id)
                )
                return [earliest.agent_id]
            return [ranking[0].agent_id]
        chosen = [ranking[0]]
        top = scores[ranking[0].agent_id]
        for candidate in ranking[1:]:
            if len(chosen) >= self.settings.burst_max:
                break
            if scores[candidate.agent_id] >= top - self.settings.burst_margin:
                chosen.append(candidate)
            else:
                break
        return [candidate.agent_id for candidate in chosen]
