# This file was generated with the assistance of an AI coding tool.
"""One user's many calls stand behind each other, and another's waits for one of them at the most (``FairTurns``)."""

from __future__ import annotations

import asyncio

import pytest

from dataregium.ifcgraph.turns import ASKER, FairTurns, TooManyWaiting


def test_another_user_waits_for_one_call_at_the_most() -> None:
    async def run() -> list[str]:
        turns, order = FairTurns(), []

        async def call(user: str) -> None:
            ASKER.set(user)
            async with turns.turn():
                order.append(user)
                await asyncio.sleep(0)

        calls = [asyncio.create_task(call("anna")) for _ in range(5)]
        await asyncio.sleep(0)
        await asyncio.gather(*calls, asyncio.create_task(call("bo")))
        assert not turns._own, "nothing is kept of who has asked"
        return order

    assert asyncio.run(run()).index("bo") <= 1


def test_so_many_may_wait_and_a_cancelled_one_leaves_the_line() -> None:
    async def run() -> None:
        turns, go = FairTurns(most=2), asyncio.Event()

        async def call(user: str) -> None:
            ASKER.set(user)
            async with turns.turn():
                await go.wait()

        first, second = (asyncio.create_task(call("anna")) for _ in range(2))
        await asyncio.sleep(0)
        with pytest.raises(TooManyWaiting, match="2 calls waiting"):
            await asyncio.create_task(call("anna"))
        other = asyncio.create_task(call("bo"))
        second.cancel()
        await asyncio.gather(second, return_exceptions=True)
        third = asyncio.create_task(call("anna"))
        go.set()
        await asyncio.wait_for(asyncio.gather(first, other, third), 5)
        assert not turns._own

    asyncio.run(run())
