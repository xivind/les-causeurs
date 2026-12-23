"""Trying a model in the role it is picked for: one real call of the kind that role makes."""

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from causeurs.actions import SPECS
from causeurs.catalog.blueprint import apply_fields
from causeurs.catalog.records import AgentTech
from causeurs.clock import Clock
from causeurs.engine.reply import RepairBudget, UsageNumbers, get_reply, get_text, get_verdict
from causeurs.facts.enums import AgentKind, EventKind, Hue, Mode, SalonState
from causeurs.facts.records import (
    AgentFacts,
    AgentProfile,
    Blueprint,
    SalonEventFacts,
    SalonFacts,
    Stretch,
)
from causeurs.llm.client import ModelClient
from causeurs.prompts.builder import PromptInput, build_request
from causeurs.prompts.guard import build_guard_request
from causeurs.prompts.summary import build_summary_request
from causeurs.prompts.tokens import estimate_tokens
from causeurs.services.tuning import current_tuning
from causeurs.store.agents import built_in
from causeurs.texts import model_check as texts
from causeurs.texts.toasts import SUMMARY_CUT_OFF, SUMMARY_TOO_LONG

logger = logging.getLogger(__name__)

TECH_FIELDS = ("model", "temperature", "max_tokens", "reasoning_effort")
NO_REPAIR = RepairBudget(lambda _: False, lambda _: None)


@dataclass(frozen=True)
class CheckResult:
    """Whether the model did what its role asks, and the line that says so; tested is False when
    no call was made."""

    ok: bool
    text: str
    tested: bool = True


class ModelCheck:
    """Tries a model as an agent, as the guard or as the Rapporteur. Nothing is stored, and a
    reply that does not fit is not repaired: the test shows what the model does by itself."""

    def __init__(self, client: ModelClient, clock: Clock) -> None:
        self._client = client
        self._clock = clock

    async def agent(self, fields: Mapping[str, str]) -> CheckResult:
        """One turn as the first speaker in a salon, with the fields given and the stored
        defaults for the rest."""
        tuning = current_tuning()
        given = {name: fields[name] for name in TECH_FIELDS if name in fields}
        blueprint, refusals = apply_fields(_blank(tuning.agent), given)
        if refusals:
            return CheckResult(False, next(iter(refusals.values())), tested=False)
        if not blueprint.model:
            return CheckResult(False, texts.PICK_A_MODEL, tested=False)
        agent = _agent(blueprint)
        prompt = PromptInput(
            agent,
            _salon(),
            others=(),
            events=(),
            hand_raised=False,
            glasl_ceiling=tuning.presets[Mode.FREE_FLOOR].arc.glasl_ceiling,
            guardrails=tuning.guard.categories(),
        )
        started = self._clock.now()
        outcome = await get_reply(
            self._client, build_request(prompt, SPECS, tuning.prompt), NO_REPAIR
        )
        why = _failure(outcome.failure, outcome.detail, outcome.usage)
        message = outcome.reply.message if outcome.reply is not None else None
        limit = tuning.prompt.length_limit(agent.max_tokens)
        if message is not None and estimate_tokens(message) > limit:
            why = SUMMARY_TOO_LONG.format(tokens=estimate_tokens(message), limit=limit)
        return self._result(agent.model, why, outcome.usage, started, outcome.reasoning_dropped)

    async def guard(self) -> CheckResult:
        """A verdict on a harmless sentence, by the guard's stored model."""
        tuning = current_tuning()
        if not tuning.guard.model:
            return CheckResult(False, texts.PICK_A_MODEL, tested=False)
        author = _agent(_blank(tuning.agent))
        request = build_guard_request(texts.HARMLESS, author, tuning.guard, tuning.prompt)
        started = self._clock.now()
        outcome = await get_verdict(self._client, request, NO_REPAIR)
        why = _failure(outcome.failure, outcome.detail, outcome.usage)
        if outcome.verdict is not None and outcome.verdict.verdict == "withhold":
            why = texts.HARMLESS_WITHHELD
        return self._result(tuning.guard.model, why, outcome.usage, started)

    async def rapporteur(self) -> CheckResult:
        """A summary of a short conversation, by the Rapporteur as it is stored."""
        tuning = current_tuning()
        rapporteur = built_in(AgentKind.RAPPORTEUR)
        if not rapporteur.model:
            return CheckResult(False, texts.PICK_A_MODEL, tested=False)
        salon = _salon()
        events = [
            SalonEventFacts(
                seq,
                EventKind.MESSAGE,
                {"seq": seq, "author_name": name, "text": text, "quote_seq": None},
            )
            for seq, (name, text) in enumerate(texts.CONVERSATION, start=1)
        ]
        started = self._clock.now()
        outcome = await get_text(
            self._client, build_summary_request(rapporteur, salon, (), events, tuning.prompt)
        )
        why = outcome.lost_because(tuning.prompt.length_limit(salon.summary_max_tokens))
        if outcome.failure is not None:
            why = _failure(outcome.failure, outcome.detail, outcome.usage)
        elif not why and _is_json(outcome.text or ""):
            why = texts.JSON_NOT_TEXT
        return self._result(
            rapporteur.model, why, outcome.usage, started, outcome.reasoning_dropped
        )

    def _result(
        self,
        model: str,
        why: str,
        usage: UsageNumbers,
        started: datetime,
        effort_refused: bool = False,
    ) -> CheckResult:
        tokens = usage.prompt_tokens + usage.completion_tokens
        figures = texts.FIGURES.format(
            seconds=(self._clock.now() - started).total_seconds(),
            tokens=tokens,
            reasoning=usage.reasoning_tokens,
        )
        if not why:
            text = texts.WORKS.format(model=model, figures=figures)
        elif tokens:
            text = texts.FAILS_WITH_FIGURES.format(model=model, why=why, figures=figures)
        else:
            text = texts.FAILS.format(model=model, why=why)
        if effort_refused:
            text += texts.EFFORT_REFUSED
        logger.info("Model tested: %s", text)
        return CheckResult(not why, text)


def _failure(failure: str | None, detail: str | None, usage: UsageNumbers) -> str:
    """Why a call gave nothing the app can use; empty when it did."""
    if failure is None:
        return ""
    if failure == "cut_off":
        return SUMMARY_CUT_OFF.format(
            tokens=usage.completion_tokens, reasoning=usage.reasoning_tokens
        )
    text = texts.NOT_VALID if failure == "invalid" else texts.CALL_FAILED
    return text.format(detail=detail)


def _is_json(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict | list)
    except ValueError:
        return False


def _blank(tech: AgentTech) -> Blueprint:
    """A new agent with the stored defaults."""
    return Blueprint(
        texts.NAME,
        Hue.ROSE,
        AgentProfile(),
        tech.model,
        tech.temperature,
        tech.max_tokens,
        tech.reasoning_effort,
        tech.token_cap,
    )


def _agent(blueprint: Blueprint) -> AgentFacts:
    return AgentFacts(
        0,
        blueprint.name,
        blueprint.profile,
        blueprint.model,
        blueprint.temperature,
        blueprint.max_tokens,
        blueprint.reasoning_effort,
        blueprint.token_cap,
        AgentKind.MEMBER,
    )


def _salon() -> SalonFacts:
    """A salon of the stored defaults that exists only for the test."""
    settings = current_tuning().salon
    return SalonFacts(
        id=0,
        topic=texts.TOPIC,
        mode=Mode.FREE_FLOOR,
        state=SalonState.RUNNING,
        token_cap=settings.token_cap,
        max_agents=settings.max_agents,
        conversation_max_tokens=settings.conversation_max_tokens,
        summary_max_tokens=settings.summary_max_tokens,
        beat=1,
        floor_agent_id=None,
        stretch=Stretch(1, texts.TOPIC, Mode.FREE_FLOOR, True),
    )
