"""The actions a reply can carry, each one module: a spec and how to apply it."""

from causeurs.actions import hand, message, reactions, reports
from causeurs.actions.base import Action, ActionContext
from causeurs.actions.message import resolve_mentions
from causeurs.actions.reactions import is_emoji
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.prompts.reply import Reply

__all__ = [
    "ACTIONS",
    "SPECS",
    "Action",
    "ActionContext",
    "apply_reply",
    "is_emoji",
    "resolve_mentions",
]

ACTIONS: tuple[Action, ...] = (
    message.ACTION,
    reactions.ACTION,
    hand.ACTION,
    reports.ACTION,
)
SPECS: tuple[ActionSpec, ...] = tuple(action.spec for action in ACTIONS)


def apply_reply(ctx: ActionContext, reply: Reply, call: UsageKind = UsageKind.SPEAKING) -> None:
    for action in ACTIONS:
        if call in action.spec.calls:
            action.apply(ctx, reply)
