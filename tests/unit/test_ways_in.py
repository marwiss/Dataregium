# This file was generated with the assistance of an AI coding tool.
"""docs/ways-in.json names what the code has: a tool or an endpoint is added, renamed or removed in both at once."""

import json

from tests.ways_in import FILE, ways_in


def test_the_file_names_the_tools_and_endpoints_of_the_code() -> None:
    listed = json.loads(FILE.read_text(encoding="utf-8"))
    assert listed == ways_in(), "run python -m tests.ways_in, and tell Dataspatium of a changed name before main has it"


def test_no_tool_lets_an_ai_decide_for_a_person() -> None:
    names = {tool["name"] for tool in ways_in()["mcp_tools"]}
    words = {word for name in names for word in name.split("_")}
    assert not words & {"approve", "approval", "accept", "reject", "publish", "sign"}, "a person decides these"
