"""What an agent reads about its notes and its changes, and what the screens say of them."""

from collections.abc import Mapping

from causeurs.facts.enums import ChangeKind, ChangeRefusal
from causeurs.facts.records import TRAITS, ChangeFacts
from causeurs.texts.agents import FIELD_LABELS

KNOWLEDGE_NOTES_HEADER = "# What you have noted about the subjects"
MEMORY_HEADER = "# What you remember"
MEMORY_NOTES_HEADER = "# What you have noted from your salons"
NOTHING_HELD = "Nothing now."
CAME_WITH_NOTHING = "nothing"
VIEW_HISTORY = (
    "You came in holding:\n{yours}\n{who} moved you to what stands above. Your reason: {reason}"
)
TRAIT_HISTORY = " You came in at {yours}. Your reason: {reason}"
NEW_MEMORY_NOTE = "You have noted, to remember: {note}"
NEW_KNOWLEDGE_NOTE = "You have noted, about the subject: {note}"
NEW_VIEW = "You have changed your {field}. This now holds, in place of what stands above:\n{now}"
NEW_TRAIT = "You have changed your {field}: it is now {now}. {text}"
CHANGE_NOT_MADE = "The change you asked for was not made: {why} You are as you were."
TIDY_SYSTEM = (
    "You are {name}, a guest in salons where people talk about a subject. Between the talk you "
    "tidy your own notes, because they have grown too long to carry along. No one else reads "
    "them.\n\n"
    "Write both kinds anew. Memory is what happened to you: who said what, and what you made of "
    "them. Knowledge is what you have learned about the subjects, whoever was there.\n"
    "Keep what matters to you, given who you are. Do not only shorten: where several notes point "
    "the same way, write down what they add up to. Keep who said what. Drop what is settled, "
    "stale or said twice. Never make up anything that is not in your notes.\n"
    'Write short lines, each starting with "- " and saying one thing: about {lines} lines in all, '
    "both kinds together. Write them once, straight into your answer. Do not count words: a line "
    "more or less does no harm.\n\n"
    'Reply with one JSON object and nothing else: {{"memory": "your memory, as lines", '
    '"knowledge": "your knowledge, as lines"}}.'
)
TIDY_YOURS = "# What you were given to remember (it stays as it is; do not repeat it)"
TIDY_MEMORY = "# Your memory notes"
TIDY_KNOWLEDGE = "# Your knowledge notes"
TIDY_NONE = "(none)"
REFUSALS: Mapping[ChangeRefusal, str] = {
    ChangeRefusal.UNKNOWN_FIELD: (
        "you can change only your positions, motivation, assumptions and temperament."
    ),
    ChangeRefusal.NO_REASON: "you gave no reason.",
    ChangeRefusal.NO_MESSAGE: (
        "you did not name, by its number, a message by someone else that moved you."
    ),
    ChangeRefusal.NO_SUCH_LINE: "the line you give up is not among yours.",
    ChangeRefusal.NOTHING_NEW: "it would have changed nothing.",
    ChangeRefusal.TOO_LONG: "that text, or your reason, would have been too long.",
    ChangeRefusal.NOT_A_NUMBER: "a trait needs a whole number.",
    ChangeRefusal.TOO_FAR_AT_ONCE: "a trait moves only a little at a time.",
    ChangeRefusal.OUT_OF_REACH: "that is further than you can go from who you are.",
    ChangeRefusal.TOO_SOON: "it is too soon after your last change of temperament.",
}
_VIEW_MARKS: Mapping[str, str] = {
    "positions": "Changed a position",
    "motivation": "Changed their motivation",
    "assumptions": "Changed an assumption",
}


def mark_words(change: ChangeFacts) -> str:
    """The few words the mark by the agent's name says of its newest record."""
    if change.kind is ChangeKind.NOTED:
        return "Took a note"
    if change.kind is ChangeKind.TIDIED:
        return "Tidied their notes"
    if change.field in TRAITS:
        return f"{FIELD_LABELS[change.field]} {change.before} to {change.after}"
    return _VIEW_MARKS[change.field]
