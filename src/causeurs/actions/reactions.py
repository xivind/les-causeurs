"""Reacting: one emoji to one existing message."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.prompts.reply import Reply
from causeurs.store import salon as salon_store

SPEC = ActionSpec(
    "reactions",
    (
        '  "reactions": [{"message": the number of a message, "emoji": "any emoji that fits'
        ' your reaction and your temperament"}]',
    ),
    frozenset({UsageKind.SPEAKING, UsageKind.LISTENING}),
)

_MAX_EMOJI_LENGTH = 16
_ASCII_LIMIT = 128


def is_emoji(text: str) -> bool:
    """1 to 16 characters, none of them ASCII. Enough to keep words out of reactions."""
    return 0 < len(text) <= _MAX_EMOJI_LENGTH and all(ord(ch) >= _ASCII_LIMIT for ch in text)


def apply(ctx: ActionContext, reply: Reply) -> None:
    """React to existing messages; unknown messages, non-emoji and one's own are skipped, and so
    is a message too soon after the last one the agent reacted to."""
    last = salon_store.last_reacted(ctx.salon.id, ctx.agent.id)
    for item in reply.reactions:
        message = salon_store.find_message(ctx.salon.id, item.message)
        if message is None or not is_emoji(item.emoji):
            continue
        if message.author_id == ctx.agent.id:
            continue
        if last is not None and item.message - last <= ctx.reaction_rest:
            continue
        ctx.recorder.add_reaction(item.message, ctx.agent, item.emoji)
        last = item.message


ACTION = Action(SPEC, apply)
