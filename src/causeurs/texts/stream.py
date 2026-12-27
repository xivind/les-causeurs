"""The Salon stream's lines: what happened, never what was said."""

from collections.abc import Mapping

from causeurs.facts.enums import PauseReason, Problem

CHAIR_SUBJECT = "You"
CHAIR_OBJECT = "you"
SENT = "{author} sent a message."
SENT_MENTIONING = "{author} sent a message, mentioning {names}."
REPLIED = "{author} replied to {quoted}."
REPLIED_MENTIONING = "{author} replied to {quoted}, mentioning {names}."
REACTED = "{author} reacted to a message from {target}."
TOO_LONG = "{name} skipped a turn: over the max length."
OUTBURST_TOO_LONG = "{name}'s outburst was not shown: over the outburst length."
CAP_REACHED = "{name} reached their token cap."
RAISED_HAND = "{name} raised a hand."
DOZED = "{name} dozed off."
WOKE = "{name} woke up."
CUT_IN = "{name} cut in."
BURST_OUT = "{name} burst out."
MOVED = "{name} was moved by a message from {author}."
LEFT = "You left the salon."
RETURNED = "You came back."
TOPIC = "You changed the topic."
TOPIC_CLEARED = "You cleared the topic."
GOAL = "You changed the goal."
GOAL_CLEARED = "You cleared the goal."
MODE = "You changed the mode to {mode}."
INVITED = "You invited {name}."
SNOOZED = "You snoozed {name}."
WOKEN = "You woke {name}."
FLOOR = "You gave the floor to {name}."
TOKEN_CAP = "You changed the token cap from {before} to {after}."
AGENT_LIMIT = "You changed the agent limit from {before} to {after}."
CONVERSATION_LENGTH = "You changed the conversation length from {before} to {after}."
SUMMARY_LENGTH = "You changed the summary length from {before} to {after}."
AGENT_CHANGED = "You changed {name}'s {field} from {before} to {after}."
AGENT_TEXT_CHANGED = "You changed {name}'s {field}."
AGENT_RESET = "You reset {name}."
AGENT_CHANGED_ELSEWHERE = "In {salon}, you changed {name}'s {field} from {before} to {after}."
AGENT_TEXT_CHANGED_ELSEWHERE = "In {salon}, you changed {name}'s {field}."
AGENT_RESET_ELSEWHERE = "In {salon}, you reset {name}."
SELF_CHANGED = "{name} changed their {field} from {before} to {after}."
SELF_TEXT_CHANGED = "{name} changed their {field}."
SELF_NOTED = "{name} updated their {field}."
SELF_FIELDS: Mapping[str, str] = {
    "memory_notes": "memory",
    "knowledge_notes": "knowledge notes",
}
STARTED = "You started the salon."
STARTED_UNATTENDED = "You started the salon and left it to run on its own."
RESUMED = "You resumed the salon."
PAUSED = "You paused the salon."
PAUSED_BECAUSE = "The salon paused: {reason}."
PAUSED_PLAIN = "The salon paused."
CLOSED = "You closed the salon."
REMARKED = "The Rapporteur remarked on {about}."
REMARKED_MIDPOINT = "The Rapporteur remarked on the halfway point."
SUMMARIZED = "The Rapporteur summed up the earlier conversation."
SUMMARY_WITHHELD = "The Rapporteur's summary was withheld by a guardrail."
SUMMARY_LOST = "The Rapporteur's summary was lost."

NAMES_JOIN = ", "
NAMES_LAST_JOIN = " and "

FREE_TEXT_FIELDS = frozenset(
    {
        "role",
        "company",
        "knowledge",
        "positions",
        "motivation",
        "assumptions",
        "memory",
        "memory_notes",
        "knowledge_notes",
    }
)

PAUSE_REASONS: Mapping[PauseReason, str] = {
    PauseReason.SALON_CAP: "its token cap is reached",
    PauseReason.BUDGET: "the model endpoint says the budget is spent",
    PauseReason.ERROR: "something went wrong",
    PauseReason.RESTART: "the app restarted while it was running",
    PauseReason.BEATS_DONE: "its beats are done",
}

REMARK_ABOUT: Mapping[Problem, str] = {
    Problem.EARLY_AGREEMENT: "early agreement",
    Problem.CIRCLING: "the circling",
    Problem.SCATTERING: "the scattering",
    Problem.OVER_CEILING: "going past the Glasl ceiling",
}
