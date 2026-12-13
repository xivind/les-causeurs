"""Reporting on what one heard: one private report per message, at most."""

from causeurs.actions.base import Action, ActionContext
from causeurs.facts.actions import ActionSpec
from causeurs.facts.enums import UsageKind
from causeurs.facts.records import ReportFacts
from causeurs.prompts.reply import Reply

REPORTS_LINE = (
    '  "reports": [{"message": the number of a message you heard, "relevance": 0 to 10, '
    '"challenged": true or false, "stance": "agree", "disagree" or "neither", '
    '"thread": "answers", "forks", "repeats" or "ignores", "moved": true or false, '
    '"tone": "calm", "sharp", "personal", "humiliating" or "threatening"}]'
)

SPEC = ActionSpec("reports", (REPORTS_LINE,), frozenset({UsageKind.LISTENING}))


def apply(ctx: ActionContext, reply: Reply) -> None:
    """Store one report per heard message; unknown and repeated messages are skipped."""
    seen: set[int] = set()
    for item in reply.reports:
        if item.message not in ctx.heard or item.message in seen:
            continue
        seen.add(item.message)
        ctx.recorder.add_report(
            ctx.agent,
            ReportFacts(
                message_seq=item.message,
                agent_id=ctx.agent.id,
                relevance=item.relevance,
                challenged=item.challenged,
                stance=item.stance,
                thread=item.thread,
                moved=item.moved,
                tone=item.tone,
            ),
        )


ACTION = Action(SPEC, apply)
