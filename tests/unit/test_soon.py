# This file was generated with the assistance of an AI coding tool.
"""Work a page asks for and asks for again: done once, given to whoever asks, and never kept for long."""

from __future__ import annotations

import asyncio

import pytest

from dataregium.ifcgraph import soon


def test_the_same_work_is_done_once_and_given_when_it_is_there() -> None:
    async def scene() -> None:
        kept, ready, made = soon.Soon(), asyncio.Event(), []

        async def make() -> dict[str, int]:
            made.append(1)
            await ready.wait()
            return {"same": 7}

        assert await kept.get("a", make, seconds=0) is None
        assert await kept.get("a", make, seconds=0.01) is None
        ready.set()
        assert await kept.get("a", make, seconds=5) == {"same": 7} == await kept.get("a", make, seconds=0)
        assert made == [1]

    asyncio.run(scene())


def test_what_went_wrong_is_said_once_and_tried_again() -> None:
    async def scene() -> None:
        kept = soon.Soon()

        async def fails() -> None:
            raise RuntimeError("no")

        async def works() -> str:
            return "yes"

        with pytest.raises(RuntimeError):
            await kept.get("a", fails, seconds=5)
        assert await kept.get("a", works, seconds=5) == "yes"

    asyncio.run(scene())


def test_no_more_than_so_many_are_held_and_a_stop_ends_them(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(soon, "MOST", 1)
    monkeypatch.setattr(soon, "KEPT_SECONDS", 0)

    async def scene() -> None:
        kept = soon.Soon()

        async def works() -> str:
            return "yes"

        assert await kept.get("long", lambda: asyncio.sleep(60), seconds=0) is None
        assert await kept.get("other", works, seconds=0) == "yes", "one too many is waited for"
        assert list(kept._work) == ["long"]
        await kept.stop()
        await asyncio.sleep(0.05)
        assert not kept._work
        assert await kept.get("other", works, seconds=5) == "yes"
        await asyncio.sleep(0.05)
        assert not kept._work, "gone after its time"

    asyncio.run(scene())
