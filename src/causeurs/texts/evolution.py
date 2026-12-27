"""What an agent reads about its notes and its changes, and what the screens say of them."""

from collections.abc import Mapping

from causeurs.facts.enums import ChangeRefusal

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
