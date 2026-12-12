"""The hand: asking for the floor later, or lowering it."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.prompts.reply import Reply

SPEC = ActionSpec(
    "hand",
    ('  "hand": "up" to ask for the floor later, "down" to lower your hand, or null',),
)


def apply(ctx: ActionContext, reply: Reply) -> None:
    if reply.hand is not None:
        ctx.recorder.set_hand(ctx.agent, raised=reply.hand == "up")


ACTION = Action(SPEC, apply)
