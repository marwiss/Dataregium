# This file was generated with the assistance of an AI coding tool.
"""The one queue of the heavy work on models: a semaphore of one that knows who waits, so that a run can say how many
are ahead of it (ADR 0043). A turn goes by the name of the task that takes it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from types import TracebackType


class Turns:
    def __init__(self) -> None:
        self._one = asyncio.Semaphore(1)
        self._line: list[tuple[str]] = []  # the one whose turn it is first, then those that wait, in their order

    async def __aenter__(self) -> None:
        task = asyncio.current_task()
        entry = (task.get_name() if task is not None else "",)
        self._line.append(entry)
        try:
            await self._one.acquire()
        except BaseException:  # cancelled while it waited
            self._leave(entry)
            raise

    async def __aexit__(
        self, kind: type[BaseException] | None, value: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._line.pop(0)
        self._one.release()

    def _leave(self, entry: tuple[str]) -> None:
        self._line = [other for other in self._line if other is not entry]

    def ahead(self, name: str) -> int | None:
        """How many are before the task ``name``; None when it does not wait here."""
        return next((place for place, (waiting,) in enumerate(self._line) if waiting == name), None)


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
