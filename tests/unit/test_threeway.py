# This file was generated with the assistance of an AI coding tool.
"""IFC Three-Way Merge's report as the server takes it (``repos.threeway``, ADR 0030): its conflicts in the form of
the form the approval reads, a file it cannot merge as it is as a reason for ``["*"]``, its renumbering without
the pairs that stay, and the encodings it read. The package itself is run where it is installed."""

from __future__ import annotations

import asyncio
import re
import tempfile
from pathlib import Path
from typing import Any

import pytest

from dataregium.repos import threeway

HEAD = (
    "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('','2026-01-01T00:00:00',(''),(''),'','','');\n"
    "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
)
TAIL = "ENDSEC;\nEND-ISO-10303-21;\n"
WALL = "#1=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,{name},{description},$,$,$,$,$);\n"


def _conflict(**given: Any) -> dict[str, Any]:
    found: dict[str, Any] = {
        "kind": "attribute",
        "section": "data",
        "id": 1,
        "entity": "IFCWALL",
        "attribute": 3,
        "attributeName": "Name",
        "ref": None,
        "base": "'W'",
        "ours": "'Mine'",
        "theirs": "'Main'",
        "deletedBy": None,
        "duplicateIfKept": None,
    }
    return {**found, **given}


def test_the_conflicts_take_the_form_the_approval_reads(tmp_path: Path) -> None:
    answer = {
        "ok": False,
        "conflicts": [
            _conflict(),
            _conflict(
                kind="delete-modify",
                id=7,
                attribute=None,
                attributeName=None,
                deletedBy="theirs",
                duplicateIfKept=[{"id": 9, "side": "theirs", "globalId": "0" * 22}],
            ),
            _conflict(kind="reference-to-deleted", id=8, ref=5, attribute=None, attributeName=None),
            _conflict(section="header", id="time_stamp", entity=None),
        ],
        "renumbered": [[10, 10], [11, 21]],
        "stats": {"encodings": {"ours": {"encoding": "windows-1252", "certain": False, "replaced": 1}}, "reencoded": 2},
    }
    report = threeway.read_report(answer, tmp_path / "merged.ifc", 1)
    attribute, deleted, referenced = report.conflicts
    assert attribute["type"] == "attribute_conflict" and attribute["attribute_name"] == "Name"
    assert (attribute["local_value"], attribute["remote_value"]) == ("'Main'", "'Mine'"), (
        "theirs is main, ours the upload"
    )
    assert deleted["type"] == "entity_deleted_and_modified" and deleted["entity_id"] == 7
    assert deleted["duplicate_if_kept"] == [{"step_id": 9, "side": "theirs", "guid": "0" * 22}]
    assert referenced["type"] == "required_entity_deleted" and referenced["entity_id"] == 5, "the deleted instance"
    assert report.whole is None and report.path is None
    assert report.renumbered == [(11, 21)], "a pair whose id stays is no move"
    assert report.encodings["ours"]["replaced"] == 1 and report.reencoded == 2


def test_a_file_it_cannot_merge_as_it_is_is_the_whole_file(tmp_path: Path) -> None:
    merged = tmp_path / "merged.ifc"
    rewritten = _conflict(kind="file", section="data", id=None, entity=None, attribute=None, ours="rewritten")
    assert "re-export" in str(threeway.read_report({"ok": False, "conflicts": [rewritten]}, merged, 1).whole)
    schema = {**rewritten, "ours": None, "theirs": "schema"}
    assert "schema" in str(threeway.read_report({"ok": False, "conflicts": [schema]}, merged, 1).whole)
    header = _conflict(section="header", id="time_stamp", entity=None)
    assert "header" in str(threeway.read_report({"ok": False, "conflicts": [header]}, merged, 1).whole)
    unread = {"ok": False, "error": {"code": "IFC3WAY_PARSE", "input": "ours", "line": 3, "message": "x"}}
    assert threeway.read_report(unread, merged, 2).whole == "a file could not be read as STEP", "its words stay out"
    beyond = {"ok": False, "error": {"code": "IFC3WAY_RANGE", "input": None, "line": None, "message": "x"}}
    assert "largest id" in str(threeway.read_report(beyond, merged, 2).whole)
    io = {"ok": False, "error": {"code": "IFC3WAY_IO", "input": "ours", "line": None, "message": "x"}}
    with pytest.raises(threeway.ThreeWayError, match="read or write"):
        threeway.read_report(io, merged, 2)
    with pytest.raises(threeway.ThreeWayError, match="exit code 3"):
        threeway.read_report({}, merged, 3)
    with pytest.raises(threeway.ThreeWayError, match="wrote no file"):
        threeway.read_report({"ok": True, "conflicts": []}, merged, 0)


def _sides(folder: Path, base: str, ours: str, theirs: str) -> tuple[Path, Path, Path]:
    paths = (folder / "base.ifc", folder / "ours.ifc", folder / "theirs.ifc")
    for path, line in zip(paths, (base, ours, theirs), strict=True):
        path.write_text(HEAD + line + TAIL, encoding="utf-8")
    return paths


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_names_that_both_sides_gave_the_file_are_no_conflict(tmp_path: Path) -> None:
    storage, folder = tmp_path / "data", tmp_path / "work"
    storage.mkdir()
    folder.mkdir()
    base, ours, theirs = _sides(
        storage,
        WALL.format(name="'W'", description="$"),
        WALL.format(name="'W'", description="'Mine'"),
        WALL.format(name="'Main'", description="$"),
    )

    def merged(mine: str, mains: str) -> threeway.Report:
        for path, line in ((ours, mine), (theirs, mains)):
            text = path.read_text(encoding="utf-8")
            path.write_text(re.sub(r"FILE_(NAME|DESCRIPTION)\(.*\n", "", text), encoding="utf-8")
            path.write_text(path.read_text(encoding="utf-8").replace("HEADER;\n", "HEADER;\n" + line), encoding="utf-8")
        given = {"base": base, "ours": ours, "theirs": theirs, "folder": folder, "storage": storage}
        return asyncio.run(threeway.merge(**given, seconds=60, memory_mb=4096))

    plain = "FILE_DESCRIPTION((''),'2;1');\n"
    mine = plain + "FILE_NAME('mine.ifc','2026-01-03T00:00:00',('Me'),(''),'P 1','Mine','');\n"
    mains = plain + "FILE_NAME('main.ifc','2026-01-02T00:00:00',('Main'),('Firm'),'P 2','','');\n"
    done = merged(mine, mains)
    assert done.path is not None and not done.conflicts and done.whole is None
    text = done.path.read_text(encoding="utf-8")
    line = "FILE_NAME('main.ifc','2026-01-03T00:00:00',('Main'),('Firm'),'P 2','Mine','');"
    assert line in text, "main's where both changed it, else the one that did"
    assert "'Main'" in text and "'Mine'" in text
    viewed = "FILE_DESCRIPTION(('ViewDefinition [%s]'),'2;1');\n"
    differs = merged(mine.replace(plain, viewed % "A"), mains.replace(plain, viewed % "B"))
    assert differs.path is None and "header" in str(differs.whole), "what the file says it holds is still a conflict"


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_the_package_merges_two_changes_and_reports_one_on_the_same_attribute(tmp_path: Path) -> None:
    storage = tmp_path / "data"
    storage.mkdir()
    base, ours, theirs = _sides(
        storage,
        WALL.format(name="'W'", description="$"),
        WALL.format(name="'W'", description="'Mine'"),
        WALL.format(name="'Main'", description="$"),
    )

    def run(ours_path: Path) -> threeway.Report:
        with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
            done = asyncio.run(
                threeway.merge(
                    base=base,
                    ours=ours_path,
                    theirs=theirs,
                    folder=Path(folder),
                    storage=storage,
                    seconds=60,
                    memory_mb=4096,
                )
            )
            if done.path is not None:
                done.path = Path(tmp_path / "kept.ifc")
                done.path.write_bytes((Path(folder) / "merged.ifc").read_bytes())
            return done

    merged = run(ours)
    assert merged.path is not None and "'Main','Mine'" in merged.path.read_text(encoding="utf-8")
    assert merged.encodings["ours"]["encoding"] == "ascii" and not merged.conflicts
    for path, program in ((ours, "Dataspatium 0.8.17"), (theirs, "Dataregium 0.7.16")):  # each side its own program
        path.write_text(
            path.read_text(encoding="utf-8").replace("'','','');", f"'{program}','','');"), encoding="utf-8"
        )
    merged = run(ours)
    assert merged.whole is None and merged.path is not None, "which program wrote the file is no conflict"
    assert "'Main','Mine'" in merged.path.read_text(encoding="utf-8")
    assert "Dataspatium 0.8.17" in ours.read_text(encoding="utf-8"), "the stored upload is as it came"
    assert re.fullmatch(rb"'Dataregium [0-9a-z.]+ \(IFC Three-Way Merge [0-9.]+\)'", threeway.WRITTEN_BY)
    clash = storage / "clash.ifc"
    clash.write_text(HEAD + WALL.format(name="'Other'", description="$") + TAIL, encoding="utf-8")
    collided = run(clash)
    (conflict,) = collided.conflicts
    assert conflict["type"] == "attribute_conflict" and conflict["attribute_name"] == "Name" and collided.path is None


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_the_doctor_merges_its_own_model(tmp_path: Path) -> None:
    from dataregium.repos.doctor import checks
    from tests.conftest import test_settings

    on = {"git_enabled": True, "bim_enabled": True, "store_url": "postgresql://cde@127.0.0.1:9/cde"}
    found = asyncio.run(checks(test_settings(tmp_path, **on), None))
    (row,) = [check for check in found if check.key == "ifc3way"]
    assert row.ok and row.detail_key == "ifc3way_ok"


def test_the_encodings_read_go_in_the_versions_metadata(tmp_path: Path) -> None:
    """F223 c, SA-195: one JSON object per input, so that a field can be added; nothing without the new merge."""
    import json

    from dataregium.documents.three_way import ThreeWay, encodings_metadata

    read = {
        "base": {"encoding": "ascii", "certain": True, "mixed": False, "replaced": 0},
        "ours": {"encoding": "windows-1252", "certain": False, "mixed": True, "replaced": 1},
    }
    entries = encodings_metadata(ThreeWay(path=tmp_path, encodings=read, reencoded=3))
    by_name = {entry.name: entry.value for entry in entries}
    first, second = (json.loads(value) for value in by_name["ifc_merge_encodings"])
    assert first == {"side": "base", "encoding": "ascii", "certain": True, "mixed": False, "replaced": 0}
    assert second["side"] == "ours" and second["certain"] is False and second["replaced"] == 1
    assert by_name["ifc_merge_reencoded"] == ["3"]
    assert encodings_metadata(ThreeWay(path=tmp_path)) == [], "nothing read, nothing said"


def test_two_records_with_one_globalid_are_a_conflict_of_their_own(tmp_path: Path) -> None:
    from dataregium.repos.conflicts import _change

    duplicate = _conflict(kind="duplicate-globalid", id=242, ref=242, entity=None, attribute=None, attributeName=None)
    (found,) = threeway.read_report({"ok": False, "conflicts": [duplicate]}, tmp_path / "merged.ifc", 1).conflicts
    assert _change(found, "IFC4") == {
        "key": "#242",
        "step_id": 242,
        "entity": None,
        "attribute": None,
        "op": "duplicate",
    }


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_an_upload_written_anew_is_aligned_to_base_and_merged(tmp_path: Path) -> None:
    """B-102, SA-196: a re-export with every id moved is aligned (its rule 14) and merged, and each of its ids is
    known where it went; main keeps its own."""
    storage = tmp_path / "data"
    storage.mkdir()
    walls = [
        "#{a}=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,{name},$,$,$,$,$,$);\n",
        "#{b}=IFCWALL('3eT96F_cnDsOufCEsotwtp',$,'B',$,$,$,$,$,$);\n",
    ]

    def written(a: int, b: int, name: str, path: Path) -> Path:
        path.write_text(HEAD + walls[0].format(a=a, name=name) + walls[1].format(b=b) + TAIL, encoding="utf-8")
        return path

    base = written(1, 2, "'W'", storage / "base.ifc")
    theirs = written(1, 2, "'W'", storage / "theirs.ifc")
    theirs.write_text(theirs.read_text(encoding="utf-8").replace("'B'", "'Main'"), encoding="utf-8")
    ours = written(20, 10, "'Mine'", storage / "ours.ifc")  # written anew: both ids moved
    with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
        done = asyncio.run(
            threeway.merge(
                base=base, ours=ours, theirs=theirs, folder=Path(folder), storage=storage, seconds=60, memory_mb=4096
            )
        )
        merged = done.path.read_text(encoding="utf-8") if done.path is not None else ""
    assert done.whole is None and not done.conflicts, done
    assert "#1=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Mine'" in merged and "'Main'" in merged
    assert done.align_map == {20: 1, 10: 2}, "the upload's ids, where the alignment put them"
    assert done.aligned is not None and done.aligned["pairs"]["globalId"] == 2


def test_the_client_learns_where_each_id_of_an_aligned_upload_went(tmp_path: Path) -> None:
    """SA-196: ``ifc_renumbered`` keeps "old>new" from the upload's own ids, through the alignment and the merge."""
    import json

    from dataregium.documents.step import Protection
    from dataregium.documents.three_way import ThreeWay, encodings_metadata, renumbering

    ours = tmp_path / "ours.ifc"
    ours.write_text(HEAD + "#20=IFCWALL($);\n#10=IFCWALL($);\n#30=IFCWALL($);\n" + TAIL, encoding="utf-8")
    counts = {"pairs": {"globalId": 2, "references": 0, "loose": 0}, "unpaired": {"base": 0, "side": 1}}
    merge = ThreeWay(
        path=ours,
        moved={3: 7},  # the merge's own renumbering, of the aligned file's ids
        aligned_ids={20: 1, 10: 2, 30: 3},
        aligned={**counts, "blocked": {"base": 0, "side": 0}},
        encodings={"ours": {"encoding": "ascii", "certain": True, "mixed": False, "replaced": 0}},
    )
    pairs, count = renumbering(ours, merge, Protection())
    assert pairs == [(10, 2), (20, 1), (30, 7)] and count == 3
    entries = {entry.name: entry.value for entry in encodings_metadata(merge)}
    assert json.loads(entries["ifc_merge_aligned"][0])["unpaired"] == {"base": 0, "side": 1}


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_new_ids_start_above_the_documents_history(tmp_path: Path) -> None:
    """UL-48: the id floor is the document's highest STEP id, so that the upload's additions never take an id a version
    before base had and has since deleted (its rule 4.2)."""
    storage = tmp_path / "data"
    storage.mkdir()
    wall = WALL.format(name="'W'", description="$")
    base, ours, theirs = _sides(
        storage,
        wall,
        wall + "#2=IFCBUILDINGSTOREY('3eT96F_cnDsOufCEsotwtp',$,'Mine',$,$,$,$,$,$,$);\n",
        wall + "#2=IFCBUILDINGSTOREY('1Xezbq735AdBO_4DerG66G',$,'Main',$,$,$,$,$,$,$);\n",
    )
    with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
        done = asyncio.run(
            threeway.merge(
                base=base,
                ours=ours,
                theirs=theirs,
                folder=Path(folder),
                storage=storage,
                seconds=60,
                memory_mb=4096,
                id_floor=100,
            )
        )
        merged = done.path.read_text(encoding="utf-8") if done.path is not None else ""
    assert not done.conflicts and done.renumbered == [(2, 101)], done
    assert "#101=IFCBUILDINGSTOREY('3eT96F_cnDsOufCEsotwtp'" in merged and "#2=IFCBUILDINGSTOREY('1Xez" in merged


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
@pytest.mark.parametrize("already", [False, True])
def test_two_change_sets_that_each_place_along_one_alignment_merge(already: bool, tmp_path: Path) -> None:
    """ifc-model-ops 1.101.0 relates what stands along an alignment to it by one IfcRelPositions."""
    import ifcopenshell

    from dataregium.ifcgraph.ops import run
    from tests.unit.test_ifc_ops import STOREYS, _column, made, new_model

    model = new_model("IFC4X3_ADD2")
    line = {"tool": "create_alignment", "name": "T1", "start": [0, 0], "horizontal": [{"type": "line", "length": 90}],
            "start_height": 5, "vertical": [{"type": "gradient", "start_gradient": 0.01}]}  # fmt: skip
    first = run(model, [STOREYS, line, _column([0, 0]), _column([5, 5]), _column([9, 9])], proposer="anna")
    assert first["failed"] is None, first
    columns = [made(model, first, ref).GlobalId for ref in ("new-2", "new-3", "new-4")]

    def along(file: ifcopenshell.file, guid: str, distance: int) -> None:
        step = {"tool": "place_along", "ids": [guid], "alignment": "T1", "distance": distance}
        assert run(file, [step], proposer="anna", changeset_id=guid)["failed"] is None

    if already:
        along(model, columns[2], 60)
    base = tmp_path / "base.ifc"
    model.write(str(base))
    for name, guid, distance in (("ours", columns[0], 20), ("theirs", columns[1], 40)):
        side = ifcopenshell.open(str(base))
        along(side, guid, distance)
        side.write(str(tmp_path / f"{name}.ifc"))
    with tempfile.TemporaryDirectory() as folder:
        report = asyncio.run(
            threeway.merge(
                base=base,
                ours=tmp_path / "ours.ifc",
                theirs=tmp_path / "theirs.ifc",
                folder=Path(folder),
                storage=tmp_path,
                seconds=60,
                memory_mb=0,
            )
        )
        assert report.path is not None, report.conflicts
        merged = ifcopenshell.open(str(report.path))
    related = {one.GlobalId for relation in merged.by_type("IfcRelPositions") for one in relation.RelatedProducts}
    assert set(columns[: 3 if already else 2]) <= related


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3_ADD2"])
@pytest.mark.parametrize("on_the_map", [False, True])
def test_two_change_sets_that_each_build_a_wall_merge(schema: str, on_the_map: bool, tmp_path: Path) -> None:
    """What one change set builds is new, and changes nothing that another changes too: ifc-model-ops 1.82.0 gave the
    project a context for the first wall's axis, and two such change sets on one version were a conflict."""
    import ifcopenshell

    from dataregium.ifcgraph.ops import run
    from tests.unit.test_ifc_ops import STOREYS, WALL, new_model

    if on_the_map and schema == "IFC2X3":
        pytest.skip("IFC2X3 has no map conversion")
    model = new_model(schema)
    site = {"tool": "set_site", "latitude": 60, "longitude": 10, "crs": "EPSG:25832", "eastings": 600000,
            "northings": 6650000}  # fmt: skip
    assert run(model, [STOREYS, *([site] if on_the_map else [])], proposer="anna")["failed"] is None
    base = tmp_path / "base.ifc"
    model.write(str(base))
    for name, y in (("ours", 5), ("theirs", 0)):
        side = ifcopenshell.open(str(base))
        wall = {**WALL, "name": name, "start": [0, y], "end": [4, y]}
        assert run(side, [wall], proposer=name, changeset_id=name)["failed"] is None
        side.write(str(tmp_path / f"{name}.ifc"))
    with tempfile.TemporaryDirectory() as folder:
        report = asyncio.run(
            threeway.merge(
                base=base,
                ours=tmp_path / "ours.ifc",
                theirs=tmp_path / "theirs.ifc",
                folder=Path(folder),
                storage=tmp_path,
                seconds=60,
                memory_mb=0,
            )
        )
        assert report.path is not None, report.conflicts
        merged = ifcopenshell.open(str(report.path))
    assert {wall.Name for wall in merged.by_type("IfcWall")} == {"ours", "theirs"}
    assert len(merged.by_type("IfcProject")[0].RepresentationContexts) == 1
