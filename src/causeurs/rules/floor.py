"""The floor: who could speak, and each mode's rule for choosing among them."""

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from causeurs.facts.enums import AgentState, Stance
from causeurs.facts.records import CastMember, FloorFacts, ReportFacts
from causeurs.modes.preset import DirectorSettings, FloorRule, ModePreset

TRAIT_SCALE = 10
CHALLENGE_BASE = 0.5


@dataclass(frozen=True)
class Candidate:
    """An agent who could take the floor: invited, not snoozed, not spent."""

    agent_id: int
    intensity: int
    waited: int
    hand_raised_at: datetime | None
    mentioned: bool
    just_spoke: bool
    mention_share: float = 0.0
    engagement: float = 0.0
    challenged: bool = False
    minority: bool = False
    contrarianism: int = 5
    politeness: int = 5
    disagreed: bool = False
    early_agreement: bool = False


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
    """The members who could speak now, with their waiting, mentions and who just spoke.

    A mention waits until the agent has had a turn in which it could read it."""
    found = []
    for member in cast:
        if member.snoozed or member.state in (AgentState.SPENT, AgentState.DOZING):
            continue
        agent = member.agent
        last = facts.last_seq.get(agent.id)
        since = facts.total_messages + 1 if last is None else facts.total_messages - last
        waited = since - sum(1 for seq in facts.remark_seqs if last is None or seq > last)
        mention_share = sum(
            1 / mention.named
            for mention in facts.mentions
            if mention.agent_id == agent.id
            and mention.message_seq > member.turn_seq
            and mention.author_id != agent.id
        )
        own_reports = [report for report in facts.reports if report.agent_id == agent.id]
        found.append(
            Candidate(
                agent_id=agent.id,
                intensity=agent.profile.intensity,
                waited=waited,
                hand_raised_at=member.hand_raised_at,
                mentioned=mention_share > 0,
                just_spoke=beat > 0 and member.last_picked_beat == beat,
                mention_share=mention_share,
                engagement=member.engagement,
                challenged=any(report.challenged for report in own_reports),
                minority=any(_in_the_minority(report, facts) for report in own_reports),
                contrarianism=agent.profile.contrarianism,
                politeness=agent.profile.politeness,
                disagreed=any(report.stance is Stance.DISAGREE for report in own_reports),
                early_agreement=facts.early_agreement,
            )
        )
    return tuple(found)


def _in_the_minority(report: ReportFacts, facts: FloorFacts) -> bool:
    """Whether that report disagrees while fewer than half on its message do."""
    if report.stance is not Stance.DISAGREE:
        return False
    on_the_message = [other for other in facts.reports if other.message_seq == report.message_seq]
    disagreeing = sum(1 for other in on_the_message if other.stance is Stance.DISAGREE)
    return 2 * disagreeing < len(on_the_message)


def base_score(candidate: Candidate, settings: DirectorSettings) -> float:
    """What the Director's score adds before the random draw."""
    score = settings.wait_weight * candidate.waited
    score += settings.intensity_weight * candidate.intensity / TRAIT_SCALE
    if candidate.hand_raised_at is not None:
        score += settings.hand_bonus
    score += settings.mention_bonus * candidate.mention_share
    if candidate.just_spoke:
        score -= settings.just_spoke_penalty
    score += settings.engagement_weight * candidate.engagement / TRAIT_SCALE
    if candidate.challenged:
        score += settings.challenge_bonus * (CHALLENGE_BASE + candidate.contrarianism / TRAIT_SCALE)
    if candidate.minority:
        factor = settings.early_agreement_factor if candidate.early_agreement else 1.0
        score += settings.minority_bonus * factor
    return score


class RulesDirector:
    """Scores the candidates from waiting time, intensity, hands, @-mentions and jitter."""

    def __init__(self, rng: random.Random) -> None:
        self._rng = rng

    def score(self, candidate: Candidate, settings: DirectorSettings) -> float:
        return base_score(candidate, settings) + self._rng.uniform(0, settings.jitter)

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
