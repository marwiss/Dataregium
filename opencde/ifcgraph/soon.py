# This file was generated with the assistance of an AI coding tool.
"""Answers that may take longer than a page should: the work goes on in the background, and the page that asked for it
says so and asks again until it is there. Nothing is kept beyond a few minutes, and only in memory."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

#: As many as are worked on or kept at once; whoever asks for one more waits for it, as without this.
MOST = 16
KEPT_SECONDS = 300


class Soon:
    def __init__(self) -> None:
        self._work: dict[str, asyncio.Task[Any]] = {}

    async def get(self, name: str, make: Callable[[], Coroutine[Any, Any, Any]], *, seconds: float) -> Any | None:
        """What ``make`` gives, or None when it is not there within ``seconds``; the same ``name`` asked for again takes
        up the same work. What it raises is raised to one that asks, and the next one starts afresh. The task has the
        name, by which ``Turns.ahead`` finds it."""
        task = self._work.get(name)
        if task is None:
            if len(self._work) >= MOST:
                return await make()
            task = self._work[name] = asyncio.create_task(make(), name=name)
            task.add_done_callback(self._done)
        await asyncio.wait({task}, timeout=seconds)
        if not task.done():
            return None
        if task.cancelled() or task.exception() is not None:
            self._forget(name, task)
        return task.result()

    def _done(self, task: asyncio.Task[Any]) -> None:
        if not task.cancelled():
            task.exception()  # seen, also when nobody asks again
        asyncio.get_running_loop().call_later(KEPT_SECONDS, self._forget, task.get_name(), task)

    def _forget(self, name: str, task: asyncio.Task[Any]) -> None:
        if self._work.get(name) is task:
            del self._work[name]

    async def stop(self) -> None:
        tasks = list(self._work.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
