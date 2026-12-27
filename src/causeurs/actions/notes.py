"""Taking notes: what to remember from this salon, and what to know about the subject."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.prompts.reply import Reply

SPEC = ActionSpec(
    "notes",
    (
        '  "memory_note": "what you want to remember from this salon, in a sentence or two, or null"',  # noqa: E501  # the plan's exact shape line
        '  "knowledge_note": "what you have learned about the subject, in a sentence or two, or null"',  # noqa: E501  # the plan's exact shape line
    ),
    frozenset({UsageKind.SPEAKING, UsageKind.LISTENING}),
    switch="takes_notes",
    guide=(
        "# Your notes\n"
        "When something strikes you as worth keeping, note it at once. Most messages are not "
        "worth a note. Ask yourself: would it make sense to someone who was not there? If it "
        "would, it is a knowledge_note. If not, it is a memory_note: what happened, who said it, "
        "what you made of it. You will read your notes in other salons, so name the people and "
        "the subject. No one else ever sees them."
    ),
)


def apply(ctx: ActionContext, reply: Reply) -> None:
    """Store each note the reply carries, in the order the prompt gives them."""
    for field, note in (
        ("memory_notes", reply.memory_note),
        ("knowledge_notes", reply.knowledge_note),
    ):
        if note is not None:
            ctx.recorder.note(ctx.agent, field, note, ctx.notes_limit)


ACTION = Action(SPEC, apply)
