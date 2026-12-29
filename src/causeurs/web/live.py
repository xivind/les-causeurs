"""The salon as it happens: the parts of its page, and the stream that keeps them current."""

import json
import re
from collections.abc import AsyncIterator, Collection, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import replace
from functools import partial
from itertools import groupby, pairwise
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from markupsafe import Markup, escape

from causeurs.catalog.specs import setting_label, spec_for
from causeurs.catalog.values import format_value
from causeurs.facts.enums import (
    RUNNING_STATES,
    AgentState,
    AuthorKind,
    Limit,
    Mode,
    PauseReason,
    SalonChange,
    SalonState,
    SummaryStep,
    UsageKind,
)
from causeurs.facts.records import AgentFacts, ChangeView, MessageView, SalonView, Seat, SummaryView
from causeurs.hub import HubItem, SalonUpdate, StatusUpdate, Toast
from causeurs.rules.mentions import find_mentions
from causeurs.services.salons import SalonService
from causeurs.services.watch import Watch
from causeurs.texts import salon as texts
from causeurs.texts.evolution import mark_words
from causeurs.texts.prompt import CHAIR_NAME, MODE_NAMES
from causeurs.texts.settings import LIMITS
from causeurs.texts.stream import CHAIR_SUBJECT
from causeurs.texts.toasts import salon_label
from causeurs.web.access import salon_service
from causeurs.web.render import fragment

router = APIRouter()

QUIET_SECONDS = 15.0
STREAM_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}

STATE, TOKENS, TYPING, SEATS = "state", "tokens", "typing", "seats"
SETTINGS = "settings"
EVERY_PART = (STATE, TOKENS, TYPING, SEATS, SETTINGS)
REDRAWS_ALL = ("salon_state", "settings", "cast")

LIMIT_KEYS: Mapping[str, str] = {limit.value: f"salon.{limit.value}" for limit in Limit}
REACTIONS = ("👏", "🤔", "😂", "🔥", "👎")
ENDED = (SalonState.CLOSED, SalonState.ARCHIVED)

STATE_ICONS: Mapping[SalonState, str] = {
    SalonState.RUNNING: "",
    SalonState.RUNNING_UNATTENDED: "",
    SalonState.PAUSED: "pause",
    SalonState.CLOSED: "door-closed",
    SalonState.ARCHIVED: "archive",
}
MODE_ICONS: Mapping[Mode, str] = {
    Mode.BABYLON: "flame",
    Mode.FREE_FLOOR: "messages-square",
    Mode.TOWN_HALL: "landmark",
    Mode.MONTAIGNE: "feather",
    Mode.CHAIR_LED: "armchair",
}
SEAT_LOOKS: Mapping[AgentState, tuple[str, str]] = {
    AgentState.LISTENING: ("", ""),
    AgentState.COMPOSING: ("st-composing", "pen-line"),
    AgentState.SHARPENING_EARS: ("st-ears", "ear"),
    AgentState.DOZING: ("st-dozing", "moon"),
    AgentState.SPENT: ("st-spent", "battery-low"),
    AgentState.UPDATING_MEMORY: ("st-memory", "notebook-pen"),
}
NOTHING = ("", "", "")
HAND_UP = ("st-hand", "hand", texts.HAND_UP)
SNOOZED = ("st-snoozed", "bell-off", texts.SNOOZED)
HAND_SHOWS = (AgentState.LISTENING, AgentState.SHARPENING_EARS)
EMPHASIS = re.compile(r"(?<![\w*])(\*{1,3}|_{1,2})(?=[^\s*_])(.+?)(?<![\s*_])\1(?![\w*])")
EMPHASIS_TAGS: Mapping[int, tuple[str, str]] = {
    1: ("<em>", "</em>"),
    2: ("<strong>", "</strong>"),
    3: ("<strong><em>", "</em></strong>"),
}
HEADING = re.compile(r"\s*#{1,6}\s+(?=\S)")
LIST_ITEM = re.compile(r"\s*(?:[-*•]|(\d{1,3})[.)])\s+(?=\S)")


def at_cap(seat: Seat) -> bool:
    """Whether the agent has used up its tokens in this salon: it takes no part until its cap is
    raised."""
    return sum(seat.tokens.values()) >= seat.member.agent.token_cap


def _look_of(state: AgentState) -> tuple[str, str, str]:
    """What shows that an agent is in this state."""
    return (*SEAT_LOOKS[state], texts.SEAT_WORDS[state])


def seat_look(seat: Seat, running: bool) -> tuple[str, str, str]:
    """A seat's class, icon and word. Snoozed and out of tokens hold in every state of the salon;
    what the agent does now shows while it runs. A raised hand goes before listening, never before
    composing or resting."""
    member = seat.member
    if member.snoozed:
        return SNOOZED
    if at_cap(seat):
        return _look_of(AgentState.SPENT)
    if not running:
        return NOTHING
    if member.hand_raised_at is not None and member.state in HAND_SHOWS:
        return HAND_UP
    return _look_of(member.state)


def change_text(change: ChangeView) -> str:
    """A change to the salon, in words."""
    if change.change in texts.CLEARED_TEXTS and not change.value:
        return texts.CLEARED_TEXTS[change.change]
    value = MODE_NAMES[Mode(change.value)] if change.change is SalonChange.MODE else change.value
    return texts.CHANGE_TEXTS[change.change].format(value=value)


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
    """The element a line of a message belongs in: a list's, a heading's, or a paragraph."""
    if HEADING.match(line):
        return "h"
    item = LIST_ITEM.match(line)
    if item is None:
        return "p"
    return "ol" if item[1] else "ul"


def message_body(text: str, agents: Sequence[AgentFacts]) -> Markup:
    """A whole message: its paragraphs, bullet lists and numbered lists, and a heading as a bold
    line. Only these are drawn; anything else a model writes stays text."""
    lines: list[str] = []
    for line in text.splitlines():
        if line.strip():
            lines.append(line + "\n")
        elif lines and _part_of(lines[-1]) == "p" and not lines[-1].endswith("\n\n"):
            lines[-1] += "\n"
    if all(_part_of(line) == "p" for line in lines):
        return Markup("<p>{}</p>").format(said(text, agents))
    parts = []
    for tag, group in groupby(lines, key=_part_of):
        own = list(group)
        if tag == "h":
            for line in own:
                title = said(HEADING.sub("", line, count=1).rstrip("\n"), agents)
                parts.append(Markup("<p><strong>{}</strong></p>").format(title))
            continue
        if tag == "p":
            parts.append(Markup("<p>{}</p>").format(said("".join(own).strip("\n"), agents)))
            continue
        first = LIST_ITEM.match(own[0])
        start = f' start="{int(first[1])}"' if first and first[1] else ""
        items = Markup("\n").join(
            Markup("<li>{}</li>").format(
                said(LIST_ITEM.sub("", line, count=1).rstrip("\n"), agents)
            )
            for line in own
        )
        parts.append(Markup(f"<{tag}{start}>") + items + Markup(f"</{tag}>"))
    return Markup("\n").join(parts)


def called(name: str) -> str:
    """Who reacted, in few words: an agent by first name, the Chair as "You"."""
    return CHAIR_SUBJECT if name == CHAIR_NAME else name.split(maxsplit=1)[0]


def entry_id(entry: MessageView | ChangeView | SummaryView) -> str:
    """The element of the page that shows this line of the conversation."""
    if isinstance(entry, MessageView):
        return f"m-{entry.message.seq}"
    return f"cut-{entry.upto_seq}" if isinstance(entry, SummaryView) else f"c-{entry.seq}"


def limits(key: str) -> str:
    """The lowest and highest value a setting takes, in words."""
    spec = spec_for(key)
    assert spec is not None
    assert spec.minimum is not None
    assert spec.maximum is not None
    return LIMITS.format(minimum=format_value(spec.minimum), maximum=format_value(spec.maximum))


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
        "pause_text": texts.PAUSE_TEXTS.get(view.pause_reason)
        if paused and view.pause_reason
        else None,
        "paused_by_chair": view.pause_reason is PauseReason.CHAIR,
        "raises_cap": view.pause_reason is PauseReason.SALON_CAP,
        "view": view,
        "salon": salon,
        "label": salon_label(salon),
        "running": running,
        "started": salon.beat > 0 or bool(view.conversation) or running,
        "typists": composing if running else [],
        "summarizing": view.summarizing and running,
        "open": salon.state not in ENDED,
        "awake": sum(1 for seat in view.seats if not seat.member.snoozed),
        "stored": {
            "topic": salon.topic,
            "goal": salon.goal,
            "mode": salon.mode.value,
            **{name: str(getattr(salon, name)) for name in LIMIT_KEYS},
        },
        "limit_labels": {name: setting_label(key) for name, key in LIMIT_KEYS.items()},
        "limits": {name: limits(key) for name, key in LIMIT_KEYS.items()},
        "length_help": texts.LENGTH_HELP,
        "reactions": REACTIONS,
        "chair_name": CHAIR_NAME,
        "mode_lines": texts.MODE_LINES,
        "mode_icons": MODE_ICONS,
        "agents": {agent.id: agent for agent in agents},
        "said": partial(said, agents=agents),
        "message_body": partial(message_body, agents=agents),
        "called": called,
        "seat_look": seat_look,
        "mark_words": mark_words,
        "at_cap": at_cap,
        "change_text": change_text,
        "entry_id": entry_id,
        "state_names": texts.STATE_NAMES,
        "state_icons": STATE_ICONS,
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


def summary_lines(view: SalonView, only_seq: int | None = None) -> dict[str, str]:
    """The line of each summary, or only of the one up to that event, by the element it goes
    after. The page leaves out one it shows."""
    context = salon_context(view)
    return {
        entry_id(before): fragment(
            "_salon_entry.html", {**context, "entry": entry, "after": entry_id(before)}
        )
        for before, entry in pairwise(view.conversation)
        if isinstance(entry, SummaryView) and only_seq in (None, entry.upto_seq)
    }


def _event(name: str, data: str, number: int | None = None) -> str:
    """One server-sent event. Only a salon event has a number: it is where a browser resumes."""
    head = f"event: {name}\n" if number is None else f"id: {number}\nevent: {name}\n"
    return head + "".join(f"data: {line}\n" for line in data.splitlines() or [""]) + "\n"


def _toast(toast: Toast) -> str:
    kind = "ok" if toast.level == "success" else toast.level
    title = {"title": toast.title} if toast.title else {}
    return _event("toast", json.dumps({"kind": kind, "text": toast.text} | title))


class _Page:
    """What one open page shows, kept current from the salon's items."""

    def __init__(self, service: SalonService, salon_id: int) -> None:
        self._service = service
        self._salon_id = salon_id
        self._view = service.view(salon_id)
        self._cuts = summary_lines(self._view)

    def opening(self) -> str:
        """The states, the counters and the summaries as they are now: a browser that was away
        missed them."""
        return _event("update", parts_of(self._view, EVERY_PART) + "".join(self._cuts.values()))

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
        shown = _event("message", fragment("_salon_entry.html", context), item.seq)
        cut = self._cuts.get(entry_id(entry))
        return shown if cut is None else shown + _event("update", cut)

    def _status(self, item: StatusUpdate) -> str:
        if item.kind in REDRAWS_ALL:
            self._view = self._service.view(self._salon_id)
            return _event("update", parts_of(self._view, EVERY_PART))
        if item.kind not in ("agent_state", "agent_changed", "hand", "tokens", "floor", "summary"):
            return ""
        self._view = replace(
            self._view,
            summary=self._service.summary(self._salon_id),
            seats=self._service.seats(self._salon_id),
            summarizing=self._service.summarizing(self._salon_id),
        )
        if item.kind == "floor":
            return _event("update", parts_of(self._view, (SEATS,)))
        if item.kind == "summary":
            shown = parts_of(self._view, (TYPING, SEATS))
            if item.payload["step"] == SummaryStep.WRITTEN.value:
                view = self._service.view(self._salon_id)
                lines = summary_lines(view, item.payload["upto_seq"])
                shown += "".join(lines.values())
            return _event("update", shown)
        parts = {"agent_state": (TYPING,), "tokens": (TOKENS,)}.get(item.kind, ())
        agent_id = item.payload["agent_id"]
        raised = agent_id if item.payload.get("raised") else None
        return _event("update", parts_of(self._view, parts, seat_id=agent_id, raised_id=raised))


async def stream(
    service: SalonService, salon_id: int, following: AbstractContextManager[Watch]
) -> AsyncIterator[str]:
    """The page's parts as they are now, then one event per item; a comment line when quiet,
    so that no proxy takes the connection for dead."""
    with following as watch:
        page = _Page(service, salon_id)
        yield page.opening()
        while True:
            item = await watch.next_within(QUIET_SECONDS)
            shown = ": quiet\n\n" if item is None else page.show(item)
            if shown:
                yield shown


def _resume_from(request: Request, after: int) -> int:
    """The last number the browser saw: its own header, else the number in the URL."""
    last = request.headers.get("Last-Event-ID", "")
    return int(last) if last.isdecimal() else after


@router.get("/salons/{salon_id}/events")
async def events(request: Request, salon_id: int, after: int = 0) -> StreamingResponse:
    service = salon_service(request)
    following = service.watch(salon_id, _resume_from(request, after))
    return StreamingResponse(
        stream(service, salon_id, following),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )
