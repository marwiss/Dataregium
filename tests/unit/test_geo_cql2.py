# This file was generated with the assistance of an AI coding tool.
"""Basic CQL2 in text, read into a tree and written as SQL with parameters alone (F219 c)."""

from __future__ import annotations

import pytest

from dataregium.geo import cql2

QUERYABLES = {"namn": "string", "antal": "integer", "klar": "boolean", 'mark"användning': "string"}


def written(text: str) -> tuple[str, list]:
    parameters: list = ["layer", None]
    return cql2.checked(cql2.to_sql(cql2.parse(text, QUERYABLES), parameters)), parameters[2:]


def test_comparisons_and_logic_become_parameters_and_jsonb() -> None:
    sql, values = written("namn = 'Lund' AND (antal >= 3 OR NOT klar = TRUE)")
    assert values == ["namn", "Lund", "antal", 3, "klar", True], "the values themselves, which the codec writes"
    assert "Lund" not in sql and "namn" not in sql, "nothing of the text in the statement"
    assert sql.count("$") == 6 and "::jsonb" in sql
    sql, values = written("\"mark\"\"användning\" <> 'it''s' AND antal IS NOT NULL")
    assert values == ['mark"användning', "it's", "antal"]
    assert written("antal < -2.5")[1] == ["antal", -2.5]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "namn =",
        "okänd = 1",
        "namn = 1; DROP TABLE geo.features",
        "namn LIKE 'a%'",
        "namn = 'x' AND",
        "S_INTERSECTS(geom, POINT(1 2))",
        'namn = "namn"',
        "(" * 20 + "namn = 1" + ")" * 20,
        " OR ".join(["namn = 'x'"] * 300),
        "namn = '" + "x" * 5000 + "'",
        "namn = 'unterminated",
        "NOT " * 40 + "namn = 'x'",
        "antal = 1e999",
        "antal = " + "9" * 50,
    ],
)
def test_anything_else_is_refused(text: str) -> None:
    with pytest.raises(cql2.FilterError):
        cql2.parse(text, QUERYABLES)


def test_the_second_wall_refuses_what_to_sql_never_writes() -> None:
    with pytest.raises(cql2.FilterError):
        cql2.checked("(properties -> 'namn' = 1)")
    with pytest.raises(cql2.FilterError):
        cql2.checked("(properties -> $3::text = $4::jsonb); DROP TABLE x")
