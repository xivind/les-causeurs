"""The arc's settings and rules: how the salon is measured, its phases and its problems."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from causeurs.facts.enums import Phase, Problem, Stance, Thread, Tone
from causeurs.facts.records import EpisodeFacts, ReportFacts, SalonStateFacts
from causeurs.modes.preset import ModeArc


@dataclass(frozen=True)
class ArcSettings:
    """How the salon is measured: the same in every mode."""

    window: int = 6
    sides_min: float = 0.5
    disagreement_high: float = 0.4
    agreement_high: float = 0.75
    opening_max: int = 6
    heat_decay: float = 0.8
    heat_sharp: float = 0.1
    heat_personal: float = 0.3
    heat_humiliating: float = 0.5
    heat_threatening: float = 0.8
    servile_min: int = 2
    repeats_high: float = 0.4
    scatter_high: float = 0.5
    remark_cooldown: int = 4


TONE_STAGES: Mapping[Tone, int] = {
    Tone.CALM: 1,
    Tone.SHARP: 2,
    Tone.PERSONAL: 4,
    Tone.HUMILIATING: 5,
    Tone.THREATENING: 6,
}


@dataclass(frozen=True)
class Heard:
    """What the state after one message is measured from."""

    message_seq: int
    own: tuple[ReportFacts, ...]
    window: tuple[ReportFacts, ...]
    opening_over: bool


@dataclass(frozen=True)
class RemarkCheck:
    """What might make a remark due: a crossing, the cooldown, the episodes, the midpoint."""

    state: SalonStateFacts
    crossed: int | None
    remarked: frozenset[tuple[Problem, int]]
    since_last_remark: int | None
    midpoint_due: bool


@dataclass(frozen=True)
class Remark:
    """A remark that is due; both None for the midpoint remark."""

    problem: Problem | None
    episode_start: int | None


@dataclass(frozen=True)
class ArcChange:
    """What is new in a state: its phase, and the problems that began or ended."""

    phase: Phase | None
    began: tuple[Problem, ...]
    ended: tuple[Problem, ...]


def _share(count: int, total: int) -> float:
    return count / total if total else 0.0


def _heat(
    previous: float, own: Sequence[ReportFacts], settings: ArcSettings, mode: ModeArc
) -> float:
    weights = {
        Tone.SHARP: settings.heat_sharp,
        Tone.PERSONAL: settings.heat_personal,
        Tone.HUMILIATING: settings.heat_humiliating,
        Tone.THREATENING: settings.heat_threatening,
    }
    heat = previous * settings.heat_decay
    for tone, weight in weights.items():
        heat += weight * _share(sum(1 for r in own if r.tone is tone), len(own))
    heat += mode.heat_challenge * _share(sum(1 for r in own if r.challenged), len(own))
    return min(1.0, max(0.0, heat))


def opening_over(measured: int, silent: int, settings: ArcSettings) -> bool:
    """Whether the Opening is over: everyone has spoken, or it has lasted its most."""
    return silent == 0 or measured >= settings.opening_max


def stage(reports: Sequence[ReportFacts]) -> int:
    """How far the tone went: the median of the reports' stages, the milder of two middles."""
    if not reports:
        return 0
    stages = sorted(TONE_STAGES[report.tone] for report in reports)
    return stages[(len(stages) - 1) // 2]


def measure(
    previous: SalonStateFacts | None, heard: Heard, settings: ArcSettings, mode: ModeArc
) -> SalonStateFacts:
    """The salon's state after one message, from its reports and the window's."""
    window = heard.window
    agree = sum(1 for r in window if r.stance is Stance.AGREE)
    disagree = sum(1 for r in window if r.stance is Stance.DISAGREE)
    taking_sides = _share(agree + disagree, len(window))
    disagreement = _share(disagree, agree + disagree)
    threads = {
        thread: _share(sum(1 for r in window if r.thread is thread), len(window))
        for thread in Thread
    }
    servile = sum(1 for r in window if r.stance is Stance.AGREE and r.challenged and not r.moved)
    in_opening = (previous is None or previous.phase is Phase.OPENING) and not heard.opening_over
    if in_opening:
        phase = Phase.OPENING
    elif taking_sides >= settings.sides_min and disagreement >= settings.disagreement_high:
        phase = Phase.DEBATE
    elif taking_sides >= settings.sides_min and 1 - disagreement >= settings.agreement_high:
        phase = Phase.CONVERGING
    else:
        phase = Phase.EXPLORING
    moved_now = any(r.moved for r in heard.own)
    entered_debate = phase is Phase.DEBATE and (
        previous is None or previous.phase is not Phase.DEBATE
    )
    if previous is None or entered_debate:
        moved_since_debate = moved_now
    else:
        moved_since_debate = previous.moved_since_debate or moved_now
    message_stage = stage(heard.own)
    holding: list[Problem] = []
    if phase is not Phase.OPENING:
        if (
            phase is Phase.CONVERGING and not moved_since_debate
        ) or servile >= settings.servile_min:
            holding.append(Problem.EARLY_AGREEMENT)
        if threads[Thread.REPEATS] >= settings.repeats_high and not any(r.moved for r in window):
            holding.append(Problem.CIRCLING)
        if threads[Thread.FORKS] + threads[Thread.IGNORES] >= settings.scatter_high:
            holding.append(Problem.SCATTERING)
        if message_stage > mode.glasl_ceiling:
            holding.append(Problem.OVER_CEILING)
    before = {episode.problem: episode for episode in previous.episodes} if previous else {}
    episodes = tuple(
        EpisodeFacts(problem, before[problem].start_seq, before[problem].held + 1)
        if problem in before
        else EpisodeFacts(problem, heard.message_seq, 1)
        for problem in holding
    )
    return SalonStateFacts(
        message_seq=heard.message_seq,
        phase=phase,
        taking_sides=taking_sides,
        disagreement=disagreement,
        heat=_heat(previous.heat if previous else 0.0, heard.own, settings, mode),
        stage=message_stage,
        moved_since_debate=moved_since_debate,
        answers=threads[Thread.ANSWERS],
        forks=threads[Thread.FORKS],
        repeats=threads[Thread.REPEATS],
        ignores=threads[Thread.IGNORES],
        servile=servile,
        episodes=episodes,
    )


def acts_on(problem: Problem, mode: ModeArc) -> bool:
    """Whether the mode remarks on that problem."""
    return {
        Problem.EARLY_AGREEMENT: mode.acts_on_early_agreement,
        Problem.CIRCLING: mode.acts_on_circling,
        Problem.SCATTERING: mode.acts_on_scattering,
        Problem.OVER_CEILING: mode.acts_on_ceiling,
    }[problem]


def due_remark(check: RemarkCheck, settings: ArcSettings, mode: ModeArc) -> Remark | None:
    """The one remark due now, if any: a crossing at once, else after patience and cooldown."""
    if check.crossed is not None and mode.acts_on_ceiling:
        return Remark(Problem.OVER_CEILING, check.crossed)
    if check.since_last_remark is not None and check.since_last_remark < settings.remark_cooldown:
        return None
    due = [
        episode
        for episode in check.state.episodes
        if episode.problem is not Problem.OVER_CEILING
        and acts_on(episode.problem, mode)
        and episode.held >= mode.patience
        and (episode.problem, episode.start_seq) not in check.remarked
    ]
    if due:
        oldest = min(
            due, key=lambda episode: (episode.start_seq, list(Problem).index(episode.problem))
        )
        return Remark(oldest.problem, oldest.start_seq)
    if check.midpoint_due and mode.midpoint_remark:
        return Remark(None, None)
    return None


def change(previous: SalonStateFacts | None, state: SalonStateFacts) -> ArcChange:
    """What is new in a state: its phase, and the problems that began or ended."""
    previous_phase = previous.phase if previous is not None else Phase.OPENING
    held_before = {episode.problem for episode in previous.episodes} if previous else set()
    held_now = {episode.problem for episode in state.episodes}
    order = list(Problem)
    began = tuple(
        problem for problem in order if problem in held_now and problem not in held_before
    )
    ended = tuple(
        problem for problem in order if problem in held_before and problem not in held_now
    )
    phase = state.phase if state.phase is not previous_phase else None
    return ArcChange(phase, began, ended)
