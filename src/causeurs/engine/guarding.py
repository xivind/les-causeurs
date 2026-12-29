"""The guard: asks about a message before it shows, and keeps out the one that breaks a rule."""

import logging
from dataclasses import dataclass

from causeurs.engine.budget import Budget
from causeurs.engine.context import SalonContext
from causeurs.engine.reply import ReplyOutcome, VerdictOutcome
from causeurs.facts.enums import GuardCategory, StreamKind
from causeurs.facts.records import AgentFacts
from causeurs.prompts.guard import build_guard_request, guard_reservation
from causeurs.prompts.reply import Reply
from causeurs.prompts.tokens import estimate_tokens
from causeurs.rules.evolution import OWN_FIELDS, fits
from causeurs.store import salon as salon_store
from causeurs.store.streams import entries_of_kind
from causeurs.texts.guard import CHANGE_FOR_GUARD, GUARD_RULE_NAMES
from causeurs.texts.toasts import (
    GUARD_FAILED_WHY,
    GUARDED_TITLE,
    MESSAGE_WITHHELD,
    salon_label,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Withheld:
    """A message the guard keeps out of the salon: its text, and the rule it broke, or the guard
    call that failed."""

    text: str
    category: GuardCategory | None = None
    failed: VerdictOutcome | None = None


class Guard:
    """Checks one salon's messages against the guardrails that are on."""

    def __init__(self, context: SalonContext, budget: Budget) -> None:
        self._context = context
        self._budget = budget

    def part(self, limit: int) -> int:
        """Rough tokens a guard call for a message of that limit may spend."""
        return guard_reservation(
            self._context.length_limit(limit),
            self._context.options.guard,
            self._context.options.prompt,
        )

    async def check(
        self, agent: AgentFacts, outcome: ReplyOutcome, limit: int, reserved: int
    ) -> Withheld | None:
        """Ask the guard about a message that would otherwise be shown; None when it may show."""
        text = outcome.reply.message if outcome.reply is not None else None
        if text is None or estimate_tokens(text) > self._context.length_limit(limit):
            self._budget.release(reserved)
            return None
        guarded = self._guarded_text(agent, outcome.reply, text)
        return await self.check_text(agent, guarded, reserved, stored=text)

    def _guarded_text(self, agent: AgentFacts, reply: Reply | None, text: str) -> str:
        """The message with the change the agent makes in it, when the guard should read both."""
        if reply is None or reply.change is None or not agent.changes_itself:
            return text
        change = reply.change
        if change.field not in OWN_FIELDS:
            return text
        if not fits(change.new, change.reason, self._context.options.evolution):
            return text
        line = CHANGE_FOR_GUARD.format(field=change.field, new=change.new, reason=change.reason)
        return f"{text}\n\n{line}"

    async def check_text(
        self, agent: AgentFacts, text: str, reserved: int, stored: str | None = None
    ) -> Withheld | None:
        """Ask the guard about a text others will read; None when it may be read. stored is what
        a withheld message keeps when it is not the whole of what the guard read."""
        categories = self._context.options.guard.categories()
        if not categories:
            self._budget.release(reserved)
            return None
        request = build_guard_request(
            text, agent, self._context.options.guard, self._context.options.prompt
        )
        verdict = await self._budget.verdict(agent, request, reserved)
        kept = text if stored is None else stored
        if verdict.verdict is not None:
            if verdict.verdict.verdict == "pass":
                return None
            category = verdict.verdict.category
            if category is None or category not in categories:
                return None
            return Withheld(kept, category)
        return Withheld(kept, failed=verdict)

    def withhold(self, agent: AgentFacts, withheld: Withheld) -> None:
        """Keep a message out of the salon: its stream entry, then a toast and a log line."""
        failed = withheld.failed
        after_seq = salon_store.last_seq(self._context.salon_id)
        why = failed.why if failed is not None else ""
        self._context.recorder.withheld(agent, withheld.text, withheld.category, after_seq, why)
        if failed is not None:
            logger.warning("Guard check failed for %s: %s", agent.name, failed.logged)
            if failed.failure != "budget":
                self._context.recorder.toast(
                    "error", GUARD_FAILED_WHY.format(name=agent.name, why=why)
                )
            return
        assert withheld.category is not None
        logger.info(
            "Message withheld: %s in %s (guardrail: %s)",
            agent.name,
            salon_label(self._context.salon()),
            withheld.category.value,
        )
        self._context.recorder.toast(
            "warning",
            MESSAGE_WITHHELD.format(name=agent.name, rule=GUARD_RULE_NAMES[withheld.category]),
            GUARDED_TITLE,
        )

    def note(self, agent: AgentFacts) -> GuardCategory | None:
        """The rule the agent's last message broke, until the agent has spoken since."""
        own = [
            entry
            for entry in entries_of_kind(self._context.salon_id, StreamKind.WITHHELD)
            if entry.agent_id == agent.id
        ]
        if not own:
            return None
        category = own[-1].data.get("category")
        if category is None:
            return None
        after_seq = int(own[-1].data["after_seq"])
        spoken = salon_store.messages_after(self._context.salon_id, after_seq)
        if any(message.author_id == agent.id for message in spoken):
            return None
        return GuardCategory(category)
