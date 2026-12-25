# This file was generated with the assistance of an AI coding tool.
"""The registry of the installation's processes (ADR 0033): how long a row outlives its last round."""

from __future__ import annotations

from dataregium import processes


def test_an_expired_row_lasts_a_few_rounds() -> None:
    assert processes._expiry("2026-12-06T08:00:00.000Z", 60) == "2026-12-06T08:03:00.000Z"
    assert processes._expiry("2026-12-06T08:00:00.000Z", 600) == "2026-12-06T08:30:00.000Z"
