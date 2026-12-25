# This file was generated with the assistance of an AI coding tool.
"""The one queue of the heavy work on models: a semaphore of one that knows who waits, so that a run can say how many
are ahead of it (ADR 0043). A turn goes by the name of the task that takes it."""

from __future__ import annotations

import asyncio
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
