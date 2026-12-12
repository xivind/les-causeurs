"""Speaking: the message, its quote and its @-mentions."""

from collections.abc import Sequence

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.records import AgentFacts
from causeurs.prompts.reply import Reply
from causeurs.store import salon as salon_store

SPEC = ActionSpec(
    "message",
    (
        '  "message": "what you say to the salon, or null to stay silent"',
        '  "quote": the number of a message you quote, or null',
        '  "mentions": ["names of the people you address with @"]',
    ),
)


def resolve_mentions(
    names: Sequence[str], cast: Sequence[AgentFacts], author: AgentFacts | None
) -> list[AgentFacts]:
    """Agents whose full name or first name matches, ignoring case and a leading "@".

    Unknown names are left out; so is the author, unless the author is None (the human
    Chair), who is never left out. The result follows the cast's order.
    """
    wanted = {name.strip().lstrip("@").strip().casefold() for name in names}
    found = []
    for agent in cast:
        if author is not None and agent.id == author.id:
            continue
        full = agent.name.casefold()
        first = agent.name.split(" ", 1)[0].casefold()
        if full in wanted or first in wanted:
            found.append(agent)
    return found


def apply(ctx: ActionContext, reply: Reply) -> None:
    """Post the message with its quote and @-mentions; in Chair-led a mention raises a hand."""
    if reply.message is None:
        return
    quoted = (
        salon_store.find_message(ctx.salon.id, reply.quote) if reply.quote is not None else None
    )
    mentions = resolve_mentions(reply.mentions, ctx.cast, ctx.agent)
    ctx.recorder.post_message(
        ctx.agent,
        reply.message,
        quote_seq=quoted.seq if quoted is not None else None,
        mention_ids=[agent.id for agent in mentions],
        beat=ctx.beat,
    )
    if ctx.preset_raises_hand:
        for agent in mentions:
            ctx.recorder.set_hand(agent, raised=True)


ACTION = Action(SPEC, apply)
