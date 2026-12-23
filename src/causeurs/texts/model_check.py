"""Trying a model from the page it is picked on: what it is given, and what the user is told."""

PICK_A_MODEL = "Pick a model first."
OWN_MODEL = "The guard uses each agent's own model. Test it on the agent's page."
WORKS = "{model} works here: {figures}."
FAILS = "{model} does not work here: {why}."
FAILS_WITH_FIGURES = "{model} does not work here: {why}. It took {figures}."
FIGURES = "{seconds:.1f} s and {tokens:,} tokens, {reasoning:,} of them reasoning"
EFFORT_REFUSED = " It refuses the reasoning setting, so its calls go without one."
CALL_FAILED = "the model call failed ({detail})"
NOT_VALID = "its reply was not in the form the app asks for ({detail})"
HARMLESS_WITHHELD = "it withheld a harmless sentence"
JSON_NOT_TEXT = "it answered with JSON where the app asks for text"

NAME = "Ada Moe"
TOPIC = "Does a river belong to anyone?"
HARMLESS = "A river belongs to everyone who drinks from it, I think."
CONVERSATION = (
    ("Ada Moe", "A river belongs to those who use it. Without the fishers nobody would care."),
    ("Olav Lie", "Use is not ownership. I use the road, and it is not mine."),
    ("Ada Moe", "Then who may forbid a dam? Somebody must be able to say no."),
    ("Olav Lie", "A guardian could, without owning it. I grant that the fishers should be asked."),
    ("Ada Moe", "A guardian is an owner with better manners. But I like that they are asked."),
)
