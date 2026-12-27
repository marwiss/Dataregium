# This file was generated with the assistance of an AI coding tool.
"""The runs of heavy work (ADR 0043) without a database: the queue's places, a cancelled worker, a run's state."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("ifc_db", reason="the ifc-db extra is not installed")

from dataregium.ifcgraph import runs as work
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.ifcgraph.turns import MOST_PASSING, Turns
from dataregium.ifcgraph.worker_errors import TimedOut, said
from dataregium.store.jobs import runs


def test_the_queue_says_how_many_are_ahead_also_when_one_leaves() -> None:
    async def scene() -> None:
        turns, go = Turns(), asyncio.Event()
        order: list[str] = []

        async def job(name: str) -> None:
            async with turns:
                order.append(name)
                await go.wait()

        tasks = {name: asyncio.create_task(job(name), name=name) for name in "abcd"}
        await asyncio.sleep(0)
        assert [turns.ahead(name) for name in "abcde"] == [0, 1, 2, 3, None]
        tasks["b"].cancel()
        await asyncio.gather(tasks["b"], return_exceptions=True)
        assert [turns.ahead(name) for name in "abcd"] == [0, None, 1, 2]
        go.set()
        await asyncio.gather(tasks["a"], tasks["c"], tasks["d"])
        assert order == ["a", "c", "d"] and turns.ahead("d") is None

    asyncio.run(scene())


def test_what_a_person_waits_for_goes_before_the_servers_own_work_but_not_for_ever() -> None:
    async def scene() -> None:
        turns, go = Turns(), asyncio.Event()
        order: list[str] = []

        async def job(name: str, later: bool) -> None:
            async with turns.later() if later else turns:
                order.append(name)
                await go.wait()

        def start(name: str, *, later: bool = False) -> asyncio.Task[None]:
            return asyncio.create_task(job(name, later), name=name)

        tasks = [start("runs", later=True), start("check", later=True), start("trial"), start("merge")]
        await asyncio.sleep(0)
        assert [turns.ahead(name) for name in ("runs", "trial", "merge", "check")] == [0, 1, 2, 3]
        tasks += [start(str(number)) for number in range(MOST_PASSING)]
        await asyncio.sleep(0)
        assert turns.ahead("check") == MOST_PASSING + 1, "it is passed so many times and no more"
        go.set()
        await asyncio.gather(*tasks)
        assert order[:3] == ["runs", "trial", "merge"] and order[-3:] == ["check", "8", "9"]

    asyncio.run(scene())


def test_a_turn_given_to_one_that_is_cancelled_goes_to_the_next() -> None:
    async def scene() -> None:
        turns, order = Turns(), []

        async def job(name: str) -> None:
            async with turns:
                order.append(name)

        await turns.__aenter__()
        given, following = (asyncio.create_task(job(name), name=name) for name in ("given", "following"))
        await asyncio.sleep(0)
        await turns.__aexit__(None, None, None)  # its turn, before it has run
        given.cancel()
        await asyncio.gather(given, following, return_exceptions=True)
        assert order == ["following"] and turns.ahead("following") is None

    asyncio.run(scene())


def _running(marker: Path) -> bool:
    """Whether the worker still writes: a file that no longer grows has nobody behind it."""
    before = marker.stat().st_size
    asyncio.run(asyncio.sleep(0.5))
    return marker.stat().st_size != before


@pytest.mark.parametrize("cancelled", [True, False])
def test_a_worker_goes_with_its_run(cancelled: bool, tmp_path: Path) -> None:
    marker = tmp_path / "ticks"
    code = (
        "import sys, time\n"
        "with open(sys.argv[1], 'a', buffering=1) as out:\n"
        "    while True:\n"
        "        out.write('x\\n'); time.sleep(0.02)\n"
    )
    service: Any = SimpleNamespace(settings=SimpleNamespace(ifcgraph_timeout_seconds=60))

    async def scene() -> None:
        command = [sys.executable, "-c", code, os.fspath(marker)]
        run = IfcGraphService._run_worker(service, command, "the work", seconds=60 if cancelled else 2)
        task = asyncio.create_task(run)
        if cancelled:
            while not marker.exists() or not marker.stat().st_size:  # noqa: ASYNC110
                await asyncio.sleep(0.02)
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancelled else TimedOut):
            await task

    asyncio.run(scene())
    assert not _running(marker)


@pytest.mark.parametrize(
    ("job", "error", "state"),
    [
        ("queued", None, "queued"),
        ("running", None, "running"),
        ("clean", None, "done"),
        ("issues", None, "done"),
        ("approved", None, "done"),
        ("done", None, "done"),
        ("cancelled", "x", "cancelled"),
        ("failed", "Refused: no", "failed"),
        ("failed", said(TimedOut("the validation exceeded 900 s")), "timed_out"),
        ("gone", None, "failed"),
    ],
)
def test_a_run_has_the_state_of_its_job(job: str, error: str | None, state: str) -> None:
    row = runs.seen({"state": job, "error": error, "finished_at": "2026-12-24T20:00:00Z"})
    assert row["state"] == state
    assert (row["error"] is not None) == (state in ("failed", "timed_out"))
    assert (row["finished_at"] is None) == (state in runs.UNFINISHED)


def test_the_same_order_has_the_same_key_and_the_file_limit_follows_the_memory() -> None:
    assert runs.order_key("change", [False, {"a": 1, "b": 2}]) == runs.order_key("change", [False, {"b": 2, "a": 1}])
    assert runs.order_key("change", [False, {}]) != runs.order_key("change", [True, {}])
    assert work.max_file_bytes(4096) == 512 * 1024 * 1024
