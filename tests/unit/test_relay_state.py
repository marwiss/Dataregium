# This file was generated with the assistance of an AI coding tool.
"""The relay's queue (ADR 0048): one tab at a time, a command handed out once, and what time and size take away."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from dataregium.relay import state
from dataregium.relay.content import MAX_PICTURE, MAX_TEXT, answer_content
from dataregium.relay.state import AnotherTab, Relay, RelayError, TabGone

READ = {"name": "read", "writes": False, "sends": False}
WRITE = {"name": "write", "writes": True, "sends": False}
SILENT = {"name": "silent", "sends": False}
SENDS = {"name": "send", "writes": False, "sends": True}
APPROVAL = {"name": "set_approval", "writes": False, "sends": False}
ALL = [READ, WRITE, SILENT, SENDS, APPROVAL]


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def relay(clock: Clock) -> Relay:
    return Relay(clock)


def ask(
    relay: Relay, name: str = "read", *, user: str = "u", asker: str = "f", reading: bool = False, args: Any = None
):
    return relay.ask(user, asker, "Claude", name, args or {}, reading=reading)


async def test_a_command_goes_to_the_tab_and_its_answer_back(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    run = ask(relay, args={"a": 1})
    assert await relay.next("u", tab, 0) is run
    assert run.state == "running"
    relay.answer("u", tab, run.id, answer_content(True, {"rows": 3}, None))
    got = await relay.settled("u", "f", run.id, 0)
    assert (
        got.over and got.ok and got.content == {"content": [{"type": "text", "text": '{"rows": 3}'}], "isError": False}
    )


async def test_a_waiting_tab_and_a_waiting_program_are_woken(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    waiting = asyncio.create_task(relay.next("u", tab, 60))
    await asyncio.sleep(0)
    run = ask(relay)
    assert await asyncio.wait_for(waiting, 1) is run
    settled = asyncio.create_task(relay.settled("u", "f", run.id, 60))
    await asyncio.sleep(0)
    relay.answer("u", tab, run.id, answer_content(True, 1, None))
    assert (await asyncio.wait_for(settled, 1)).over


async def test_an_older_question_never_takes_a_command(relay: Relay) -> None:
    """A question whose connection broke may still wait here: the newer one gets the command."""
    tab = relay.register("u", ALL, None, False)
    old = asyncio.create_task(relay.next("u", tab, 60))
    await asyncio.sleep(0)
    new = asyncio.create_task(relay.next("u", tab, 60))
    await asyncio.sleep(0)
    run = ask(relay)
    assert await asyncio.wait_for(old, 1) is None
    assert await asyncio.wait_for(new, 1) is run


@pytest.mark.parametrize("name", ["write", "silent", "send"])
def test_only_what_says_it_reads_and_sends_nothing_is_reading(relay: Relay, name: str) -> None:
    relay.register("u", ALL, None, False)
    with pytest.raises(RelayError, match="run_changing_command"):
        ask(relay, name, reading=True)
    assert ask(relay, name).state == "queued"


def test_an_approval_is_refused_by_name_and_never_listed(relay: Relay) -> None:
    relay.register("u", ALL, None, False)
    assert "set_approval" not in relay.commands("u")
    for name in ("set_approval", "model.set_approval"):
        for reading in (True, False):
            with pytest.raises(RelayError, match="Only a person"):
                ask(relay, name, reading=reading)


def test_one_tab_at_a_time(relay: Relay) -> None:
    first = relay.register("u", [READ], None, False)
    assert relay.register("u", [READ, WRITE], first, False) == first
    assert set(relay.commands("u")) == {"read", "write"}
    for tab in (None, "another"):
        with pytest.raises(AnotherTab):
            relay.register("u", [READ], tab, False)
    second = relay.register("u", [READ], None, True)
    assert second != first and len(second) >= 22  # 128 bits or more
    with pytest.raises(AnotherTab):
        asyncio.run(relay.next("u", first, 0))


async def test_a_lost_command_ends_as_unclear_and_never_runs_again(relay: Relay, clock: Clock) -> None:
    tab = relay.register("u", ALL, None, False)
    run = ask(relay)
    await relay.next("u", tab, 0)
    assert await relay.next("u", tab, 0) is None  # it asks again without having answered
    assert run.over and not run.ok and "unclear" in (run.error or "")
    relay.answer("u", tab, run.id, answer_content(True, "late", None))  # the answer that still came is kept
    assert (await relay.settled("u", "f", run.id, 0)).content is not None

    other = ask(relay)
    await relay.next("u", tab, 0)
    clock.now += state.TAB_SECONDS + 1
    assert (await relay.settled("u", "f", other.id, 0)).error == state.UNCLEAR + state.LOOK
    with pytest.raises(TabGone):
        await relay.next("u", tab, 0)


async def test_a_command_nobody_took_was_not_run(relay: Relay, clock: Clock) -> None:
    relay.register("u", ALL, None, False)
    run = ask(relay)
    clock.now += state.TAB_SECONDS + 1
    assert (await relay.settled("u", "f", run.id, 0)).error == state.NOT_RUN
    with pytest.raises(RelayError, match="No app is connected"):
        ask(relay)


async def test_a_long_command_lives_while_the_tab_watches_it(relay: Relay, clock: Clock) -> None:
    tab = relay.register("u", ALL, None, False)
    run = ask(relay)
    await relay.next("u", tab, 0)
    for _ in range(10):
        clock.now += state.TAB_SECONDS - 1
        assert (await relay.watch("u", tab, run.id, 0)).state == "running"
        relay.sweep()
    assert not run.over and relay.connected("u")


async def test_stopping(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    waiting, running = ask(relay), ask(relay)
    relay.stop("u", "f", waiting.id)
    assert waiting.state == "cancelled" and await relay.next("u", tab, 0) is running
    relay.stop("u", "f", running.id)
    assert (await relay.watch("u", tab, running.id, 60)).state == "cancelling"
    relay.answer("u", tab, running.id, answer_content(False, None, "stopped"))
    assert running.state == "cancelled"


async def test_turning_it_off_ends_everything_and_says_so(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    running, waiting = ask(relay), ask(relay)
    await relay.next("u", tab, 0)
    relay.leave("u", "another")
    assert not waiting.over
    relay.leave("u", tab)
    for run in (running, waiting):
        assert run.over and "turned the control off" in (run.error or "")
    assert not relay.connected("u")


async def test_a_second_answer_changes_nothing(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    run = ask(relay)
    await relay.next("u", tab, 0)
    first = answer_content(True, 1, None)
    relay.answer("u", tab, run.id, first)
    assert relay.answer("u", tab, run.id, answer_content(False, None, "no")).content is first


async def test_a_command_that_never_left_goes_back_first(relay: Relay) -> None:
    tab = relay.register("u", ALL, None, False)
    first, _second = ask(relay), ask(relay)
    assert await relay.next("u", tab, 0) is first
    relay.put_back("u", first)
    assert await relay.next("u", tab, 0) is first


def test_the_caps(relay: Relay, monkeypatch: pytest.MonkeyPatch) -> None:
    relay.register("u", ALL, None, False)
    for _ in range(state.MAX_QUEUED):
        ask(relay)
    with pytest.raises(RelayError, match="wait already"):
        ask(relay)
    relay.register("v", ALL, None, False)
    monkeypatch.setattr(state, "MAX_BYTES", 100)
    with pytest.raises(RelayError, match="full for the moment"):
        ask(relay, user="v", args={"text": "x" * 200})
    with pytest.raises(RelayError, match="cannot carry"):
        ask(relay, user="v", args={"text": "\ud800"})


async def test_the_oldest_answers_make_room_and_all_go_in_time(relay: Relay, clock: Clock, monkeypatch) -> None:
    tab = relay.register("u", ALL, None, False)
    runs = []
    monkeypatch.setattr(state, "MAX_BYTES", 500)
    for _ in range(3):
        clock.now += 1
        run = ask(relay)
        await relay.next("u", tab, 0)
        relay.answer("u", tab, run.id, answer_content(True, "x" * 150, None))
        runs.append(run)
    assert runs[0].id not in relay.desks["u"].runs and runs[2].id in relay.desks["u"].runs
    clock.now += state.DONE_SECONDS + 1
    relay.sweep()
    assert relay.desks == {}


def test_the_answers_sizes_and_pictures() -> None:
    picture = {"mime_type": "image/png", "base64": "iVBORw0KGgo="}
    content = answer_content(True, {"image": picture, "width": 5}, None)["content"]
    assert content[0] == {"type": "image", "data": "iVBORw0KGgo=", "mimeType": "image/png"}
    assert content[1]["text"] == '{"image": {"mime_type": "image/png"}, "width": 5}'
    assert not answer_content(True, "x" * (MAX_TEXT - 2), None)["isError"]
    for wrong in (
        "x" * MAX_TEXT,
        float("nan"),
        {"image": picture | {"mime_type": "image/svg+xml"}},
        {"image": picture | {"base64": "iVBORw0KGgo<"}},
        {"image": picture | {"base64": "iVBORw0KGgo" + "A" * MAX_PICTURE}},
    ):
        assert answer_content(True, wrong, None)["isError"]


async def test_half_a_character_in_an_answer_is_mended(relay: Relay) -> None:
    """JavaScript cuts a text in the middle of an emoji, and JSON carries the half that is left. UTF-8 does not."""
    tab = relay.register("u", ALL, None, False)
    run = ask(relay)
    await relay.next("u", tab, 0)
    relay.answer("u", tab, run.id, answer_content(True, {"name": "Hus \ud83d", "whole": "\U0001f3e0"}, None))
    got = await relay.settled("u", "f", run.id, 0)
    assert got.over and got.ok and got.content is not None
    assert got.content["content"][0]["text"] == '{"name": "Hus \ufffd", "whole": "\U0001f3e0"}'
