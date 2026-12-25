# This file was generated with the assistance of an AI coding tool.
"""The parts CI runs the integration tests in: together every file, and none twice."""

from __future__ import annotations

from collections import Counter

from tests.conftest import shares


def test_every_file_is_in_one_part_and_the_parts_are_even() -> None:
    files = Counter({f"tests/integration/test_{n}.py": n % 17 + 1 for n in range(100)})
    given = shares(files, 3)
    assert set(given) == set(files) and set(given.values()) == {0, 1, 2}
    held = [sum(files[name] for name, part in given.items() if part == n) for n in range(3)]
    assert max(held) - min(held) <= 1
    assert shares(Counter(dict(reversed(files.items()))), 3) == given, "whatever order they are found in"
