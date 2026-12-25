# This file was generated with the assistance of an AI coding tool.
"""The names of every way in to the server, as docs/ways-in.json lists them: the MCP tools and the REST endpoints.

Dataspatium's comparison of the two projects' ways in reads the file. ``python -m tests.ways_in`` writes it anew, and
``tests/unit/test_ways_in.py`` fails when the code and the file differ.
"""

import json
from pathlib import Path
from typing import Any

from dataregium.main import create_app
from dataregium.mcp.registry import input_schema
from dataregium.mcp.routes import TOOLS
from tests.conftest import test_settings as make_settings

FILE = Path(__file__).parents[1] / "docs" / "ways-in.json"


def ways_in() -> dict[str, Any]:
    paths = create_app(make_settings(mcp_enabled=True)).openapi()["paths"]
    return {
        "format": "dataregium-ways-in/1",
        "note": "Written from the code by python -m tests.ways_in; do not edit.",
        "mcp_tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "read_only": tool.read_only,
                "arguments": list(input_schema(tool.arguments)["properties"]),
            }
            for tool in TOOLS
        ],
        "endpoints": [
            {
                "method": method.upper(),
                "path": path,
                "summary": operation.get("summary", ""),
                "group": operation["tags"][0],
            }
            for path, item in sorted(paths.items())
            for method, operation in sorted(item.items())
        ],
    }


def written(content: dict[str, Any]) -> str:
    """One entry a line, so that a change of a name is one line in the diff."""
    parts = []
    for key, value in content.items():
        if isinstance(value, list):
            rows = ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in value)
            parts.append(f"  {json.dumps(key)}: [\n{rows}\n  ]")
        else:
            parts.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


if __name__ == "__main__":
    FILE.write_text(written(ways_in()), encoding="utf-8", newline="\n")
