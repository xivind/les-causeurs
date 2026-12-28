"""Taking notes: what to remember from this salon, and what to know about the subject."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.prompts.reply import Reply

SPEC = ActionSpec(
    "notes",
    (
        '  "note": null, which is nearly always right, or {"kind": "memory", '
        '"text": "one short sentence"}',
    ),
    frozenset({UsageKind.SPEAKING, UsageKind.LISTENING}),
    switch="takes_notes",
    guide=(
        "# Your notes\n"
        "You may keep a note, but seldom: most messages are not worth one, and neither is what "
        "your notes already say. When something strikes you, note that one thing, in one short "
        "sentence. Would it make sense to someone who was not there? Then its kind is knowledge. "
        "If not, it is memory: what happened, who said it, what you made of it. You will read "
        "your notes in other salons, so name the people and the subject. No one else ever sees "
        "them."
    ),
)


def apply(ctx: ActionContext, reply: Reply) -> None:
    """Store the note the reply carries, if any."""
    if reply.note is not None:
        ctx.recorder.note(ctx.agent, f"{reply.note.kind}_notes", reply.note.text, ctx.notes_limit)


ACTION = Action(SPEC, apply)
