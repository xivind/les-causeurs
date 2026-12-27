"""Every enum the app stores or passes between layers."""

from enum import IntEnum, StrEnum


class Mode(StrEnum):
    BABYLON = "babylon"
    FREE_FLOOR = "free_floor"
    TOWN_HALL = "town_hall"
    MONTAIGNE = "montaigne"
    CHAIR_LED = "chair_led"


class SalonState(StrEnum):
    RUNNING = "running"
    RUNNING_UNATTENDED = "running_unattended"
    PAUSED = "paused"
    CLOSED = "closed"
    ARCHIVED = "archived"


RUNNING_STATES = (SalonState.RUNNING, SalonState.RUNNING_UNATTENDED)


class PauseReason(StrEnum):
    CHAIR = "chair"
    SALON_CAP = "salon_cap"
    BUDGET = "budget"
    ERROR = "error"
    RESTART = "restart"
    BEATS_DONE = "beats_done"


class AgentState(StrEnum):
    LISTENING = "listening"
    COMPOSING = "composing"
    SPENT = "spent"
    UPDATING_MEMORY = "updating_memory"
    SHARPENING_EARS = "sharpening_ears"
    DOZING = "dozing"


class UsageKind(StrEnum):
    SPEAKING = "speaking"
    LISTENING = "listening"
    GUARD = "guard"


class GuardCategory(StrEnum):
    HATE = "hate"
    SEXUAL = "sexual"
    THREATS = "threats"
    PRIVATE_PERSONS = "private_persons"
    DANGEROUS = "dangerous"


class AgentKind(StrEnum):
    MEMBER = "member"
    RAPPORTEUR = "rapporteur"
    CHAIR = "chair"


class Hue(StrEnum):
    ROSE = "rose"
    EMBER = "ember"
    OCHRE = "ochre"
    MOSS = "moss"
    TEAL = "teal"
    OCEAN = "ocean"
    IRIS = "iris"
    PLUM = "plum"


class AuthorKind(StrEnum):
    AGENT = "agent"
    CHAIR = "chair"
    RAPPORTEUR = "rapporteur"


class ChangeKind(StrEnum):
    CREATED = "created"
    CHANGED = "changed"
    RESET = "reset"
    NOTED = "noted"
    TIDIED = "tidied"


class ChangeAuthor(StrEnum):
    YOU = "you"
    AGENT = "agent"


class ChangeRefusal(StrEnum):
    """Why the app refuses a change an agent asks for."""

    UNKNOWN_FIELD = "unknown_field"
    NO_REASON = "no_reason"
    NO_MESSAGE = "no_message"
    NO_SUCH_LINE = "no_such_line"
    NOTHING_NEW = "nothing_new"
    TOO_LONG = "too_long"
    NOT_A_NUMBER = "not_a_number"
    TOO_FAR_AT_ONCE = "too_far_at_once"
    OUT_OF_REACH = "out_of_reach"
    TOO_SOON = "too_soon"


class ReasoningEffort(StrEnum):
    MODEL_DEFAULT = "model_default"
    OFF = "off"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EventKind(StrEnum):
    MESSAGE = "message"
    REACTION = "reaction"
    SALON_CHANGE = "salon_change"


class SalonChange(StrEnum):
    CHAIR_LEFT = "chair_left"
    CHAIR_RETURNED = "chair_returned"
    TOPIC = "topic"
    MODE = "mode"
    GOAL = "goal"
    INVITED = "invited"
    SNOOZED = "snoozed"
    WOKEN = "woken"


class StreamKind(StrEnum):
    STATE = "state"
    HAND = "hand"
    TOO_LONG = "too_long"
    REASONING = "reasoning"
    SALON_STATE = "salon_state"
    FLOOR = "floor"
    REPORT = "report"
    DOZED = "dozed"
    WOKE = "woke"
    REASONING_REFUSED = "reasoning_refused"
    INTERJECTED = "interjected"
    BURST_OUT = "burst_out"
    NO_REPORT = "no_report"
    WITHHELD = "withheld"
    PHASE = "phase"
    PROBLEM = "problem"
    REMARK = "remark"
    LIMIT = "limit"
    FAILED = "failed"
    SUMMARY = "summary"
    CHANGE_REFUSED = "change_refused"


class SummaryStep(StrEnum):
    """What became of one summary: begun, written, withheld by the guard, or failed."""

    BEGAN = "began"
    WRITTEN = "written"
    WITHHELD = "withheld"
    FAILED = "failed"


class Limit(StrEnum):
    """A salon's limits: each is the name of its field, and of its default among the settings."""

    MAX_AGENTS = "max_agents"
    TOKEN_CAP = "token_cap"
    CONVERSATION_LENGTH = "conversation_max_tokens"
    SUMMARY_LENGTH = "summary_max_tokens"


class LineGroup(StrEnum):
    MESSAGES = "messages"
    STATES = "states"
    CHANGES = "changes"
    STATUS = "status"


class LineSource(IntEnum):
    """Which owner a line comes from, and its place among lines of the same instant."""

    EVENT = 0
    CHANGE = 1
    ENTRY = 2


class LineKey(StrEnum):
    SENT = "sent"
    SENT_MENTIONING = "sent_mentioning"
    REPLIED = "replied"
    REPLIED_MENTIONING = "replied_mentioning"
    REACTED = "reacted"
    WITHHELD = "withheld"
    GUARD_FAILED = "guard_failed"
    TOO_LONG = "too_long"
    OUTBURST_TOO_LONG = "outburst_too_long"
    CALL_FAILED = "call_failed"
    CUT_OFF = "cut_off"
    REPLY_INVALID = "reply_invalid"
    OUTBURST_CALL_FAILED = "outburst_call_failed"
    OUTBURST_CUT_OFF = "outburst_cut_off"
    OUTBURST_REPLY_INVALID = "outburst_reply_invalid"
    CAP_REACHED = "cap_reached"
    RAISED_HAND = "raised_hand"
    DOZED = "dozed"
    WOKE = "woke"
    CUT_IN = "cut_in"
    BURST_OUT = "burst_out"
    MOVED = "moved"
    LEFT = "left"
    RETURNED = "returned"
    TOPIC = "topic"
    TOPIC_CLEARED = "topic_cleared"
    GOAL = "goal"
    GOAL_CLEARED = "goal_cleared"
    MODE = "mode"
    INVITED = "invited"
    SNOOZED = "snoozed"
    WOKEN = "woken"
    FLOOR = "floor"
    TOKEN_CAP = "token_cap"
    AGENT_LIMIT = "agent_limit"
    AGENT_CHANGED = "agent_changed"
    AGENT_TEXT_CHANGED = "agent_text_changed"
    AGENT_RESET = "agent_reset"
    AGENT_CHANGED_ELSEWHERE = "agent_changed_elsewhere"
    AGENT_TEXT_CHANGED_ELSEWHERE = "agent_text_changed_elsewhere"
    AGENT_RESET_ELSEWHERE = "agent_reset_elsewhere"
    STARTED = "started"
    STARTED_UNATTENDED = "started_unattended"
    RESUMED = "resumed"
    PAUSED = "paused"
    PAUSED_BECAUSE = "paused_because"
    PAUSED_PLAIN = "paused_plain"
    CLOSED = "closed"
    PHASE = "phase"
    PROBLEM_BEGAN = "problem_began"
    PROBLEM_ENDED = "problem_ended"
    REMARKED = "remarked"
    REMARKED_MIDPOINT = "remarked_midpoint"
    CONVERSATION_LENGTH = "conversation_length"
    SUMMARY_LENGTH = "summary_length"
    SUMMARIZED = "summarized"
    SUMMARY_WITHHELD = "summary_withheld"
    SUMMARY_LOST = "summary_lost"
    SELF_CHANGED = "self_changed"
    SELF_TEXT_CHANGED = "self_text_changed"
    SELF_NOTED = "self_noted"


class Stance(StrEnum):
    AGREE = "agree"
    DISAGREE = "disagree"
    NEITHER = "neither"


class Thread(StrEnum):
    ANSWERS = "answers"
    FORKS = "forks"
    REPEATS = "repeats"
    IGNORES = "ignores"


class Tone(StrEnum):
    CALM = "calm"
    SHARP = "sharp"
    PERSONAL = "personal"
    HUMILIATING = "humiliating"
    THREATENING = "threatening"


class Phase(StrEnum):
    OPENING = "opening"
    EXPLORING = "exploring"
    DEBATE = "debate"
    CONVERGING = "converging"


class Problem(StrEnum):
    EARLY_AGREEMENT = "early_agreement"
    CIRCLING = "circling"
    SCATTERING = "scattering"
    OVER_CEILING = "over_ceiling"
