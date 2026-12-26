# This file was generated with the assistance of an AI coding tool.
"""The clash check: its worker on two files, and what a topic and a viewpoint get (ADR 0019). The routes are
proved against a database in ``tests/integration/test_ifc_clash.py``."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from dataregium.documents.routes_clash import _topic_body, camera_looking_at
from tests.conftest import FIXTURES_DIR


def test_the_camera_looks_down_from_the_south_east_at_a_distance_set_by_the_size() -> None:
    near = camera_looking_at([10.0, 20.0, 3.0], None)
    assert near.camera_view_point.x > 10 and near.camera_view_point.y < 20 and near.camera_view_point.z > 3
    assert near.camera_up_vector.z == 1
    assert math.isclose(near.camera_direction.x, -near.camera_direction.y) and near.camera_direction.z < 0
    distance = math.dist(
        (10.0, 20.0, 3.0), (near.camera_view_point.x, near.camera_view_point.y, near.camera_view_point.z)
    )
    assert math.isclose(distance, 5.0, rel_tol=1e-6), "2 m of extent by default: 2 * 1.5 + 2"
    far = camera_looking_at([0.0, 0.0, 0.0], 100.0)
    assert math.isclose(
        math.dist((0, 0, 0), (far.camera_view_point.x, far.camera_view_point.y, far.camera_view_point.z)), 40.0
    )


def _pair() -> dict[str, Any]:
    element = {"document_id": "d", "version_index": 1, "id": 1, "guid": "1Xezbq735AdBO_4DerG66G", "type": "IfcWall"}
    return {
        "a": {**element, "name": "Wall 1", "storey": "Level 1"},
        "b": {**element, "guid": "3eT96F_cnDsOufCEsotwtp", "type": "IfcDuctSegment", "name": None, "storey": None},
        "kind": "intersection",
        "depth": 0.182,
        "distance": 0.0,
        "point": [12.431, 7.902, 6.35],
        "extent": None,
    }


def test_a_topic_takes_type_status_and_label_only_where_the_extensions_allow() -> None:
    plain = _topic_body(_pair(), {})
    assert plain.title == "IfcWall Wall 1 against IfcDuctSegment 3eT96F_cnDsOufCEsotwtp"
    assert plain.topic_type is None and plain.topic_status is None and plain.labels is None
    assert "182 mm" in (plain.description or "") and "no storey" in (plain.description or "")
    rich = _topic_body(_pair(), {"topic_type": ["Clash"], "topic_status": ["Open"], "topic_label": ["Clash"]})
    assert (rich.topic_type, rich.topic_status, rich.labels) == ("Clash", "Open", ["Clash"])


@pytest.fixture(scope="module")
def shifted_walls(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """The wall fixture, and a copy with new GlobalIds whose walls are moved sideways and up, so that they clash."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    folder = tmp_path_factory.mktemp("clash")
    a = FIXTURES_DIR / "three_walls_gtin.ifc"
    model = ifcopenshell.open(str(a))
    for wall in model.by_type("IfcWall"):
        wall.GlobalId = ifcopenshell.guid.new()
        location = wall.ObjectPlacement.RelativePlacement.Location
        x, y, z = location.Coordinates
        location.Coordinates = (x, y + 0.1, z + 0.3)
    b = folder / "shifted.ifc"
    model.write(str(b))
    return a, b


def test_the_worker_finds_the_wall_that_was_moved_into_another(shifted_walls: tuple[Path, Path]) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.clash import check

    a, b = shifted_walls
    report = check(a, b, mode="intersection", tolerance=0.001, clearance=0.05, types_a=[], types_b=[], max_clashes=10)
    assert (report["set_a"], report["set_b"], report["missing"], report["truncated"]) == (3, 3, 0, False)
    assert report["count"] == len(report["clashes"]) >= 1
    clash = report["clashes"][0]
    assert clash["kind"] == "intersection" and clash["depth"] and clash["depth"] > 0.001
    assert clash["a"]["guid"] in {"1Xezbq735AdBO_4DerG66G", "3eT96F_cnDsOufCEsotwtp", "3k3LbXmTfDWODxdSuyCGYE"}
    assert clash["b"]["guid"] not in {"1Xezbq735AdBO_4DerG66G", "3eT96F_cnDsOufCEsotwtp", "3k3LbXmTfDWODxdSuyCGYE"}
    assert clash["a"]["type"].startswith("IfcWall") and clash["a"]["storey"] and len(clash["point"]) == 3
    assert isinstance(clash["a"]["id"], int)


def test_a_class_stands_for_its_subclasses_and_one_the_schema_lacks_fails(shifted_walls: tuple[Path, Path]) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.clash import check
    from dataregium.ifcgraph.clash_sides import CannotCheck

    def found(*types: str) -> tuple[int, int]:
        a, b = shifted_walls
        report = check(
            a, b, mode="intersection", tolerance=0.001, clearance=0.05, types_a=[*types], types_b=[], max_clashes=10
        )
        return report["set_a"], report["count"]

    every = found()
    assert every[0] == 3 and every[1] >= 1
    for above in ("IfcElement", "IfcBuildingElement", "IfcWall", "ifcwall"):
        assert found(above) == every, above
    assert found("IfcDoor") == (0, 0) and found("IfcOpeningElement") == (0, 0)
    for wrong in ("IfcBuiltElement", "IfcNonsense", "IfcWallType", "IfcRoot", "IfcLabel", "IfcWall, material=x"):
        with pytest.raises(CannotCheck, match="IFC2X3") as refused:
            found("IfcWall", wrong)
        assert len(str(refused.value)) <= 300 and "material" not in str(refused.value)
        assert ("IfcBuildingElement" in str(refused.value)) is (wrong == "IfcBuiltElement")


def test_the_sides_are_as_asked_within_one_model(shifted_walls: tuple[Path, Path], tmp_path: Path) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    model = ifcopenshell.open(str(shifted_walls[0]))
    for wall in model.by_type("IfcWall"):
        at = model.create_entity("IfcCartesianPoint", Coordinates=(0.2, 0.1, 0.3))
        moved = model.create_entity(
            "IfcLocalPlacement",
            PlacementRelTo=wall.ObjectPlacement,
            RelativePlacement=model.create_entity("IfcAxis2Placement3D", Location=at),
        )
        shape = {"ObjectPlacement": moved, "Representation": wall.Representation}
        model.create_entity("IfcSlab", GlobalId=ifcopenshell.guid.new(), Name="Through the wall", **shape)
    one = tmp_path / "one.ifc"
    model.write(str(one))
    asked: dict[str, Any] = {"tolerance": 0.001, "clearance": 0.05, "max_clashes": 50}
    for a, b in (("IfcWall", "IfcSlab"), ("IfcSlab", "IfcWall")):
        found = check(one, one, mode="intersection", types_a=[a], types_b=[b], **asked)["clashes"]
        assert found and all(c["a"]["type"].startswith(a) and c["b"]["type"].startswith(b) for c in found), (a, b)


@pytest.mark.parametrize("without", [1, 3])
def test_what_has_no_shape_is_not_counted_as_tried(
    without: int, shifted_walls: tuple[Path, Path], tmp_path: Path
) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell

    from dataregium.ifcgraph.clash import check

    a, b = shifted_walls
    model = ifcopenshell.open(str(b))
    for wall in model.by_type("IfcWall")[:without]:
        wall.Representation = None
    bare = tmp_path / "bare.ifc"
    model.write(str(bare))
    asked: dict[str, Any] = {"tolerance": 0.001, "clearance": 0.05, "types_a": [], "types_b": [], "max_clashes": 10}
    for pair, sets in (((a, bare), (3, 3 - without)), ((bare, a), (3 - without, 3))):
        report = check(*pair, mode="intersection", **asked)
        assert (report["set_a"], report["set_b"], report["missing"]) == (*sets, without), pair
    itself = check(bare, bare, mode="intersection", **asked)
    assert (itself["set_a"], itself["missing"]) == (3 - without, without), "within one model each is told once"


def test_a_report_says_when_a_side_was_empty() -> None:
    from dataregium.documents.routes_clash import nothing_tried

    assert nothing_tried({"set_a": 2, "set_b": 1}) == {} == nothing_tried({}), "a check that is not done says nothing"
    assert nothing_tried({"set_a": 0, "set_b": 1})["empty"] == ["a"]
    both = nothing_tried({"set_a": 0, "set_b": 0})
    assert both["empty"] == ["a", "b"] and both["note"].startswith("Nothing was tried")


def test_the_same_part_twice_is_marked(shifted_walls: tuple[Path, Path], tmp_path: Path) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    a, _ = shifted_walls
    model = ifcopenshell.open(str(a))
    for wall in model.by_type("IfcWall"):
        wall.GlobalId = ifcopenshell.guid.new()
    copy, raised = tmp_path / "copy.ifc", tmp_path / "raised.ifc"
    model.write(str(copy))
    for wall in model.by_type("IfcWall"):
        location = wall.ObjectPlacement.RelativePlacement.Location
        x, y, z = location.Coordinates
        location.Coordinates = (x, y, z + 1000.0)  # a metre, of the wall's height
    model.write(str(raised))
    asked: dict[str, Any] = {"tolerance": 0.001, "clearance": 0.05, "types_a": [], "types_b": [], "max_clashes": 20}
    twice = [one for one in check(a, copy, mode="intersection", **asked)["clashes"] if one.get("twin")]
    assert len(twice) == 3 and all(one["a"]["name"] == one["b"]["name"] for one in twice)
    found = check(a, raised, mode="intersection", **asked)["clashes"]
    assert found and not any("twin" in one for one in found)


def _beam(size: tuple[float, float, float], turned: float = 0.0, middle: tuple[float, float, float] = (0, 0, 0)) -> Any:
    """A box's twelve triangles, turned about y by an angle in degrees."""
    import numpy as np

    corners = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]) * size
    c, s = math.cos(math.radians(turned)), math.sin(math.radians(turned))
    corners = corners @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T + middle
    sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return np.array([corners[[p, q, r]] for i, j, k, m in sides for p, q, r in ((i, j, k), (i, k, m))])


def test_a_twin_shares_the_space_and_not_only_the_box() -> None:
    pytest.importorskip("numpy")
    from dataregium.ifcgraph.overlap import twins

    wall = _beam((4.0, 0.2, 3.0))
    assert twins(wall, wall) and twins(wall, _beam((4.0, 0.2, 3.0), middle=(0.05, 0, 0)))
    assert not twins(wall, _beam((4.0, 0.2, 3.0), middle=(0.0, 0.05, 0)))
    brace, other = _beam((4.0, 0.1, 0.1), 45), _beam((4.0, 0.1, 0.1), -45)
    assert twins(brace, brace) and not twins(brace, other), "one box, two diagonals"
    assert twins(brace[:-1], other[:-1]), "an open body has no space to measure: the boxes decide"


def test_the_worker_counts_clearance_and_keeps_only_so_many(shifted_walls: tuple[Path, Path]) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.clash import check

    a, b = shifted_walls
    report = check(
        a, b, mode="clearance", tolerance=0.001, clearance=0.5, types_a=["IfcWall"], types_b=[], max_clashes=2
    )
    assert report["mode"] == "clearance" and report["count"] == 2 and report["truncated"] is True
    assert all(c["kind"] == "clearance" and c["depth"] is None and c["distance"] >= 0 for c in report["clashes"])


@pytest.mark.parametrize("on_type", [False, True])
def test_what_is_to_be_demolished_does_not_clash(
    shifted_walls: tuple[Path, Path], tmp_path: Path, on_type: bool
) -> None:
    """By ``Status`` in the common property set, the element's own before its type's, and counted."""
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.type

    from dataregium.ifcgraph.clash import check

    a, shifted = shifted_walls
    model = ifcopenshell.open(str(shifted))

    def status(product: Any, value: str) -> None:
        pset = ifcopenshell.api.pset.add_pset(model, product=product, name="Pset_WallCommon")
        listed = model.create_entity(
            "IfcPropertyEnumeratedValue", "Status", None, [model.create_entity("IfcLabel", value)]
        )
        pset.HasProperties = [listed]

    walls = model.by_type("IfcWall")
    if on_type:
        kind = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="Old")
        ifcopenshell.api.type.assign_type(model, related_objects=walls, relating_type=kind)
        status(kind, "DEMOLISH")
        status(walls[0], "NEW")
    else:
        for wall in walls[1:]:
            status(wall, "DEMOLISH")
    b = tmp_path / "old.ifc"
    model.write(str(b))
    options: dict[str, Any] = {"mode": "clearance", "tolerance": 0.001, "clearance": 0.5, "types_a": [], "types_b": []}
    report = check(a, b, **options, max_clashes=100)
    assert (report["set_a"], report["set_b"], report["demolished"], report["missing"]) == (3, 1, 2, 0)
    assert {clash["b"]["guid"] for clash in report["clashes"]} <= {walls[0].GlobalId}
    every = check(a, b, **options, max_clashes=100, with_demolished=True)
    assert (every["set_b"], every["demolished"]) == (3, 0) and every["count"] > report["count"]


def test_a_status_is_read_as_the_app_reads_it() -> None:
    """The rule agreed with Dataspatium (SA-346): several values, the type's, the whole's and values that say nothing."""
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.feature
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.type

    from dataregium.ifcgraph.clash import _demolished

    model = ifcopenshell.file(schema="IFC4")

    def made(name: str, *values: str, ifc_class: str = "IfcWall", within: Any = None) -> Any:
        product = ifcopenshell.api.root.create_entity(model, ifc_class=ifc_class, name=name)
        if values:
            pset = ifcopenshell.api.pset.add_pset(model, product=product, name="Pset_WallCommon")
            labels = [model.create_entity("IfcLabel", value) for value in values]
            pset.HasProperties = [model.create_entity("IfcPropertyEnumeratedValue", "Status", None, labels)]
        if within is not None:
            ifcopenshell.api.aggregate.assign_object(model, products=[product], relating_object=within)
        return product

    whole = made("whole", "DEMOLISH", ifc_class="IfcElementAssembly")
    middle = made("middle", ifc_class="IfcElementAssembly", within=whole)
    made("silent part", within=middle)
    made("part of its own", "EXISTING", within=middle)
    made("part that says something else", "NOTKNOWN", within=middle)
    made("both", "DEMOLISH", "NEW")
    made("two old", "EXISTING", "DEMOLISH")
    made("nothing")
    old = made("old", "DEMOLISH", ifc_class="IfcWallType")
    by_type, unknown = made("by its type"), made("its own unknown value", "UNSET")
    ifcopenshell.api.type.assign_type(model, related_objects=[by_type, unknown], relating_type=old)

    def filled(host: Any, *fillings: Any) -> None:
        for filling in fillings:
            opening = ifcopenshell.api.root.create_entity(model, ifc_class="IfcOpeningElement")
            ifcopenshell.api.feature.add_feature(model, feature=opening, element=host)
            ifcopenshell.api.feature.add_filling(model, opening=opening, element=filling)

    old_wall, group = made("old wall", "DEMOLISH"), made("kept group", "EXISTING", ifc_class="IfcElementAssembly")
    filled(old_wall, made("its window", ifc_class="IfcWindow"), made("a new window", "NEW", ifc_class="IfcWindow"))
    filled(old_wall, made("a door of the kept group", ifc_class="IfcDoor", within=group))
    filled(made("silent wall", within=whole), made("a door in a part", ifc_class="IfcDoor"))
    elements = {one for one in model.by_type("IfcElement") if not one.is_a("IfcOpeningElement")}
    gone = {model.by_guid(guid).Name for guid in _demolished(model, elements)}
    assert gone == {
        "whole",
        "middle",
        "silent part",
        "part that says something else",
        "two old",
        "by its type",
        "old wall",
        "its window",
        "silent wall",
        "a door in a part",
    }


def test_the_worker_runs_as_a_process_and_answers_on_stdout(shifted_walls: tuple[Path, Path]) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import json
    import subprocess
    import sys

    a, b = shifted_walls
    done = subprocess.run(  # noqa: S603  # the arguments are this test's own
        [sys.executable, "-m", "dataregium.ifcgraph.clash", str(a), str(b), "--tolerance", "0.001"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout.strip().splitlines()[-1])
    assert report["count"] >= 1
    missing = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.clash", str(a), str(b / "nowhere.ifc")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert missing.returncode == 2 and "error" in json.loads(missing.stderr.strip().splitlines()[-1])


def _box(low: tuple[float, float, float], high: tuple[float, float, float], turn: float = 0.0) -> Any:
    """A box as twelve triangles, turned about the z axis and far from the origin."""
    import math

    np = pytest.importorskip("numpy", reason="the ifc-db extra is not installed")
    x, y, z = zip(low, high, strict=True)
    corners = np.array([[x[i & 1], y[i >> 1 & 1], z[i >> 2]] for i in range(8)])
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
    faces = np.array([three for a, b, c, d in quads for three in ((a, b, c), (a, c, d))])
    cos, sin = math.cos(turn), math.sin(turn)
    return (corners @ np.array([[cos, sin, 0], [-sin, cos, 0], [0, 0, 1]]) + [1500, 800, 10])[faces]


@pytest.mark.parametrize("turn", [0.0, 0.5])
@pytest.mark.parametrize(
    ("low", "high", "depth"),
    [
        ((0, 0, 0), (4, 0.2, 3), 0.2),  # the same place
        ((1, 0, 0), (5, 0.2, 3), 0.2),
        ((0, 0.1, 0), (4, 0.3, 3), 0.1),  # half the thickness, with the ends and the height shared
        ((0, 0.197, 0), (4, 0.397, 3), 0.003),
        ((0, 0.2, 0), (4, 0.4, 3), None),  # side by side
        ((4, 0, 0), (8, 0.2, 3), None),  # end to end
        ((0, 0.1995, 0), (4, 0.4, 3), None),  # less than the tolerance
    ],
)
def test_bodies_that_share_faces_overlap(low: Any, high: Any, depth: float | None, turn: float) -> None:
    wall = _box((0, 0, 0), (4, 0.2, 3), turn)
    from dataregium.ifcgraph.overlap import overlap

    for one, other in ((wall, _box(low, high, turn)), (_box(low, high, turn), wall)):
        found = overlap(one, other, 0.001)
        assert (found is None) if depth is None else (found and found[0] == pytest.approx(depth, abs=1e-6)), found


def test_the_worker_finds_walls_in_the_same_place(shifted_walls: tuple[Path, Path], tmp_path: Path) -> None:
    """IfcClash's intersection finds none of them: every edge lies in a face of the other."""
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    a = shifted_walls[0]
    model = ifcopenshell.open(str(a))
    for wall in model.by_type("IfcWall"):
        wall.GlobalId = ifcopenshell.guid.new()
    b = tmp_path / "same.ifc"
    model.write(str(b))
    settings: dict[str, Any] = {"mode": "intersection", "tolerance": 0.001, "clearance": 0.05}
    report = check(a, b, **settings, types_a=["IfcWall"], types_b=["IfcWall"], max_clashes=10)
    placed = [(one["a"]["name"], one["b"]["name"]) for one in report["clashes"]]
    assert all((name, name) in placed for name in {wall.Name for wall in model.by_type("IfcWall")}), report
    assert all(one["kind"] == "intersection" and one["depth"] > 0.001 for one in report["clashes"])
    few = check(a, b, **settings, types_a=[], types_b=[], max_clashes=1)
    assert few["count"] == 1 and few["truncated"] is True


@pytest.mark.parametrize("related", [None, "IfcRelCoversBldgElements", "IfcRelAggregates"])
@pytest.mark.parametrize("mode", ["intersection", "clearance"])
def test_a_covering_does_not_clash_with_what_it_covers(related: str | None, mode: str, tmp_path: Path) -> None:
    """A pipe's insulation lies on the pipe, in the same file or in the one it is compared with."""
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    a = FIXTURES_DIR / "three_walls_gtin.ifc"
    model = ifcopenshell.open(str(a))
    wall = model.by_type("IfcWall")[0]
    place = {"ObjectPlacement": wall.ObjectPlacement, "Representation": wall.Representation}
    covering = model.create_entity("IfcCovering", GlobalId=ifcopenshell.guid.new(), Name="Insulation", **place)
    if related:
        model.create_entity(related, ifcopenshell.guid.new(), None, None, None, wall, [covering])
    b = tmp_path / "insulated.ifc"
    model.write(str(b))
    report = check(
        a, b, mode=mode, tolerance=0.001, clearance=0.05, types_a=[], types_b=["IfcCovering"], max_clashes=100
    )
    against = {clash["a"]["guid"] for clash in report["clashes"]}
    assert (wall.GlobalId in against) is (related is None)


@pytest.mark.parametrize("own_body", [False, True])
def test_a_wall_in_parts_counts_once_against_the_same_element(
    own_body: bool, shifted_walls: tuple[Path, Path], tmp_path: Path
) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    a, shifted = shifted_walls
    asked: dict[str, Any] = {"tolerance": 0.001, "clearance": 0.05, "types_a": [], "types_b": [], "max_clashes": 50}
    plain = check(a, shifted, mode="intersection", **asked)
    assert plain["clashes"] and all(one["parts_left_out"] == 0 and "parts" not in one for one in plain["clashes"])
    model = ifcopenshell.open(str(shifted))
    parts = set()
    for wall in model.by_type("IfcWall"):
        place = {"ObjectPlacement": wall.ObjectPlacement, "Representation": wall.Representation}
        frame = model.create_entity("IfcElementAssembly", GlobalId=ifcopenshell.guid.new(), Name="Frame")
        made = [
            model.create_entity("IfcPlate", GlobalId=ifcopenshell.guid.new(), Name=name, **place)
            for name in ("Inner", "Outer")
        ]
        parts |= {one.GlobalId for one in made}
        model.create_entity("IfcRelAggregates", ifcopenshell.guid.new(), None, None, None, wall, [made[0], frame])
        model.create_entity("IfcRelAggregates", ifcopenshell.guid.new(), None, None, None, frame, [made[1]])
        if not own_body:
            wall.Representation = None
    b = tmp_path / "parts.ifc"
    model.write(str(b))

    report = check(a, b, mode="intersection", **asked)

    def told(found: dict[str, Any]) -> set[tuple[str, str, float]]:
        return {(one["a"]["guid"], one["b"]["guid"], round(one["depth"], 3)) for one in found["clashes"]}

    assert told(report) == told(plain) and report["count"] == plain["count"], "as before the walls were built up"
    for clash in report["clashes"]:
        assert clash["b"]["type"].startswith("IfcWall") and clash["parts_left_out"] == (2 if own_body else 0)
        named = clash.get("parts", [])
        assert {part["name"] for part in named} == (set() if own_body else {"Inner", "Outer"})
        assert all(part["side"] == "b" and part["class"] == "IfcPlate" for part in named)
        assert {part["global_id"] for part in named} <= parts
    alone = check(a, b, mode="intersection", **{**asked, "types_b": ["IfcPlate"]})
    assert {one["b"]["type"] for one in alone["clashes"]} == {"IfcPlate"}, "who asks for the parts gets the parts"
    walls = check(a, b, mode="intersection", **{**asked, "types_b": ["IfcWall"]})
    assert told(walls) == told(plain), "and who asks for the walls gets them, also those of parts"
    assert (walls["set_b"], walls["missing"]) == (3, 0)


def _built() -> tuple[Any, dict[str, str]]:
    """Walls a and b of parts, a with a door of a leaf and a frame with a stud; c and d with a body and a part; a truss
    of a beam with its bolts; a covering on wall a; a duct; and a wall type of a board."""
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.file(schema="IFC4")
    made: dict[str, Any] = {}

    def body(kind: str) -> Any:
        shape = model.create_entity("IfcShapeRepresentation", RepresentationIdentifier=kind)
        return model.create_entity("IfcProductDefinitionShape", Representations=[shape])

    def make(name: str, ifc_class: str, whole: str | None = None, kind: str = "Body") -> None:
        made[name] = model.create_entity(ifc_class, GlobalId=ifcopenshell.guid.new(), Name=name)
        if not ifc_class.endswith("Type"):
            made[name].Representation = body(kind)
        if whole:
            ends = {"RelatingObject": made[whole], "RelatedObjects": [made[name]]}
            model.create_entity("IfcRelAggregates", GlobalId=ifcopenshell.guid.new(), **ends)

    make("a", "IfcWall", kind="Axis")
    make("a1", "IfcMember", "a")
    make("a2", "IfcBuildingElementPart", "a")
    make("frame", "IfcElementAssembly", "a", "Box")
    make("stud", "IfcMember", "frame")
    make("door", "IfcDoor", "a", "FootPrint")
    make("leaf", "IfcPlate", "door")
    make("b", "IfcWall", kind="Axis")
    make("b1", "IfcMember", "b")
    make("b2", "IfcBuildingElementPart", "b")
    make("c", "IfcWall")
    make("c1", "IfcMember", "c")
    make("d", "IfcWall")
    make("d1", "IfcMember", "d")
    make("truss", "IfcElementAssembly", kind="Axis")
    make("beam", "IfcBeam", "truss")
    make("bolt", "IfcMechanicalFastener", "beam")
    make("other", "IfcMechanicalFastener", "beam")
    make("finish", "IfcCovering")
    make("duct", "IfcDuctSegment")
    make("type", "IfcWallType")
    make("board", "IfcPlate", "type")
    model.create_entity(
        "IfcRelCoversBldgElements",
        GlobalId=ifcopenshell.guid.new(),
        RelatingBuildingElement=made["a"],
        RelatedCoverings=[made["finish"]],
    )
    return model, {name: one.GlobalId for name, one in made.items()}


@pytest.mark.parametrize(
    ("whole", "own_body", "is_part"),
    [
        ("IfcRoof", False, True),
        ("IfcStair", False, True),
        ("IfcRamp", False, True),
        ("IfcRoof", True, False),
        ("IfcElementAssembly", False, False),
    ],
)
def test_a_slab_is_a_part_of_a_roof_a_stair_or_a_ramp_without_a_body(
    whole: str, own_body: bool, is_part: bool, shifted_walls: tuple[Path, Path], tmp_path: Path
) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    from dataregium.ifcgraph.clash import check

    a, shifted = shifted_walls
    model = ifcopenshell.open(str(shifted))
    guids = set()
    for wall in model.by_type("IfcWall"):
        shape = {"ObjectPlacement": wall.ObjectPlacement, "Representation": wall.Representation}
        made = model.create_entity(whole, GlobalId=ifcopenshell.guid.new(), Name="Whole", **(shape if own_body else {}))
        slab = model.create_entity("IfcSlab", GlobalId=ifcopenshell.guid.new(), Name="Slab", **shape)
        model.create_entity("IfcRelAggregates", ifcopenshell.guid.new(), None, None, None, made, [slab])
        guids.add(slab.GlobalId)
    b = tmp_path / "slabs.ifc"
    model.write(str(b))
    asked: dict[str, Any] = {"tolerance": 0.001, "clearance": 0.05, "types_a": [], "max_clashes": 50}

    report = check(a, b, mode="intersection", types_b=[whole], **asked)
    if is_part:
        assert (report["set_b"], report["missing"]) == (3, 0) and report["clashes"]
        assert {one["b"]["type"] for one in report["clashes"]} == {whole}
        assert {part["global_id"] for one in report["clashes"] for part in one["parts"]} <= guids
    elif not own_body:
        assert (report["set_b"], report["missing"], report["count"]) == (0, 3, 0), "a slab under another is its own"
    alone = check(a, b, mode="intersection", types_b=["IfcSlab"], **asked)
    assert alone["set_b"] == 3 and {one["b"]["type"] for one in alone["clashes"]} == {"IfcSlab"}


def test_a_whole_and_its_parts_count_once_by_the_rule_the_app_has() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph.clash import _coverings, _once, _selected, _Wholes

    model, guids = _built()
    names = {guid: name for name, guid in guids.items()}
    everything = {names[one.GlobalId] for one in _selected(model, [])}
    assert everything == {*guids} - {"type", "board"}, "a type's parts are none of the model's"

    def side(_key: str, guid: str) -> dict[str, Any]:
        element = model.by_guid(guid)
        return {"guid": guid, "type": element.is_a(), "name": element.Name}

    def told(*pairs: Any, asked: set[str] = everything, kind: str = "intersection") -> list[Any]:
        clashes = []
        for first, second, depth, *twin in pairs:
            deep = {"depth": depth, "distance": 0.0} if kind == "intersection" else {"depth": None, "distance": depth}
            one = {"a": side("a", guids[first]), "b": side("b", guids[second]), "kind": kind, "point": [depth], **deep}
            clashes.append(one | ({"twin": True} if twin else {}))
        within = {guids[name] for name in asked}
        wholes = {"a": _Wholes(model), "b": _Wholes(model)}
        found = _once(clashes, wholes, {"a": within, "b": within}, _coverings(model), side)
        return [
            (
                names[one["a"]["guid"]],
                names[one["b"]["guid"]],
                one["point"][0],
                "".join(part["name"] + " " for part in one.get("parts", [])).strip(),
                one["parts_left_out"],
                one.get("twin", False),
            )
            for one in found
        ]

    assert told(("a1", "duct", 0.01), ("a2", "duct", 0.05)) == [("a", "duct", 0.05, "a1 a2", 0, False)]
    near = told(("a1", "duct", 0.04), ("a2", "duct", 0.02), kind="clearance")
    assert near == [("a", "duct", 0.02, "a1 a2", 0, False)], "the nearest"
    assert told(("a1", "b2", 0.01), ("a2", "b1", 0.03)) == [("a", "b", 0.03, "a1 b2 a2 b1", 0, False)]
    assert told(("stud", "duct", 0.01), ("leaf", "duct", 0.02)) == [
        ("a", "duct", 0.01, "stud", 0, False),
        ("door", "duct", 0.02, "leaf", 0, False),
    ], "at any depth, and what is under a door is the door's"
    assert told(("beam", "duct", 0.01), ("bolt", "duct", 0.02)) == [("truss", "duct", 0.02, "beam bolt", 0, False)]

    own = told(("c", "d", 0.02), ("c1", "d", 0.05), ("c", "d1", 0.05), ("c1", "d1", 0.05))
    assert own == [("c", "d", 0.02, "", 3, False)], "a whole with a body has its own depth"
    assert told(("c1", "duct", 0.05)) == [("c1", "duct", 0.05, "", 0, False)], "what only a part meets is the part's"

    assert told(("truss", "bolt", 0.01), ("a", "stud", 0.01), ("leaf", "a", 0.01)) == []
    assert told(("a", "finish", 0.01), ("finish", "stud", 0.01)) == [], "its own covering"
    assert told(("b1", "finish", 0.01)) == [("b", "finish", 0.01, "b1", 0, False)]

    assert told(("a1", "a2", 0.01)) == [("a1", "a2", 0.01, "", 0, False)], "two parts of one whole stay the parts'"
    assert told(("a1", "a2", 0.01), kind="clearance") == [], "they are made to lie near"
    assert told(("beam", "other", 0.01), ("bolt", "other", 0.01)) == []
    assert told(("bolt", "other", 0.01, "twin")) == [("bolt", "other", 0.01, "", 0, True)], "one drawn twice"

    boards = told(("a1", "duct", 0.01), ("a2", "duct", 0.02), asked=everything - {"a"})
    assert boards == [("a1", "duct", 0.01, "", 0, False), ("a2", "duct", 0.02, "", 0, False)]
    assert told(("a1", "a2", 0.01), asked={"a"}) == [], "who asks for walls is not told of one wall's boards"

    assert told(("b1", "a1", 0.1, "twin"), ("b2", "a2", 0.1, "twin"))[0][-1] is False, "a's stud has no twin"
    truss = told(*((name, name, 0.1, "twin") for name in ("beam", "bolt", "other")))
    assert truss == [("truss", "truss", 0.1, "beam beam bolt bolt other other", 0, True)]


def test_a_report_from_before_the_parts_does_not_say_how_many_were_left_out() -> None:
    from dataregium.documents.routes_clash import parts_left_out

    assert parts_left_out(None) is None and parts_left_out([{}]) is None and parts_left_out([]) == 0
    assert parts_left_out([{"parts_left_out": 2}, {"parts_left_out": 0}]) == 2
