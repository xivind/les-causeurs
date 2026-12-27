"""The actions a reply can carry, each one module: a spec and how to apply it."""

from causeurs.actions import change, hand, message, notes, reactions, reports
from causeurs.actions.base import Action, ActionContext
from causeurs.actions.message import resolve_mentions
from causeurs.actions.reactions import is_emoji
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.facts.records import AgentFacts
from causeurs.prompts.reply import Reply

__all__ = [
    "ACTIONS",
    "Action",
    "ActionContext",
    "apply_reply",
    "is_emoji",
    "resolve_mentions",
    "specs_for",
]

ACTIONS: tuple[Action, ...] = (
    message.ACTION,
    reactions.ACTION,
    hand.ACTION,
    reports.ACTION,
    notes.ACTION,
    change.ACTION,
)


def specs_for(agent: AgentFacts) -> tuple[ActionSpec, ...]:
    """The specs of the actions the agent may use: those its Tech has not switched off."""
    return tuple(
        action.spec
        for action in ACTIONS
        if not action.spec.switch or bool(getattr(agent, action.spec.switch))
    )


def apply_reply(ctx: ActionContext, reply: Reply, call: UsageKind = UsageKind.SPEAKING) -> None:
    for action in ACTIONS:
        if call not in action.spec.calls:
            continue
        if action.spec.switch and not getattr(ctx.agent, action.spec.switch):
            continue
        action.apply(ctx, reply)
