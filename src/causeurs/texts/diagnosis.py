"""What the diagnose command offers and prints."""

from collections.abc import Mapping

from causeurs.facts.enums import UsageKind

PROG = "causeurs.sh diagnose"
DESCRIPTION = (
    "Print how a salon went: what each agent did, its tokens, its phases, the changes made in it "
    "and what went wrong. It costs no tokens, and no salon changes."
)
SALON_HELP = "the salon's number, as in its address: /salons/3 is 3; the newest when left out"
NO_SALONS = "there is no salon yet"

TITLE = "Salon {salon_id}: {topic}"
HELD = "{mode}, {state}. {messages} messages in {minutes} min {seconds} s, begun {started}."
NOT_STARTED = "{mode}, {state}. Never started."
TOKENS = (
    "{total:,} of {cap:,} tokens, {each:,} a message. {cached:,} of them were read from the cache."
)
AGENTS = "Agents (the model and the reasoning effort are as they are now)"
AGENT_COLUMNS = (
    "Agent",
    "Sent",
    "Reports",
    "No report",
    "Moved",
    "Changes",
    "Refused",
    "Notes",
    "Tidied",
    "Model",
    "Effort",
)
USAGE = "Tokens"
USAGE_COLUMNS = ("Agent", "For", "Calls", "Read", "Cached", "Written", "Reasoning")
USAGE_KINDS: Mapping[UsageKind, str] = {
    UsageKind.SPEAKING: "speaking",
    UsageKind.LISTENING: "listening",
    UsageKind.GUARD: "guard",
}
COURSE = "Course"
PHASE_AT = "#{seq} {phase}"
PROBLEM_BEGAN_AT = "#{seq} {problem}"
PROBLEM_ENDED_AT = "#{seq} no longer {problem}"
CHANGES = "Changes"
CHANGE_BY_AGENT = "{time} {name}: {field}"
CHANGE_BY_YOU = "{time} You, for {name}: {field}"
MOVED_BY = ", moved by #{seq} {mover}"
LINE_GONE = "  - {line}"
LINE_NEW = "  + {line}"
REASON = "  Reason: {reason}"
TROUBLES = "What went wrong"
TROUBLE = "{time} {line}"
WRITTEN = "  It wrote: {text}"
NONE = "none"
TIMES = "All times are UTC, as in the log."
