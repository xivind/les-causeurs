"""The interruption rules: who cuts in at the pick, and who bursts out from a listen reply."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from causeurs.facts.records import ReportFacts
from causeurs.modes.preset import DirectorSettings
from causeurs.rules.floor import FloorView, base_score


@dataclass(frozen=True)
class CutInHistory:
    """The newest message each agent last cut in on, and the newest message in the salon."""

    last_seqs: Mapping[int, int]
    latest_seq: int


@dataclass(frozen=True)
class OutburstHistory:
    """The message the agent last burst out at, and how many outbursts this beat has had."""

    last_seq: int | None
    this_beat: int


def interjectors(view: FloorView, picked: Sequence[int], history: CutInHistory) -> list[int]:
    """The agents who cut in on the pick: provoked, blunt, contrary, cooled down,
    best score first."""
    settings = view.preset.director
    if view.floor_agent_id is not None or not picked or settings.interjection_max == 0:
        return []
    qualifying = [
        candidate
        for candidate in view.candidates
        if candidate.agent_id not in picked
        and (candidate.challenged or candidate.disagreed)
        and candidate.politeness <= settings.interject_politeness_max
        and candidate.contrarianism >= settings.interject_contrarianism_min
        and (
            candidate.agent_id not in history.last_seqs
            or history.latest_seq - history.last_seqs[candidate.agent_id]
            >= settings.interjection_cooldown
        )
    ]
    ranked = sorted(
        qualifying, key=lambda candidate: (-base_score(candidate, settings), candidate.agent_id)
    )
    return [candidate.agent_id for candidate in ranked[: settings.interjection_max]]


def outburst_target(
    reports: Sequence[ReportFacts],
    intensity: int,
    history: OutburstHistory,
    settings: DirectorSettings,
) -> int | None:
    """The newest message worth bursting out at, or None."""
    if settings.outburst_max == 0 or intensity < settings.outburst_intensity_min:
        return None
    if history.this_beat >= settings.outburst_max:
        return None
    qualifying = [
        report.message_seq
        for report in reports
        if report.challenged
        and report.relevance >= settings.outburst_relevance_min
        and (
            history.last_seq is None
            or report.message_seq - history.last_seq >= settings.outburst_cooldown
        )
    ]
    return max(qualifying) if qualifying else None
