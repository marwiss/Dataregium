# This file was generated with the assistance of an AI coding tool.
"""The one queue of the heavy work on models: one at a time, and it knows who waits, so that a run can say how many
are ahead of it (ADR 0043). A turn goes by the name of the task that takes it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from types import TracebackType

#: How many turns of work a person waits for may pass one that nobody does, before it too stands in its place.
MOST_PASSING = 10


@dataclass(eq=False)
class _Place:
    name: str
    later: bool
    turn: asyncio.Future[None]
    passed: int = 0


class Turns:
    """``async with turns`` is the turn of work that a person waits for, and ``async with turns.later()`` of work the
    server does by itself, such as the checks of an upload: the first goes before the second in the line (F349 a),
    though never before what runs, and not more than ``MOST_PASSING`` times before the same one."""

    def __init__(self) -> None:
        self._line: list[_Place] = []  # the one whose turn it is first, then those that wait, in their order

    async def __aenter__(self) -> None:
        await self._enter(later=False)

    async def __aexit__(
        self, kind: type[BaseException] | None, value: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._next()

    @asynccontextmanager
    async def later(self) -> AsyncGenerator[None]:
        await self._enter(later=True)
        try:
            yield
        finally:
            self._next()

    async def _enter(self, *, later: bool) -> None:
        task = asyncio.current_task()
        place = _Place(task.get_name() if task is not None else "", later, asyncio.get_running_loop().create_future())
        if not self._line:
            self._line.append(place)
            return
        at = len(self._line)
        while not later and at > 1 and self._line[at - 1].later and self._line[at - 1].passed < MOST_PASSING:
            at -= 1
            self._line[at].passed += 1
        self._line.insert(at, place)
        try:
            await place.turn
        except BaseException:  # cancelled while it waited, or as it was given its turn
            if self._line[0] is place:
                self._next()
            else:
                self._line.remove(place)
            raise

    def _next(self) -> None:
        self._line.pop(0)
        if self._line and not self._line[0].turn.done():
            self._line[0].turn.set_result(None)

    def ahead(self, name: str) -> int | None:
        """How many are before the task ``name``; None when it does not wait here."""
        return next((at for at, place in enumerate(self._line) if place.name == name), None)


#: Who asks, for :class:`FairTurns`: the user's id, set by the endpoint for the call; one and the same where none is.
ASKER: ContextVar[str] = ContextVar("dataregium_asker", default="")


class TooManyWaiting(RuntimeError):
    """The one who asks has as many calls waiting as anyone may; the message is safe to show."""


class FairTurns:
    """One at a time, and of each user one at a time in the line: many or slow calls of one user stand behind each
    other, and another's waits for one of them at the most. An AI in a loop must not hold up everyone's."""

    def __init__(self, most: int = 8) -> None:
        self.most = most
        self._one = asyncio.Semaphore(1)
        self._own: dict[str, tuple[asyncio.Semaphore, int]] = {}  # each user's place in the line, and how many use it

    @asynccontextmanager
    async def turn(self) -> AsyncGenerator[None]:
        asker = ASKER.get()
        place, count = self._own.get(asker, (asyncio.Semaphore(1), 0))
        if count >= self.most:
            raise TooManyWaiting(f"You have {count} calls waiting on this server; wait for them to be answered")
        self._own[asker] = (place, count + 1)
        try:
            async with place, self._one:
                yield
        finally:
            count = self._own[asker][1] - 1
            if count:
                self._own[asker] = (place, count)
            else:
                del self._own[asker]
