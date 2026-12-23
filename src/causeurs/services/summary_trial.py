"""Trying the Rapporteur on a stored conversation, outside any salon that runs."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace

from causeurs.clock import Clock
from causeurs.engine.reply import UsageNumbers, get_text
from causeurs.facts.enums import AgentKind
from causeurs.llm.client import ModelClient
from causeurs.prompts.conversation import oldest_within
from causeurs.prompts.summary import build_summary_request
from causeurs.services.tuning import current_tuning
from causeurs.store import salon as salon_store
from causeurs.store.agents import built_in
from causeurs.texts.summary_trial import NO_MODEL, NO_SALON, NOTHING_SAID


class TrialRefused(Exception):
    """There is nothing to try: no such salon, no model, or nothing said."""


@dataclass(frozen=True)
class TrialPart:
    """The part of the conversation about to be summed up, and by which model."""

    model: str
    first_seq: int
    last_seq: int


@dataclass(frozen=True)
class TrialSummary:
    """What the Rapporteur wrote about a part; lost says why the app would not keep it."""

    part: TrialPart
    text: str
    lost: str
    detail: str | None
    usage: UsageNumbers
    seconds: float


class SummaryTrial:
    """Sums up a salon's conversation from its start, as the engine would, and stores nothing."""

    def __init__(self, client: ModelClient, clock: Clock) -> None:
        self._client = client
        self._clock = clock

    async def run(
        self, salon_id: int, parts: int, model: str | None = None, length: int | None = None
    ) -> AsyncIterator[TrialPart | TrialSummary]:
        """Up to that many summaries, each of the next part and the summary before it; each part
        is told before its call, which can be slow. A model
        or a summary length given here stands in for the stored one."""
        salon = salon_store.find_salon(salon_id)
        if salon is None:
            raise TrialRefused(NO_SALON.format(salon_id=salon_id))
        rapporteur = built_in(AgentKind.RAPPORTEUR)
        rapporteur = replace(rapporteur, model=model or rapporteur.model)
        if not rapporteur.model:
            raise TrialRefused(NO_MODEL)
        events = salon_store.events_from(salon_id, 1)
        if not events:
            raise TrialRefused(NOTHING_SAID)
        settings = current_tuning().prompt
        cast = [member.agent for member in salon_store.cast(salon_id)]
        summary_length = length or salon.summary_max_tokens
        summary = ""
        for _ in range(parts):
            if not events:
                return
            window = oldest_within(events, salon.conversation_max_tokens, settings)
            events = events[len(window) :]
            so_far = replace(
                salon,
                summary_max_tokens=summary_length,
                stretch=replace(salon.stretch, summary=summary),
            )
            request = build_summary_request(rapporteur, so_far, cast, window, settings)
            part = TrialPart(rapporteur.model, window[0].seq, window[-1].seq)
            yield part
            started = self._clock.now()
            outcome = await get_text(self._client, request)
            seconds = (self._clock.now() - started).total_seconds()
            lost = outcome.lost_because(settings.length_limit(summary_length))
            yield TrialSummary(
                part,
                outcome.text or "",
                lost,
                outcome.detail,
                outcome.usage,
                seconds,
            )
            if not lost:
                summary = outcome.text or ""
