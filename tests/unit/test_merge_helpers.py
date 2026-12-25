# This file was generated with the assistance of an AI coding tool.
"""What the server reads around a merge (``repos.merge``, ADR 0030, F227 b): the actors both sides made stand once,
a merged file with an instance left empty is refused, and the conflicts are named by the schema's attributes. The
merge itself, IFC Three-Way Merge, is tried in ``test_threeway``."""

from __future__ import annotations

from pathlib import Path

import pytest

from dataregium.repos.merge import PREPROCESSOR, collapse_identities, emptied, file_name, shape, write_file_name


def model(*lines: str, schema: str = "IFC4") -> bytes:
    head = f"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('{schema}'));\nENDSEC;\nDATA;\n"
    return (head + "".join(line + "\n" for line in lines) + "ENDSEC;\nEND-ISO-10303-21;\n").encode()


def test_a_files_schema_and_globalids_are_read(tmp_path: Path) -> None:
    path = tmp_path / "model.ifc"
    path.write_bytes(model("#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'W',$,$,$,$,$,$);", schema="IFC2X3"))
    found = shape(path)
    assert found.schema == "IFC2X3" and found.global_ids == {"2O2Fr$t4X7Zf8NOew3FLOH": 5}


def test_a_merged_file_with_an_instance_left_empty_is_refused(tmp_path: Path) -> None:
    """A complex instance written ``#40=();`` is no instance a valid file has (L-192): an exit 0 is not taken on trust."""
    kept = tmp_path / "kept.ifc"
    kept.write_bytes(model("#41=IFCCARTESIANPOINT((0.,0.));"))
    left = tmp_path / "merged.ifc"
    left.write_bytes(model("#41=IFCCARTESIANPOINT((0.,0.));", "#40=();"))
    assert not emptied(kept) and emptied(left)


def test_the_actors_both_sides_made_stand_once_after_the_merge(tmp_path: Path) -> None:
    """Two change sets on one base each make the server's organisation and application: once merged, the other
    side's go into main's, and every reference follows outside the strings. An application of another version is
    another one, told apart by its version (IfcApplication UR1), so that nothing is said to be made by the wrong one."""
    org = "IFCORGANIZATION($,'Dataregium',$,$,$)"
    theirs = tmp_path / "theirs.ifc"
    theirs.write_bytes(model(f"#10={org};", "#11=IFCAPPLICATION(#10,'0.1.0','Dataregium','Dataregium');"))
    merged = tmp_path / "merged.ifc"
    lines = (
        f"#10={org};",
        "#11=IFCAPPLICATION(#10,'0.1.0','Dataregium','Dataregium');",
        f"#20={org};",
        "#21=IFCAPPLICATION(#20,'0.1.1','Dataregium','Dataregium');",
        "#22=IFCPERSON($,'editor',$,$,$,$,$,$);",
        "#23=IFCPERSONANDORGANIZATION(#22,#20,$);",
        "#24=IFCOWNERHISTORY(#23,#21,$,.ADDED.,$,$,$,0);",
        "#25=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',#24,'Not #20, it''s #21',$,$,$,$,$,$);",
    )
    merged.write_bytes(model(*lines))
    assert collapse_identities(merged, theirs) == {20: 10}
    assert merged.read_bytes() == model(
        lines[0],
        lines[1],
        "#21=IFCAPPLICATION(#10,'0.1.1','Dataregium','Dataregium 0.1.1');",
        lines[4],
        "#23=IFCPERSONANDORGANIZATION(#22,#10,$);",
        "#24=IFCOWNERHISTORY(#23,#21,$,.ADDED.,$,$,$,0);",
        lines[7],
    )
    assert collapse_identities(merged, theirs) == {}, "nothing more to do"


def test_two_applications_with_one_name_and_version_are_one(tmp_path: Path) -> None:
    """IfcApplication UR2: the name with the version is unique too, whatever the identifiers; another version is
    another application."""
    main = "#11=IFCAPPLICATION(#10,'5.0','Modeller','modeller-a');"
    theirs, merged = tmp_path / "theirs.ifc", tmp_path / "merged.ifc"
    theirs.write_bytes(model(main))
    other = "#22=IFCAPPLICATION(#10,'5.1','Modeller','modeller-c');"
    merged.write_bytes(model(main, "#21=IFCAPPLICATION(#10,'5.0','Modeller','modeller-b');", other))
    assert collapse_identities(merged, theirs) == {21: 11}
    assert merged.read_bytes() == model(main, other)


def test_what_main_has_twice_already_is_one_and_an_enumeration_alike_is_one(tmp_path: Path) -> None:
    """Applications main has against the rules are put right too, the first kept; a property enumeration both sides
    made alike is main's, and one of the same name with other values is left for the checks to say."""
    first = "#11=IFCAPPLICATION(#10,'0.8.15','Dataspatium','Dataspatium');"
    again = "#12=IFCAPPLICATION(#10,'0.8.15','Dataspatium','Dataspatium 0.8.15');"
    status = "IFCPROPERTYENUMERATION('Status',(IFCLABEL('NEW'),IFCLABEL('OLD')),$);"
    other = "#31=IFCPROPERTYENUMERATION('Status',(IFCLABEL('NEW')),$);"
    theirs, merged = tmp_path / "theirs.ifc", tmp_path / "merged.ifc"
    theirs.write_bytes(model(first, again, "#20=" + status))
    used = "#40=IFCPROPERTYENUMERATEDVALUE('Status',$,(IFCLABEL('NEW')),#%d);"
    merged.write_bytes(model(first, again, "#20=" + status, "#30=" + status, other, used % 30))
    assert collapse_identities(merged, theirs) == {12: 11, 30: 20}
    assert merged.read_bytes() == model(first, "#20=" + status, other, used % 20)


HEADER = (
    b"ISO-10303-21;\nHEADER;\n/* FILE_NAME( */\nFILE_DESCRIPTION(('FILE_NAME(; it''s'),'2;1');\n"
    b"FILE_NAME ('a;b','2026-12-24T12:00:00',('A','B'),('O'),\n'Modeller 1','Modeller','');\n"
)
REST = b"FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n#1=IFCWALL('FILE_NAME(');\nENDSEC;\n"


def test_the_headers_file_name_is_read_and_written(tmp_path: Path) -> None:
    source, target = tmp_path / "a.ifc", tmp_path / "b.ifc"
    source.write_bytes(HEADER + REST)
    before = file_name(source)
    assert before is not None and before[0] == b"'a;b'" and before[PREPROCESSOR] == b"'Modeller 1'"
    assert write_file_name(source, target, {PREPROCESSOR: b"'Merger 2'"})
    line = b"FILE_NAME('a;b','2026-12-24T12:00:00',('A','B'),('O'),'Merger 2','Modeller','');\n"
    assert target.read_bytes() == HEADER[: HEADER.index(b"FILE_NAME (")] + line + REST
    source.write_bytes(model("#1=IFCWALL('FILE_NAME(a,b,c,d,e,f,g);');"))
    assert file_name(source) is None and not write_file_name(source, target, {0: b"'x'"}), "none in the header"


def test_the_conflicts_are_named_by_the_schemas_attributes() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from dataregium.repos.conflicts import _change, attribute_name, entity_name

    assert (
        attribute_name("IFC4", "IFCWALL", 3) == "Name"
        and attribute_name("IFC2X3", "IfcLocalPlacement", 1) == "PlacementRelTo"
    )
    assert attribute_name("IFC4", "IFCWALL", 99) is None and attribute_name("IFC4", "IFCNOSUCH", 1) is None
    named = _change(
        {"type": "attribute_conflict", "entity_id": 5, "attribute_index": 6, "entity_class": "IFCWALL"}, "IFC4"
    )
    assert named == {
        "key": "#5.ObjectPlacement",
        "step_id": 5,
        "entity": "IfcWall",
        "attribute": "ObjectPlacement",
        "op": "set",
    }
    gone = _change({"type": "entity_deleted_and_modified", "entity_id": 7, "entity_class": "IFCDOOR"}, "IFC4")
    assert (gone["key"], gone["op"], gone["entity"]) == ("#7", "delete", "IfcDoor")
    assert entity_name("IFC2X3", "IFCRELSPACEBOUNDARY") == "IfcRelSpaceBoundary"
    assert entity_name("IFC4", "IFCNOSUCH") is None
    assert _change({"type": "class_changed", "entity_id": 8}, "IFC4")["op"] == "class"


async def test_a_deleted_instance_still_referred_to_is_given_as_itself(tmp_path: Path) -> None:
    """SA-279, Dataspatium's H3: the row of a reference to a deleted instance names the deleted instance's class and
    its own line in each file, not the referring instance's; ``reason`` tells the two kinds of delete apart."""
    from types import SimpleNamespace

    from dataregium.repos.conflicts import details
    from dataregium.repos.threeway import server_conflict

    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    head, tail = "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n", "ENDSEC;\nEND-ISO-10303-21;\n"
    space = "#8=IFCSPACE('0000000000000000000008',$,'Room',$,$,#5,$,$,$,$,$);\n"
    placement = "#5=IFCLOCALPLACEMENT($,#4);\n"
    (tmp_path / "base").write_text(head + placement + space + tail)
    (tmp_path / "latest").write_text(head + space + tail)
    (tmp_path / "ours").write_text(head + placement + space.replace("'Room'", "'Hall'") + tail)

    async def values_of(*_: object) -> list[dict[str, object]]:
        return []

    ifcgraph = SimpleNamespace(storage=SimpleNamespace(path=lambda key: tmp_path / key), values_of=values_of)
    report = {"section": "data", "kind": "reference-to-deleted", "id": 8, "ref": 5, "entity": "IFCSPACE"}
    conflict = server_conflict({**report, "base": "#8=IFCSPACE(...)", "ours": "#8=IFCSPACE(...)"})
    assert conflict is not None
    files = (("base", "a.ifc"), ("latest", "a.ifc"), ("ours", "a.ifc"))
    keys, listed = await details(ifcgraph, [conflict], schema="IFC4", files=files, guids={}, latest_index=2)  # ty: ignore[invalid-argument-type]
    assert keys == ["#5"]
    row = listed[0]
    assert (row["step_id"], row["entity"], row["op"], row["reason"]) == (
        5,
        "IfcLocalPlacement",
        "delete",
        "required_entity_deleted",
    )
    assert (row["base"], row["theirs"], row["ours"]) == (
        "#5=IFCLOCALPLACEMENT($,#4);",
        None,
        "#5=IFCLOCALPLACEMENT($,#4);",
    )
