"""Every enum the app stores or passes between layers."""

from enum import StrEnum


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


class ChangeAuthor(StrEnum):
    YOU = "you"
    AGENT = "agent"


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


class Limit(StrEnum):
    TOKEN_CAP = "token_cap"
    MAX_AGENTS = "max_agents"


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
