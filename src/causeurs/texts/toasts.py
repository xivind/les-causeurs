"""The admin's feedback, in words the user sees; never salon content."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from causeurs.facts.enums import Limit
from causeurs.facts.records import SalonFacts

DONE_TITLE = "Done"
GUARDED_TITLE = "Stopped by guardrail"
CALL_FAILED = "{name} skipped a turn: the model call failed."
CUT_OFF = (
    "{name} skipped a turn: the reply was cut off at {tokens} tokens, "
    "{reasoning} of them reasoning."
)
REPLY_INVALID = "{name} skipped a turn: the reply was not valid."
REASONING_REFUSED = (
    "{name}'s model, {model}, refuses the reasoning effort {effort}, so it reasons as it likes. "
    "Pick another effort or another model."
)
LISTEN_REASONING_REFUSED = (
    "{name}'s model, {model}, refuses the reasoning effort {effort}, which {name} listens with, "
    "so it reasons as it likes while it listens. Pick another model, or turn reasoning off."
)
LISTEN_CALL_FAILED = "{name} missed {seqs}: the model call failed."
LISTEN_REPLY_INVALID = "{name} missed {seqs}: the reply was not valid."
LISTEN_CUT_OFF = (
    "{name} missed {seqs}: the reply was cut off at {tokens} tokens, {reasoning} of them reasoning."
)
AGENT_SPENT = "{name} has reached its token cap."
SALON_CAP = "{label} paused: the salon's token cap is reached."
BUDGET_PAUSED = "{label} paused: the model endpoint says the budget is spent."
MESSAGE_TOO_LONG = (
    "{name} skipped a turn: the message was {tokens} tokens, over the max length of {limit}."
)
OUTBURST_TOO_LONG = (
    "{name}'s outburst was not shown: it was {tokens} tokens, over the outburst length of {limit}."
)
OUTBURST_CUT_OFF = (
    "{name}'s outburst was lost: the reply was cut off at {tokens} tokens, "
    "{reasoning} of them reasoning."
)
OUTBURST_CALL_FAILED = "{name}'s outburst was lost: the model call failed."
OUTBURST_REPLY_INVALID = "{name}'s outburst was lost: the reply was not valid."
NOTE_NOT_KEPT = (
    "A note by {name} was not kept: it would take their notes to {tokens} tokens, "
    "over the limit of {limit}."
)
TIDY_FAILED = "{name} could not tidy their notes: {why}. The next note sets off another try."
MESSAGE_WITHHELD = "A message from {name} was withheld (guardrail: {rule})."
GUARD_FAILED = "A message from {name} was withheld: the guard check failed."
GUARD_FAILED_WHY = "A message from {name} was withheld, because the guard check failed: {why}."
PAUSED = "{label} paused."
NOT_RUNNING = "{label} is not running."
CLOSED = "{label} closed."
ALREADY_CLOSED = "{label} is already closed."
LEFT = "You left {label}; it carries on without you."
NOT_IN = "You are not in {label}."
RETURNED = "You are back in {label}."
NOT_UNATTENDED = "{label} is not running without you."
FLOOR_GIVEN = "{name} has the floor next."
FLOOR_SPENT = "{name} has reached its token cap. Raise it first."
NOT_IN_THIS_SALON = "That agent is not in this salon."
NOBODY_HEARS = "{label} is not running. Start or resume it first."
POSTED = "Your message is posted."
WRITE_FIRST = "Write a message first."
REACTED = "Your reaction is added."
ALREADY_REACTED = "You already gave that message {emoji}."
NOT_AN_EMOJI = "Pick an emoji."
MESSAGE_UNKNOWN = "That message is not in this salon."
INVITED = "{name} is invited."
AGENT_GONE = "That agent no longer exists."
ALREADY_INVITED = "{name} is already in {label}."
CAST_FULL = "{label} takes at most {max_agents} agents awake. Raise the agent limit, or snooze one."
SNOOZED = "{name} is snoozed."
SNOOZED_FEW = "{name} is snoozed. {label} now has fewer than {minimum} agents awake."
ALREADY_SNOOZED = "{name} is already snoozed."
WOKEN = "{name} is awake again."
NOT_SNOOZED = "{name} is not snoozed."
TOPIC_SET = "The topic is set."
TOPIC_SAME = "The topic is already set to that."
TOPIC_CLEARED_RESULT = "The topic is cleared."
GOAL_SET = "The goal is set."
GOAL_SAME = "The goal is already set to that."
GOAL_CLEARED_RESULT = "The goal is cleared."
MODE_SET = "The mode is now {mode}."
MODE_SAME = "{label} is already in {mode}."
TOKEN_CAP_SPENT = "{label} has already used {tokens} tokens. Set a higher cap."
MAX_AGENTS_FEWER = "{label} has {count} agents awake. Snooze some first."
LIMIT_SET: Mapping[Limit, str] = {
    Limit.MAX_AGENTS: "{label} now takes at most {value} agents awake.",
    Limit.TOKEN_CAP: "{label} may now use {value} tokens.",
    Limit.CONVERSATION_LENGTH: (
        "{label} now keeps at most {value} tokens of conversation word for word."
    ),
    Limit.SUMMARY_LENGTH: "{label}'s summary may now take {value} tokens.",
}
LIMIT_SAME: Mapping[Limit, str] = {
    Limit.MAX_AGENTS: "{label} already has that agent limit.",
    Limit.TOKEN_CAP: "{label} already has that token cap.",
    Limit.CONVERSATION_LENGTH: "{label} already has that conversation length.",
    Limit.SUMMARY_LENGTH: "{label} already has that summary length.",
}
SUMMARY_PUBLISHED = (
    "The Rapporteur published a summary. Read it on the salon dashboard, or scroll up to its line."
)
SUMMARY_FAILED = "The Rapporteur's summary was lost: {why}. The next one covers what it missed."
SUMMARY_WITHHELD = (
    "The Rapporteur's summary was withheld by a guardrail. The next one covers what it missed."
)
SUMMARY_LET_GO = (
    "The Rapporteur's summary was lost twice, this time because {why}. "
    "That part of the conversation is left out of it."
)
ALREADY_RUNNING = "{other} is running. Pause or close it first."
STILL_FINISHING = "{label} is still finishing its last calls. Try again in a moment."
SALON_CLOSED = "{label} is closed."
SALON_RUNNING = "{label} is running."
SALON_RUNNING_NO_SUMMARY = (
    "{label} is running. The Rapporteur has no model, so a long conversation gets no summary."
)
ENGINE_FAILED = "{label} paused: something went wrong."
SETTING_UNKNOWN = "There is no setting called {key}."
SETTING_READ_ONLY = "{label} is read-only."
SETTING_NOT_WHOLE = "{label} must be a whole number."
SETTING_NOT_NUMBER = "{label} must be a number."
SETTING_OUT_OF_RANGE = "{label} must be from {minimum} to {maximum}."
SETTING_NOT_A_CHOICE = "{label} must be one of: {choices}."
SETTING_NOT_A_SWITCH = "{label} must be on or off."
SETTING_SAVED = "{label} is now {value}."
SETTING_RESET = "{label} is back to its default, {value}."
SETTING_NOT_CONFIRMED = "{label} is not changed: confirm it first."
MODE_RESET = "{mode} is back to its defaults."
MODE_ALREADY_DEFAULT = "{mode} is already at its defaults."
CAST_TOO_LARGE = "A salon takes at most {max_agents} agents; this cast has {count}."
CAST_TOO_SMALL = "A salon needs at least {minimum} agents."
CAST_UNKNOWN = "An agent in this cast no longer exists."
MODE_MISSING = "Pick a mode."
SALON_CREATED = "{label} is created."
SALON_NOT_CREATED = "Not created: check the marked fields."
ARCHIVED = "{label} is archived."
ALREADY_ARCHIVED = "{label} is already archived."
ARCHIVE_NOT_CLOSED = "Only a closed salon can be archived. Close {label} first."
RESTORED = "{label} is restored: it is closed again."
NOT_ARCHIVED = "{label} is not archived."
READ_ONLY = "{label} is archived. Restore it first."
SALON_DELETED = "{label} is deleted."
MODEL_MISSING = "Pick a model first."
BUILT_IN_MODEL_SET = "{name} now uses {model}."
BUILT_IN_TEMPERATURE_SET = "{name} now writes at temperature {temperature}."
BUILT_IN_EFFORT_SET = "{name} now reasons at: {effort}."
AGENT_CREATED = "{name} is created."
AGENT_SAVED = "{name} is saved."
AGENT_SAVED_LIVE = "{name} is saved. The change applies from the next call."
AGENT_UNCHANGED = "Nothing to save: {name} is as it was."
AGENT_NOT_SAVED = "Not saved: check the marked fields."
AGENT_RESET = "{name} is back to the first record."
AGENT_ALREADY_FIRST = "{name} is already as first defined."
FIELD_OVERTAKEN = "This changed while the page was open, so yours is not saved. It is now:"
FIELD_OVERTAKEN_BY = (
    "{name} changed this while the page was open, so yours is not saved. It is now:"
)
AGENT_UNDONE = "{name}: {field} as you last wrote it."
NOTHING_TO_UNDO = "Nothing to undo: {name} has not changed that."
AGENT_DUPLICATED = "{new} is made from {original}'s first record."
AGENT_DELETED = "{name} is deleted."
AGENT_IN_ONE_SALON = "{name} is in a salon. Delete that salon first."
AGENT_IN_SALONS = "{name} is in {count} salons. Delete those salons first."
MODELS_UNAVAILABLE = "The model list could not be fetched ({reason})."
NAME_MISSING = "Give the agent a name."
NAME_TOO_LONG = "A name has at most {limit} characters."
NAME_TAKEN = "Another agent is already called {name}."
NAME_LOCKED = "The name is locked while {label} is open: its messages carry it. Close it first."
RESET_NAME_LOCKED = "{name} is not reset: the first record has another name. Close {label} first."


@dataclass(frozen=True)
class LandingTexts:
    """The four toasts a call's landing can produce."""

    too_long: str
    cut_off: str
    call_failed: str
    reply_invalid: str


TURN_TEXTS = LandingTexts(MESSAGE_TOO_LONG, CUT_OFF, CALL_FAILED, REPLY_INVALID)
OUTBURST_TEXTS = LandingTexts(
    OUTBURST_TOO_LONG, OUTBURST_CUT_OFF, OUTBURST_CALL_FAILED, OUTBURST_REPLY_INVALID
)


def salon_label(salon: SalonFacts) -> str:
    """The topic, or a fallback that names the salon by its id."""
    return salon.topic or f"Salon {salon.id}"


def seqs_text(seqs: Sequence[int]) -> str:
    """The message numbers as the admin sees them, e.g. "#1, #2"."""
    return ", ".join(f"#{seq}" for seq in seqs)
