# This file was generated with the assistance of an AI coding tool.
"""A check takes more of the computer only when there is room for it."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from dataregium.ifcgraph import room

MB = 1024 * 1024
GB = 1024 * MB


def _file(folder: Path, size: int) -> Path:
    path = folder / "model.ifc"
    with path.open("wb") as file:
        file.truncate(size)  # its size alone
    return path


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(room, "_MEMINFO", tmp_path / "meminfo")
    monkeypatch.setattr(room, "_CGROUP", tmp_path)
    monkeypatch.setattr(room, "_WINDOWS", False)

    def set_to(free: int, processors: int = 8, limit: str | None = None, used: int = 0) -> None:
        (tmp_path / "meminfo").write_text(f"MemTotal: 1 kB\nMemAvailable:   {free // 1024} kB\n", "ascii")
        if limit is not None:
            (tmp_path / "memory.max").write_text(limit + "\n", "ascii")
            (tmp_path / "memory.current").write_text(f"{used}\n", "ascii")
        monkeypatch.setattr(room, "_processors", lambda: processors)

    return set_to


@pytest.mark.parametrize(
    ("free", "processors", "size", "at_once"),
    [
        (16 * GB, 8, 14 * MB, 4),
        (16 * GB, 3, 14 * MB, 2),
        (16 * GB, 1, 14 * MB, 1),
        (2 * GB, 8, 14 * MB, 2),
        (500 * MB, 8, 14 * MB, 1),
        (16 * GB, 8, 300 * MB, 1),
    ],
)
def test_the_rules_are_shared_out_as_there_is_room(
    machine, tmp_path: Path, free: int, processors: int, size: int, at_once: int
) -> None:
    machine(free, processors)
    assert room.at_once(_file(tmp_path, size)) == at_once


def test_the_containers_limit_counts(machine, tmp_path: Path) -> None:
    machine(16 * GB, limit="max")
    assert room.at_once(_file(tmp_path, MB)) == 4
    machine(16 * GB, limit=str(2 * GB), used=2 * GB - 100 * MB)
    assert room.free_memory() == 100 * MB and room.at_once(_file(tmp_path, MB)) == 1


def test_a_file_that_is_not_there_is_the_rules_own_to_say(machine, tmp_path: Path) -> None:
    machine(16 * GB)
    assert room.at_once(tmp_path / "none.ifc") == 1


def test_one_at_a_time_where_nothing_says_how_much_is_free(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(room, "_MEMINFO", tmp_path / "none")
    monkeypatch.setattr(room, "_WINDOWS", False)
    assert room.free_memory() is None and room.at_once(_file(tmp_path, 1)) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows says it in its own way")
def test_windows_says_how_much_is_free() -> None:
    assert MB < (room.free_memory() or 0) < 100_000 * GB
