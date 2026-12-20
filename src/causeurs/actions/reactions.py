"""Reacting: one emoji to one existing message."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.prompts.reply import Reply
from causeurs.rules.reactions import may_react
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
_MIDDLING = 5


def is_emoji(text: str) -> bool:
    """1 to 16 characters, none of them ASCII. Enough to keep words out of reactions."""
    return 0 < len(text) <= _MAX_EMOJI_LENGTH and all(ord(ch) >= _ASCII_LIMIT for ch in text)


def _felt(ctx: ActionContext, reply: Reply) -> dict[int, tuple[int, bool]]:
    """What the agent made of each message it reacts to: its relevance, and whether it challenged.

    From the agent's own reports: those in this reply, and those it has made before."""
    seqs = {item.message for item in reply.reactions}
    felt = {
        report.message_seq: (report.relevance, report.challenged)
        for report in salon_store.reports(ctx.salon.id, seqs)
        if report.agent_id == ctx.agent.id
    }
    for item in reply.reports:
        if item.message in ctx.heard:
            felt.setdefault(item.message, (item.relevance, item.challenged))
    return felt


def apply(ctx: ActionContext, reply: Reply) -> None:
    """React to existing messages; unknown messages, non-emoji, one's own and those already
    reacted to are skipped, and so is one that comes too soon for how little it matters."""
    reacted = salon_store.reacted_seqs(ctx.salon.id, ctx.agent.id)
    felt = _felt(ctx, reply)
    for item in reply.reactions:
        message = salon_store.find_message(ctx.salon.id, item.message)
        if message is None or not is_emoji(item.emoji):
            continue
        if message.author_id == ctx.agent.id or message.seq in reacted:
            continue
        relevance, challenged = felt.get(message.seq, (_MIDDLING, False))
        since = message.seq - max(reacted) if reacted else None
        reached = challenged or ctx.agent.id in message.mention_ids
        if not may_react(since, ctx.reaction_rest, relevance, reached):
            continue
        ctx.recorder.add_reaction(item.message, ctx.agent, item.emoji)
        reacted.add(message.seq)


ACTION = Action(SPEC, apply)
