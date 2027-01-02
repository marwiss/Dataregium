# This file was generated with the assistance of an AI coding tool.
"""The reading tools of ifc-model-ops behind the MCP endpoint (F824 a): the catalogue's names and arguments beside
the server's own, and each asked of a model as the worker asks it."""

from pathlib import Path
from typing import Any

import pytest

from dataregium.ifcgraph import histories, mcp_worker
from dataregium.mcp.core_reads import CORE_READ_TOOLS
from dataregium.mcp.registry import input_schema
from dataregium.mcp.write_tools import CATALOGUE

MODEL = Path(__file__).parents[1] / "fixtures" / "three_walls_gtin.ifc"
READS = {read["name"]: read for read in CATALOGUE["reads"]}
OWN = {"copy_id", "document_id", "version_index"}


def _run(tool: str, **arguments: Any) -> Any:
    return mcp_worker.run(MODEL, tool, arguments, write=False, max_step_id=0, proposer="")


def test_every_reading_function_of_the_catalogue_is_a_tool_with_its_arguments() -> None:
    #: read_flat_sources reads the file a flat came from where it is open, which is in the app.
    assert {tool.name for tool in CORE_READ_TOOLS} == {*READS} - {"read_flat_sources"}
    for tool in CORE_READ_TOOLS:
        taken = input_schema(tool.arguments)["properties"]
        given = READS[tool.name]["tool"]["properties"]
        assert tool.read_only and tool.description == READS[tool.name]["description"]
        if tool.name == "compare_versions":
            assert {*given} - {*taken} == {"whole"} and {*taken} - {*given} == {"document_id"}, "a document's versions"
            assert taken["a"]["type"] == "integer", "never a path"
        else:
            assert {key: value for key, value in taken.items() if key not in OWN} == given
            assert {*taken} - {*given} == OWN


def test_the_worker_answers_as_the_core_does() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    found = _run("find_elements", ifc_class="IfcWall", limit=2)
    assert found["count"] == 3 and len(found["elements"]) == 2 and found["more"] == 1
    wall = found["elements"][0]
    read = _run("read_element", id=wall["global_id"])
    assert (read["id"], read["ifc_class"]) == (wall["id"], wall["ifc_class"])
    assert _run("list_rooms")["count"] == 0
    assert _run("suspect_classes", limit=5)["findings"] == []
    (library,) = _run("read_library_information")["libraries"]
    assert library["ifc_class"] == "IfcProject" and "license" in library["missing"], "what is not said is told"


def test_a_comparison_is_cut_to_the_entries_asked_for() -> None:
    report = histories.cut({"added": [1, 2, 3], "removed": [], "changed": [1], "replaced": [1, 2]}, 1)
    assert report == {
        "added": [1], "removed": [], "changed": [1], "replaced": [1], "replaced_count": 2, "truncated": True,
    }  # fmt: skip
