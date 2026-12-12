"""The floor: who could speak, and each mode's rule for choosing among them."""

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from causeurs.facts.enums import AgentState
from causeurs.facts.records import CastMember, FloorFacts
from causeurs.modes.preset import DirectorSettings, FloorRule, ModePreset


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
class FloorView:
    preset: ModePreset
    candidates: tuple[Candidate, ...]
    floor_agent_id: int | None


@dataclass(frozen=True)
class FloorPick:
    candidates: tuple[Candidate, ...]
    ranking: tuple[Candidate, ...]
    scores: Mapping[int, float]
    settings: DirectorSettings


class Director(Protocol):
    def pick(self, view: FloorView) -> list[int]: ...


def candidates(cast: Sequence[CastMember], facts: FloorFacts, beat: int) -> tuple[Candidate, ...]:
    """The members who could speak now, with their waiting, mentions and who just spoke."""
    found = []
    for member in cast:
        if member.snoozed or member.state in (AgentState.SPENT, AgentState.DOZING):
            continue
        agent = member.agent
        last = facts.last_seq.get(agent.id)
        waited = facts.total_messages + 1 if last is None else facts.total_messages - last
        own_last = last or 0
        mentioned = any(
            mentioned_id == agent.id and message_seq > own_last and message_author != agent.id
            for mentioned_id, message_seq, message_author in facts.mentions
        )
        found.append(
            Candidate(
                agent_id=agent.id,
                intensity=agent.profile.intensity,
                waited=waited,
                hand_raised_at=member.hand_raised_at,
                mentioned=mentioned,
                just_spoke=beat > 0 and member.last_picked_beat == beat,
            )
        )
    return tuple(found)


class RulesDirector:
    """Scores the candidates from waiting time, intensity, hands, @-mentions and jitter."""

    def __init__(self, rng: random.Random) -> None:
        self._rng = rng

    def score(self, candidate: Candidate, settings: DirectorSettings) -> float:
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

    def pick(self, view: FloorView) -> list[int]:
        ordered = sorted(view.candidates, key=lambda candidate: candidate.agent_id)
        settings = view.preset.director
        scores = {candidate.agent_id: self.score(candidate, settings) for candidate in ordered}
        if view.floor_agent_id is not None and any(
            candidate.agent_id == view.floor_agent_id for candidate in ordered
        ):
            return [view.floor_agent_id]
        if not ordered:
            return []
        ranking = sorted(
            ordered, key=lambda candidate: (-scores[candidate.agent_id], candidate.agent_id)
        )
        pick = FloorPick(tuple(ordered), tuple(ranking), scores, settings)
        return FLOOR_RULES[view.preset.floor_rule](pick)


def _score_rule(pick: FloorPick) -> list[int]:
    chosen = [pick.ranking[0]]
    top = pick.scores[pick.ranking[0].agent_id]
    for candidate in pick.ranking[1:]:
        if len(chosen) >= pick.settings.burst_max:
            break
        if pick.scores[candidate.agent_id] >= top - pick.settings.burst_margin:
            chosen.append(candidate)
        else:
            break
    return [candidate.agent_id for candidate in chosen]


def _queue_rule(pick: FloorPick) -> list[int]:
    mentioned = [candidate for candidate in pick.ranking if candidate.mentioned]
    if mentioned:
        return [mentioned[0].agent_id]
    hands = [candidate for candidate in pick.candidates if candidate.hand_raised_at is not None]
    if hands:
        earliest = min(hands, key=lambda candidate: (candidate.hand_raised_at, candidate.agent_id))
        return [earliest.agent_id]
    return [pick.ranking[0].agent_id]


def _chair_rule(pick: FloorPick) -> list[int]:
    return []


FLOOR_RULES: Mapping[FloorRule, Callable[[FloorPick], list[int]]] = {
    "score": _score_rule,
    "queue": _queue_rule,
    "chair": _chair_rule,
}
