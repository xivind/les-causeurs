"""What the summary command offers and prints."""

PROG = "causeurs.sh summary"
DESCRIPTION = (
    "Have the Rapporteur sum up a stored conversation from its start, and print what it wrote. "
    "It costs tokens. It works on a copy of the database: no salon changes."
)
SALON_HELP = "the salon's number, as in its address: /salons/3 is 3"
MODEL_HELP = "model name, as the endpoint lists it; the Rapporteur's own when left out"
LENGTH_HELP = "summary length in tokens; the salon's own when left out"
PARTS_HELP = "how many summaries to write, each building on the one before (default %(default)s)"
NOT_POSITIVE = "must be a whole number above 0"

NO_SALON = "no salon has the number {salon_id}"
NO_MODEL = "the Rapporteur has no model; name one with --model"
NOTHING_SAID = "nothing has been said in that salon"

HEADING = "Summary {number}, of #{first} to #{last}, by {model}. This can take a minute or more."
LOST = "The app would not keep this one: {why}."
LOST_DETAIL = "The app would not keep this one: {why} ({detail})."
FIGURES = (
    "{prompt_tokens} tokens in, {completion_tokens} out ({reasoning_tokens} of them reasoning), "
    "{seconds:.1f} s"
)
