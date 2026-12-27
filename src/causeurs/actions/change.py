"""Changing itself: an agent moves its views and its temperament, by the rules of change."""

from datetime import datetime

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import (
    AgentKind,
    AuthorKind,
    ChangeAuthor,
    ChangeKind,
    ChangeRefusal,
)
from causeurs.facts.records import TRAITS, Cause
from causeurs.prompts.reply import Reply
from causeurs.rules.evolution import (
    OWN_FIELDS,
    VIEWS,
    Standing,
    Wish,
    judge,
    value_of,
    yours,
)
from causeurs.store import salon as salon_store
from causeurs.store.agents import get_agent
from causeurs.store.evolution import standing_changes

SPEC = ActionSpec(
    "change",
    (
        '  "change": null, which is nearly always right, or {"field": "positions", '
        '"old": "the line you give up", "new": "what you hold instead", "moved_by": 12, '
        '"reason": "why, in a sentence"}',
    ),
    switch="changes_itself",
    guide=(
        "# Changing yourself\n"
        "You may change, as people do, but seldom: one thing at a time, when you speak, and "
        "with a reason. The field is positions, motivation, assumptions, politeness, intensity, "
        "verbosity, curiosity or contrarianism.\n"
        "- Your positions, motivation and assumptions change when someone's argument moves you. "
        "Give that message's number in moved_by. That others agree is no argument, and holding "
        "on to a view is as honourable as conceding it.\n"
        "- Your temperament changes through what you have been through. Leave moved_by null, "
        "and give the new number in new, at most {trait_step} away from the present one.\n"
        "In positions and assumptions you change one line. Give the line as it stands in old, "
        "and the new one in new. Leave new null to let a line go, or old null to add one. For "
        "motivation, leave old null and give the whole new text in new.\n"
        "When you change your mind, say so in your message."
    ),
)


def _moved_by(ctx: ActionContext, agent_id: int, seq: int | None) -> tuple[bool, str]:
    """Whether that message may have moved the agent, and its author's name."""
    if seq is None:
        return False, ""
    message = salon_store.find_message(ctx.salon.id, seq)
    if message is None or message.author_id == agent_id:
        return False, ""
    if message.author_kind is AuthorKind.CHAIR:
        return True, message.author_name
    if (
        message.author_kind is AuthorKind.AGENT
        and message.author_id is not None
        and get_agent(message.author_id).kind is AgentKind.MEMBER
    ):
        return True, message.author_name
    return False, ""


def _messages_since(agent_id: int, now: datetime) -> int | None:
    """Messages the agent wrote since its newest trait change, this change's own not counted."""
    for record in standing_changes(agent_id):
        if (
            record.kind is ChangeKind.CHANGED
            and record.author is ChangeAuthor.AGENT
            and record.field in TRAITS
        ):
            count = salon_store.messages_since(agent_id, record.created_at)
            return count - 1 if now > record.created_at else count
    return None


def apply(ctx: ActionContext, reply: Reply) -> None:
    """Judge the change the reply asks for and record it, or why it was refused."""
    change = reply.change
    if change is None or reply.message is None:
        return
    agent = get_agent(ctx.agent.id)
    records = standing_changes(agent.id)
    now = ctx.recorder.clock.now()
    if change.field in OWN_FIELDS:
        present = value_of(agent, change.field)
        written = yours(records, change.field)
    else:
        present = written = ""
    moved, mover = _moved_by(ctx, agent.id, change.moved_by)
    standing = Standing(present, written, moved, _messages_since(agent.id, now))
    wish = Wish(change.field, change.old, change.new, change.reason)
    result = judge(wish, standing, ctx.evolution)
    if isinstance(result, ChangeRefusal):
        ctx.recorder.change_refused(agent, result)
        return
    cause = (
        Cause(change.reason, change.moved_by, mover)
        if change.field in VIEWS
        else Cause(change.reason)
    )
    ctx.recorder.changed_itself(agent, result, cause)


ACTION = Action(SPEC, apply)
