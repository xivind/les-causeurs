"""The salon as it happens: the parts of its page, and the stream that keeps them current."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Collection, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import replace
from functools import partial
from itertools import groupby
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from markupsafe import Markup, escape

from causeurs.catalog.specs import setting_label, spec_for
from causeurs.catalog.values import format_value
from causeurs.engine.orders import RUNNING_STATES
from causeurs.facts.enums import (
    AgentState,
    AuthorKind,
    Mode,
    PauseReason,
    SalonChange,
    SalonState,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, ChangeView, SalonView, Seat
from causeurs.hub import HubItem, SalonUpdate, StatusUpdate, Toast
from causeurs.rules.mentions import find_mentions
from causeurs.services.salons import SalonService
from causeurs.services.watch import Watch
from causeurs.texts.prompt import CHAIR_NAME, MODE_NAMES
from causeurs.texts.salon import PAUSE_TEXTS
from causeurs.web.render import fragment

router = APIRouter()

QUIET_SECONDS = 15.0
STREAM_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}

STATE, TOKENS, TYPING, SEATS = "state", "tokens", "typing", "seats"
SETTINGS = "settings"
EVERY_PART = (STATE, TOKENS, TYPING, SEATS, SETTINGS)
REDRAWS_ALL = ("salon_state", "settings", "cast")

MAX_AGENTS, TOKEN_CAP = "salon.max_agents", "salon.token_cap"
REACTIONS = ("👏", "🤔", "😂", "🔥", "👎")
ENDED = (SalonState.CLOSED, SalonState.ARCHIVED)

STATES: Mapping[SalonState, tuple[str, str]] = {
    SalonState.RUNNING: ("Running", ""),
    SalonState.RUNNING_UNATTENDED: ("Running, Chair away", ""),
    SalonState.PAUSED: ("Paused", "pause"),
    SalonState.CLOSED: ("Closed", "door-closed"),
    SalonState.ARCHIVED: ("Archived", "archive"),
}
MODE_LINES: Mapping[Mode, tuple[str, str]] = {
    Mode.BABYLON: ("flame", "Everyone talks: big bursts, jabs allowed. Chaos, on purpose."),
    Mode.FREE_FLOOR: ("messages-square", "Whoever is provoked speaks; bursts of up to three."),
    Mode.TOWN_HALL: ("landmark", "One main speaker at a time; hands set the order."),
    Mode.MONTAIGNE: (
        "feather",
        "Frank, in good faith, and self-governing. A good hunt, not a verdict.",
    ),
    Mode.CHAIR_LED: ("armchair", "Strictly one at a time, in your order."),
}
CAP_REACHED = ("st-spent", "battery-low", "Cap reached")
SEAT_LOOKS: Mapping[AgentState, tuple[str, str, str]] = {
    AgentState.LISTENING: ("", "", "Listening"),
    AgentState.COMPOSING: ("st-composing", "pen-line", "Composing"),
    AgentState.SHARPENING_EARS: ("st-ears", "ear", "Sharpening ears"),
    AgentState.DOZING: ("st-dozing", "moon", "Dozing"),
    AgentState.SPENT: CAP_REACHED,
}
NOTHING = ("", "", "")
HAND_UP = ("st-hand", "hand", "Hand up")
SNOOZED = ("st-snoozed", "bell-off", "Snoozed")
HAND_SHOWS = (AgentState.LISTENING, AgentState.SHARPENING_EARS)
CHANGE_TEXTS: Mapping[SalonChange, str] = {
    SalonChange.CHAIR_LEFT: "You left the salon; it carried on without you.",
    SalonChange.CHAIR_RETURNED: "You came back.",
    SalonChange.TOPIC: "The topic is now “{value}”.",
    SalonChange.MODE: "The mode is now {value}.",
    SalonChange.GOAL: "The goal is now “{value}”.",
    SalonChange.INVITED: "You invited {value}.",
    SalonChange.SNOOZED: "You snoozed {value}.",
    SalonChange.WOKEN: "You woke {value}.",
}
CLEARED_TEXTS: Mapping[SalonChange, str] = {
    SalonChange.TOPIC: "The topic was cleared.",
    SalonChange.GOAL: "The goal was cleared.",
}
EMPHASIS = re.compile(r"(?<![\w*])(\*{1,3}|_{1,2})(?=[^\s*_])(.+?)(?<![\s*_])\1(?![\w*])")
EMPHASIS_TAGS: Mapping[int, tuple[str, str]] = {
    1: ("<em>", "</em>"),
    2: ("<strong>", "</strong>"),
    3: ("<strong><em>", "</em></strong>"),
}
LIST_ITEM = re.compile(r"\s*(?:[-*•]|(\d{1,3})[.)])\s+(?=\S)")


def at_cap(seat: Seat) -> bool:
    """Whether the agent has used up its tokens in this salon: it takes no part until its cap is
    raised."""
    return sum(seat.tokens.values()) >= seat.member.agent.token_cap


def seat_look(seat: Seat, running: bool) -> tuple[str, str, str]:
    """A seat's class, icon and word. Snoozed and out of tokens hold in every state of the salon;
    what the agent does now shows while it runs. A raised hand goes before listening, never before
    composing or resting."""
    member = seat.member
    if member.snoozed:
        return SNOOZED
    if at_cap(seat):
        return CAP_REACHED
    if not running:
        return NOTHING
    if member.hand_raised_at is not None and member.state in HAND_SHOWS:
        return HAND_UP
    return SEAT_LOOKS[member.state]


def change_text(change: ChangeView) -> str:
    """A change to the salon, in words."""
    if change.change in CLEARED_TEXTS and not change.value:
        return CLEARED_TEXTS[change.change]
    value = MODE_NAMES[Mode(change.value)] if change.change is SalonChange.MODE else change.value
    return CHANGE_TEXTS[change.change].format(value=value)


def _emphasis(text: str, start: int, end: int) -> Iterator[tuple[int, int, Markup]]:
    """The marks around *italic* and **bold** words, as the tags that take their place. Emphasis
    inside emphasis is found within it, so no two ever cross."""
    for match in EMPHASIS.finditer(text, start, end):
        opens, closes = EMPHASIS_TAGS[len(match[1])]
        yield match.start(), match.start(2), Markup(opens)
        yield from _emphasis(text, match.start(2), match.end(2))
        yield match.end(2), match.end(), Markup(closes)


def said(text: str, agents: Sequence[AgentFacts]) -> Markup:
    """What someone said, as one run of text: escaped, each @mention in its agent's hue, *italic*
    and **bold** set so. A first name that two agents share takes neither's hue."""
    hues = {agent.id: agent.hue for agent in agents}
    marks: list[tuple[int, int, Markup]] = []
    for span in find_mentions(text, agents):
        hue = f" hue-{hues[span.agent_ids[0]]}" if len(span.agent_ids) == 1 else ""
        marks.append((span.start, span.start, Markup(f'<span class="mention{hue}">')))
        marks.append((span.end, span.end, Markup("</span>")))
    marks.extend(_emphasis(text, 0, len(text)))
    shown, at = Markup(), 0
    for start, end, tag in sorted(marks):
        shown += escape(text[at:start]) + tag
        at = end
    return shown + escape(text[at:])


def _part_of(line: str) -> str:
    """The element a line of a message belongs in: a list's, or a paragraph."""
    item = LIST_ITEM.match(line)
    if item is None:
        return "p"
    return "ol" if item[1] else "ul"


def message_body(text: str, agents: Sequence[AgentFacts]) -> Markup:
    """A whole message: its paragraphs, bullet lists and numbered lists. Only these are drawn;
    anything else a model writes stays text."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not any(LIST_ITEM.match(line) for line in lines):
        return Markup("<p>{}</p>").format(said(text, agents))
    parts = []
    for tag, group in groupby(lines, key=_part_of):
        own = list(group)
        if tag == "p":
            parts.append(Markup("<p>{}</p>").format(said("\n".join(own), agents)))
            continue
        first = LIST_ITEM.match(own[0])
        start = f' start="{int(first[1])}"' if first and first[1] else ""
        items = Markup("\n").join(
            Markup("<li>{}</li>").format(said(LIST_ITEM.sub("", line, count=1), agents))
            for line in own
        )
        parts.append(Markup(f"<{tag}{start}>") + items + Markup(f"</{tag}>"))
    return Markup("\n").join(parts)


def called(name: str) -> str:
    """Who reacted, in few words: an agent by first name, the Chair as "You"."""
    return "You" if name == CHAIR_NAME else name.split(maxsplit=1)[0]


def limits(key: str) -> str:
    """The lowest and highest value a setting takes, in words."""
    spec = spec_for(key)
    assert spec is not None
    assert spec.minimum is not None
    assert spec.maximum is not None
    return f"{format_value(spec.minimum)} to {format_value(spec.maximum)}"


def salon_context(view: SalonView) -> dict[str, Any]:
    """What the templates of the salon page and its parts read."""
    salon = view.summary.salon
    running = salon.state in RUNNING_STATES
    composing = [
        seat.member.agent for seat in view.seats if seat.member.state is AgentState.COMPOSING
    ]
    agents = [seat.member.agent for seat in view.seats]
    paused = salon.state is SalonState.PAUSED and view.pause_reason is not None
    return {
        "pause_text": PAUSE_TEXTS.get(view.pause_reason) if paused and view.pause_reason else None,
        "paused_by_chair": view.pause_reason is PauseReason.CHAIR,
        "raises_cap": view.pause_reason is PauseReason.SALON_CAP,
        "view": view,
        "salon": salon,
        "label": salon.topic or f"Salon {salon.id}",
        "running": running,
        "started": salon.beat > 0 or bool(view.conversation) or running,
        "typists": composing if running else [],
        "open": salon.state not in ENDED,
        "awake": sum(1 for seat in view.seats if not seat.member.snoozed),
        "stored": {
            "topic": salon.topic,
            "goal": salon.goal,
            "mode": salon.mode.value,
            "max_agents": str(salon.max_agents),
            "token_cap": str(salon.token_cap),
        },
        "agent_limit": setting_label(MAX_AGENTS),
        "cap_label": setting_label(TOKEN_CAP),
        "agent_limits": limits(MAX_AGENTS),
        "cap_limits": limits(TOKEN_CAP),
        "reactions": REACTIONS,
        "chair_name": CHAIR_NAME,
        "mode_lines": MODE_LINES,
        "agents": {agent.id: agent for agent in agents},
        "said": partial(said, agents=agents),
        "message_body": partial(message_body, agents=agents),
        "called": called,
        "seat_look": seat_look,
        "at_cap": at_cap,
        "change_text": change_text,
        "states": STATES,
        "running_states": RUNNING_STATES,
        "mode_names": MODE_NAMES,
        "SalonState": SalonState,
        "AuthorKind": AuthorKind,
        "UsageKind": UsageKind,
    }


def parts_of(view: SalonView, parts: Collection[str], **more: Any) -> str:
    """Those parts of the page as they are now, each taking the place of the one shown."""
    return fragment(
        "_salon_update.html", {**salon_context(view), "parts": parts, "oob": True, **more}
    )


def _event(name: str, data: str, number: int | None = None) -> str:
    """One server-sent event. Only a salon event has a number: it is where a browser resumes."""
    head = f"event: {name}\n" if number is None else f"id: {number}\nevent: {name}\n"
    return head + "".join(f"data: {line}\n" for line in data.splitlines() or [""]) + "\n"


def _toast(toast: Toast) -> str:
    kind = "ok" if toast.level == "success" else toast.level
    return _event("toast", json.dumps({"kind": kind, "text": toast.text}))


class _Page:
    """What one open page shows, kept current from the salon's items."""

    def __init__(self, service: SalonService, salon_id: int) -> None:
        self._service = service
        self._salon_id = salon_id
        self._view = service.view(salon_id)

    def opening(self) -> str:
        """The states and counters as they are now: a browser that was away missed them."""
        return _event("update", parts_of(self._view, EVERY_PART))

    def show(self, item: HubItem) -> str:
        """The item as events for the browser; empty when the page does not show it."""
        if isinstance(item, Toast):
            return _toast(item)
        if isinstance(item, SalonUpdate):
            return self._salon_event(item)
        return self._status(item)

    def _salon_event(self, item: SalonUpdate) -> str:
        entry = self._service.entry(self._salon_id, item.seq)
        if entry is None:
            return ""
        context = {**salon_context(self._view), "entry": entry}
        if item.kind == "reaction":
            context |= {"again": True, "landed": item.payload["emoji"]}
            return _event("update", fragment("_salon_entry.html", context), item.seq)
        context["arriving"] = True
        return _event("message", fragment("_salon_entry.html", context), item.seq)

    def _status(self, item: StatusUpdate) -> str:
        if item.kind in REDRAWS_ALL:
            self._view = self._service.view(self._salon_id)
            return _event("update", parts_of(self._view, EVERY_PART))
        if item.kind not in ("agent_state", "hand", "tokens", "floor"):
            return ""
        self._view = replace(
            self._view,
            summary=self._service.summary(self._salon_id),
            seats=self._service.seats(self._salon_id),
        )
        if item.kind == "floor":
            return _event("update", parts_of(self._view, (SEATS,)))
        parts = {"agent_state": (TYPING,), "tokens": (TOKENS,), "hand": ()}[item.kind]
        agent_id = item.payload["agent_id"]
        raised = agent_id if item.payload.get("raised") else None
        return _event("update", parts_of(self._view, parts, seat_id=agent_id, raised_id=raised))


async def _next(watch: Watch) -> HubItem | None:
    """The next item, or None after a quiet while."""
    try:
        return await asyncio.wait_for(watch.next(), QUIET_SECONDS)
    except TimeoutError:
        return None


async def stream(
    service: SalonService, salon_id: int, following: AbstractContextManager[Watch]
) -> AsyncIterator[str]:
    """The page's parts as they are now, then one event per item; a comment line when quiet,
    so that no proxy takes the connection for dead."""
    with following as watch:
        page = _Page(service, salon_id)
        yield page.opening()
        while True:
            item = await _next(watch)
            shown = ": quiet\n\n" if item is None else page.show(item)
            if shown:
                yield shown


def _resume_from(request: Request, after: int) -> int:
    """The last number the browser saw: its own header, else the number in the URL."""
    last = request.headers.get("Last-Event-ID", "")
    return int(last) if last.isdecimal() else after


@router.get("/salons/{salon_id}/events")
async def events(request: Request, salon_id: int, after: int = 0) -> StreamingResponse:
    service: SalonService = request.app.state.parts.salons
    following = service.watch(salon_id, _resume_from(request, after))
    return StreamingResponse(
        stream(service, salon_id, following),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )
