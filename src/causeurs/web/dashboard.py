"""The salon dashboard, for the Chair only: the salon's figures and the Salon stream, also for a
closed salon. The panel asks for its parts when it opens, and again while it is open."""

from collections.abc import Collection, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse
from markupsafe import Markup, escape

from causeurs.facts.enums import Hue, LineGroup, LineKey, LineSource, Phase
from causeurs.facts.records import SalonFigures, StreamCursor, StreamLine, StreamPage
from causeurs.texts.arc import GLASL_STAGES, PHASE_NAMES
from causeurs.web.access import salon_service
from causeurs.web.live import message_body
from causeurs.web.render import fragment

router = APIRouter()

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)
CURSOR_PARTS = 3
WARNING_SHARE, ERROR_SHARE = 0.75, 0.9
PERCENT = 100
RESTART = {"HX-Reswap": "innerHTML"}

LINE_ICONS: Mapping[LineKey, tuple[str, str]] = {
    LineKey.SENT: ("message-square", ""),
    LineKey.SENT_MENTIONING: ("at-sign", ""),
    LineKey.REPLIED: ("reply", ""),
    LineKey.REPLIED_MENTIONING: ("reply", ""),
    LineKey.REACTED: ("smile-plus", ""),
    LineKey.WITHHELD: ("message-square-off", ""),
    LineKey.GUARD_FAILED: ("message-square-off", ""),
    LineKey.TOO_LONG: ("message-square-off", ""),
    LineKey.OUTBURST_TOO_LONG: ("message-square-off", ""),
    LineKey.CALL_FAILED: ("message-square-off", ""),
    LineKey.CUT_OFF: ("message-square-off", ""),
    LineKey.REPLY_INVALID: ("message-square-off", ""),
    LineKey.OUTBURST_CALL_FAILED: ("message-square-off", ""),
    LineKey.OUTBURST_CUT_OFF: ("message-square-off", ""),
    LineKey.OUTBURST_REPLY_INVALID: ("message-square-off", ""),
    LineKey.CAP_REACHED: ("battery-low", "st-spent"),
    LineKey.RAISED_HAND: ("hand", "st-hand"),
    LineKey.DOZED: ("moon", "st-dozing"),
    LineKey.WOKE: ("sun", ""),
    LineKey.CUT_IN: ("speech", ""),
    LineKey.BURST_OUT: ("flame", ""),
    LineKey.MOVED: ("lightbulb", ""),
    LineKey.LEFT: ("log-out", ""),
    LineKey.RETURNED: ("log-in", ""),
    LineKey.TOPIC: ("quote", ""),
    LineKey.TOPIC_CLEARED: ("quote", ""),
    LineKey.GOAL: ("flag", ""),
    LineKey.GOAL_CLEARED: ("flag", ""),
    LineKey.MODE: ("drama", ""),
    LineKey.INVITED: ("plus", ""),
    LineKey.SNOOZED: ("bell-off", "st-snoozed"),
    LineKey.WOKEN: ("sun", ""),
    LineKey.FLOOR: ("mic-vocal", ""),
    LineKey.TOKEN_CAP: ("gauge", ""),
    LineKey.AGENT_LIMIT: ("users-round", ""),
    LineKey.CONVERSATION_LENGTH: ("gauge", ""),
    LineKey.SUMMARY_LENGTH: ("gauge", ""),
    LineKey.AGENT_CHANGED: ("user-round-pen", ""),
    LineKey.AGENT_TEXT_CHANGED: ("user-round-pen", ""),
    LineKey.AGENT_RESET: ("rotate-ccw", ""),
    LineKey.AGENT_CHANGED_ELSEWHERE: ("user-round-pen", ""),
    LineKey.AGENT_TEXT_CHANGED_ELSEWHERE: ("user-round-pen", ""),
    LineKey.AGENT_RESET_ELSEWHERE: ("rotate-ccw", ""),
    LineKey.STARTED: ("play", ""),
    LineKey.STARTED_UNATTENDED: ("play", ""),
    LineKey.RESUMED: ("play", ""),
    LineKey.PAUSED: ("pause", ""),
    LineKey.PAUSED_BECAUSE: ("pause", ""),
    LineKey.PAUSED_PLAIN: ("pause", ""),
    LineKey.CLOSED: ("door-closed", ""),
    LineKey.PHASE: ("compass", ""),
    LineKey.PROBLEM_BEGAN: ("triangle-alert", ""),
    LineKey.PROBLEM_ENDED: ("check", ""),
    LineKey.REMARKED: ("scroll-text", ""),
    LineKey.REMARKED_MIDPOINT: ("scroll-text", ""),
    LineKey.SUMMARIZED: ("scroll-text", ""),
    LineKey.SUMMARY_WITHHELD: ("message-square-off", ""),
    LineKey.SUMMARY_LOST: ("message-square-off", ""),
    LineKey.SELF_CHANGED: ("sparkles", ""),
    LineKey.SELF_TEXT_CHANGED: ("sparkles", ""),
    LineKey.SELF_NOTED: ("notebook-pen", ""),
}


PHASE_ICONS: Mapping[Phase, str] = {
    Phase.OPENING: "door-open",
    Phase.EXPLORING: "telescope",
    Phase.DEBATE: "scale",
    Phase.CONVERGING: "merge",
}


def cursor_text(cursor: StreamCursor) -> str:
    """A line's place in the stream, for a URL: microseconds since 1970, the source, the row."""
    micros = (cursor.at - EPOCH) // MICROSECOND
    return f"{micros}.{cursor.source.value}.{cursor.row_id}"


def read_cursor(text: str) -> StreamCursor | None:
    """The place cursor_text wrote; None when the text is not one."""
    parts = text.split(".")
    if len(parts) != CURSOR_PARTS or not all(part.isdecimal() for part in parts):
        return None
    micros, source, row_id = (int(part) for part in parts)
    if source not in {member.value for member in LineSource}:
        return None
    try:
        at = EPOCH + micros * MICROSECOND
    except OverflowError:
        return None
    return StreamCursor(at=at, source=LineSource(source), row_id=row_id)


def read_groups(text: str) -> set[LineGroup] | None:
    """The groups a filter asks for, comma-separated; every group when empty; None when one is
    unknown."""
    if not text:
        return set(LineGroup)
    values = {member.value for member in LineGroup}
    names = text.split(",")
    if not all(name in values for name in names):
        return None
    return {LineGroup(name) for name in names}


def line_text(line: StreamLine, hues: Mapping[int, Hue]) -> Markup:
    """A line, escaped, with each agent's name in its hue."""
    shown, at = Markup(), 0
    for span in line.names:
        hue = hues.get(span.agent_id)
        opens = Markup(f'<b class="line-name hue-{hue.value}">') if hue else Markup("<b>")
        shown += escape(line.text[at : span.start]) + opens
        shown += escape(line.text[span.start : span.end]) + Markup("</b>")
        at = span.end
    return shown + escape(line.text[at:])


def _share_class(share: float) -> str:
    if share >= ERROR_SHARE:
        return "spend-error"
    if share >= WARNING_SHARE:
        return "spend-warning"
    return ""


def _glasl_class(stage: int | None, ceiling: int) -> str:
    if stage is None:
        return ""
    if stage > ceiling:
        return "glasl-error"
    if stage == ceiling:
        return "glasl-warning"
    return "glasl-ok"


def figures_context(figures: SalonFigures) -> dict[str, Any]:
    """What the tiles show, worked out from the figures."""
    usage = figures.usage
    total = usage.prompt_tokens + usage.completion_tokens
    share = min(total / figures.token_cap, 1.0) if figures.token_cap else 0.0
    cached = (
        round(usage.cached_tokens * PERCENT / usage.prompt_tokens) if usage.prompt_tokens else None
    )
    return {
        "figures": figures,
        "phase_name": PHASE_NAMES[figures.phase] if figures.phase else None,
        "phase_icon": PHASE_ICONS[figures.phase] if figures.phase else None,
        "stage_name": GLASL_STAGES.get(figures.stage) if figures.stage else None,
        "glasl_class": _glasl_class(figures.stage, figures.ceiling),
        "total": total,
        "share": share,
        "share_class": _share_class(share),
        "percent": round(share * PERCENT),
        "cached": cached,
    }


def _summary_context(request: Request, salon_id: int) -> dict[str, Any]:
    """The running summary, drawn as a message is: a model wrote it, so it is escaped as one."""
    service = salon_service(request)
    text = service.summary(salon_id).salon.stretch.summary
    agents = [seat.member.agent for seat in service.seats(salon_id)]
    return {"summary": message_body(text, agents) if text else None}


def _lines_context(
    request: Request, salon_id: int, groups: Collection[LineGroup], page: StreamPage
) -> dict[str, Any]:
    """What the list of lines shows. "whole" when the page is the list's start: an empty one then
    says so."""
    seats = salon_service(request).seats(salon_id)
    hues = {seat.member.agent.id: seat.member.agent.hue for seat in seats}
    return {
        "salon_id": salon_id,
        "page": page,
        "groups": ",".join(sorted(group.value for group in groups)),
        "every_group": set(groups) == set(LineGroup),
        "line_text": lambda line: line_text(line, hues),
        "cursor_text": cursor_text,
        "icons": LINE_ICONS,
        "whole": True,
        "newer": False,
    }


@router.get("/salons/{salon_id}/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, salon_id: int) -> Response:
    """The panel's insides: the figures, and the newest lines of every group."""
    service = salon_service(request)
    figures = service.figures(salon_id)
    page = service.stream(salon_id, set(LineGroup))
    context = {
        **figures_context(figures),
        **_summary_context(request, salon_id),
        **_lines_context(request, salon_id, set(LineGroup), page),
    }
    return HTMLResponse(fragment("_dashboard.html", context))


@router.get("/salons/{salon_id}/figures", response_class=HTMLResponse)
def figures(request: Request, salon_id: int) -> Response:
    """The tiles as they are now, and the summary to take the place of the one shown."""
    context = {
        **figures_context(salon_service(request).figures(salon_id)),
        **_summary_context(request, salon_id),
    }
    tiles = fragment("_dashboard_figures.html", context)
    return HTMLResponse(tiles + fragment("_dashboard_summary.html", {**context, "oob": True}))


@router.get("/salons/{salon_id}/stream", response_class=HTMLResponse)
def stream(
    request: Request, salon_id: int, groups: str = "", before: str = "", after: str = ""
) -> Response:
    """Lines of the Salon stream: the newest, those before a line shown (to go below it), or
    those after the newest shown (to go above it). When more came after it than a page holds,
    the newest page takes the list's place."""
    wanted = read_groups(groups)
    older = read_cursor(before) if before else None
    newer = read_cursor(after) if after else None
    if (
        wanted is None
        or (before and older is None)
        or (after and newer is None)
        or (older and newer)
    ):
        return Response(status_code=400)
    service = salon_service(request)
    if newer is not None:
        page = service.stream_since(salon_id, wanted, newer)
        if not page.more:
            context = _lines_context(request, salon_id, wanted, page)
            return HTMLResponse(fragment("_dashboard_lines.html", {**context, "newer": True}))
        page = service.stream(salon_id, wanted)
        context = _lines_context(request, salon_id, wanted, page)
        return HTMLResponse(fragment("_dashboard_lines.html", context), headers=RESTART)
    page = service.stream(salon_id, wanted, older)
    context = _lines_context(request, salon_id, wanted, page)
    return HTMLResponse(fragment("_dashboard_lines.html", {**context, "whole": older is None}))
