"""What the Rapporteur says: the remarks for each problem, and the midpoint's."""

from collections.abc import Mapping

from causeurs.facts.enums import Phase, Problem

REMARKS: Mapping[Problem, tuple[str, ...]] = {
    Problem.EARLY_AGREEMENT: (
        "We agree quickly. Has anyone changed their mind, or did we never disagree?",
        "Everyone seems to agree. Is there a view here that no one has spoken for yet?",
        "We are of one mind already. Where does this agreement stop?",
    ),
    Problem.CIRCLING: (
        "We have come back to the same point more than once. What is still unsaid?",
        "The same point keeps returning. Is there a question under it we have not asked?",
        "We are going in circles. What angles or perspectives are we missing?",
    ),
    Problem.SCATTERING: (
        "Several threads are open at once. Which one matters most?",
        "We have gone off in many directions. What was the question we started from?",
        "We are all over the place. Is it because we misunderstand each other, "
        "or because we perceive and interpret the topic differently?",
    ),
    Problem.OVER_CEILING: (
        "That last exchange went further than this salon allows. Back to the argument, please.",
        "That went past what this salon allows. Let us return to the views, not the people.",
        "That last turn crossed the line this salon allows. "
        "Let's keep our focus on our views and differences, not the people behind them.",
    ),
}
MIDPOINT_REMARK = (
    "Half our time is gone. What have we learned, what is still open, "
    "and where do we agree and disagree?"
)

PHASE_NAMES: Mapping[Phase, str] = {
    Phase.OPENING: "Opening",
    Phase.EXPLORING: "Exploring",
    Phase.DEBATE: "Debate",
    Phase.CONVERGING: "Converging",
}
PHASE_LINE = "The salon moved to {phase}."
PROBLEM_STATES: Mapping[Problem, str] = {
    Problem.EARLY_AGREEMENT: "agreeing too early",
    Problem.CIRCLING: "circling",
    Problem.SCATTERING: "scattering",
    Problem.OVER_CEILING: "over its Glasl ceiling",
}
PROBLEM_BEGAN = "The salon is {problem}."
PROBLEM_ENDED = "The salon is no longer {problem}."

GLASL_STAGES: Mapping[int, str] = {
    1: "Hardening",
    2: "Debate and polemics",
    3: "Actions, not words",
    4: "Images and coalitions",
    5: "Loss of face",
    6: "Threat strategies",
}
