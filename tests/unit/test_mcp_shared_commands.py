# This file was generated with the assistance of an AI coding tool.
"""The commands Dataspatium and the server have by one name (F824 a): the tools as the shared file describes them, the
two checks as the worker makes them, in the form the file gives the answers, and a clash check before and after it is
done."""

import json
from pathlib import Path
from typing import Any

import pytest

from dataregium.mcp import clash, shared_commands
from dataregium.mcp.registry import ToolRefusal, input_schema
from dataregium.mcp.shared_commands import SHARED, SHARED_TOOLS

MODEL = Path(__file__).parents[1] / "fixtures" / "three_walls_gtin.ifc"
TOOLS = {tool.name: tool for tool in SHARED_TOOLS}


def _specification(name: str, usage: str, ifc_class: str, wanted: str = "", versions: str = "IFC2X3") -> str:
    return (
        f'<specification name="{name}" ifcVersion="{versions}"><applicability {usage}>'
        f"<entity><name><simpleValue>{ifc_class}</simpleValue></name></entity></applicability>"
        f"<requirements>{wanted}</requirements></specification>"
    )


REQUIRED, OPTIONAL, PROHIBITED = (
    'minOccurs="1" maxOccurs="unbounded"',
    'minOccurs="0" maxOccurs="unbounded"',
    'minOccurs="0" maxOccurs="0"',
)
NAMED = '<attribute cardinality="required"><name><simpleValue>{0}</simpleValue></name></attribute>'


def _ids(*specifications: str) -> str:
    return (
        '<ids xmlns="http://standards.buildingsmart.org/IDS" xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        f"<info><title>Delivery</title></info><specifications>{''.join(specifications)}</specifications></ids>"
    )


def _held(value: Any, schema: dict[str, Any], where: str = "answer") -> None:
    """The value has the form the file gives: every property required, no unknown one, of the types and the words
    listed."""
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    of = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool}
    if value is None:
        assert "null" in kinds, where
        return
    assert any(isinstance(value, of[kind]) for kind in kinds if kind != "null"), (where, value)
    assert value in schema.get("enum", [value]), (where, value)
    if isinstance(value, dict):
        assert set(schema["required"]) <= set(value) <= set(schema["properties"]), where
        for key, item in value.items():
            _held(item, schema["properties"][key], f"{where}.{key}")
    if isinstance(value, list):
        for item in value:
            _held(item, schema["items"], f"{where}[]")


def test_every_shared_command_is_a_tool_with_the_files_words_and_arguments() -> None:
    assert [*TOOLS] == [*SHARED, "get_job"]
    for name, command in SHARED.items():
        tool, server = TOOLS[name], command["where"]["server"]
        taken = input_schema(tool.arguments)["properties"]
        assert tool.description.startswith(command["description"]) and not command["writes"]
        for key, schema in (server["properties"] | command["parameters"]["properties"]).items():
            of = command.get("where_of", {}).get(key)
            assert taken[key] == (of["server"] if of else schema), (name, key)
        assert {*taken} == {*server["required"], *command["parameters"]["required"]}
    asked = shared_commands._GET_JOB["parameters"]
    assert input_schema(TOOLS["get_job"].arguments)["properties"] == asked["properties"]
    assert asked["properties"]["wait_seconds"]["maximum"] == clash.MAX_WAIT_SECONDS


def test_a_model_is_tried_against_an_ids(tmp_path: Path) -> None:
    pytest.importorskip("ifctester", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.shared_checks import check_ids

    source = tmp_path / "a.ids"
    source.write_text(
        _ids(
            _specification("Walls are tagged", REQUIRED, "IFCWALLSTANDARDCASE", NAMED.format("Description")),
            _specification("Doors, if any", OPTIONAL, "IFCDOOR", NAMED.format("Name")),
            _specification("For another version", REQUIRED, "IFCWALL", versions="IFC4"),
            _specification("A roof", REQUIRED, "IFCROOF"),
            _specification("No proxies", PROHIBITED, "IFCBUILDINGELEMENTPROXY"),
        ),
        encoding="utf-8",
    )
    answer = check_ids(MODEL, source, 200)
    _held(answer, SHARED["check_ids"]["returns"])
    specifications = [(row["specification"], row["status"]) for row in answer["results"][:5]]
    assert specifications[1:] == [
        ("Doors, if any", "not_applicable"),
        ("For another version", "not_applicable"),
        ("A roof", "fail"),
        ("No proxies", "pass"),
    ]
    assert "IFC4" in answer["results"][2]["reason"] and "nothing in the file" in answer["results"][3]["reason"]
    assert all(row["guid"] is None for row in answer["results"][:5]), "the specifications first"
    elements = answer["results"][5:]
    assert all(row["guid"] and row["ifc_class"] and row["reason"] and row["requirement"] for row in elements)
    assert (answer["title"], answer["status"], answer["not_applicable"]) == ("Delivery", "fail", 2)
    cut = check_ids(MODEL, source, 5)
    assert cut["results"] == answer["results"][:5] and cut["truncated"] is bool(elements)

    source.write_text(_ids(_specification("Doors, if any", OPTIONAL, "IFCDOOR")), encoding="utf-8")
    assert check_ids(MODEL, source, 200)["status"] == "not_applicable", "what tried nothing does not pass"


def test_an_ids_that_cannot_be_read_is_refused_and_never_a_pass(tmp_path: Path, capfd: Any) -> None:
    pytest.importorskip("ifctester", reason="the ifc-db extra is not installed")
    from ifc_db.ids import InvalidIds

    from dataregium.ifcgraph.shared_checks import check_ids

    source = tmp_path / "a.ids"
    source.write_text('<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><ids>&e;</ids>', encoding="utf-8")
    with pytest.raises(InvalidIds, match="DTD"):
        check_ids(MODEL, source, 200)


def test_a_model_is_tried_against_its_schema(tmp_path: Path) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.shared_checks import check_schema

    fine = check_schema(MODEL, 200, express_rules=False)
    _held(fine, SHARED["check_schema"]["returns"])
    assert (fine["errors"], fine["findings"], fine["truncated"]) == (0, [], False)

    import ifcopenshell

    model = ifcopenshell.open(str(MODEL))
    walls = model.by_type("IfcWall")
    for wall in walls:
        wall.GlobalId = "not a GlobalId"
    model.write(str(tmp_path / "broken.ifc"))
    broken = check_schema(tmp_path / "broken.ifc", 1, express_rules=False)
    _held(broken, SHARED["check_schema"]["returns"])
    assert broken["errors"] >= len(walls) and len(broken["findings"]) == 1 and broken["truncated"] is True
    assert broken["findings"][0]["ifc_class"].startswith("IfcWall") and broken["findings"][0]["id"]


def test_a_clash_check_is_a_job_until_it_is_done() -> None:
    side = {"guid": "1" * 22, "type": "IfcWall", "name": None, "document_id": "d", "id": 5, "storey": None}
    pair = {"a": side, "b": side, "kind": "intersection", "depth": 0.1, "distance": 0.0, "point": [0.0, 1.0, 2.0]}
    row: dict[str, Any] = {"id": "j", "state": "running", "request": {"answer": {"limit": 1}}}
    assert shared_commands._job(row) == {"job": "j", "state": "running"}
    row |= {
        "state": "done",
        "count": 2,
        "set_a": 1,
        "set_b": 1,
        "missing": 3,
        "truncated": False,
        "clashes": [pair, pair],
    }
    answer = shared_commands._job(row)
    _held(answer, SHARED["find_clashes"]["returns"])
    assert answer["untried"] == 3, "without a shape, so not tried"
    assert answer["count"] == 2 and len(answer["clashes"]) == 1 and answer["truncated"] is True
    assert "document_id" not in json.dumps(answer), "in the file's form alone"


@pytest.mark.parametrize("limit", [0, -1, 1001])
def test_a_limit_outside_the_files_is_refused(limit: int) -> None:
    arguments = TOOLS["check_schema"].arguments.model_validate(
        {"project_id": "p", "document_id": "d", "version_index": None, "express_rules": None, "limit": limit}
    )
    with pytest.raises(ToolRefusal, match="from 1 to 1000"):
        shared_commands._limit(arguments)
