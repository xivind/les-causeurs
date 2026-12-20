"""When an agent may react: at once to what reaches it, and the less it cares the later."""

RELEVANCE_SCALE = 10


def wait_between(rest: int, relevance: int) -> int:
    """How many messages pass before one of that relevance earns a reaction.

    The setting is the wait at middling relevance: none at 10, twice as long at 0."""
    return round(rest * 2 * (RELEVANCE_SCALE - relevance) / RELEVANCE_SCALE)


def may_react(since: int | None, rest: int, relevance: int, reached: bool) -> bool:
    """Whether the agent may react to a message that many messages after its last reaction;
    one that names or challenges it has reached it, and waits for nothing."""
    return reached or since is None or since > wait_between(rest, relevance)
