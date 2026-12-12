"""The admin's feedback, in words the user sees; never salon content."""

from causeurs.facts.records import SalonFacts

CALL_FAILED = "{name} skipped a turn: the model call failed."
REPLY_INVALID = "{name} skipped a turn: the reply was not valid."
AGENT_SPENT = "{name} is spent: its token cap is reached."
SALON_CAP = "{label} paused: the salon's token cap is reached."
MESSAGE_TOO_LONG = (
    "{name} skipped a turn: the message was {tokens} tokens, over the max length of {limit}."
)


def salon_label(salon: SalonFacts) -> str:
    """The topic, or a fallback that names the salon by its id."""
    return salon.topic or f"Salon {salon.id}"
