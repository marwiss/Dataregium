# This file was generated with the assistance of an AI coding tool.
"""The relay's queue (ADR 0048): each user's commands from an AI program to the app, and the answers on their way back.

Everything is in memory, in the one process that serves the module, and goes within the times below; a restart forgets
it all. A user has one tab at a time, the app's page that said which commands it has, and one queue. The tab takes a
command, runs it and answers before it asks for the next one. A command is handed out at most once: when the tab that
took it is lost, it ends with words that say it is unclear whether it ran, and is never run again. An answer that still
comes is kept. The log has a command's name, its time and how it ended, never what it was given or answered.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from dataregium.logging import get_logger

TAB_SECONDS = 60.0  # a tab that has not been heard from for this long is gone
QUEUED_SECONDS = 3600.0
RUNNING_SECONDS = 6 * 3600.0
DONE_SECONDS = 1800.0
MAX_QUEUED = 20
MAX_DONE = 50
MAX_BYTES = 64 * 1024 * 1024  # what every user's commands and answers may hold together

#: What only a person does, whatever a tab says it has.
REFUSED = frozenset({"set_approval", "model.set_approval"})

UNCLEAR = "The app was closed, asleep or loaded anew while the command ran, so it is unclear whether it was done. "
LOOK = "Look at the data before asking for it again."
NOT_RUN = "The app was closed before it took the command, so nothing was done."
TURNED_OFF = "The person turned the control off in the app."
NO_APP = (
    "No app is connected: the person opens Dataspatium in the browser, signs in to this server and turns on the control "
    "from outside there."
)

log = get_logger(__name__)


class RelayError(Exception):
    """A refusal, in fixed words that never repeat what was sent."""


class TabGone(RelayError):
    """The tab is not known: it has expired, or the server has restarted."""


class AnotherTab(RelayError):
    """Another tab of the same user is at it."""


@dataclass
class Run:
    id: str
    name: str
    args: dict[str, Any]
    asker: str  # the sign-in that asked, which alone reads and stops it
    program: str
    asked_at: float
    size: int
    state: str = "queued"  # queued, running, cancelling, done or cancelled
    tab: str | None = None
    seen: float = 0.0
    started: float = 0.0
    ended_at: float | None = None
    ok: bool = False
    content: dict[str, Any] | None = None  # the app's answer, as the AI program gets it
    error: str | None = None  # why it ended without one
    answered: bool = False  # by the app; an end the relay itself gave can still be replaced by the answer

    @property
    def over(self) -> bool:
        return self.state in ("done", "cancelled")


@dataclass
class Tab:
    id: str
    commands: dict[str, dict[str, Any]]
    seen: float
    asking: int = 0  # the newest question for a command; an older one that still waits gets none


@dataclass
class Desk:
    """One user's side of the relay."""

    tab: Tab | None = None
    runs: dict[str, Run] = field(default_factory=dict)
    queue: list[Run] = field(default_factory=list)
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def tell(self) -> None:
        self.changed.set()
        self.changed = asyncio.Event()


def reads_only(command: dict[str, Any]) -> bool:
    """Whether a command of the catalogue only reads: when it says both that it changes nothing and sends nothing."""
    return command.get("writes") is False and command.get("sends") is False


class Relay:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.desks: dict[str, Desk] = {}
        self.programs: dict[str, str] = {}  # what each sign-in calls itself

    # -- the app's side ---------------------------------------------------------------

    def register(self, user_id: str, commands: list[dict[str, Any]], tab: str | None, take_over: bool) -> str:
        """The tab that has these commands, by its id: the same again when it is the user's tab already."""
        self.sweep()
        desk = self.desks.setdefault(user_id, Desk())
        known = {c["name"]: c for c in commands if c["name"] not in REFUSED}
        now = self.clock()
        if desk.tab is not None:
            if desk.tab.id == tab:
                desk.tab.commands, desk.tab.seen = known, now
                desk.tell()
                return desk.tab.id
            if not take_over:
                raise AnotherTab("Another tab is connected")
        desk.tab = Tab(secrets.token_urlsafe(24), known, now)
        desk.tell()
        return desk.tab.id

    def leave(self, user_id: str, tab: str) -> None:
        """The person turned the control off, or the page went away: what waits and what runs ends."""
        desk = self.desks.get(user_id)
        if desk is None or desk.tab is None or desk.tab.id != tab:
            return
        desk.tab = None
        for run in list(desk.runs.values()):
            if run.state == "queued":
                self._end(desk, run, "cancelled", f"{TURNED_OFF} The command was not run.")
            elif not run.over and run.tab == tab:
                self._end(desk, run, "cancelled", f"{TURNED_OFF} The command had begun. {LOOK}")
        desk.tell()

    async def next(self, user_id: str, tab: str, wait: float) -> Run | None:
        """The next command for the tab, or None after ``wait`` seconds."""
        desk, mine = self._tab(user_id, tab)
        for run in list(desk.runs.values()):
            if not run.over and run.state != "queued" and run.tab == tab:
                self._end(desk, run, "done", UNCLEAR + LOOK)  # the tab asks for another without having answered it
        mine.asking += 1
        asking = mine.asking
        until = self.clock() + wait
        while True:
            desk, mine = self._tab(user_id, tab)
            if mine.asking != asking:
                return None
            if desk.queue:
                run = desk.queue.pop(0)
                run.state, run.tab, run.started, run.seen = "running", tab, self.clock(), self.clock()
                desk.tell()
                return run
            if not await self._changed(desk, until):
                return None

    def put_back(self, user_id: str, run: Run) -> None:
        """The command never left: the page that asked had gone."""
        desk = self.desks.get(user_id)
        if desk is not None and run.state == "running":
            run.state, run.tab = "queued", None
            desk.queue.insert(0, run)
            desk.tell()

    def withdraw(self, user_id: str, run: Run) -> None:
        """The command never left: the program that asked has been signed out."""
        desk = self.desks.get(user_id)
        if desk is not None:
            self._end(desk, run, "cancelled", "The program that asked has been signed out.")

    async def watch(self, user_id: str, tab: str, run_id: str, wait: float) -> Run:
        """The command the tab runs, once it is to stop or is over, or after ``wait`` seconds."""
        desk, run = self._taken(user_id, tab, run_id)
        until = self.clock() + wait
        while True:
            run.seen = self.clock()
            if desk.tab is not None and desk.tab.id == tab:
                desk.tab.seen = run.seen
            if run.state != "running" or not await self._changed(desk, until):
                return run

    def answer(self, user_id: str, tab: str, run_id: str, content: dict[str, Any]) -> Run:
        """The app's answer to a command, as MCP content; the first one counts, and another changes nothing."""
        desk, run = self._taken(user_id, tab, run_id)
        if desk.tab is not None and desk.tab.id == tab:
            desk.tab.seen = self.clock()
        if run.answered:
            return run
        run.answered, run.ok, run.content = True, not content["isError"], content
        run.size += _size(content)
        self._end(desk, run, "done" if run.ok or run.state != "cancelling" else "cancelled", None)
        self._fit()
        return run

    def stop_from_app(self, user_id: str, tab: str, run_id: str) -> Run:
        desk, run = self._taken(user_id, tab, run_id)
        return self._stop(desk, run)

    # -- the AI program's side ----------------------------------------------------------

    def commands(self, user_id: str) -> dict[str, dict[str, Any]]:
        """The commands of the user's tab; :class:`RelayError` when there is none."""
        self.sweep()
        desk = self.desks.get(user_id)
        if desk is None or desk.tab is None:
            raise RelayError(NO_APP)
        return desk.tab.commands

    def ask(self, user_id: str, asker: str, program: str, name: str, args: dict[str, Any], *, reading: bool) -> Run:
        """Queue a command of the tab's catalogue; one that changes something is refused where only reading is asked."""
        if name in REFUSED:
            raise RelayError("Only a person sets an approval, in the app.")
        commands = self.commands(user_id)
        if name not in commands:
            raise RelayError("The app has no command of that name: list_commands names them.")
        if reading and not reads_only(commands[name]):
            raise RelayError("That command can change or send something: run it with run_changing_command.")
        desk = self.desks[user_id]
        if len(desk.queue) >= MAX_QUEUED:
            raise RelayError(f"{MAX_QUEUED} commands wait already: read their answers, or stop some, first.")
        try:
            size = _size(args)
        except (ValueError, RecursionError):  # half a character, or nested beyond reason
            raise RelayError("The arguments hold something JSON cannot carry.") from None
        self._fit(size)
        if self._held() + size > MAX_BYTES:
            raise RelayError("The relay is full for the moment: try again in a while.")
        run = Run(secrets.token_urlsafe(24), name, args, asker, program, self.clock(), size)
        desk.runs[run.id] = run
        desk.queue.append(run)
        desk.tell()
        return run

    async def settled(self, user_id: str, asker: str, run_id: str, wait: float) -> Run:
        """A command of the sign-in's own, once it is over or after ``wait`` seconds."""
        until = self.clock() + wait
        while True:
            self.sweep()
            desk, run = self._asked(user_id, asker, run_id)
            if run.over or not await self._changed(desk, until):
                return run

    def stop(self, user_id: str, asker: str, run_id: str) -> Run:
        desk, run = self._asked(user_id, asker, run_id)
        return self._stop(desk, run)

    def connected(self, user_id: str) -> bool:
        self.sweep()
        desk = self.desks.get(user_id)
        return desk is not None and desk.tab is not None

    # -- time and size --------------------------------------------------------------------

    def sweep(self) -> None:
        """What has had its time goes: tabs, commands and answers, of every user."""
        now = self.clock()
        for user_id, desk in list(self.desks.items()):
            if desk.tab is not None and now - desk.tab.seen > TAB_SECONDS:
                desk.tab = None
                desk.tell()
            for run in list(desk.runs.values()):
                if run.over:
                    if now - (run.ended_at or now) > DONE_SECONDS:
                        del desk.runs[run.id]
                elif run.state == "queued":
                    if desk.tab is None:
                        self._end(desk, run, "done", NOT_RUN)
                    elif now - run.asked_at > QUEUED_SECONDS:
                        self._end(desk, run, "done", "The command waited too long and was not run.")
                elif now - run.seen > TAB_SECONDS or now - run.started > RUNNING_SECONDS:
                    self._end(desk, run, "done", UNCLEAR + LOOK)
            over = sorted((run for run in desk.runs.values() if run.over), key=lambda run: run.ended_at or 0)
            for run in over[:-MAX_DONE]:
                del desk.runs[run.id]
            if desk.tab is None and not desk.runs:
                del self.desks[user_id]

    def _held(self) -> int:
        return sum(run.size for desk in self.desks.values() for run in desk.runs.values())

    def _fit(self, more: int = 0) -> None:
        """The oldest answers go, whosever they are, until what is held and ``more`` fit."""
        held = self._held() + more
        if held <= MAX_BYTES:
            return
        over = [
            (run.ended_at or 0, run.id, desk) for desk in self.desks.values() for run in desk.runs.values() if run.over
        ]
        for _at, run_id, desk in sorted(over, key=lambda one: one[:2]):
            held -= desk.runs.pop(run_id).size
            if held <= MAX_BYTES:
                return

    async def _changed(self, desk: Desk, until: float) -> bool:
        """Waits for something to change at the desk; False when the time is up. It wakes now and then, as a tab that is
        lost tells nobody."""
        left = until - self.clock()
        if left <= 0:
            return False
        try:
            await asyncio.wait_for(desk.changed.wait(), min(left, 5.0))
        except TimeoutError:
            pass
        return True

    def _tab(self, user_id: str, tab: str) -> tuple[Desk, Tab]:
        """The user's tab, heard from now."""
        desk = self.desks.get(user_id)
        if desk is None or desk.tab is None:
            raise TabGone("The tab is not connected: send the commands again")
        if desk.tab.id != tab:
            raise AnotherTab("Another tab has taken over")
        desk.tab.seen = self.clock()
        self.sweep()
        return desk, desk.tab

    def _taken(self, user_id: str, tab: str, run_id: str) -> tuple[Desk, Run]:
        desk = self.desks.get(user_id)
        run = desk.runs.get(run_id) if desk is not None else None
        if desk is None or run is None or run.tab != tab:
            raise TabGone("The command is not known")
        return desk, run

    def _asked(self, user_id: str, asker: str, run_id: str) -> tuple[Desk, Run]:
        desk = self.desks.get(user_id)
        run = desk.runs.get(run_id) if desk is not None else None
        if desk is None or run is None or run.asker != asker:
            raise RelayError("This sign-in has no run with that number: its answer may be too old.")
        return desk, run

    def _stop(self, desk: Desk, run: Run) -> Run:
        if run.state == "queued":
            self._end(desk, run, "cancelled", "Stopped before it was run.")
        elif run.state == "running":
            run.state = "cancelling"
            desk.tell()
        return run

    def _end(self, desk: Desk, run: Run, state: str, error: str | None) -> None:
        if run in desk.queue:
            desk.queue.remove(run)
        run.state, run.error, run.ended_at = state, error, self.clock()
        log.info(
            "app_relay_command",
            command=run.name,
            outcome="answered" if run.ok else "refused_or_failed" if run.answered else state,
            seconds=round(run.ended_at - (run.started or run.asked_at), 1),
        )
        desk.tell()


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode())
