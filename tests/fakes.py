"""Fakes for tests: a clock that moves only when slept, a scripted model client, directors."""

import asyncio
import json
import re
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from causeurs.facts.chat import ChatRequest, ChatResult
from causeurs.hub import Hub, HubItem
from causeurs.llm.client import ModelCallError
from causeurs.rules.floor import FloorView
from causeurs.texts.guard import GUARD_HEAD
from causeurs.texts.summary import SUMMARY_SYSTEM


class FakeClock:
    """Starts at 2026-12-05 00:00 UTC; sleep() advances it at once and records the seconds."""

    def __init__(self, start: datetime = datetime(2026, 12, 5, tzinfo=UTC)) -> None:
        self._now = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        """Move the clock on without recording a sleep, as a model call's time would."""
        self._now += timedelta(seconds=seconds)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self._now += timedelta(seconds=seconds)
        await asyncio.sleep(0)


class FakeModelClient:
    """Returns the scripted items in order (a str is the reply text, a ChatResult is returned
    as it is, an exception is raised), then a default reply {"message": "Line <n>"}, n counting
    every call from 1. Listen requests play their own per-agent script, or a default report.
    Guard requests play their own script, or pass, and touch no counter. Summary and tidying
    requests play their own scripts, known by their system message.
    Each call yields to the event loop a few times, so concurrent calls overlap."""

    def __init__(  # noqa: PLR0913  # a fake, one keyword per scripted behaviour
        self,
        script: Iterable[str | ChatResult | Exception] = (),
        *,
        prompt_tokens: int = 100,
        completion_tokens: int = 20,
        cached_tokens: int = 0,
        listen_scripts: Mapping[str, Iterable[str | ChatResult | Exception]] | None = None,
        relevances: Mapping[str, int] | None = None,
        report_for: Callable[[int], dict[str, Any]] | None = None,
        guard_script: Iterable[str | ChatResult | Exception] = (),
        summary_script: Iterable[str | ChatResult | Exception] = (),
        tidy_script: Iterable[str | ChatResult | Exception] = (),
        call_seconds: float = 0.0,
        model_list: Sequence[str] | ModelCallError = ("test-model",),
    ) -> None:
        self._script: deque[str | ChatResult | Exception] = deque(script)
        self._listen_scripts = {
            name: deque(items) for name, items in (listen_scripts or {}).items()
        }
        self._relevances = dict(relevances or {})
        self._report_for = report_for
        self._guard_script: deque[str | ChatResult | Exception] = deque(guard_script)
        self._summary_script: deque[str | ChatResult | Exception] = deque(summary_script)
        self._tidy_script: deque[str | ChatResult | Exception] = deque(tidy_script)
        self._prompt_tokens = prompt_tokens
        self._completion_tokens = completion_tokens
        self._cached_tokens = cached_tokens
        self._call_seconds = call_seconds
        self._model_list = model_list
        self.clock: FakeClock | None = None
        self.requests: list[ChatRequest] = []
        self.listen_requests: list[ChatRequest] = []
        self.guard_requests: list[ChatRequest] = []
        self.summary_requests: list[ChatRequest] = []
        self.tidy_requests: list[ChatRequest] = []
        self.all_requests: list[ChatRequest] = []
        self.in_flight = 0
        self.max_in_flight = 0

    def _advance(self) -> None:
        """Move the client's clock on by a call's seconds, without recording a sleep."""
        if self.clock is not None:
            self.clock.advance(self._call_seconds)

    async def models(self) -> list[str]:
        """The model list the test gave, or the error it gave."""
        if isinstance(self._model_list, ModelCallError):
            raise self._model_list
        return list(self._model_list)

    async def chat(self, request: ChatRequest) -> ChatResult:
        if is_guard_request(request):
            self.guard_requests.append(request)
            result = self._next_guard()
            self._advance()
            return result
        if is_summary_request(request):
            self.summary_requests.append(request)
            return await self._summary_chat(request)
        if is_tidy_request(request):
            self.tidy_requests.append(request)
            return await self._tidy_chat(request)
        self.all_requests.append(request)
        listen = is_listen_request(request)
        if listen:
            self.listen_requests.append(request)
        else:
            self.requests.append(request)
        number = len(self.all_requests)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            for _ in range(3):
                await asyncio.sleep(0)
            if listen:
                item = self._next_listen(request)
            elif self._script:
                item = self._script.popleft()
            else:
                item = json.dumps({"message": f"Line {number}"})
            if isinstance(item, Exception):
                raise item
            if isinstance(item, ChatResult):
                self._advance()
                return item
            result = ChatResult(
                item, self._prompt_tokens, self._completion_tokens, self._cached_tokens
            )
            self._advance()
            return result
        finally:
            self.in_flight -= 1

    def _next_listen(self, request: ChatRequest) -> str | ChatResult | Exception:
        name = agent_name(request)
        script = self._listen_scripts.get(name)
        if script:
            return script.popleft()
        return self._default_listen_reply(request, name)

    async def _summary_chat(self, request: ChatRequest) -> ChatResult:
        for _ in range(3):
            await asyncio.sleep(0)
        if self._summary_script:
            item = self._summary_script.popleft()
        else:
            item = f"Summary {len(self.summary_requests)}"
        if isinstance(item, Exception):
            raise item
        if isinstance(item, ChatResult):
            self._advance()
            return item
        result = ChatResult(item, self._prompt_tokens, self._completion_tokens, self._cached_tokens)
        self._advance()
        return result

    async def _tidy_chat(self, request: ChatRequest) -> ChatResult:
        for _ in range(3):
            await asyncio.sleep(0)
        if self._tidy_script:
            item = self._tidy_script.popleft()
        else:
            item = json.dumps({"memory": "- Tidied memory.", "knowledge": "- Tidied knowledge."})
        if isinstance(item, Exception):
            raise item
        if isinstance(item, ChatResult):
            self._advance()
            return item
        result = ChatResult(item, self._prompt_tokens, self._completion_tokens, self._cached_tokens)
        self._advance()
        return result

    def _next_guard(self) -> ChatResult:
        if not self._guard_script:
            return ChatResult('{"verdict": "pass"}', 0, 0)
        item = self._guard_script.popleft()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, ChatResult):
            return item
        return ChatResult(item, 0, 0)

    def _default_listen_reply(self, request: ChatRequest, name: str) -> ChatResult:
        found = re.search(r"New: ([^.]*)\.", request.messages[2].content)
        seqs = [int(seq) for seq in re.findall(r"#(\d+)", found.group(1) if found else "")]
        if self._report_for is not None:
            reports = [self._report_for(seq) for seq in seqs]
        else:
            relevance = self._relevances.get(name, 5)
            reports = [
                {
                    "message": seq,
                    "relevance": relevance,
                    "challenged": False,
                    "stance": "neither",
                    "thread": "answers",
                    "moved": False,
                    "tone": "calm",
                }
                for seq in seqs
            ]
        return ChatResult(
            json.dumps({"reports": reports}),
            self._prompt_tokens,
            self._completion_tokens,
            self._cached_tokens,
        )


def is_listen_request(request: ChatRequest) -> bool:
    """A listen request's third message is the listening ending; a repair adds messages after it."""
    return len(request.messages) >= 3 and "You are listening, " in request.messages[2].content


def is_guard_request(request: ChatRequest) -> bool:
    """A guard request's system message is the guard's head."""
    return request.messages[0].content.startswith(GUARD_HEAD)


def is_summary_request(request: ChatRequest) -> bool:
    """A summary request's system message starts with the Rapporteur's first sentence."""
    return request.messages[0].content.startswith(SUMMARY_SYSTEM.split(". ", 1)[0])


def is_tidy_request(request: ChatRequest) -> bool:
    """A tidying request's system message says the agent tidies its own notes."""
    return (
        request.messages[0].content.startswith("You are ")
        and "tidy your own notes" in request.messages[0].content
    )


def is_outburst_request(request: ChatRequest) -> bool:
    """An outburst request's third message is the outburst ending."""
    return len(request.messages) >= 3 and "provoked you, " in request.messages[2].content


def agent_name(request: ChatRequest) -> str:
    """The agent named in the system message's Name line."""
    found = re.search(r"^Name: (.+)$", request.messages[0].content, re.MULTILINE)
    return found.group(1).strip() if found else ""


class ScriptedDirector:
    """Returns the scripted picks in order, then nobody."""

    def __init__(self, picks: Iterable[list[int]]) -> None:
        self._picks = deque(picks)
        self.views: list[FloorView] = []

    def pick(self, view: FloorView) -> list[int]:
        self.views.append(view)
        return self._picks.popleft() if self._picks else []


class EveryoneDirector:
    """Gives the floor to every candidate at once (to test the ceiling)."""

    def pick(self, view: FloorView) -> list[int]:
        return [candidate.agent_id for candidate in view.candidates]


class RecordingHub(Hub):
    """A hub that also keeps everything published, in order."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[HubItem] = []

    def publish(self, item: HubItem) -> None:
        self.published.append(item)
        super().publish(item)
