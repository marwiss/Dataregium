# This file was generated with the assistance of an AI coding tool.
"""References to instances a file does not have (F287 a, SA-281): found as text, named by the schema."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from dataregium.documents.dangling import checked, find, refused
from dataregium.errors import CODE_DANGLING_REFERENCE
from tests.conftest import FIXTURES_DIR

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
HEAD = b"ISO-10303-21;\nHEADER;FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
TAIL = b"ENDSEC;\nEND-ISO-10303-21;\n"
#: Without IfcOpenShell (CI's jobs without the ifc-db extra) the class is the file's word and the attribute unnamed.
NAMED = importlib.util.find_spec("ifcopenshell") is not None


def _named(item: dict[str, Any]) -> dict[str, Any]:
    return item if NAMED else {**item, "entity": item["entity"].upper(), "attribute": None}


def _file(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(HEAD + data + TAIL)
    return path


def test_a_whole_model_has_none() -> None:
    assert find(MODEL) == ([], 0)


def test_a_dangling_reference_is_named_by_its_instance_and_attribute(tmp_path: Path) -> None:
    broken = tmp_path / "broken.ifc"
    broken.write_bytes(MODEL.read_bytes().replace(b"(#110),#125);", b"(#110),#99999);"))
    items, count = find(broken)
    assert count == 1
    assert items == [
        _named(
            {
                "step_id": 130,
                "entity": "IfcRelDefinesByProperties",
                "guid": "0l65N8yZCPuwGi0lRf7Opq",
                "attribute": "RelatingPropertyDefinition",
                "missing": 99999,
            }
        )
    ]


def test_strings_comments_and_lines_are_no_references(tmp_path: Path) -> None:
    path = _file(
        tmp_path,
        "a.ifc",
        b"#1=IFCPROPERTYSINGLEVALUE('Room #7; see #8',$,IFCLABEL('it''s #9'),$);\n"
        b"/* #10 is gone */ #2=IFCPROPERTYSET('2SkiM1$jT09fgkZAoPnw_K',$,'P',$,\n(#1,\n#3));\n"
        b"#4=IFCPROPERTYSINGLEVALUE('x\n#11',$,$,$);\n",
    )
    items, count = find(path)
    assert count == 1
    assert items[0] | {"in_base": None} == _named(
        {
            "step_id": 2,
            "entity": "IfcPropertySet",
            "guid": "2SkiM1$jT09fgkZAoPnw_K",
            "attribute": "HasProperties",
            "missing": 3,
            "in_base": None,
        }
    )


def test_whether_the_base_and_the_latest_have_what_is_missing(tmp_path: Path) -> None:
    base = _file(
        tmp_path, "base.ifc", b"#1=IFCPROPERTYSINGLEVALUE('a',$,$,$);\n#3=IFCPROPERTYSINGLEVALUE('b',$,$,$);\n"
    )
    latest = _file(tmp_path, "latest.ifc", b"#1=IFCPROPERTYSINGLEVALUE('a',$,$,$);\n")
    upload = _file(
        tmp_path, "upload.ifc", b"#1=IFCPROPERTYSINGLEVALUE('a',$,$,$);\n#2=IFCPROPERTYSET($,$,'P',$,(#1,#3));\n"
    )
    items, _ = checked(upload, base, latest)
    assert (items[0]["in_base"], items[0]["in_latest"]) == (True, False)
    items, _ = checked(upload, None, tmp_path / "gone.ifc")
    assert (items[0]["in_base"], items[0]["in_latest"]) == (False, False)


def test_the_refusal_is_cut_and_counted(tmp_path: Path) -> None:
    lines = b"".join(b"#%d=IFCPROPERTYSET($,$,'P',$,(#9999999));\n" % n for n in range(1, 1003))
    items, count = find(_file(tmp_path, "many.ifc", lines))
    assert (len(items), count) == (1000, 1002)
    error = refused(items, count, "upload", report="https://example.org/r")
    assert error.status_code == 422 and error.code == CODE_DANGLING_REFERENCE
    assert error.details is not None
    assert error.details["dangling_count"] == 1002 and error.details["origin"] == "upload"
    assert error.details["report"] == "https://example.org/r"
    assert "dangling_count" not in (refused(items[:1], 1, "merge").details or {})
