"""Action handlers: each field of the structured reply maps to one handler.

Adding an action is one field in Reply and one handler here.
"""

from collections.abc import Callable, Sequence

from causeurs.prompts.reply import Reply
from causeurs.room import Room
from causeurs.store.agents import Agent

Handler = Callable[[Room, Agent, Reply, int, bool], None]

_MAX_EMOJI_LENGTH = 16
_ASCII_LIMIT = 128


def resolve_mentions(names: Sequence[str], cast: Sequence[Agent], author: Agent) -> list[Agent]:
    """Agents whose full name or first name matches, ignoring case and a leading "@".

    Unknown names and the author are left out; the result follows the cast's order.
    """
    wanted = {name.strip().lstrip("@").strip().casefold() for name in names}
    found = []
    for agent in cast:
        if agent.id == author.id:
            continue
        full = agent.name.casefold()
        first = agent.name.split(" ", 1)[0].casefold()
        if full in wanted or first in wanted:
            found.append(agent)
    return found


def is_emoji(text: str) -> bool:
    """1 to 16 characters, none of them ASCII. Enough to keep words out of reactions."""
    return 0 < len(text) <= _MAX_EMOJI_LENGTH and all(ord(ch) >= _ASCII_LIMIT for ch in text)


def handle_message(
    room: Room, agent: Agent, reply: Reply, beat: int, mention_raises_hand: bool
) -> None:
    """Post the message with its quote and @-mentions; in Chair-led a mention raises a hand."""
    if reply.message is None:
        return
    quoted = room.find_message(reply.quote) if reply.quote is not None else None
    mentions = resolve_mentions(reply.mentions, room.cast(), agent)
    room.post_message(
        agent,
        reply.message,
        quote_seq=quoted.seq if quoted is not None else None,
        mentions=mentions,
        beat=beat,
    )
    if mention_raises_hand:
        for other in mentions:
            room.set_hand(other, raised=True)


def handle_reactions(
    room: Room, agent: Agent, reply: Reply, beat: int, mention_raises_hand: bool
) -> None:
    """React to existing messages; unknown messages and non-emoji are skipped."""
    for item in reply.reactions:
        message = room.find_message(item.message)
        if message is not None and is_emoji(item.emoji):
            room.add_reaction(message, agent, item.emoji)


def handle_hand(
    room: Room, agent: Agent, reply: Reply, beat: int, mention_raises_hand: bool
) -> None:
    if reply.hand is not None:
        room.set_hand(agent, raised=reply.hand == "up")


HANDLERS: tuple[Handler, ...] = (handle_message, handle_reactions, handle_hand)


def apply_reply(
    room: Room, agent: Agent, reply: Reply, beat: int, mention_raises_hand: bool
) -> None:
    for handler in HANDLERS:
        handler(room, agent, reply, beat, mention_raises_hand)
