# This file was generated with the assistance of an AI coding tool.
"""Dataspatium's write tools applied with the app's own code (``dataregium/ifcgraph/ops.py``), on small files made here:
storeys, a grid, walls, slabs, roofs and openings with their refs, elements named by GlobalId, properties, a
classification with its system's facts, a storey and a material, a move, a deletion, the site with an EPSG code, the
units of a millimetre file, the owner histories, and the classes and values the schema allows; and, from
Dataspatium's 437982f on IFC4 and IFC4X3, layered and door, window, column and covering types, the building
elements and stairs of create_element, wall joins, base quantities and the common sets, a storey's description, a
room's number and type, a material's category, the vertical datum, elements changed in place, the templates that hold
a standard set, and a door moved with its opening while the site, the building and the storeys stay; and, from 9dc4f9f, a
curtain wall with its parts, the responsible party and a deletion that takes a whole's parts; and, from 2cbe038,
the wall of an opening that nothing fills. The trial around it is proved against a database in
``tests/integration/test_ifc_proposal.py``."""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import pairwise
from typing import Any

import pytest

from tests.conftest import FIXTURES_DIR

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.owner
import ifcopenshell.api.owner.settings as owner_settings
import ifcopenshell.api.project
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.unit
import ifcopenshell.util.element
import ifcopenshell.util.placement
import ifcopenshell.util.system
import ifcopenshell.util.unit

from dataregium import __version__
from dataregium.documents.changes import OPS_TOOLS, ops_problem, take_ops
from dataregium.ifcgraph.ops import SERVER, DataspatiumError, ServerChangeSet, _ChangeSet, _reached, run
from dataregium.mcp import write_tools

FIXTURE = FIXTURES_DIR / "three_walls_gtin.ifc"  # IFC2X3 in millimetres, with an owner history and one storey


@contextmanager
def lent_owner(model: ifcopenshell.file) -> Iterator[None]:
    """An author for the file being made, as an IFC2X3 file needs one on every IfcRoot."""
    organisation = ifcopenshell.api.owner.add_organisation(model, identification="AUTHOR", name="Author")
    person = ifcopenshell.api.owner.add_person(model, identification="author", family_name="Author", given_name="")
    user = ifcopenshell.api.owner.add_person_and_organisation(model, person=person, organisation=organisation)
    application = ifcopenshell.api.owner.add_application(
        model, application_developer=organisation, version="1", application_full_name="Tool", application_identifier="T"
    )
    model.createIfcOwnerHistory(OwningUser=user, OwningApplication=application, ChangeAction="ADDED", CreationDate=1)
    previous = (owner_settings.get_user, owner_settings.get_application)
    owner_settings.get_user = lambda _file: user  # ty: ignore[invalid-assignment]
    owner_settings.get_application = lambda _file: application  # ty: ignore[invalid-assignment]
    try:
        yield
    finally:
        owner_settings.get_user, owner_settings.get_application = previous


def new_model(schema: str = "IFC4", prefix: str | None = None) -> ifcopenshell.file:
    """A project with its length unit (metres, or with a prefix), a model context, a site and a building."""
    model = ifcopenshell.api.project.create_file(version=schema)

    def build() -> None:
        project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="Project")
        unit = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix=prefix)
        ifcopenshell.api.unit.assign_unit(model, units=[unit])
        ifcopenshell.api.context.add_context(model, context_type="Model")
        site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
        building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Building")
        ifcopenshell.api.aggregate.assign_object(model, products=[site], relating_object=project)
        ifcopenshell.api.aggregate.assign_object(model, products=[building], relating_object=site)

    if schema == "IFC2X3":
        with lent_owner(model):
            build()
    else:
        build()
    return model


STOREYS = {
    "tool": "create_storeys_and_grid",
    "storeys": [{"name": "Level 1", "elevation": 0}, {"name": "Level 2", "elevation": 3.5}],
    "grid": {"x_spacing": 5, "x_count": 2, "y_spacing": 4, "y_count": 1},
}
WALL = {"tool": "create_wall", "storey": "Level 1", "start": [0, 0], "end": [10, 0], "thickness": 0.2, "height": 3}
SLAB = {"tool": "create_slab", "storey": None, "outline": None, "thickness": 0.25, "name": "Floor"}
DOOR = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "fill": "door"}


def placed_at(element: Any) -> list[float]:
    """Where an element is, in the file's units, from its placement and those it is relative to."""
    matrix = ifcopenshell.util.placement.get_local_placement(element.ObjectPlacement)
    return [round(float(matrix[i][3]), 6) for i in range(3)]


def extrusion(element: Any) -> Any:
    """The solid of an element's body; a wall has its Axis beside it."""
    (representation,) = [r for r in element.Representation.Representations if r.RepresentationIdentifier == "Body"]
    (solid,) = representation.Items
    return solid


def test_every_tool_of_the_schema_is_an_operation_of_the_copy() -> None:
    """The schema's names and the copy's ``op_`` methods are one list, so neither has a tool the other lacks, but for
    the operations on libraries, which the server opens from the type libraries a container reaches (ADR 0038)."""
    operations = {name[3:] for name in dir(_ChangeSet) if name.startswith("op_")}
    assert operations == set(OPS_TOOLS)


def test_the_tools_that_create_hand_out_the_refs() -> None:
    assert {"create_wall", "create_slab", "create_roof", "create_dormer"} <= {*_ChangeSet.CREATES}
    assert set(_ChangeSet.CREATES) == {
        op["name"] for op in write_tools.CATALOGUE["operations"] if op["ref"] in ("one", "per_item")
    }, "the catalogue's ref says how many each gives"
    assert write_tools.CREATES == _ChangeSet.CREATES


@pytest.mark.parametrize(("schema", "prefix", "per_metre"), [("IFC4", None, 1), ("IFC2X3", "MILLI", 1000)])
def test_a_wall_carries_its_centre_line_as_its_axis_after_its_body(
    schema: str, prefix: str | None, per_metre: int
) -> None:
    """The topology reads a wall's centre line without the geometry kernel: create_wall writes it as the Axis, a
    polyline from (0, 0) to (length, 0) in the wall's own placement and the file's unit, in a sub-context
    Model/Axis/GRAPH_VIEW that the file's walls share, when the file has no context for plans."""
    model = new_model(schema, prefix)
    answer = run(model, [STOREYS, WALL, {**WALL, "start": [10, 0], "end": [10, 6]}], proposer="anna")
    assert answer["failed"] is None, answer
    first, second = (model.by_guid(answer["created"][ref]) for ref in ("new-1", "new-2"))
    body, axis = first.Representation.Representations
    assert (body.RepresentationIdentifier, axis.RepresentationIdentifier, axis.RepresentationType) == (
        "Body",
        "Axis",
        "Curve2D",
    )
    (line,) = axis.Items
    assert line.is_a("IfcPolyline")
    assert [list(p.Coordinates) for p in line.Points] == [[0, 0], pytest.approx([10 * per_metre, 0])]
    (context,) = [c for c in model.by_type("IfcGeometricRepresentationSubContext") if c.ContextIdentifier == "Axis"]
    assert (context.ContextType, context.TargetView, context.ParentContext.ContextType) == (
        "Model",
        "GRAPH_VIEW",
        "Model",
    )
    assert axis.ContextOfItems == context == second.Representation.Representations[1].ContextOfItems, "one shared"
    (other,) = second.Representation.Representations[1].Items
    assert [list(p.Coordinates) for p in other.Points] == [[0, 0], pytest.approx([6 * per_metre, 0])], "its own way"
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


def test_a_file_with_an_axis_context_keeps_it_for_its_new_walls() -> None:
    model = new_model()
    parent = ifcopenshell.api.context.add_context(model, context_type="Plan")
    own = ifcopenshell.api.context.add_context(
        model, context_type="Plan", context_identifier="Axis", target_view="GRAPH_VIEW", parent=parent
    )
    answer = run(model, [STOREYS, WALL], proposer="anna")
    wall = model.by_guid(answer["created"]["new-1"])
    assert wall.Representation.Representations[1].ContextOfItems == own
    assert [c.ContextIdentifier for c in model.by_type("IfcGeometricRepresentationSubContext")].count("Axis") == 1


def test_storeys_a_grid_a_wall_a_slab_and_a_door_get_their_refs_in_order() -> None:
    model = new_model()
    answer = run(model, [STOREYS, WALL, SLAB, DOOR], proposer="anna")
    assert answer["failed"] is None and answer["count"] == answer["applied"] == 4
    assert list(answer["created"]) == ["new-1", "new-2", "new-3"], "a wall, a slab and the door: storeys get none"
    wall, slab, door = (model.by_guid(answer["created"][ref]) for ref in ("new-1", "new-2", "new-3"))
    assert (wall.is_a(), slab.is_a(), door.is_a()) == ("IfcWall", "IfcSlab", "IfcDoor")
    storeys = {storey.Name: storey for storey in model.by_type("IfcBuildingStorey")}
    assert set(storeys) == {"Level 1", "Level 2"} and storeys["Level 2"].Elevation == pytest.approx(3.5)
    assert ifcopenshell.util.element.get_container(wall) == storeys["Level 1"]
    assert ifcopenshell.util.element.get_container(slab) == storeys["Level 1"], "the lowest storey when none is named"
    (grid,) = model.by_type("IfcGrid")
    assert [axis.AxisTag for axis in grid.UAxes] == ["A", "B", "C"] and [a.AxisTag for a in grid.VAxes] == ["1", "2"]
    box = extrusion(wall)
    assert (box.SweptArea.XDim, box.SweptArea.YDim, box.Depth) == pytest.approx((10, 0.2, 3))
    outline = [tuple(point.Coordinates) for point in extrusion(slab).SweptArea.OuterCurve.Points]
    assert outline[:4] == [(0, 0), (10, 0), (10, 4), (0, 4)], "no outline: the slab follows the grid"
    (opening,) = model.by_type("IfcOpeningElement")
    assert [rel.RelatingBuildingElement for rel in opening.VoidsElements] == [wall]
    assert [rel.RelatedBuildingElement for rel in opening.HasFillings] == [door]
    assert placed_at(door) == pytest.approx([1, 0, 0]), "one metre along the wall"
    present = {model.by_guid(guid).GlobalId for guid in answer["objects"]}
    assert set(answer["created"].values()) <= present and answer["removed"] == []
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


def test_properties_a_classification_a_storey_and_a_material() -> None:
    model = new_model()
    answer = run(
        model,
        [
            STOREYS,
            WALL,
            {
                "tool": "set_properties",
                "ids": ["new-1"],
                "pset": "Pset_WallCommon",
                "properties": {"FireRating": "EI60"},
            },
            {
                "tool": "set_properties",
                "ids": ["new-1"],
                "pset": "Pset_WallCommon",
                "properties": {"IsExternal": True, "ThermalTransmittance": 0.18},
            },
            {
                "tool": "set_classification",
                "ids": ["new-1"],
                "system": "CoClass",
                "name": "Wall",
                "code": "QQA",
                "uri": "https://identifier.buildingsmart.org/uri/coclass/QQA",
            },
            {"tool": "assign", "ids": ["new-1"], "storey": "Level 2", "material": "Concrete"},
        ],
        proposer="anna",
    )
    assert answer["failed"] is None, answer
    wall = model.by_guid(answer["created"]["new-1"])
    psets = ifcopenshell.util.element.get_psets(wall)
    assert psets["Pset_WallCommon"]["FireRating"] == "EI60" and psets["Pset_WallCommon"]["IsExternal"] is True
    assert psets["Pset_WallCommon"]["ThermalTransmittance"] == pytest.approx(0.18), "one set, filled twice"
    (reference,) = model.by_type("IfcClassificationReference")
    assert (reference.Identification, reference.Name, reference.ReferencedSource.Name) == ("QQA", "Wall", "CoClass")
    assert reference.Location == "https://identifier.buildingsmart.org/uri/coclass/QQA"
    assert ifcopenshell.util.element.get_container(wall).Name == "Level 2"
    assert ifcopenshell.util.element.get_material(wall).Name == "Concrete"


def test_the_core_s_operations_since_catalogue_1_1_0_apply_on_the_server() -> None:
    """ifc-model-ops's core applies the server's operations (ADR 0036): a material's facts (set_material), a class in
    its system's hierarchy (set_classification's parents) and a class taken off again (remove_classification), as
    its catalogue 1.3.0 gives them."""
    model = new_model()
    resource = {"library": "Climate database", "version": "2", "date": "2026-01-01", "library_uri": None,
                "code": "C30", "name": "Concrete C30/37", "uri": None}  # fmt: skip
    parents = [{"code": "2", "name": "Building elements", "uri": None}]
    answer = run(
        model,
        [
            STOREYS,
            WALL,
            {"tool": "assign", "ids": ["new-1"], "storey": None, "material": "Concrete"},
            {"tool": "set_material", "material": "Concrete", "category": "concrete", "density": 2400,
             "resource": resource},
            {"tool": "set_classification", "ids": ["new-1"], "system": "CoClass", "name": "Walls", "code": "21",
             "uri": None, "parents": parents},
        ],
        proposer="anna",
    )  # fmt: skip
    assert answer["failed"] is None, answer
    wall = model.by_guid(answer["created"]["new-1"])
    material = ifcopenshell.util.element.get_material(wall)
    assert material.Category == "concrete"
    assert ifcopenshell.util.element.get_psets(material)["Pset_MaterialCommon"]["MassDensity"] == pytest.approx(2400)
    (library,) = model.by_type("IfcLibraryReference")
    assert (library.Identification, library.Name) == ("C30", "Concrete C30/37")
    (wall_class,) = [r for r in model.by_type("IfcClassificationReference") if r.Identification == "21"]
    assert wall_class.ReferencedSource.Identification == "2", "hung under its parent"
    taken = run(
        model,
        [{"tool": "remove_classification", "ids": [wall.GlobalId], "system": "CoClass", "code": "21", "name": None}],
        proposer="anna",
    )
    assert taken["failed"] is None, taken
    assert not [r for r in model.by_type("IfcClassificationReference") if r.Identification in ("2", "21")]


def test_the_core_s_operations_since_catalogue_1_37_0_apply_on_the_server() -> None:
    """Catalogue 1.37.0 to 1.44.0 (ifc-model-ops 1.44.0 to 1.51.0): a site with a building on it and a grid, a dimension
    in the building, quantities of a method of one's own, the base quantities measured on the geometry by ifc5d (which
    the ``ifc-db`` extra brings through IfcEdit, ADR 0031), a property taken out of its set, a list value, a set on a
    material, a space made under a storey and an attribute set after the schema, each as the server's checks take a
    client's operation."""
    model = new_model()
    ops = [
        {"tool": "create_site", "name": "North plot", "at": [0, 80], "elevation": 1.5},
        {"tool": "create_building", "name": "House B", "site": "new-1"},
        {"tool": "create_grid", "name": "Plot grid", "container": "new-1",
         "rectangular": {"x_spacing": 10, "x_count": 3, "y_spacing": 10, "y_count": 2}},
        STOREYS,
        WALL,
        {"tool": "create_dimension", "container": "Building", "points": [[0, 0, 0], [10, 0, 0]], "name": "Wall"},
        {"tool": "set_quantities", "ids": ["new-4"], "qto": "SE-ACME-42_Areas", "method": "SS 21054:2020",
         "quantities": {"BTA": {"kind": "area", "value": 12.5}}},
        {"tool": "compute_quantities", "ids": ["new-4"]},
        {"tool": "set_properties", "ids": ["new-4"], "pset": "Pset_WallCommon",
         "properties": {"FireRating": "EI 60", "AcousticRating": "R'w 52"}},
        {"tool": "remove_properties", "ids": ["new-4"], "pset": "Pset_WallCommon", "properties": ["FireRating"],
         "confirm": True},
        {"tool": "set_properties", "ids": ["new-4"], "pset": "SE-ACME-42_Access",
         "properties": {"KeyGroups": {"list": ["A", "B"]}}},
        {"tool": "assign", "ids": ["new-4"], "material": "Concrete"},
        {"tool": "set_properties", "materials": ["Concrete"], "pset": "Pset_MaterialCommon",
         "properties": {"MassDensity": 2400}},
        {"tool": "create_spatial", "ifc_class": "IfcSpace", "parent": "Building/Level 1", "name": "Hall"},
        {"tool": "set_entity_attributes", "id": "new-4", "attributes": {"Tag": "W-01", "Description": None}},
    ]  # fmt: skip
    assert ops_problem(ops) is None, "the server takes each as a client sends it"
    answer = run(model, ops, proposer="anna")
    assert answer["failed"] is None, answer
    site, building, grid, wall, dimension = (model.by_guid(answer["created"][f"new-{n}"]) for n in (1, 2, 3, 4, 5))
    assert (site.is_a(), building.is_a(), grid.is_a()) == ("IfcSite", "IfcBuilding", "IfcGrid")
    assert ifcopenshell.util.element.get_aggregate(building) == site
    assert (dimension.is_a(), dimension.ObjectType) == ("IfcAnnotation", "DIMENSION")
    assert ifcopenshell.util.element.get_container(dimension).Name == "Building"
    psets = ifcopenshell.util.element.get_psets(wall)
    assert psets["SE-ACME-42_Areas"]["BTA"] == pytest.approx(12.5)
    assert psets["Qto_WallBaseQuantities"]["Length"] == pytest.approx(10), "measured on the geometry"
    assert psets["Pset_WallCommon"].keys() >= {"AcousticRating"} and "FireRating" not in psets["Pset_WallCommon"]
    assert list(psets["SE-ACME-42_Access"]["KeyGroups"]) == ["A", "B"], "an IfcPropertyListValue"
    material = ifcopenshell.util.element.get_material(wall)
    assert ifcopenshell.util.element.get_psets(material)["Pset_MaterialCommon"]["MassDensity"] == pytest.approx(2400)
    (space,) = [s for s in model.by_type("IfcSpace") if s.Name == "Hall"]
    assert ifcopenshell.util.element.get_aggregate(space).Name == "Level 1"
    assert (wall.Tag, wall.Description) == ("W-01", None)
    guid = run(model, [{"tool": "set_entity_attributes", "id": wall.GlobalId, "attributes": {"GlobalId": "x" * 22}}],
               proposer="anna")  # fmt: skip
    assert guid["failed"] is not None and model.by_guid(wall.GlobalId) == wall, "the GlobalId is never set"


def test_the_core_s_parts_groups_and_ports_of_catalogue_1_45_0_apply_on_the_server() -> None:
    """Catalogue 1.45.0 (ifc-model-ops 1.53.1): an insulation layer and a bolt as parts of a wall of the model (a part
    of a step's wall the server, as the app, refuses), a slab as a part of it, a plate made an assembly that a member
    joins, a group of the wall, and two pipes' ports connected, each as the server's checks take a client's
    operation."""
    model = new_model()
    first = run(model, [STOREYS, WALL], proposer="anna")
    assert first["failed"] is None, first
    wall = made(model, first, "new-1")
    (storey,) = [s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 1"]
    pipes = []
    for n in (1, 2):
        pipe = ifcopenshell.api.root.create_entity(model, ifc_class="IfcPipeSegment", name=f"Pipe {n}")
        ifcopenshell.api.geometry.edit_object_placement(model, product=pipe)
        ifcopenshell.api.spatial.assign_container(model, products=[pipe], relating_structure=storey)
        pipes.append(pipe.GlobalId)
    shape = {"profile": "rectangle", "x": 4, "y": 0.1, "radius": None, "outline": None, "depth": 2.7, "along": "z"}
    bolt = {"profile": "circle", "x": None, "y": None, "radius": 0.008, "outline": None, "depth": 0.2, "along": "x"}
    ops = [
        {"tool": "create_element", "storey": None, "ifc_class": "IfcBuildingElementPart", "predefined_type": "INSULATION",
         "name": "Insulation", "at": [2, 0.1], "z": 0, "rotation": 0, "shape": shape, "part_of": wall.GlobalId},
        {"tool": "create_element", "storey": None, "ifc_class": "IfcMechanicalFastener", "predefined_type": "BOLT",
         "name": "M16 bolt", "at": [0, 0], "z": 2.4, "rotation": 90, "shape": bolt, "part_of": wall.GlobalId},
        {"tool": "create_slab", "storey": None, "outline": [[0, 0], [4, 0], [4, 1], [0, 1]], "thickness": 0.2,
         "name": "Ledge", "part_of": wall.GlobalId},
        {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPlate", "predefined_type": "SHEET",
         "name": "Sheet", "at": [2, 2], "z": 0, "rotation": 0, "shape": {**shape, "y": 0.02}},
        {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcMember", "predefined_type": "STUD",
         "name": "Stud", "at": [2, 3], "z": 0, "rotation": 0, "shape": {**shape, "x": 0.045, "y": 0.095}},
        {"tool": "create_assembly", "ids": ["new-4"], "name": "Panel"},
        {"tool": "add_to_assembly", "whole": "new-6", "ids": ["new-5"]},
        {"tool": "create_group", "name": "Walls to check", "ids": [wall.GlobalId]},
        {"tool": "create_port", "element": pipes[0], "name": "Out", "flow_direction": "SOURCE",
         "predefined_type": "PIPE", "system_type": "HEATING"},
        {"tool": "create_port", "element": pipes[1], "name": "In", "flow_direction": "SINK",
         "predefined_type": "PIPE", "system_type": "HEATING"},
        {"tool": "connect_ports", "port": "new-8", "other": "new-9"},
    ]  # fmt: skip
    assert ops_problem(ops) is None, "the server takes each as a client sends it"
    answer = run(model, ops, proposer="anna")
    assert answer["failed"] is None, answer
    layer, fastener, slab, plate, member, panel, group, out, into = (
        made(model, answer, f"new-{n}") for n in range(1, 10)
    )
    assert (layer.is_a(), fastener.is_a(), plate.is_a()) == ("IfcBuildingElementPart", "IfcMechanicalFastener",
                                                            "IfcPlate")  # fmt: skip
    assert {ifcopenshell.util.element.get_aggregate(e) for e in (layer, fastener, slab)} == {wall}
    assert ifcopenshell.util.element.get_container(layer, should_get_direct=True) is None, (
        "a part stands in the storey through its whole"
    )
    assert panel.is_a("IfcElementAssembly")
    assert set(ifcopenshell.util.element.get_parts(panel)) == {plate, member}
    assert group.is_a() == "IfcGroup" and list(group.IsGroupedBy[0].RelatedObjects) == [wall]
    (connection,) = model.by_type("IfcRelConnectsPorts")
    assert (connection.RelatingPort, connection.RelatedPort) == (out, into), "the flow runs from the source"


def test_the_core_s_georeference_of_catalogue_1_46_0_applies_on_the_server() -> None:
    """Catalogue 1.46.0 (ifc-model-ops 1.54.0): normalize_georeference gives a model without a map conversion one
    from the map coordinates of its origin, and a later call on the model takes no fields; a model without one and
    without crs is refused."""
    model = new_model()
    assert run(model, [STOREYS, WALL], proposer="anna")["failed"] is None
    bare = [{"tool": "normalize_georeference"}]
    assert ops_problem(bare) is None
    assert run(model, bare, proposer="anna")["failed"] is not None, "no conversion and no crs"
    given = [{"tool": "normalize_georeference", "crs": "EPSG:3006", "eastings": 674000, "northings": 6580000,
              "height": 12, "rotation": 0}]  # fmt: skip
    assert ops_problem(given) is None, "the server takes it as a client sends it"
    answer = run(model, given, proposer="anna")
    assert answer["failed"] is None, answer
    (conversion,) = model.by_type("IfcMapConversion")
    assert (conversion.Eastings, conversion.Northings, conversion.OrthogonalHeight) == (674000, 6580000, 12)
    assert conversion.TargetCRS.Name == "EPSG:3006"
    assert run(model, bare, proposer="anna")["failed"] is None, "a model with a conversion takes no fields"


def test_the_core_s_repairs_of_catalogue_1_48_0_apply_on_the_server() -> None:
    """Catalogue 1.48.0 (ifc-model-ops 1.57.0): two storeys merged, an element moved to another storey, a joint taken
    apart, and new GlobalIds, of which the server's answer says which object had which, since issues, statuses and a
    team's part of the model go by the old ones."""
    model = new_model()
    second = {**WALL, "start": [10, 0], "end": [10, 8]}
    made_first = run(model, [STOREYS, WALL, second], proposer="anna")
    assert made_first["failed"] is None and made_first["renamed"] == [], made_first
    walls = [made(model, made_first, ref) for ref in ("new-1", "new-2")]
    old = [wall.GlobalId for wall in walls]
    (upper,) = [s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 2"]
    ops = [
        {"tool": "join_walls", "ids": old, "join": "none"},
        {"tool": "renew_guids", "ids": [old[0]], "confirm": True},
        {"tool": "merge_storeys", "ids": [upper.GlobalId], "into": "Level 1", "confirm": True},
    ]
    assert ops_problem(ops) is None, "the server takes each as a client sends it"
    answer = run(model, ops, proposer="anna")
    assert answer["failed"] is None, answer
    renamed = {"step_id": walls[0].id(), "old": old[0], "new": walls[0].GlobalId}
    assert answer["renamed"] == [renamed] and walls[0].GlobalId != old[0]
    assert walls[1].GlobalId == old[1], "only the one that was named"
    assert [storey.Name for storey in model.by_type("IfcBuildingStorey")] == ["Level 1"]


def test_an_object_that_is_renamed_and_deleted_is_removed_under_the_guid_the_base_has() -> None:
    """The team whose part an object is in is found by the GlobalId the base has: a change set that gives the object
    another one first and then deletes it does not get around that team's approval."""
    for name in ("renew_guids", "adopt_guids"):
        model = new_model()
        first = run(model, [STOREYS, WALL], proposer="anna")
        wall = made(model, first, "new-1")
        old, step_id, other = wall.GlobalId, wall.id(), "2Hf9sLq0D3xRkT7uVbNcWe"
        pairs = {"pairs": [{"id": step_id, "global_id": other}]} if name == "adopt_guids" else {"ids": [old]}
        ops = [{"tool": name, "confirm": True, **pairs}, {"tool": "delete_elements", "ids": [step_id], "confirm": True}]
        assert ops_problem(ops) is None
        answer = run(model, ops, proposer="anna")
        assert answer["failed"] is None, answer
        assert old in answer["removed"] and not model.by_type("IfcWall"), name


def test_every_object_an_operation_changes_is_reached_so_that_its_team_is_asked() -> None:
    """The core names some of what an operation changes: where the origin moves, every product does, and a shape that a
    type owns is every occurrence's. What it does not name is in ``reached``."""
    model = new_model()
    second = {**WALL, "start": [0, 5], "end": [10, 5]}
    answer = run(model, [STOREYS, WALL, second], proposer="anna")
    walls = {made(model, answer, ref).GlobalId for ref in ("new-1", "new-2")}
    assert answer["reached"] == [], "the core names all that these change"
    moved = [{"tool": "rebase_coordinates", "point": [1000, 1000, 0], "crs": "EPSG:3006", "confirm": True}]
    assert ops_problem(moved) is None
    answer = run(model, moved, proposer="anna")
    assert answer["failed"] is None, answer
    assert walls <= {*answer["objects"], *answer["reached"]}

    model = new_model()
    answer = run(model, [STOREYS, WALL, second], proposer="anna")
    first, other = (made(model, answer, ref) for ref in ("new-1", "new-2"))
    kind = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcWallType", name="T")
    ifcopenshell.api.run("type.assign_type", model, related_objects=[first, other], relating_type=kind)
    named = {first.GlobalId}
    assert _reached(model, [{"tool": "rebuild_as_extrusion"}], named) == {first.GlobalId, other.GlobalId}
    assert _reached(model, [{"tool": "edit_element"}], named) == named, "no other shares its solid"


def test_a_storey_that_holds_something_goes_only_with_a_word_on_its_contents() -> None:
    """Catalogue 1.47.0 (ifc-model-ops 1.56.0): deleting a storey with a wall in it is refused without contents, takes
    the wall with it with ``delete``, and puts it in another storey with ``move``."""
    for contents, walls in (("delete", 0), ("move", 1)):
        model = new_model()
        assert run(model, [STOREYS, WALL], proposer="anna")["failed"] is None
        (storey,) = [s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 1"]
        gone = {"tool": "delete_elements", "ids": [storey.GlobalId], "confirm": True}
        assert run(model, [gone], proposer="anna")["failed"] is not None, "the wall would be left without a container"
        chosen = [{**gone, "contents": contents, **({"container": "Level 2"} if contents == "move" else {})}]
        assert ops_problem(chosen) is None, "the server takes it as a client sends it"
        answer = run(model, chosen, proposer="anna")
        assert answer["failed"] is None, answer
        assert [s.Name for s in model.by_type("IfcBuildingStorey")] == ["Level 2"]
        assert len(model.by_type("IfcWall")) == walls
    (wall,) = model.by_type("IfcWall")
    assert ifcopenshell.util.element.get_container(wall).Name == "Level 2"


def test_a_material_takes_a_class_and_loses_it_on_the_server() -> None:
    """Catalogue 1.4.0: set_classification and remove_classification name the model's materials beside or instead of
    ids; the class goes on the material through an IfcExternalReferenceRelationship and comes off again, and a
    material the model lacks fails the step."""
    model = new_model()
    answer = run(
        model,
        [
            STOREYS,
            WALL,
            {"tool": "assign", "ids": ["new-1"], "storey": None, "material": "Concrete"},
            {"tool": "set_classification", "materials": ["Concrete"], "system": "Example system", "name": "Concrete",
             "code": "M.21", "uri": None},
        ],
        proposer="anna",
    )  # fmt: skip
    assert answer["failed"] is None, answer
    (relation,) = model.by_type("IfcExternalReferenceRelationship")
    assert relation.RelatingReference.Identification == "M.21"
    assert [m.Name for m in relation.RelatedResourceObjects] == ["Concrete"]
    taken = run(
        model,
        [{"tool": "remove_classification", "materials": ["Concrete"], "system": "Example system", "code": "M.21",
          "name": None}],
        proposer="anna",
    )  # fmt: skip
    assert taken["failed"] is None, taken
    assert not model.by_type("IfcExternalReferenceRelationship"), "an empty relationship goes"
    lacking = run(
        model,
        [{"tool": "set_classification", "materials": ["Steel"], "system": "Example system", "name": "Steel",
          "code": "M.22", "uri": None}],
        proposer="anna",
    )  # fmt: skip
    assert lacking["failed"] is not None, "a material the model lacks is refused"


def test_a_document_reference_is_set_reused_and_taken_off_on_the_server() -> None:
    """Catalogue 1.5.0: set_document refers elements to a document outside the model through an IfcDocumentReference
    and an IfcRelAssociatesDocument; the same identification is the same reference, changed in place, and with
    remove the reference comes off, and goes once it is on nothing."""
    model = new_model()
    plan = {"tool": "set_document", "ids": ["new-1"], "name": "Detailed plan", "identification": "P2024/1",
            "location": "https://example.org/plans/P2024-1", "description": None}  # fmt: skip
    answer = run(model, [STOREYS, WALL, plan], proposer="anna")
    assert answer["failed"] is None, answer
    wall = model.by_guid(answer["created"]["new-1"])
    (reference,) = model.by_type("IfcDocumentReference")
    assert (reference.Identification, reference.Location) == ("P2024/1", "https://example.org/plans/P2024-1")
    (relation,) = model.by_type("IfcRelAssociatesDocument")
    assert relation.RelatedObjects == (wall,) and relation.RelatingDocument == reference
    renamed = {**plan, "ids": [wall.GlobalId], "name": "Detailed plan, adopted", "description": "Adopted 2025"}
    assert run(model, [renamed], proposer="anna")["failed"] is None
    (reference,) = model.by_type("IfcDocumentReference")
    assert (reference.Name, reference.Description) == ("Detailed plan, adopted", "Adopted 2025"), "changed in place"
    taken = run(model, [{**renamed, "remove": True}], proposer="anna")
    assert taken["failed"] is None, taken
    assert not model.by_type("IfcDocumentReference") and not model.by_type("IfcRelAssociatesDocument")


@pytest.mark.parametrize(("schema", "address"), [("IFC4", "Location"), ("IFC4X3", "Specification"), ("IFC2X3", None)])
def test_a_classification_carries_its_systems_facts_and_reuses_only_the_same_class(
    schema: str, address: str | None
) -> None:
    """set_classification's edition, source and dictionary_uri go on the system's IfcClassification, the address as
    Location in IFC4 and Specification in IFC4X3; the same class of the same system is one reference with one
    relationship, a system of the same name with another edition is another, and IFC2X3 gets empty labels for the
    Source and Edition it requires."""
    model = new_model(schema)
    uri = "https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0"
    cci = {"tool": "set_classification", "system": "CCI Construction", "name": "Wall", "code": "QQA",
           "edition": "1.0", "source": "Molio", "dictionary_uri": uri}  # fmt: skip
    own = {"tool": "set_classification", "ids": ["new-1"], "system": "Own", "name": "Wall"}
    answer = run(
        model,
        [STOREYS, WALL, WALL, {**cci, "ids": ["new-1"]}, {**cci, "ids": ["new-2"]},
         {**cci, "ids": ["new-2"], "edition": "2.0"}, own],
        proposer="anna",
    )  # fmt: skip
    assert answer["failed"] is None, answer
    systems = {(c.Name, c.Edition): c for c in model.by_type("IfcClassification")}
    first, second = systems["CCI Construction", "1.0"], systems["CCI Construction", "2.0"]
    assert first.Source == second.Source == "Molio" and len(systems) == 3
    assert address is None or getattr(first, address) == uri
    blank = "" if schema == "IFC2X3" else None
    assert (systems["Own", blank].Source, systems["Own", blank].Edition) == (blank, blank)
    code = "ItemReference" if schema == "IFC2X3" else "Identification"
    refs = {
        (r.ReferencedSource.Name, r.ReferencedSource.Edition): r for r in model.by_type("IfcClassificationReference")
    }
    assert len(refs) == 3 and getattr(refs["CCI Construction", "1.0"], code) == "QQA"
    related = {
        r.RelatingClassification.id(): [o.GlobalId for o in r.RelatedObjects]
        for r in model.by_type("IfcRelAssociatesClassification")
    }
    walls = [answer["created"][ref] for ref in ("new-1", "new-2")]
    assert related[refs["CCI Construction", "1.0"].id()] == walls, "one relationship for both walls"
    assert related[refs["CCI Construction", "2.0"].id()] == walls[1:]
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3", "IFC2X3"])
def test_a_wall_is_solid_or_with_partition_partitioning(schema: str) -> None:
    """STANDARD is deprecated (bSI rule IFC102): a wall is SOLIDWALL, and PARTITIONING with partition true only;
    IFC2X3's walls have no PredefinedType."""
    model = new_model(schema)
    answer = run(model, [STOREYS, WALL, {**WALL, "partition": True}, {**WALL, "partition": "yes"}], proposer="anna")
    assert answer["failed"] is None, answer
    walls = [model.by_guid(answer["created"][ref]) for ref in ("new-1", "new-2", "new-3")]
    kinds = [getattr(wall, "PredefinedType", None) for wall in walls]
    assert kinds == ([None] * 3 if schema == "IFC2X3" else ["SOLIDWALL", "PARTITIONING", "SOLIDWALL"])


def test_a_deprecated_or_unknown_value_and_a_class_the_schema_lacks_are_refused() -> None:
    """B-57.2, the right IFC class: every class and enumeration value the copy sets is checked against the file's
    schema, and a value the release deprecates is never written (IFC102)."""
    model = new_model("IFC4X3")
    built = run(model, [STOREYS, WALL], proposer="anna")
    wall = model.by_guid(built["created"]["new-1"])
    changeset = ServerChangeSet(model, "anna")
    with pytest.raises(
        DataspatiumError, match=r"^STANDARD is deprecated for IfcWall in IFC4X3_ADD2 \(bSI rule IFC102\)"
    ):
        changeset.predefined(wall, "STANDARD")
    with pytest.raises(DataspatiumError, match=r"^INTERNAL is deprecated for IfcSpace"):
        changeset.predefined(model.create_entity("IfcSpace"), "INTERNAL")
    with pytest.raises(DataspatiumError, match=r"^BOGUS is not a PredefinedType of IfcWall in IFC4X3_ADD2; it takes "):
        changeset.predefined(wall, "BOGUS")
    with pytest.raises(DataspatiumError, match=r"^IfcWall USERDEFINED needs ObjectType"):
        changeset.predefined(wall, "USERDEFINED")
    assert wall.PredefinedType == "SOLIDWALL", "as it was"
    with pytest.raises(DataspatiumError, match=r"^IfcElement is abstract in IFC4X3_ADD2; use one of "):
        changeset.root("IfcElement", "Element")
    with pytest.raises(DataspatiumError, match=r"^IfcBuildingElement is not an entity of IFC4X3_ADD2; near: "):
        changeset.root("IfcBuildingElement", "Element")
    older = ServerChangeSet(new_model("IFC4"), "anna")
    with pytest.raises(DataspatiumError, match=r"^STANDARD is deprecated for IfcWall in IFC4 "):
        older.predefined(older.m.create_entity("IfcWall"), "STANDARD")
    open_outline = {"tool": "create_slab", "outline": [[0, 0], [1, 0], [0, 0]]}
    refused = run(model, [open_outline], proposer="anna")
    assert refused["failed"]["error"] == "an outline needs at least three different corners"


def test_a_move_and_a_deletion_that_takes_the_door_along() -> None:
    model = new_model()
    built = run(model, [STOREYS, WALL, DOOR], proposer="anna")
    wall_guid, door_guid = built["created"]["new-1"], built["created"]["new-2"]
    wall = model.by_guid(wall_guid)
    moved = run(model, [{"tool": "transform_elements", "ids": [wall.id()], "dx": 1, "dy": 2, "dz": 0.5}], proposer="a")
    assert moved["failed"] is None and moved["created"] == {}
    assert {wall_guid, door_guid} <= {*moved["objects"]}, "the door goes with its wall (ifc-model-ops 1.73.0)"
    assert placed_at(wall) == pytest.approx([1, 2, 0.5])

    refused = run(model, [{"tool": "delete_elements", "ids": [wall.id()]}], proposer="anna")
    assert refused["failed"] == {
        "op": 0,
        "tool": "delete_elements",
        "error": "deleting needs confirm: true, which the person gives",
    }
    assert refused["applied"] == 0 and model.by_guid(wall_guid)
    deleted = run(model, [{"tool": "delete_elements", "ids": [wall.id()], "confirm": True}], proposer="anna")
    assert deleted["failed"] is None and deleted["removed"] == sorted([wall_guid, door_guid])
    assert not model.by_type("IfcWall") and not model.by_type("IfcDoor"), "the door in its opening goes too"


def test_the_site_gets_its_place_on_earth_and_the_map_conversion_its_epsg_code() -> None:
    model = new_model()
    site_op = {
        "tool": "set_site",
        "latitude": 59.329444,
        "longitude": -18.068611,
        "elevation": 28,
        "crs": "EPSG:3006",
        "eastings": 674032.5,
        "northings": 6580821.25,
        "rotation": 90,
        "site_name": "Riddarholmen",
    }
    answer = run(model, [site_op], proposer="anna")
    assert answer["failed"] is None and answer["notes"] == []
    (site,) = model.by_type("IfcSite")
    assert site.Name == "Riddarholmen" and site.RefElevation == pytest.approx(28)
    assert tuple(site.RefLatitude) == (59, 19, 45, 998400) and tuple(site.RefLongitude) == (-18, -4, -6, -999600)
    (crs,) = model.by_type("IfcProjectedCRS")
    assert (crs.Name, crs.GeodeticDatum, crs.MapProjection, crs.MapZone) == (
        "EPSG:3006",
        "SWEREF99",
        "Transverse Mercator",
        "TM",
    )
    (conversion,) = model.by_type("IfcMapConversion")
    assert (conversion.Eastings, conversion.Northings, conversion.OrthogonalHeight) == pytest.approx(
        (674032.5, 6580821.25, 28)
    )
    assert (conversion.XAxisAbscissa, conversion.XAxisOrdinate) == pytest.approx((0, 1), abs=1e-12)
    run(model, [{**site_op, "eastings": 1, "northings": 2}], proposer="anna")
    assert len(model.by_type("IfcMapConversion")) == 1 and model.by_type("IfcMapConversion")[0].Eastings == 1, (
        "made once, then updated"
    )

    old = new_model("IFC2X3")
    noted = run(old, [site_op], proposer="anna")
    assert noted["failed"] is None and old.by_type("IfcSite")[0].Name == "Riddarholmen"
    assert noted["notes"] == [], "since catalogue 1.47.0 the conversion is written in IFC2X3 too, as property sets"
    kept = ifcopenshell.util.element.get_psets(old.by_type("IfcProject")[0])
    assert kept["ePSet_MapConversion"]["Eastings"] == pytest.approx(674032.5)
    assert kept["ePSet_ProjectedCRS"]["Name"] == "EPSG:3006"
    refused = run(model, [{**site_op, "crs": "SWEREF 99 TM"}], proposer="anna")
    assert refused["failed"]["error"] == "crs must be an EPSG code such as EPSG:3006"


def test_lengths_are_metres_in_a_file_of_millimetres() -> None:
    model = new_model(prefix="MILLI")
    answer = run(
        model,
        [
            STOREYS,
            WALL,
            {"tool": "transform_elements", "ids": ["new-1"], "dx": 1, "dy": 0, "dz": 0},
            {"tool": "set_site", "latitude": 60, "longitude": 10, "elevation": 20, "crs": "EPSG:25832",
             "eastings": 600000, "northings": 6650000},
        ],
        proposer="anna",
    )  # fmt: skip
    assert answer["failed"] is None, answer
    wall = model.by_guid(answer["created"]["new-1"])
    box = extrusion(wall)
    assert (box.SweptArea.XDim, box.SweptArea.YDim, box.Depth) == pytest.approx((10_000, 200, 3_000))
    assert placed_at(wall) == pytest.approx([1_000, 0, 0])
    level_2 = next(storey for storey in model.by_type("IfcBuildingStorey") if storey.Name == "Level 2")
    assert level_2.Elevation == pytest.approx(3_500)
    assert model.by_type("IfcSite")[0].RefElevation == pytest.approx(20_000)
    (conversion,) = model.by_type("IfcMapConversion")
    assert (conversion.Eastings, conversion.OrthogonalHeight, conversion.Scale) == pytest.approx(
        (600_000, 20, 0.001)
    ), "in the map's metres, with the file's unit as the Scale (bSI rule GRF005)"
    (crs,) = model.by_type("IfcProjectedCRS")
    assert crs.MapZone == "UTM 32N" and (crs.MapUnit.Name, crs.MapUnit.Prefix) == ("METRE", None)
    assert model.by_type("IfcBuilding")[0].ElevationOfRefHeight == pytest.approx(20_000), "the building's height"


def test_the_existing_millimetre_model_gets_a_wall_and_a_window_in_its_wall() -> None:
    model = ifcopenshell.open(str(FIXTURE))
    answer = run(
        model,
        [
            {"tool": "create_wall", "start": [0, 0], "end": [4, 0]},
            {"tool": "create_opening", "wall_id": 242, "offset": 1, "width": 1.2, "height": 1.2, "sill": 0.9,
             "fill": "window"},
            {"tool": "set_properties", "ids": [373], "pset": "Pset_WallCommon", "properties": {"FireRating": "EI60"}},
        ],
        proposer="anna",
    )  # fmt: skip
    assert answer["failed"] is None and list(answer["created"]) == ["new-1", "new-2"]
    new_wall = model.by_guid(answer["created"]["new-1"])
    assert ifcopenshell.util.element.get_container(new_wall).Name == "1. etasje", "the file's only storey"
    assert extrusion(new_wall).SweptArea.XDim == pytest.approx(4_000) and extrusion(new_wall).Depth == pytest.approx(
        3_000
    )
    window = model.by_guid(answer["created"]["new-2"])
    assert window.is_a("IfcWindow") and window.OverallWidth == pytest.approx(1_200)
    assert "1Xezbq735AdBO_4DerG66G" in answer["objects"], "the wall that got the opening is touched"
    assert "3eT96F_cnDsOufCEsotwtp" in answer["objects"], "and the wall that got the property"


FOUR_WALLS = [
    {"tool": "create_wall", "storey": "Level 1", "start": start, "end": end, "thickness": 0.2, "height": 3}
    for start, end in (([0, 0], [10, 0]), ([10, 0], [10, 6]), ([10, 6], [0, 6]), ([0, 6], [0, 0]))
]


def roof_slabs(roof: Any) -> list[Any]:
    return [part for rel in roof.IsDecomposedBy for part in rel.RelatedObjects]


def boundaries(space: Any) -> dict[str, tuple[str, str]]:
    """What bounds a space, by GlobalId: whether inside or outside, and that it is physical."""
    return {
        rel.RelatedBuildingElement.GlobalId: (rel.InternalOrExternalBoundary, rel.PhysicalOrVirtualBoundary)
        for rel in space.BoundedBy
    }


def quantities(space: Any) -> dict[str, float]:
    return ifcopenshell.util.element.get_psets(space, qtos_only=True)["Qto_SpaceBaseQuantities"]


@pytest.mark.parametrize(
    ("schema", "prefix", "per_metre"), [("IFC4", None, 1), ("IFC2X3", "MILLI", 1000), ("IFC4X3", None, 1)]
)
def test_create_spaces_makes_a_closed_room_with_a_door_a_space_bounded_by_its_walls_and_the_door(
    schema: str, prefix: str | None, per_metre: int
) -> None:
    """F37 a, the rooms become IfcSpace through a proposal: a listed room, found by a point inside it, is an IfcSpace in
    its storey with the next ref, the room's outline extruded up to the next storey, its quantities, and a physical
    boundary to each of the four walls along its edge and to the door in one of them, external as the walls are. It is
    INTERNAL, except in IFC4X3, which deprecates that (bSI rule IFC102): there it is SPACE, with IsExternal false."""
    model = new_model(schema, prefix)
    kitchen = {"at": [5, 3], "name": "Kitchen", "long_name": "Kök"}
    spaces = {"tool": "create_spaces", "storey": "Level 1", "rooms": [kitchen], "height": None}
    answer = run(model, [STOREYS, *FOUR_WALLS, DOOR, spaces], proposer="anna")
    assert answer["failed"] is None, answer
    assert list(answer["created"]) == ["new-1", "new-2", "new-3", "new-4", "new-5", "new-6"], "walls, door, room"
    space = model.by_guid(answer["created"]["new-6"])
    assert (space.is_a(), space.Name, space.LongName) == ("IfcSpace", "Kitchen", "Kök")
    kind = space.InteriorOrExteriorSpace if schema == "IFC2X3" else space.PredefinedType
    assert kind == ("SPACE" if schema == "IFC4X3" else "INTERNAL")
    psets = ifcopenshell.util.element.get_psets(space)
    if schema == "IFC4X3":
        assert psets["Pset_SpaceCommon"]["IsExternal"] is False, "inside, as IFC4X3 says it"
    else:
        assert "Pset_SpaceCommon" not in psets
    points = extrusion(space).SweptArea.OuterCurve.Points
    assert len(points) == 5 and points[-1].id() == points[0].id(), "closed on its first point (bSI rule GEM111)"
    (aggregate,) = space.Decomposes
    assert aggregate.RelatingObject.Name == "Level 1" and space.GlobalId in answer["objects"]
    walls = [answer["created"][ref] for ref in ("new-1", "new-2", "new-3", "new-4")]
    assert boundaries(space) == {guid: ("EXTERNAL", "PHYSICAL") for guid in [*walls, answer["created"]["new-5"]]}
    assert extrusion(space).Depth == pytest.approx(3.5 * per_metre), "up to the next storey"
    found = quantities(space)
    assert found["GrossFloorArea"] == pytest.approx(9.8 * 5.8), "drawn to the walls' inner faces (core 1.34.0, B-145)"
    assert found["GrossPerimeter"] == pytest.approx(31.2 * per_metre)
    assert found["NetFloorArea"] == pytest.approx(9.8 * 5.8), "inside the walls' faces"
    assert found["Height"] == pytest.approx(3.5 * per_metre)
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


def test_a_window_made_later_bounds_the_space_its_wall_bounds_and_every_room_gets_a_space() -> None:
    """rooms null makes every room the walls enclose, named by default_name, without refs; a window cut afterwards in
    a wall that bounds a space bounds it too, as create_spaces would have made it."""
    model = new_model()
    every = {"tool": "create_spaces", "storey": None, "rooms": None, "default_name": "Rum {n}"}
    built = run(model, [STOREYS, *FOUR_WALLS, every], proposer="anna")
    assert built["failed"] is None and list(built["created"]) == ["new-1", "new-2", "new-3", "new-4"], "no ref"
    (space,) = model.by_type("IfcSpace")
    assert space.Name == "Rum 1" and len(boundaries(space)) == 4
    window = {"tool": "create_opening", "wall_id": built["created"]["new-2"], "offset": 2, "width": 1.2,
              "height": 1.2, "sill": 0.9, "fill": "window"}  # fmt: skip
    answer = run(model, [window], proposer="anna")
    assert answer["failed"] is None
    assert boundaries(space)[answer["created"]["new-1"]] == ("EXTERNAL", "PHYSICAL"), "the new window joins them"
    again = run(model, [every], proposer="anna")
    assert again["failed"]["error"] == "every room the walls enclose has a space already"
    listed = {"tool": "create_spaces", "storey": "Level 1", "rooms": [{"index": 1, "name": "Hall"}]}
    taken = run(model, [listed], proposer="anna")
    assert taken["failed"]["error"] == "room 1 on storey 'Level 1' lies in the space 'Rum 1' already"
    nowhere = run(model, [{**listed, "storey": "Level 2"}], proposer="anna")
    assert nowhere["failed"]["error"].startswith("the walls enclose no room on storey 'Level 2'")


def test_a_gable_roof_on_a_storey_is_an_ifcroof_of_two_roof_slabs() -> None:
    """create_roof over the storey's walls: an IfcRoof in the storey on the walls' tops, the only one with a ref, which
    aggregates one roof slab per face."""
    model = new_model()
    gable = {"tool": "create_roof", "storey": "Level 1", "shape": "gable", "pitch": 30, "overhang": 0.5}
    answer = run(model, [STOREYS, *FOUR_WALLS, gable], proposer="anna")
    assert answer["failed"] is None and answer["notes"] == [], answer
    assert list(answer["created"]) == ["new-1", "new-2", "new-3", "new-4", "new-5"], "the four walls and the roof"
    roof = model.by_guid(answer["created"]["new-5"])
    assert roof.is_a("IfcRoof") and roof.PredefinedType == "GABLE_ROOF"
    assert ifcopenshell.util.element.get_container(roof).Name == "Level 1"
    assert placed_at(roof) == pytest.approx([-0.1, -0.1, 3]), "the walls' outer corner, on their tops"
    slabs = roof_slabs(roof)
    assert len(slabs) == 2 and all(slab.is_a("IfcSlab") and slab.PredefinedType == "ROOF" for slab in slabs)
    assert {slab.GlobalId for slab in slabs} <= set(answer["objects"]) and len(model.by_type("IfcSlab")) == 2
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


def test_a_hip_a_flat_and_a_shed_roof_and_what_a_roof_needs() -> None:
    model = new_model()
    built = run(model, [STOREYS, *FOUR_WALLS], proposer="anna")
    assert built["failed"] is None
    outline = [[0, 0], [10, 0], [10, 6], [0, 6]]
    for shape, faces, kind in (("hip", 4, "HIP_ROOF"), ("flat", 1, "FLAT_ROOF"), ("shed", 1, "SHED_ROOF")):
        answer = run(model, [{"tool": "create_roof", "shape": shape, "outline": outline, "base": 3}], proposer="anna")
        assert answer["failed"] is None, (shape, answer)
        roof = model.by_guid(answer["created"]["new-1"])
        assert roof.PredefinedType == kind and len(roof_slabs(roof)) == faces, shape
        assert ifcopenshell.util.element.get_container(roof).Name == "Level 2", "the top storey when none is named"
    bent = run(
        model,
        [{"tool": "create_roof", "shape": "flat", "outline": [[0, 0], [8, 0], [8, 3], [4, 6], [0, 6]], "base": 3}],
        proposer="anna",
    )
    assert bent["failed"] is None and not bent["notes"], "a flat roof on its own outline (core 1.38.0)"
    dome = run(model, [{"tool": "create_roof", "shape": "dome"}], proposer="anna")
    assert dome["failed"]["error"] == "shape must be gable, hip, shed, flat, gambrel or mansard"
    bare = run(model, [{"tool": "create_roof", "storey": "Level 2", "shape": "gable"}], proposer="anna")
    assert bare["failed"]["error"] == "give an outline: storey 'Level 2' has no walls whose shape the app can read"


def test_an_element_is_named_by_its_globalid_its_step_id_or_its_ref() -> None:
    """F34 a: an operation names an element by its GlobalId, by its STEP id where no GlobalId reaches it, and what the
    change set created by its ref; the server's copy takes all three, as the app's does."""
    model = ifcopenshell.open(str(FIXTURE))
    door = {"tool": "create_opening", "wall_id": "1Xezbq735AdBO_4DerG66G", "offset": 1, "width": 0.9, "fill": "door"}
    tagged = {"tool": "set_properties", "pset": "SE-DR-1_Test", "properties": {"Tagged": True}}
    answer = run(model, [door, {**tagged, "ids": ["3eT96F_cnDsOufCEsotwtp", 459, "new-1"]}], proposer="anna")
    assert answer["failed"] is None, answer
    (opening,) = model.by_type("IfcOpeningElement")
    assert [rel.RelatingBuildingElement.GlobalId for rel in opening.VoidsElements] == ["1Xezbq735AdBO_4DerG66G"], (
        "the wall named by its GlobalId gets the opening"
    )
    for element in (
        model.by_guid("3eT96F_cnDsOufCEsotwtp"),
        model.by_id(459),
        model.by_guid(answer["created"]["new-1"]),
    ):
        assert ifcopenshell.util.element.get_psets(element)["SE-DR-1_Test"]["Tagged"] is True
    by_text = run(model, [{**tagged, "ids": ["373"]}], proposer="anna")
    assert by_text["failed"] is None and by_text["objects"] == ["3eT96F_cnDsOufCEsotwtp"], "a STEP id as digits"
    unknown = run(model, [{"tool": "create_opening", "wall_id": "0NotInTheModel00000000"}], proposer="anna")
    assert unknown["failed"]["error"] == "no element with GlobalId '0NotInTheModel00000000'"
    digits = run(model, [{"tool": "create_opening", "wall_id": "0" * 22}], proposer="anna")
    assert digits["failed"]["error"] == f"no element with id '{'0' * 22}'", "22 digits are a STEP id, as in the app"


def test_an_operation_that_fails_stops_the_rest_and_says_which() -> None:
    model = ifcopenshell.open(str(FIXTURE))
    walls = len(model.by_type("IfcWall"))
    answer = run(
        model,
        [
            {"tool": "create_wall", "start": [0, 0], "end": [4, 0]},
            {"tool": "create_wall", "storey": "Level 9", "start": [0, 0], "end": [4, 0]},
            {"tool": "create_wall", "start": [0, 0], "end": [8, 0]},
        ],
        proposer="anna",
    )
    assert answer["failed"] == {
        "op": 1,
        "tool": "create_wall",
        "error": "no storey named 'Level 9'; the storeys are 1. etasje",
    }
    assert answer["applied"] == 1 and answer["count"] == 3 and list(answer["created"]) == ["new-1"]
    assert len(model.by_type("IfcWall")) == walls + 1, "the third is not applied"
    no_ref = run(model, [{"tool": "create_opening", "wall_id": "new-7"}], proposer="anna")
    assert no_ref["failed"]["error"] == "no element with id 'new-7'", "a ref of another change set names nothing"
    not_a_wall = run(model, [{"tool": "create_opening", "wall_id": 167}], proposer="anna")
    assert not_a_wall["failed"]["error"] == "wall_id must name a wall, not IfcBuildingStorey"


def test_the_owner_histories_name_this_server_and_no_person() -> None:
    """IFC2X3 needs an owner on every IfcRoot: what the operations make gets the core's own owner history, ADDED, with
    this server as the application and the core's neutral user, so that no person comes into the file (core 1.34.0;
    the journal names the proposer); the file's own history stays as it was, and the settings are given back."""
    before = (owner_settings.get_user, owner_settings.get_application)
    model = ifcopenshell.open(str(FIXTURE))
    first = model.by_type("IfcOwnerHistory")[0]
    kept = first.get_info(recursive=False)
    answer = run(model, [WALL | {"storey": None}, DOOR], proposer="anna")
    assert answer["failed"] is None
    assert (owner_settings.get_user, owner_settings.get_application) == before, "given back"
    (server,) = [found for found in model.by_type("IfcApplication") if found.ApplicationIdentifier == SERVER]
    assert (server.Version, server.ApplicationFullName, server.ApplicationDeveloper.Name) == (
        __version__,
        SERVER,
        SERVER,
    )
    wall = model.by_guid(answer["created"]["new-1"]).OwnerHistory
    assert (wall.OwningApplication, wall.ChangeAction) == (server, "ADDED")
    assert wall.OwningUser.ThePerson.Id == "user" and wall.OwningUser.ThePerson.FamilyName == "User", "the neutral user"
    (opening,) = model.by_type("IfcOpeningElement")
    assert opening.VoidsElements[0].OwnerHistory == wall, "a relationship the API made"
    assert not [person for person in model.by_type("IfcPerson") if person.Id == "anna"], "no person comes in"
    assert first.get_info(recursive=False) == kept, "the file's own is as it was"
    assert all(entity.OwnerHistory is not None for entity in model.by_type("IfcRoot")), "every IfcRoot has one"
    again = run(model, [WALL | {"storey": None}], proposer="anna")
    assert again["failed"] is None
    assert len([a for a in model.by_type("IfcApplication") if a.ApplicationIdentifier == SERVER]) == 1, "found again"
    assert len([p for p in model.by_type("IfcPerson") if p.Id == "user"]) == 1
    server.Version = "0.0.9"  # as an earlier release left it: this one is told apart by its version (UR1)
    assert run(model, [WALL | {"storey": None}], proposer="anna")["failed"] is None
    assert sorted((a.ApplicationIdentifier, a.Version) for a in model.by_type("IfcApplication") if a != first[1]) == [
        (SERVER, "0.0.9"),
        (f"{SERVER} {__version__}", __version__),
    ]

    plain = new_model()
    run(plain, [STOREYS, WALL], proposer="anna")
    assert not plain.by_type("IfcOwnerHistory") and not plain.by_type("IfcApplication"), "none, as in the app"


def test_a_compound_angle_carries_its_sign_in_every_part() -> None:
    """The site's angles as the app writes them, and the copy's units on the way: degrees to IFC's four parts."""
    from dataregium.ifcgraph.ops import _cs_angle, _cs_crs_facts

    assert _cs_angle(-0.5) == [0, -30, 0, 0] and _cs_angle(10.5) == [10, 30, 0, 0]
    assert _cs_crs_facts("EPSG:3011") == ("SWEREF99", "Transverse Mercator", "18 00")
    assert _cs_crs_facts("EPSG:4326") == (None, None, None)
    assert math.isclose(sum(part / 60**i for i, part in enumerate(_cs_angle(59.5)[:3])), 59.5)


# -- the operations and fields of Dataspatium's 437982f ------------------------------------------------------------


def layer(material: str, thickness: float, category: str | None = None, role: str | None = None) -> dict[str, Any]:
    return {"material": material, "thickness": thickness, "category": category, "role": role}


#: A 0.3 m outer wall from the outside in, a floor and a roof from the top down, as define_type takes them.
YV1 = {"tool": "define_type", "kind": "wall", "name": "YV1", "predefined_type": "SOLIDWALL",
       "layers": [layer("Puts", 0.02, None, "outer_finish"), layer("Lättbetong", 0.25, "block", "load_bearing"),
                  layer("Puts", 0.03, None, "inner_finish")]}  # fmt: skip
BJ1 = {"tool": "define_type", "kind": "slab", "name": "BJ1", "predefined_type": None,
       "layers": [layer("Parkett", 0.015, "wood"), layer("Betong", 0.2, "concrete", "load_bearing")]}  # fmt: skip
TAK1 = {"tool": "define_type", "kind": "roof", "name": "TAK1", "predefined_type": None,
        "layers": [layer("Takpannor", 0.05), layer("Takstol", 0.2, "wood", "load_bearing")]}  # fmt: skip
#: Four outer walls of type new-1, counter-clockwise so that their right side is the outside, and a partition.
TYPED_BOX = [
    {"tool": "create_wall", "storey": "Level 1", "start": start, "end": end, "thickness": 0.3, "height": 3,
     "name": name, "type": "new-1", "load_bearing": True, "status": "EXISTING"}
    for name, start, end in (("S", [0, 0], [8, 0]), ("E", [8, 0], [8, 6]), ("N", [8, 6], [0, 6]), ("W", [0, 6], [0, 0]))
]  # fmt: skip
PARTITION = {"tool": "create_wall", "storey": "Level 1", "start": [4, 0], "end": [4, 6], "thickness": 0.1,
             "height": 3, "name": "Mid", "partition": True, "load_bearing": False}  # fmt: skip
STOREYS_437982F = {
    "tool": "create_storeys_and_grid",
    "storeys": [
        {"name": "Level 1", "elevation": 0, "description": "Level 1 (Entrance)", "long_name": "Entrance level"},
        {"name": "Level 2", "elevation": 3.5},
    ],
    "grid": None,
}


def made(model: ifcopenshell.file, answer: dict[str, Any], ref: str) -> Any:
    return model.by_guid(answer["created"][ref])


def layers_of(element: Any) -> list[tuple[str, float, str | None, str | None]]:
    """A type's layers: material, thickness, the material's category and the layer's."""
    found = ifcopenshell.util.element.get_material(element)
    return [
        (x.Material.Name, round(float(x.LayerThickness), 6), x.Material.Category, x.Category)
        for x in found.MaterialLayers
    ]


@pytest.mark.parametrize(
    ("schema", "finish"), [("IFC4", ("Finish", "Finish")), ("IFC4X3", ("Outer finish", "Inner finish"))]
)
def test_layered_types_give_walls_slabs_and_roofs_their_layers_joins_and_quantities(
    schema: str, finish: tuple[str, str]
) -> None:
    """define_type makes a wall, slab and roof type with its material layers and a ref; a typed wall takes the type,
    its thickness from the layers and an IfcMaterialLayerSetUsage, the walls whose axes meet are joined, what the
    change set made gets its base quantities, and LoadBearing, Status and IsExternal land in the common sets."""
    model = new_model(schema)
    floor = {"tool": "create_slab", "storey": "Level 1", "outline": [[0, 0], [8, 0], [8, 6], [0, 6]],
             "thickness": 0.215, "type": "new-2", "load_bearing": True, "status": "NEW"}  # fmt: skip
    roof = {"tool": "create_roof", "storey": "Level 1", "shape": "gable", "pitch": 30, "thickness": 0.25,
            "type": "new-3", "status": "NEW"}  # fmt: skip
    answer = run(model, [STOREYS_437982F, YV1, BJ1, TAK1, *TYPED_BOX, PARTITION, floor, roof], proposer="anna")
    assert answer["failed"] is None and answer["notes"] == [], answer
    assert list(answer["created"]) == [f"new-{n}" for n in range(1, 11)], "types, walls, slab and roof, in order"
    wall_type, slab_type, roof_type = (made(model, answer, ref) for ref in ("new-1", "new-2", "new-3"))
    assert (wall_type.is_a(), wall_type.Name, wall_type.PredefinedType) == ("IfcWallType", "YV1", "SOLIDWALL")
    assert (slab_type.PredefinedType, roof_type.is_a(), roof_type.PredefinedType) == ("FLOOR", "IfcSlabType", "ROOF")
    assert layers_of(wall_type) == [
        ("Puts", 0.02, None, finish[0]),
        ("Lättbetong", 0.25, "block", "LoadBearing"),
        ("Puts", 0.03, None, finish[1]),
    ], "the material's category and the layer's role, as the schema spells it"
    south = made(model, answer, "new-4")
    usage = ifcopenshell.util.element.get_material(south, should_skip_usage=False)
    assert ifcopenshell.util.element.get_type(south) == wall_type and south.PredefinedType is None
    assert (usage.LayerSetDirection, usage.DirectionSense) == ("AXIS2", "POSITIVE")
    assert usage.OffsetFromReferenceLine == pytest.approx(-0.15), "centred on the axis, the first layer outside"
    assert extrusion(south).SweptArea.YDim == pytest.approx(0.3)
    joins = {
        (r.RelatingElement.Name, r.RelatingConnectionType, r.RelatedElement.Name, r.RelatedConnectionType)
        for r in model.by_type("IfcRelConnectsPathElements")
    }
    assert ("S", "ATEND", "E", "ATSTART") in joins and ("Mid", "ATSTART", "S", "ATPATH") in joins and len(joins) == 6
    quantities = ifcopenshell.util.element.get_psets(south, qtos_only=True)["Qto_WallBaseQuantities"]
    assert quantities["Width"] == pytest.approx(0.3) and quantities["Height"] == pytest.approx(3)
    common = ifcopenshell.util.element.get_psets(south)["Pset_WallCommon"]
    assert (common["LoadBearing"], common["Status"], common["IsExternal"]) == (True, ["EXISTING"], True)
    middle = ifcopenshell.util.element.get_psets(made(model, answer, "new-8"))["Pset_WallCommon"]
    assert (middle["LoadBearing"], middle["IsExternal"]) == (False, False), "inside, from the topology"
    slab = made(model, answer, "new-9")
    assert ifcopenshell.util.element.get_type(slab) == slab_type
    assert ifcopenshell.util.element.get_psets(slab)["Pset_SlabCommon"]["Status"] == ["NEW"]
    typed_roof_slabs = {ifcopenshell.util.element.get_type(s) for s in roof_slabs(made(model, answer, "new-10"))}
    assert typed_roof_slabs == {roof_type}
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


def element(ifc_class: str, **fields: Any) -> dict[str, Any]:
    """A create_element step on Level 1, standing at (2, 3)."""
    return {"tool": "create_element", "storey": "Level 1", "ifc_class": ifc_class, "at": [2, 3], "z": 0,
            "rotation": 0, **fields}  # fmt: skip


def shape(profile: str, **fields: Any) -> dict[str, Any]:
    return {"profile": profile, "x": None, "y": None, "radius": None, "outline": None, "depth": None, "along": "z",
            **fields}  # fmt: skip


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_door_window_column_and_covering_types_and_the_elements_that_take_them(schema: str) -> None:
    """define_type's kinds without layers: a door and a window type with IfcOpenShell's geometry as a mapped
    representation, whose fillings take their size from them; a column type with its material; a layered covering
    type. create_element makes a column, a beam, a covering over a slab, a straight stair with its flight and
    landing, a railing as a part of the stair, and furniture of a kind of its own."""
    model = new_model(schema)
    door_type = {"tool": "define_type", "kind": "door", "name": "D1", "layers": None, "material": "Oak",
                 "material_category": "wood", "operation": "SINGLE_SWING_RIGHT", "width": 1.0, "height": 2.1,
                 "lining_depth": 0.05}  # fmt: skip
    window_type = {"tool": "define_type", "kind": "window", "name": "F1", "layers": None,
                   "partitioning": "DOUBLE_PANEL_VERTICAL", "width": 1.2, "height": 1.4, "lining_depth": 0.1}  # fmt: skip
    column_type = {"tool": "define_type", "kind": "column", "name": "C1", "layers": None, "material": "Concrete",
                   "material_category": "concrete"}  # fmt: skip
    covering_type = {"tool": "define_type", "kind": "covering", "name": "K1", "predefined_type": "FLOORING",
                     "layers": [layer("Tiles", 0.01, "stone"), layer("Glue", 0.005)]}  # fmt: skip
    door = {"tool": "create_opening", "wall_id": "new-5", "offset": 1, "width": 1.0, "height": 2.1, "sill": 0,
            "fill": "door", "type": "new-1", "side": "right"}  # fmt: skip
    window = {"tool": "create_opening", "wall_id": "new-5", "offset": 5, "width": 1.2, "height": 1.4, "sill": 0.9,
              "fill": "window", "type": "new-2", "side": "left"}  # fmt: skip
    floor = {"tool": "create_slab", "storey": "Level 1", "outline": [[0, 0], [8, 0], [8, 6], [0, 6]],
             "thickness": 0.2}  # fmt: skip
    flight = {"risers": 16, "riser_height": 0.1875, "tread_length": 0.25, "width": 1.0, "thickness": 0.2,
              "landing": 1.0}  # fmt: skip
    elements = [
        element("IfcColumn", name="P1", type="new-3", shape=shape("rectangle", x=0.3, y=0.3, depth=3)),
        element("IfcBeam", name="B1", predefined_type="LINTEL", at=[0, 3], z=2.7,
                shape=shape("rectangle", x=0.2, y=0.3, depth=4, along="x")),
        element("IfcCovering", name="Tiles", type="new-4", at=None, host="new-8",
                shape=shape("polygon", outline=[[0, 0], [4, 0], [4, 6], [0, 6]], depth=0.015)),
        element("IfcStair", name="Stair", at=[5, 1], rotation=90, stair=flight),
        element("IfcRailing", storey=None, name="Rail", predefined_type="HANDRAIL", at=[5.5, 1], z=0.9, rotation=90,
                part_of="new-12", shape=shape("circle", radius=0.025, depth=3.75, along="x")),
        element("IfcFurniture", predefined_type="USERDEFINED", object_type="Table", at=[6, 4],
                shape=shape("circle", radius=0.5, depth=0.75)),
    ]  # fmt: skip
    ops = [STOREYS, door_type, window_type, column_type, covering_type, {**WALL, "end": [8, 0]}, door, window, floor]
    answer = run(model, [*ops, *elements], proposer="anna")
    assert answer["failed"] is None, answer
    assert list(answer["created"]) == [f"new-{n}" for n in range(1, 15)]
    d1, f1 = made(model, answer, "new-1"), made(model, answer, "new-2")
    assert (d1.is_a(), d1.OperationType, d1.PredefinedType) == ("IfcDoorType", "SINGLE_SWING_RIGHT", "DOOR")
    assert (f1.is_a(), f1.PartitioningType) == ("IfcWindowType", "DOUBLE_PANEL_VERTICAL")
    assert [m.MappedRepresentation.RepresentationIdentifier for m in d1.RepresentationMaps] == ["Body"]
    linings = [p.Name if p.is_a("IfcPropertySet") else p.is_a() for p in d1.HasPropertySets]
    assert linings == (
        ["Pset_DoorLiningProperties", "Pset_DoorPanelProperties"]
        if schema == "IFC4X3"
        else ["IfcDoorLiningProperties", "IfcDoorPanelProperties"]
    ), "IFC4.3 deprecates the definitions for their standard sets"
    oak = ifcopenshell.util.element.get_material(d1)
    assert (oak.Name, oak.Category) == ("Oak", "wood")
    filled_door, filled_window = made(model, answer, "new-6"), made(model, answer, "new-7")
    assert ifcopenshell.util.element.get_type(filled_door) == d1 and filled_door.OverallWidth == pytest.approx(1.0)
    assert [i.is_a() for r in filled_door.Representation.Representations for i in r.Items] == ["IfcMappedItem"]
    assert ifcopenshell.util.element.get_type(filled_window) == f1
    assert filled_window.OverallHeight == pytest.approx(1.4)
    column, beam, covering, stair, railing, furniture = (made(model, answer, f"new-{n}") for n in range(9, 15))
    assert ifcopenshell.util.element.get_type(column).Name == "C1"
    assert ifcopenshell.util.element.get_material(column).Name == "Concrete", "from its type"
    assert ifcopenshell.util.element.get_container(column).Name == "Level 1"
    assert (beam.is_a(), beam.PredefinedType) == ("IfcBeam", "LINTEL")
    assert ifcopenshell.util.element.get_type(covering).Name == "K1"
    assert covering.Decomposes[0].RelatingObject == made(model, answer, "new-8"), (
        "IFC4 deprecates IfcRelCoversBldgElements: the covering is a part of the slab it covers"
    )
    parts = sorted((p.is_a(), p.PredefinedType) for r in stair.IsDecomposedBy for p in r.RelatedObjects)
    assert parts == [("IfcRailing", "HANDRAIL"), ("IfcSlab", "LANDING"), ("IfcStairFlight", "STRAIGHT")]
    assert stair.PredefinedType == "STRAIGHT_RUN_STAIR" and railing.Decomposes[0].RelatingObject == stair
    assert not railing.ContainedInStructure, "a part is in the storey through its whole"
    (run_of_steps,) = [p for r in stair.IsDecomposedBy for p in r.RelatedObjects if p.is_a("IfcStairFlight")]
    risers = ifcopenshell.util.element.get_psets(run_of_steps)["Pset_StairFlightCommon"]
    assert risers["RiserHeight"] == pytest.approx(0.1875) and risers["NumberOfRiser"] == 16
    assert (furniture.PredefinedType, furniture.ObjectType) == ("USERDEFINED", "Table")
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_storeys_rooms_materials_and_the_site_take_their_new_fields(schema: str) -> None:
    """A storey's description and long name, a room's number and type, the material's category and the vertical
    datum; IFC4.3 deprecates a storey's Elevation and a space's INTERNAL and EXTERNAL (bSI rule IFC102)."""
    model = new_model(schema)
    kitchen = {"at": [3, 3], "index": None, "name": "Kitchen", "long_name": "Kitchen to the west", "number": "101",
               "room_type": "Kitchen"}  # fmt: skip
    living = {"at": [7, 3], "index": None, "name": "Living room", "long_name": None}
    rooms = {"tool": "create_spaces", "storey": "Level 1", "rooms": [kitchen, living], "height": None}
    material = {"tool": "assign", "ids": ["new-1"], "storey": None, "material": "Concrete", "category": "concrete"}
    site = {"tool": "set_site", "latitude": 59.33, "longitude": 18.07, "elevation": 12, "crs": "EPSG:3006",
            "eastings": 674032, "northings": 6580822, "rotation": 0, "vertical_datum": "RH 2000"}  # fmt: skip
    middle = {**PARTITION, "start": [5, 0], "end": [5, 6]}
    answer = run(model, [STOREYS_437982F, *FOUR_WALLS, middle, rooms, material, site], proposer="anna")
    assert answer["failed"] is None, answer
    first = next(s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    assert (first.Description, first.LongName) == ("Level 1 (Entrance)", "Entrance level")
    assert first.Elevation == (None if schema == "IFC4X3" else 0), "the height in the placement alone in IFC4.3"
    numbered, plain = made(model, answer, "new-6"), made(model, answer, "new-7")
    assert (numbered.Name, numbered.LongName, numbered.Description) == ("101", "Kitchen", "Kitchen to the west")
    assert (numbered.ObjectType, numbered.PredefinedType) == ("Kitchen", "USERDEFINED")
    assert (plain.Name, plain.LongName) == ("Living room", None)
    assert plain.PredefinedType == ("SPACE" if schema == "IFC4X3" else "INTERNAL")
    concrete = ifcopenshell.util.element.get_material(made(model, answer, "new-1"))
    assert (concrete.Name, concrete.Category) == ("Concrete", "concrete")
    (crs,) = model.by_type("IfcProjectedCRS")
    assert (crs.Name, crs.VerticalDatum, crs.Description) == ("EPSG:3006", "RH 2000", "SWEREF 99 TM + RH 2000")
    findings, errors = ServerChangeSet(model, "anna").findings()
    assert errors == 0, findings


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_edit_element_changes_elements_in_place_and_keeps_their_globalids(schema: str) -> None:
    """edit_element: a name, a door's offset with its opening, a roof's pitch, a slab's outline and a wall's end, each
    on the element itself; a field its kind does not take, and a door beyond its wall, are refused."""
    model = new_model(schema)
    floor = {"tool": "create_slab", "storey": "Level 1", "outline": [[0, 0], [10, 0], [10, 6], [0, 6]],
             "thickness": 0.2}  # fmt: skip
    gable = {"tool": "create_roof", "storey": "Level 1", "shape": "gable", "pitch": 30, "overhang": 0.5}
    door = {**DOOR, "wall_id": "new-1"}
    built = run(model, [STOREYS, *FOUR_WALLS, door, floor, gable], proposer="anna")
    assert built["failed"] is None, built
    guids = dict(built["created"])
    edits = [
        {"tool": "edit_element", "id": guids["new-1"], "name": "South"},
        {"tool": "edit_element", "id": guids["new-5"], "offset": 3},
        {"tool": "edit_element", "id": guids["new-7"], "pitch": 20},
        {"tool": "edit_element", "id": guids["new-6"], "outline": [[0, 0], [10, 0], [10, 7], [0, 7]]},
    ]
    answer = run(model, edits, proposer="anna")
    assert answer["failed"] is None and answer["created"] == {}, answer
    south, filled, slab, roof = (model.by_guid(guids[ref]) for ref in ("new-1", "new-5", "new-6", "new-7"))
    assert south.Name == "South" and {guids[f"new-{n}"] for n in (1, 5, 6, 7)} <= set(answer["objects"])
    (opening,) = model.by_type("IfcOpeningElement")
    assert placed_at(filled) == pytest.approx([3, 0, 0]) and placed_at(opening) == pytest.approx([3, 0, 0])
    corners = [tuple(p.Coordinates) for p in extrusion(slab).SweptArea.OuterCurve.Points][:4]
    assert corners == [(0, 0), (10, 0), (10, 7), (0, 7)]
    assert len(roof_slabs(roof)) == 2
    wrong = run(model, [{"tool": "edit_element", "id": guids["new-1"], "pitch": 20}], proposer="anna")
    assert wrong["failed"]["error"].endswith(
        "takes start, end, through, thickness, height, slant, base, straight, uncut, type or name, not pitch"
    )
    beyond = run(model, [{"tool": "edit_element", "id": guids["new-5"], "offset": 9.5}], proposer="anna")
    assert "would reach beyond wall" in beyond["failed"]["error"]
    longer = run(model, [{"tool": "edit_element", "id": guids["new-1"], "end": [11, 0]}], proposer="anna")
    assert longer["failed"] is None and model.by_guid(guids["new-1"]) == south, longer
    (axis,) = [r for r in south.Representation.Representations if r.RepresentationIdentifier == "Axis"]
    assert [tuple(p.Coordinates) for p in axis.Items[0].Points] == [(0, 0), (11, 0)], "the centre line, as drawn"
    assert placed_at(filled) == pytest.approx([3, 0, 0]), "the door keeps its place along the wall"


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_set_properties_holds_ifcs_own_sets_to_their_templates(schema: str) -> None:
    """A set named Pset_ or Qto_ is checked against IfcOpenShell's template of the file's schema: an unknown set or
    property, a value of the wrong type or outside an enumeration, and a number with its unit are refused; a set of
    the model's own takes any property, but never a unit in a value."""
    model = new_model(schema)
    assert run(model, [STOREYS, WALL], proposer="anna")["failed"] is None
    wall = model.by_type("IfcWall")[0].GlobalId

    def refused(pset: str, properties: dict[str, Any]) -> str:
        op = {"tool": "set_properties", "ids": [wall], "pset": pset, "properties": properties}
        answer = run(model, [op], proposer="anna")
        assert answer["failed"] is not None, (pset, properties)
        return answer["failed"]["error"]

    assert refused("Pset_WallCommon", {"Colour": "red"}).startswith("Pset_WallCommon has no property Colour")
    assert refused("Pset_WallCommon", {"LoadBearing": "yes"}) == (
        "Pset_WallCommon.LoadBearing is true or false, not 'yes'"
    )
    assert refused("Pset_WallCommon", {"ThermalTransmittance": "0.18 W/m2K"}) == (
        "Pset_WallCommon.ThermalTransmittance: give the number only, without its unit (0.18, not '0.18 W/m2K'): IFC "
        "gives the property its unit"
    )
    assert refused("Pset_WallCommon", {"Status": "PLANNED"}).startswith("Pset_WallCommon.Status takes one of ")
    assert refused("Pset_MyOwn", {"A": 1}).startswith(f"Pset_MyOwn is not a property or quantity set of {schema};")
    assert refused("SE-ACME-42_Acoustics", {"Rw": "52 dB"}).startswith("SE-ACME-42_Acoustics.Rw: give the number only")
    fine = {"ThermalTransmittance": 0.18, "loadbearing": True, "Status": "NEW"}
    op = {"tool": "set_properties", "ids": [wall], "pset": "Pset_WallCommon", "properties": fine}
    assert run(model, [op], proposer="anna")["failed"] is None
    common = ifcopenshell.util.element.get_psets(model.by_guid(wall))["Pset_WallCommon"]
    assert (common["ThermalTransmittance"], common["LoadBearing"], common["Status"]) == (0.18, True, ["NEW"]), (
        "the template's spelling of a name, and an enumeration as a list"
    )


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_a_door_moves_with_its_opening_and_the_site_building_and_storeys_stay(schema: str) -> None:
    model = new_model(schema)
    built = run(model, [STOREYS, WALL, DOOR], proposer="anna")
    door = made(model, built, "new-2")
    step = {"tool": "transform_elements", "ids": [door.GlobalId], "dx": 1, "dy": 0, "dz": 0}
    assert run(model, [step], proposer="anna")["failed"] is None
    (opening,) = model.by_type("IfcOpeningElement")
    assert placed_at(door) == pytest.approx([2, 0, 0]) and placed_at(opening) == pytest.approx([2, 0, 0])
    for whole in (*model.by_type("IfcSite"), *model.by_type("IfcBuilding"), model.by_type("IfcBuildingStorey")[0]):
        answer = run(model, [{**step, "ids": [whole.GlobalId]}], proposer="anna")
        assert answer["failed"]["error"].startswith(f"{whole.is_a()} #{whole.id()} {whole.Name!r} is not moved: ")


def test_the_wall_of_a_door_and_of_an_opening_that_nothing_fills_is_found() -> None:
    """Dataspatium's 2cbe038: ``host_of`` is defined once, as the one that finds the wall of an opening that nothing
    fills as well as the wall a door or window is in, so that a hole cut in a wall reaches the wall's spaces too."""
    model = new_model()
    built = run(model, [STOREYS, WALL, DOOR, {**DOOR, "offset": 5, "fill": None}], proposer="anna")
    assert built["failed"] is None, built
    wall, door, hole = (made(model, built, ref) for ref in ("new-1", "new-2", "new-3"))
    assert (door.is_a(), hole.is_a(), hole.HasFillings) == ("IfcDoor", "IfcOpeningElement", ())
    change_set = ServerChangeSet(model, "anna")
    assert [change_set.host_of(e).id() for e in (door, hole)] == [wall.id(), wall.id()]
    assert change_set.host_of(wall) is None


CURTAIN = {"start": [0, 0], "end": [6, 0], "height": 3, "base": 0, "bays": 4, "bay_width": None, "rows": 2,
           "row_height": None}  # fmt: skip
PARTS = {"panel": "Panel", "mullion": "Mullion", "transom": "Transom"}


@pytest.mark.parametrize("schema", ["IFC4", "IFC4X3"])
def test_a_curtain_wall_with_its_parts_a_responsible_party_and_a_deletion_that_takes_the_parts(schema: str) -> None:
    """From Dataspatium's 9dc4f9f: create_element's IfcCurtainWall gets its mullions, transoms and panels as its
    parts, of the types its curtain wall type makes; set_responsible_party names the organisation that answers for
    the model, the last call standing; delete_elements takes a whole's aggregated parts with it."""
    model = new_model(schema)
    curtain_type = {"tool": "define_type", "kind": "curtain_wall", "name": "GF1", "layers": None,
                    "predefined_type": None, "material": "Aluminium", "material_category": "aluminium",
                    "panel_material": "Triple glazing", "member_width": 0.06, "member_depth": 0.2,
                    "panel_thickness": 0.04}  # fmt: skip
    facade = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcCurtainWall", "predefined_type": None,
              "object_type": None, "name": "South", "at": None, "z": None, "rotation": None, "shape": None,
              "stair": None, "part_of": None, "host": None, "type": "new-1", "curtain": CURTAIN,
              "part_names": PARTS}  # fmt: skip
    party = {"tool": "set_responsible_party", "organization": "Arkitektkontoret AB", "role": "ARCHITECT",
             "designation": "A"}  # fmt: skip
    answer = run(model, [STOREYS, curtain_type, facade, party], proposer="anna")
    assert answer["failed"] is None, answer
    (wall,) = model.by_type("IfcCurtainWall")
    assert (wall.Name, ifcopenshell.util.element.get_type(wall).Name) == ("South", "GF1")
    parts = [p for r in wall.IsDecomposedBy for p in r.RelatedObjects]
    panels = [p for p in parts if p.is_a("IfcPlate")]
    assert len(panels) == 4 * 2, "a panel per bay and row"
    assert {ifcopenshell.util.element.get_type(p).PredefinedType for p in panels} == {"CURTAIN_PANEL"}
    assert any(p.is_a("IfcMember") for p in parts), "its mullions and transoms"
    (actor,) = model.by_type("IfcActor")
    assert actor.TheActor.Name == "Arkitektkontoret AB"
    assert [r.Role for r in actor.TheActor.Roles] == ["ARCHITECT"]
    deleted = run(model, [{"tool": "delete_elements", "ids": [wall.GlobalId], "confirm": True}], proposer="anna")
    assert deleted["failed"] is None, deleted
    assert not model.by_type("IfcCurtainWall") and not model.by_type("IfcPlate"), "the parts went with it"


def test_a_change_set_s_id_derives_its_global_ids_and_refuses_a_second_run() -> None:
    """With a change set's id the core derives the GlobalIds its steps make (ifc-model-ops's ``derived_global_id``),
    so that the app's preview and the server's trial agree; run again on the model that holds them, the change set
    fails, naming the GlobalId."""
    import ifc_model_ops

    model = new_model()
    answer = run(model, [STOREYS, WALL], proposer="anna", changeset_id="cs-1")
    assert answer["failed"] is None, answer
    derived = {ifc_model_ops.derived_global_id("cs-1", 2, n) for n in range(1, 50)}
    assert answer["created"]["new-1"] in derived, "the wall's GlobalId is the second step's"
    again = run(model, [STOREYS, WALL], proposer="anna", changeset_id="cs-1")
    assert again["failed"] is not None and again["failed"]["global_id"] in {
        ifc_model_ops.derived_global_id("cs-1", 1, n) for n in range(1, 50)
    }
    assert run(new_model(), [STOREYS, WALL], proposer="anna")["created"]["new-1"] not in derived, "random without"


def test_elements_are_copied_turned_and_mirrored_on_the_server() -> None:
    """Catalogues 1.7.0 and 1.8.0 on the server's IfcOpenShell: copy_elements gives each element a ref to its copy,
    which rotate_elements and mirror_elements then change in place, purge_unused runs too, and edit_fill_type changes a
    door type. An operation on a library the server did not open fails."""
    model = new_model()
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    take_ops(
        cs,
        [
            STOREYS,
            WALL,
            {"tool": "copy_elements", "ids": ["new-1"], "dx": 0, "dy": 4, "dz": 0},
            {"tool": "rotate_elements", "ids": ["new-2"], "angle": 90, "about": [0, 4]},
            {"tool": "mirror_elements", "ids": ["new-2"], "start": [-5, 0], "end": [-5, 10]},
            {"tool": "purge_unused", "confirm": True},
        ],
    )
    door = [
        {"tool": "define_type", "kind": "door", "name": "D1"},
        {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "fill": "door",
         "type": "new-3"},
        {"tool": "edit_fill_type", "type": "new-3", "operation": "DOUBLE_DOOR_SINGLE_SWING", "lining_depth": 0.12},
    ]  # fmt: skip
    take_ops(cs, door)
    assert cs["ops"][2]["refs"] == ["new-2"] and cs["refs"] == 4, "the copy, the door type and its door"
    answer = run(model, write_tools.to_wheel(cs["ops"]), proposer="anna")
    assert answer["failed"] is None, answer
    original, copied = (model.by_guid(answer["created"][ref]) for ref in ("new-1", "new-2"))
    assert original.GlobalId != copied.GlobalId and len(model.by_type("IfcWall")) == 2
    (door_type,) = model.by_type("IfcDoorType")
    assert door_type.OperationType == "DOUBLE_DOOR_SINGLE_SWING", "edit_fill_type changes the type in place"
    library = {"tool": "append_type", "library": "Typbibliotek", "type": "YV-01"}
    refused = run(model, [library], proposer="anna")
    assert refused["failed"] is not None and refused["failed"]["tool"] == "append_type"


@pytest.mark.parametrize("schema", ["IFC4", "IFC2X3"])
def test_a_type_is_taken_from_an_opened_library_in_the_file_s_schema(schema: str) -> None:
    """ifc-model-ops 1.12.1: append_type takes a library's type with its GlobalId and writes where it came from in the
    schema's own form, IFC2X3's too (ADR 0038)."""
    import ifcopenshell.api.root

    model, library = new_model(schema), new_model(schema)
    wall_type = ifcopenshell.api.root.create_entity(library, ifc_class="IfcWallType", name="YV-LIB")
    wall_type.GlobalId = "0Lib0Type0000000000001"
    opened = {"lib-1": {"file": library, "uri": "https://example.invalid/type-libraries/lib-1?version=1",
                        "name": "Typbibliotek", "version": "1", "date": "2026-12-05"}}  # fmt: skip
    step = {"tool": "append_type", "library": "lib-1", "type": "YV-LIB"}
    answer = run(model, [step], proposer="anna", libraries=opened)
    assert answer["failed"] is None, answer
    assert answer["created"]["new-1"] == "0Lib0Type0000000000001"
    assert model.by_guid("0Lib0Type0000000000001").Name == "YV-LIB"
    assert model.by_type("IfcLibraryReference"), "the origin is written"


def test_the_operations_since_the_copy_are_taken_as_the_catalogue_takes_them() -> None:
    """ifc-model-ops 1.40.0 (F280 a): a client's change set with a field the catalogue added to an old tool (a wall's
    base) and with tools the catalogue alone builds (a row of copies, a floor finish) is taken as the catalogue's
    schemas take it, its refs counted as the catalogue's ``ref`` says, and the core applies it."""
    ops = [
        STOREYS,
        *FOUR_WALLS,
        WALL | {"start": [0, 3], "end": [10, 3], "base": 0.5},
        {"tool": "array_elements", "ids": ["new-5"], "count": 3, "dx": 0, "dy": 1, "dz": 0},
        {
            "tool": "create_spaces",
            "storey": "Level 1",
            "rooms": [{"at": [5, 1], "index": None, "name": "Hall", "long_name": None}],
        },
    ]
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    take_ops(cs, ops)
    assert cs["ops"][5]["base"] == 0.5, "the field the copy does not know is kept"
    assert cs["ops"][6]["refs"] == ["new-6", "new-7"] and cs["ops"][7]["refs"] == ["new-8"], "a ref per copy, per room"
    covering = {"tool": "create_coverings", "ids": ["new-8"], "predefined_type": "FLOORING", "thickness": 0.02}
    take_ops(cs, [covering])
    assert cs["ops"][8]["refs"] == ["new-9"], "a ref per space covered"
    with pytest.raises(ValueError, match="step 10 \\(array_elements\\)"):
        take_ops(cs, [{"tool": "array_elements", "ids": ["new-99"], "count": 2, "dx": 1, "dy": 0, "dz": 0}])
    model = new_model()
    answer = run(model, write_tools.to_wheel(cs["ops"]), proposer="anna")
    assert answer["failed"] is None, answer
    assert len(model.by_type("IfcWall")) == 7, "four, one more, and two copies of it"
    assert [covering.PredefinedType for covering in model.by_type("IfcCovering")] == ["FLOORING"]


def test_the_core_s_new_steps_of_catalogue_1_50_0_apply_on_the_server() -> None:
    """Catalogue 1.49.0 and 1.50.0 (ifc-model-ops 1.59.0): many elements in one step, an element of any class, a room
    drawn by its outline, and other units, which reach every object: their teams are asked."""
    model = new_model()
    items = [{"start": [0, 0], "end": [6, 0]}, {"start": [6, 0], "end": [6, 5], "name": "East"}]
    common = {"storey": "Level 1", "thickness": 0.2, "height": 3}
    column = {"profile": "rectangle", "x": 0.3, "y": 0.3, "depth": 3, "along": "z", "radius": None, "outline": None}
    ops = [
        STOREYS,
        {"tool": "create_elements", "operation": "create_wall", "common": common, "items": items},
        {"tool": "create_elements", "operation": "create_opening", "common": None,
         "items": [{"wall_id": "new-2", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door",
                    "name": None}]},
        {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcValve", "predefined_type": None,
         "object_type": None, "name": "V1", "at": [1, 1], "z": 0, "rotation": None, "shape": None, "stair": None,
         "part_of": None, "host": None},
        {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcColumn", "predefined_type": None,
         "object_type": None, "name": "C1", "at": [2, 2], "z": 0, "rotation": 0, "shape": column, "stair": None,
         "part_of": None, "host": None},
        {"tool": "create_spaces", "storey": "Level 1", "height": None, "default_name": None,
         "rooms": [{"at": None, "index": None, "name": "Kitchen", "long_name": None,
                    "outline": [[10, 0], [14, 0], [14, 3], [10, 3]]}]},
    ]  # fmt: skip
    assert ops_problem(ops) is None, "the server takes each as a client sends it"
    answer = run(model, ops, proposer="anna")
    assert answer["failed"] is None, answer
    assert [made(model, answer, f"new-{n}").is_a() for n in range(1, 7)] == [
        "IfcWall", "IfcWall", "IfcDoor", "IfcValve", "IfcColumn", "IfcSpace"
    ]  # fmt: skip
    edit = {"tool": "edit_element", "id": answer["created"]["new-5"], "shape": {"depth": 4}}
    assert ops_problem([edit]) is None and run(model, [edit], proposer="anna")["failed"] is None

    units = run(model, [{"tool": "set_units", "length": "mm", "convert": True}], proposer="anna")
    assert units["failed"] is None, units
    everything = {product.GlobalId for product in model.by_type("IfcProduct")}
    assert everything == {*units["reached"], *units["objects"]} & everything, "every object, whose teams are asked"
    money = run(model, [{"tool": "set_units", "currency": "SEK"}], proposer="anna")
    assert money["failed"] is None and money["reached"] == [], "a currency changes no object"


def test_elements_whose_costs_or_actors_change_are_reached() -> None:
    """The core names the cost item or the organisation; the elements covered are reached as well, so that their teams
    are asked. One that shares the solid of an element that is edited keeps its own since ifc-model-ops 1.66.0."""
    model = new_model()
    column = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcColumn", "predefined_type": None,
              "object_type": None, "name": "C1", "at": [2, 2], "z": 0, "rotation": 0, "stair": None, "part_of": None,
              "host": None, "shape": {"profile": "rectangle", "x": 0.3, "y": 0.3, "depth": 3, "along": "z",
                                      "radius": None, "outline": None}}  # fmt: skip
    ops = [STOREYS, WALL, column, {**column, "name": "C2", "at": [5, 5]}]
    first = run(model, ops, proposer="anna")
    assert first["failed"] is None, first
    wall, one, two = (made(model, first, f"new-{n}") for n in (1, 2, 3))

    def reached(*ops: dict[str, Any]) -> set[str]:
        assert ops_problem(list(ops)) is None
        answer = run(model, list(ops), proposer="anna")
        assert answer["failed"] is None, answer
        return {*answer["reached"], *answer["objects"]}

    actor = {"tool": "assign_actor", "ids": [wall.GlobalId], "organization": "Bygg AB", "role": "CONTRACTOR"}
    assert wall.GlobalId in reached(actor)
    assert wall.GlobalId in reached({**actor, "remove": True})
    reached({"tool": "create_cost_schedule", "name": "Budget"}, {"tool": "create_cost_item", "name": "Walls"})
    assert wall.GlobalId in reached({"tool": "assign_cost", "item": "Walls", "ids": [wall.GlobalId]})
    assert wall.GlobalId in reached({"tool": "remove_cost_item", "item": "Walls", "confirm": True})

    edit = {"tool": "edit_element", "id": one.GlobalId, "shape": {"depth": 4}}
    assert two.GlobalId not in reached(edit), "with a solid of its own"
    body = [rep for product in (one, two) for rep in product.Representation.Representations]
    body[-1].Items = body[0].Items
    assert two.GlobalId not in reached({**edit, "shape": {"depth": 6}}), "the first got a solid of its own"
    solid = next(rep.Items[0] for rep in two.Representation.Representations if rep.RepresentationIdentifier == "Body")
    assert round(solid.Depth * ifcopenshell.util.unit.calculate_unit_scale(model), 6) == 4, (
        "and the second is as it was"
    )

    kind = run(model, [{"tool": "define_type", "kind": "wall", "name": "YV1", "predefined_type": None,
                        "layers": [{"material": "Brick", "thickness": 0.12, "category": None, "role": None}]}],
               proposer="anna")  # fmt: skip
    assert kind["failed"] is None, kind
    assert kind["created"]["new-1"] in reached({"tool": "set_units", "length": "mm", "convert": True}), "types too"


def test_what_moves_with_a_wall_and_what_a_type_holds_for_is_reached() -> None:
    """A door follows the wall it stands in, and a type's material holds for its doors: the core names the wall and the
    type alone, and the doors' team is asked too."""
    model = new_model()
    door = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door", "name": None, "type": "new-2"}  # fmt: skip
    kind = {"tool": "define_type", "kind": "door", "name": "D1", "layers": None, "predefined_type": None,
            "operation": "SINGLE_SWING_LEFT", "width": 0.9, "height": 2.1}  # fmt: skip
    first = run(model, [STOREYS, WALL, kind, door], proposer="anna")
    assert first["failed"] is None, first
    wall, typed, hung = (made(model, first, f"new-{n}").GlobalId for n in (1, 2, 3))
    for op in (
        {"tool": "transform_elements", "ids": [wall], "dx": 1, "dy": 0, "dz": 0},
        {"tool": "rotate_elements", "ids": [wall], "angle": 10, "about": [0, 0]},
        {"tool": "edit_element", "id": wall, "base": -0.1},
        {"tool": "set_constituents", "name": "K", "constituents": [{"material": "Oak"}], "ids": [typed]},
        {"tool": "assign", "ids": [typed], "material": "Oak", "storey": None, "category": None},
        {"tool": "flip_fill", "ids": [hung], "flip": "side"},
        {"tool": "create_plan_symbols"},
    ):
        assert ops_problem([op]) is None, op
        answer = run(model, [op], proposer="anna")
        assert answer["failed"] is None and hung in {*answer["objects"], *answer["reached"]}, (op, answer)
    higher = run(model, [{"tool": "edit_element", "id": wall, "height": 3.2}], proposer="anna")
    assert hung not in {*higher["objects"], *higher["reached"]}, "the door stays as it was"


def test_what_lies_on_a_layer_is_reached_when_the_layer_changes() -> None:
    """Catalogue 1.52.0: a layer is renamed, merged or removed by its name alone, and the core names no element."""
    model = new_model()
    first = run(model, [STOREYS, WALL, {**WALL, "start": [0, 5], "end": [10, 5]}], proposer="anna")
    on, off = (made(model, first, ref).GlobalId for ref in ("new-1", "new-2"))
    assert run(model, [{"tool": "assign_layer", "ids": [on], "name": "A-WALL"}], proposer="anna")["failed"] is None
    for op in ({"tool": "edit_layer", "layer": "A-WALL", "name": "W"}, {"tool": "remove_layer", "layer": "W"}):
        assert ops_problem([op]) is None
        answer = run(model, [op], proposer="anna")
        assert answer["failed"] is None and on in answer["reached"] and off not in answer["reached"], answer


def test_a_spiral_stair_and_one_with_winding_steps_are_made() -> None:
    model = new_model()
    stair = {"risers": 16, "riser_height": 0.175, "tread_length": 0.27, "width": 1, "thickness": 0.2, "landing": None}
    base = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcStair", "predefined_type": None,
            "object_type": None, "name": None, "z": 0, "rotation": 0, "shape": None, "part_of": None,
            "host": None}  # fmt: skip
    ops = [
        STOREYS,
        {**base, "at": [0, 0], "stair": {**stair, "tread_length": None, "spiral": {"inner_radius": 0.1, "angle": 360}}},
        {**base, "at": [9, 0], "stair": {**stair, "turn": "left", "first": 6, "winders": 3}},
    ]
    assert ops_problem(ops) is None
    answer = run(model, ops, proposer="anna")
    assert answer["failed"] is None, answer
    kinds = {stair.PredefinedType for stair in model.by_type("IfcStair")}
    assert kinds == {"SPIRAL_STAIR", "QUARTER_WINDING_STAIR"}


def _column(at: list[float]) -> dict[str, Any]:
    shape = {"profile": "rectangle", "x": 0.3, "y": 0.3, "depth": 3, "along": "z"}
    return {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcColumn", "at": at, "shape": shape}


def test_what_moves_with_an_element_or_a_storey_is_reached() -> None:
    """The bars in a beam and what a storey holds are placed in relation to it, and the core names only the moved."""
    model = new_model()
    bar = {"tool": "create_reinforcing_bar", "path": [[0, 0, 0], [0, 0, 2]], "diameter": 0.016, "part_of": "new-1"}
    first = run(model, [STOREYS, _column([0, 0]), bar, _column([5, 0])], proposer="anna")
    column, steel, other = (made(model, first, ref).GlobalId for ref in ("new-1", "new-2", "new-3"))
    moved = run(model, [{"tool": "transform_elements", "ids": [column], "dx": 1, "dy": 0, "dz": 0}], proposer="anna")
    assert moved["failed"] is None and steel in {*moved["objects"], *moved["reached"]}
    assert other not in {*moved["objects"], *moved["reached"]}
    raised = {"tool": "edit_storey", "storey": "Level 1", "elevation": 0.5, "contents": "move"}
    assert ops_problem([raised]) is None
    answer = run(model, [raised], proposer="anna")
    assert answer["failed"] is None and {column, other} <= {*answer["objects"], *answer["reached"]}


def test_what_follows_an_alignment_is_reached() -> None:
    """Catalogue 1.53.0: an edited line moves its stations, what is placed along it and what is swept along it."""
    model = new_model("IFC4X3_ADD2")
    line = {"tool": "create_alignment", "name": "T1", "start": [0, 0], "horizontal": [{"type": "line", "length": 90}],
            "start_height": 5, "vertical": [{"type": "gradient", "start_gradient": 0.01}]}  # fmt: skip
    swept = {"profile": "rectangle", "x": 0.1, "y": 0.1, "alignment": {"id": "T1", "from": 10, "to": 50}}
    ops = [
        STOREYS,
        line,
        _column([0, 0]),
        {"tool": "create_element", "ifc_class": "IfcRail", "name": "Rail", "shape": swept},
        _column([5, 40]),
        {"tool": "place_along", "ids": ["new-2"], "alignment": "T1", "distance": 20},
        {"tool": "set_stationing", "id": "T1", "referents": [{"distance": 0, "station": 100}]},
    ]
    assert ops_problem(ops) is None
    first = run(model, ops, proposer="anna")
    assert first["failed"] is None, first
    placed, rail, apart = (made(model, first, ref).GlobalId for ref in ("new-2", "new-3", "new-4"))
    station = model.by_type("IfcReferent")[0].GlobalId
    answer = run(model, [{"tool": "edit_alignment", "id": "T1", "direction": 10}], proposer="anna")
    assert answer["failed"] is None, answer
    assert {placed, rail, station} <= {*answer["objects"], *answer["reached"]}
    assert apart not in {*answer["objects"], *answer["reached"]}


def test_the_volume_along_an_alignment_is_right_at_map_coordinates() -> None:
    """IfcOpenShell 0.9.0 leaves two faces in such a solid, which gave thousands of cubic metres (ifc-model-ops 1.99.0)."""
    model = new_model("IFC4X3_ADD2")
    line = {"tool": "create_alignment", "name": "T1", "start": [672345.678, 6580123.456], "direction": 0,
            "start_height": 10, "horizontal": [{"type": "line", "length": 40}],
            "vertical": [{"type": "gradient", "length": None, "start_gradient": 0}]}  # fmt: skip
    layer = {"tool": "create_element", "ifc_class": "IfcSlab", "name": "Layer",
             "shape": {"profile": "polygon", "outline": [[2, 0], [4, 0], [4, -0.5], [2, -0.5]],
                       "alignment": {"id": "T1"}}}  # fmt: skip
    answer = run(model, [STOREYS, line, layer, {"tool": "compute_quantities", "ids": None}], proposer="anna")
    assert answer["failed"] is None, answer
    sets = ifcopenshell.util.element.get_psets(model.by_type("IfcSlab")[0], qtos_only=True)
    assert abs(sets["Qto_SlabBaseQuantities"]["NetVolume"] - 40) < 0.01


def test_a_pipe_is_cut_and_its_ports_are_reached() -> None:
    model = new_model()
    pipe = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPipeSegment", "ports": {"flow": "along"},
            "shape": {"profile": "circle", "radius": 0.05, "path": [[0, 0, 1], [5, 0, 1]]}}  # fmt: skip
    cut = {"tool": "split_segment", "id": "new-1", "at": 2}
    assert ops_problem([STOREYS, pipe, cut]) is None
    first = run(model, [STOREYS, pipe], proposer="anna")
    ports = {port.GlobalId for port in model.by_type("IfcDistributionPort")}
    answer = run(model, [{**cut, "id": made(model, first, "new-1").GlobalId}], proposer="anna")
    assert answer["failed"] is None and len(ports) == 2
    assert ports <= {*answer["objects"], *answer["reached"]}


def test_the_events_and_edges_of_a_line_are_told() -> None:
    """Catalogue 1.94.0: the events nest in the alignment, and its edges are drawn anew with them."""
    model = new_model("IFC4X3_ADD2")
    line = {"tool": "create_alignment", "name": "T1", "start": [0, 0], "horizontal": [{"type": "line", "length": 90}]}

    def width(value: float) -> dict[str, Any]:
        return {"tool": "set_line_events", "id": "T1", "edges": [{"side": "LEFT", "name": "Edge"}],
                "width": [{"distance": 0, "side": "BOTH", "value": value, "transition": None, "name": None}]}  # fmt: skip

    assert run(model, [STOREYS, line, width(3.5)], proposer="anna")["failed"] is None
    told = {one.GlobalId for one in (*model.by_type("IfcReferent"), *model.by_type("IfcAlignment"))}
    answer = run(model, [width(4)], proposer="anna")
    assert answer["failed"] is None, answer
    assert len(told) > 2 and told <= {*answer["objects"], *answer["reached"], *answer["removed"]}


def test_the_ports_that_get_a_size_are_told() -> None:
    """Catalogue 1.89.0 and 1.90.0: the ports say the section, also when it is the type's that changes."""
    model = new_model()

    def section(radius: float) -> dict[str, Any]:
        return {"profile": "circle_hollow", "radius": radius, "wall": 0.005}

    kind = {"tool": "define_type", "kind": "pipe_segment", "name": "P1", "material": "Steel", "profile": section(0.05)}
    pipe = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPipeSegment", "type": "new-1",
            "ports": {"flow": "along"}, "shape": {"profile": "type", "path": [[0, 0, 1], [5, 0, 1]]}}  # fmt: skip
    first = run(model, [STOREYS, kind, pipe], proposer="anna")
    assert first["failed"] is None, first
    ports = {port.GlobalId for port in model.by_type("IfcDistributionPort")}
    edit = {"tool": "edit_type", "id": made(model, first, "new-1").GlobalId, "profile": section(0.08)}
    answer = run(model, [edit], proposer="anna")
    assert answer["failed"] is None and len(ports) == 2, answer
    assert ports <= {*answer["objects"], *answer["reached"]}
    for port in model.by_type("IfcDistributionPort"):
        for relation in port.IsDefinedBy:
            model.remove(relation)
    answer = run(model, [{"tool": "set_port_sizes", "ids": None}], proposer="anna")
    assert answer["failed"] is None and ports <= {*answer["objects"], *answer["reached"]}, answer


def test_what_stands_in_a_cut_pipe_is_told() -> None:
    model = new_model()
    pipe = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPipeSegment",
            "shape": {"profile": "circle", "radius": 0.05, "path": [[0, 0, 1], [5, 0, 1]]}}  # fmt: skip
    valve = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcValve",
             "shape": {"profile": "circle", "radius": 0.08, "path": [[3.9, 0, 1], [4.1, 0, 1]]}}  # fmt: skip
    first = run(model, [STOREYS, pipe, valve], proposer="anna")
    whole, held = (made(model, first, ref).GlobalId for ref in ("new-1", "new-2"))
    assert run(model, [{"tool": "nest_elements", "ids": [held], "host": whole}], proposer="anna")["failed"] is None
    answer = run(model, [{"tool": "split_segment", "id": whole, "at": 2}], proposer="anna")
    assert answer["failed"] is None, answer
    assert held in {*answer["objects"], *answer["reached"]}


def test_the_dormers_of_a_roof_with_another_pitch_are_told() -> None:
    model = new_model()
    roof = {"tool": "create_roof", "storey": "Level 1", "outline": [[0, 0], [12, 0], [12, 10], [0, 10]], "base": 3,
            "shape": "gable", "pitch": 40, "thickness": 0.2}  # fmt: skip
    first = run(model, [STOREYS, roof], proposer="anna")
    whole = made(model, first, "new-1").GlobalId
    dormer = {"tool": "create_dormer", "roof_id": whole, "side": "-y", "shape": "gable", "width": 2, "height": 1.2,
              "window_width": 1.0}  # fmt: skip
    assert run(model, [dormer], proposer="anna")["failed"] is None
    windows = {one.GlobalId for one in model.by_type("IfcWindow")}
    answer = run(model, [{"tool": "edit_element", "id": whole, "pitch": 33}], proposer="anna")
    assert answer["failed"] is None and windows
    assert windows <= {*answer["objects"], *answer["reached"]}


def test_what_is_connected_to_a_moved_pipe_is_told() -> None:
    """Catalogue 1.72.0: with follow the next segment gets longer, and it and its ports are changed too."""
    model = new_model()

    def pipe(*path: list[float]) -> dict[str, Any]:
        return {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPipeSegment",
                "ports": {"flow": "along"}, "shape": {"profile": "circle", "radius": 0.05, "path": list(path)}}  # fmt: skip

    first = run(model, [STOREYS, pipe([0, 0, 1], [5, 0, 1]), pipe([5, 0, 1], [5, 4, 1])], proposer="anna")
    moved, next_ = (made(model, first, ref) for ref in ("new-1", "new-2"))
    ports = {ref: sorted(own.id() for own in ifcopenshell.util.system.get_ports(one)) for ref, one in
             (("a", moved), ("b", next_))}  # fmt: skip
    join = {"tool": "connect_ports", "port": ports["a"][1], "other": ports["b"][0]}
    assert run(model, [join], proposer="anna")["failed"] is None
    move = {"tool": "transform_elements", "ids": [moved.GlobalId], "dx": 0, "dy": -1, "dz": 0, "follow": True}
    assert ops_problem([move]) is None
    answer = run(model, [move], proposer="anna")
    assert answer["failed"] is None, answer
    told = {*answer["objects"], *answer["reached"]}
    assert next_.GlobalId in told and {port.GlobalId for port in model.by_type("IfcDistributionPort")} - told == set()


def test_a_handrail_an_arc_and_a_wall_like_another_apply_on_the_server() -> None:
    """Catalogue 1.73.0, and 1.72.1: a pipe that gets longer takes its port along."""
    model = new_model()
    pipe = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcPipeSegment", "at": [0, 0], "z": 1,
            "ports": {"flow": "along"}, "shape": {"profile": "circle", "radius": 0.05, "depth": 2, "along": "x"}}  # fmt: skip
    rail = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcRailing",
            "railing": {"path": [[0, 0.1], [4, 0.1]], "wall": {"side": "left"}}}  # fmt: skip
    ops = [
        STOREYS,
        {**WALL, "thickness": 0.3},
        {"tool": "create_wall", "start": [0, 5], "end": [4, 5], "like": "new-1"},
        {**SLAB, "outline": [[0, 0], [4, 0, 5, 2], [4, 4], [0, 4]]},
        rail,
        pipe,
    ]
    assert ops_problem(ops) is None
    first = run(model, ops, proposer="anna")
    assert first["failed"] is None, first
    assert extrusion(made(model, first, "new-2")).SweptArea.YDim == pytest.approx(0.3)
    assert made(model, first, "new-4").PredefinedType == "HANDRAIL"
    longer = {"tool": "edit_element", "id": made(model, first, "new-5").GlobalId, "shape": {"depth": 3}}
    ports = {port.GlobalId for port in model.by_type("IfcDistributionPort")}
    answer = run(model, [longer], proposer="anna")
    assert answer["failed"] is None and ports <= {*answer["objects"], *answer["reached"]}


def test_what_goes_with_a_deleted_element_is_told() -> None:
    model = new_model()
    opening = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 1, "height": 1, "sill": 1,
               "fill": None, "type": None, "name": None}  # fmt: skip
    first = run(model, [STOREYS, WALL, opening], proposer="anna")
    assert first["failed"] is None, first
    hole = model.by_type("IfcOpeningElement")[0].GlobalId
    drop = {"tool": "delete_elements", "ids": [made(model, first, "new-1").GlobalId], "confirm": True}
    answer = run(model, [drop], proposer="anna")
    assert answer["failed"] is None and not model.by_type("IfcOpeningElement")
    assert hole in {*answer["reached"], *answer["removed"]}


def test_an_element_is_copied_out_of_a_library_with_its_type() -> None:
    """Catalogue 1.53.0: append_element names a library as append_type does (ADR 0038)."""
    library, model = new_model(), new_model()
    source = run(library, [STOREYS, {**_column([1, 1]), "name": "Boiler"}], proposer="anna")
    ops = [
        STOREYS,
        {"tool": "append_element", "library": "lib", "element": "Boiler", "storey": "Level 1", "at": [3, 4]},
    ]
    assert ops_problem(ops) is None
    opened = {"lib": {"file": library, "uri": None, "name": "Products", "version": "1", "date": None}}
    answer = run(model, ops, proposer="anna", libraries=opened)
    assert answer["failed"] is None, answer
    copy = made(model, answer, "new-1")
    assert copy.Name == "Boiler" and copy.is_a("IfcColumn") and copy.Representation is not None
    assert copy.GlobalId != made(library, source, "new-1").GlobalId
    refused = run(new_model(), ops, proposer="anna", libraries={})
    assert refused["failed"]["tool"] == "append_element", "a library the server did not open"


def _flat(schema: str) -> ifcopenshell.file:
    """A file with a flat of two rooms in a zone, a door between them and a window in its west wall."""
    corners = [([0, 0], [6, 0]), ([6, 0], [6, 4]), ([6, 4], [0, 4]), ([0, 4], [0, 0]), ([3, 0], [3, 4])]
    hole = {"tool": "create_opening", "offset": 1, "width": 0.9, "name": None}
    rooms = [
        {"name": "101", "long_name": "Kitchen", "at": [1.5, 2]},
        {"name": "102", "long_name": "Bed", "at": [4.5, 2]},
    ]
    library = new_model(schema)
    answer = run(
        library,
        [
            STOREYS,
            *({**WALL, "start": start, "end": end} for start, end in corners),
            {**hole, "wall_id": "new-5", "height": 2.1, "sill": 0, "fill": "door"},
            {**hole, "wall_id": "new-4", "height": 1.2, "sill": 0.9, "fill": "window"},
            {"tool": "create_spaces", "storey": "Level 1", "rooms": rooms},
            {"tool": "set_group", "kind": "zone", "name": "Lgh 1101", "ids": ["new-8", "new-9"]},
        ],
        proposer="anna",
    )
    assert answer["failed"] is None, answer
    return library


@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4"])
def test_a_flat_is_fetched_out_of_a_library_beside_a_wall_that_stands(schema: str) -> None:
    """Catalogue 1.145.0: by its zone, out of a file of an earlier schema too, with its window moved into the wall that
    stands here, whose team is asked. How many refs it gives is in the file, so a later step may name any of them."""
    library, base = _flat(schema), new_model()
    source = library.to_string()
    first = run(base, [STOREYS, {**WALL, "start": [20, -5], "end": [20, 9]}], proposer="anna")
    shared = first["created"]["new-1"]
    ops = [
        {"tool": "append_flat", "library": "lib", "rooms": ["Lgh 1101"], "storey": "Level 1", "at": [20.1, 0.1]},
        {"tool": "set_properties", "ids": ["new-3"], "pset": "Own", "properties": {"Checked": "yes"}},
    ]
    assert ops_problem(ops) is None
    opened = {"lib": {"file": library, "uri": None, "name": "House B", "version": "1", "date": None}}
    given = []
    for _ in ("preview", "server"):
        model = ifcopenshell.file.from_string(base.to_string())
        answer = run(model, ops, proposer="anna", changeset_id="c1", libraries=opened)
        assert answer["failed"] is None, answer
        told = {*answer["objects"], *answer["reached"]}
        (window,) = model.by_type("IfcWindow")
        host = window.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement
        assert host.GlobalId == shared and {shared, window.GlobalId} <= told, answer
        assert {space.GlobalId for space in model.by_type("IfcSpace")} <= told and len(model.by_type("IfcSpace")) == 2
        assert ifcopenshell.util.element.get_psets(model.by_guid(answer["created"]["new-3"]))["Own"]["Checked"] == "yes"
        given.append(answer["created"])
    assert given[0] == given[1]
    assert library.to_string() == source, "the library is never changed"
    refused = run(new_model(), [STOREYS, *ops], proposer="anna", libraries={})
    assert refused["failed"]["tool"] == "append_flat", "a library the server did not open"


def test_the_refs_after_a_flat_are_not_told_since_the_file_says_how_many_there_are() -> None:
    wall = {key: value for key, value in WALL.items() if key != "tool"}
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    assert write_tools.call(cs, "create_wall", wall)["ref"] == "new-1"
    flat = {"library": "lib", "rooms": ["Lgh 1101"], "storey": "Level 1", "at": None, "anchor": None, "rotation": None,
            "name": None}  # fmt: skip
    answer = write_tools.call(cs, "append_flat", flat)
    assert answer["ref"] == "new-2" and "trial" in answer["note"], answer
    later = write_tools.call(cs, "create_wall", wall)
    assert later["ok"] and "ref" not in later, "the rooms take the numbers after the flat's"
    assert "trial" in later["note"]
    named = {"ids": ["new-9"], "pset": "Own", "properties": [{"name": "A", "value": "b"}]}
    assert write_tools.call(cs, "set_properties", named).get("ok"), "the core says whether there is one"
    for _step in range(3):
        write_tools.call(cs, "manage_changeset", {"action": "remove_last"})
    assert "error" in write_tools.call(cs, "set_properties", named), "without the flat the refs are known again"
    assert write_tools.call(cs, "create_wall", wall)["ref"] == "new-2"


def test_what_an_objective_holds_for_is_reached_when_it_changes() -> None:
    """Catalogue 1.54.0: edit_objective names the objective alone, and the core names no object it holds for."""
    model = new_model()
    objective = {"tool": "create_objective", "name": "Quiet", "ids": ["new-1"]}
    first = run(model, [STOREYS, WALL, {**WALL, "start": [0, 5], "end": [10, 5]}, objective], proposer="anna")
    assert first["failed"] is None, first
    on, off = (made(model, first, ref).GlobalId for ref in ("new-1", "new-2"))
    for op in (
        {"tool": "edit_objective", "objective": "Quiet", "grade": "SOFT"},
        {"tool": "edit_objective", "objective": "quiet", "name": "Calm"},
        {"tool": "remove_objective", "objective": "Calm", "confirm": True},
    ):
        assert ops_problem([op]) is None
        answer = run(model, [op], proposer="anna")
        told = {*answer["objects"], *answer["reached"]}
        assert answer["failed"] is None and on in told and off not in told, answer


def test_a_load_that_changes_reaches_its_member() -> None:
    model = new_model()
    ops = [
        {"tool": "create_structural_model", "name": "Frame"},
        {"tool": "create_structural_member", "name": "Beam", "start": [0, 0, 3], "end": [5, 0, 3]},
        {"tool": "create_load_group", "name": "Snow"},
        {"tool": "create_structural_load", "on": "new-2", "group": "new-3", "force": [0, 0, -4]},
    ]
    assert ops_problem(ops) is None
    first = run(model, ops, proposer="anna")
    assert first["failed"] is None, first
    beam, load = (made(model, first, ref).GlobalId for ref in ("new-2", "new-4"))
    answer = run(model, [{"tool": "edit_structural_item", "id": load, "force": [0, 0, -5]}], proposer="anna")
    assert answer["failed"] is None and beam in {*answer["objects"], *answer["reached"]}, answer


def test_a_terrain_is_formed_along_a_path_in_place() -> None:
    """Catalogue 1.56.0: grade_terrain keeps the terrain's GlobalId, so the terrain is what its team is asked about."""
    model = new_model()
    grid = {"origin": [0, 0], "step": 20, "rows": [[0, 0, 0]] * 3}
    ground = {"tool": "create_terrain", "name": "Ground", "grid": grid}
    grade = {"tool": "grade_terrain", "path": [[12, 20, 0.5], [28, 20, 0.5]], "section": [[-2, 0], [2, 0]],
             "slope": 0.667}  # fmt: skip
    assert ops_problem([ground, {**grade, "id": "new-1"}]) is None
    first = run(model, [ground], proposer="anna")
    assert first["failed"] is None, first
    terrain = made(model, first, "new-1").GlobalId
    answer = run(model, [{**grade, "id": terrain}], proposer="anna")
    assert answer["failed"] is None and terrain in answer["objects"], answer
    assert model.by_guid(terrain).is_a("IfcGeographicElement")


@pytest.mark.parametrize("edit", [{"start": [-1, -1], "end": [6, -1]}, {"slant": 5}, None])
def test_a_door_placed_in_the_storey_goes_with_its_wall_and_is_reached(edit: dict[str, Any] | None) -> None:
    """ifc-model-ops 1.66.0 takes an opening and its door along that another program placed in the storey, and a door
    leans with its wall: the core names the wall alone, and the door's team is asked too."""
    model = new_model()
    door = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door", "name": None, "type": None}  # fmt: skip
    first = run(model, [STOREYS, {**WALL, "start": [0, 0], "end": [6, 0]}, door], proposer="anna")
    assert first["failed"] is None, first
    wall, filling = made(model, first, "new-1"), model.by_type("IfcDoor")[0]
    held = [model.by_type("IfcOpeningElement")[0], filling]
    where = [ifcopenshell.util.placement.get_local_placement(one.ObjectPlacement) for one in held]
    for one, matrix in zip(held, where, strict=True):
        axes = [model.createIfcDirection([float(x) for x in matrix[:3, k]]) for k in (2, 0)]
        at = model.createIfcCartesianPoint([float(x) for x in matrix[:3, 3]])
        one.ObjectPlacement = model.createIfcLocalPlacement(None, model.createIfcAxis2Placement3D(at, *axes))
    move = {"tool": "transform_elements", "ids": [wall.GlobalId], "dx": 1, "dy": 0, "dz": 0}
    step = move if edit is None else {"tool": "edit_element", "id": wall.GlobalId, **edit}
    assert ops_problem([step]) is None
    answer = run(model, [step], proposer="anna")
    assert answer["failed"] is None, answer
    assert abs(ifcopenshell.util.placement.get_local_placement(filling.ObjectPlacement) - where[1]).max() > 0.01, (
        "the door moved"
    )
    assert filling.GlobalId in {*answer["objects"], *answer["reached"]}, answer


def test_a_door_made_a_window_keeps_its_globalid_and_its_opening_is_reached() -> None:
    """Catalogue 1.58.0: swap_fill gives the door another class in place, and the copies of copy_elements' storeys come
    in the order the server numbers them."""
    model = new_model()
    door = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door", "name": None, "type": None}  # fmt: skip
    storeys = {"tool": "create_storeys_and_grid", "storeys": [{"name": n, "elevation": e} for n, e in (("U", 6), ("V", 9))],
               "grid": None}  # fmt: skip
    first = run(model, [STOREYS, WALL, {**WALL, "start": [0, 5], "end": [6, 5]}, door, storeys], proposer="anna")
    assert first["failed"] is None, first
    hung, opening = (model.by_type(cls)[0].GlobalId for cls in ("IfcDoor", "IfcOpeningElement"))
    swap = {"tool": "swap_fill", "id": hung, "fill": "window", "sill": 0.9}
    assert ops_problem([swap]) is None
    answer = run(model, [swap], proposer="anna")
    assert answer["failed"] is None and {hung, opening} <= {*answer["objects"], *answer["reached"]}, answer
    assert model.by_guid(hung).is_a("IfcWindow") and hung not in answer["removed"]

    walls = [made(model, first, ref).GlobalId for ref in ("new-1", "new-2")]
    copied = run(model, [{"tool": "copy_elements", "ids": walls, "dx": 0, "dy": 0, "dz": 0, "storeys": ["U", "V"]}],
                 proposer="anna")  # fmt: skip
    assert copied["failed"] is None, copied
    where = [ifcopenshell.util.element.get_container(made(model, copied, f"new-{n}")).Name for n in range(1, 5)]
    assert where == ["U", "U", "V", "V"]


def test_a_window_of_a_shared_type_gets_its_own_size_and_its_type_is_reached() -> None:
    """ifc-model-ops 1.173.0: a window that is given another size gets a copy of its type, with the same GlobalId in the
    preview and on the server, and the last of its type changes the type itself, whose team is asked."""
    kind = {"tool": "define_type", "name": "F1", "kind": "window", "width": 1.2, "height": 1.2,
            "predefined_type": None, "layers": None}  # fmt: skip
    window = {"tool": "create_opening", "wall_id": "new-1", "offset": 0.3, "width": None, "height": None, "sill": 0.9,
              "fill": "window", "name": None, "type": "new-2"}  # fmt: skip
    base = new_model()
    first = run(base, [STOREYS, {**WALL, "start": [0, 0], "end": [6, 0]}, kind, window, {**window, "offset": 3}],
                proposer="anna")  # fmt: skip
    assert first["failed"] is None, first
    shared = base.by_type("IfcWindowType")[0].GlobalId
    narrowed, other = (one.GlobalId for one in base.by_type("IfcWindow"))
    copies = []
    for _ in ("preview", "server"):
        model = ifcopenshell.file.from_string(base.to_string())
        step = {"tool": "edit_element", "id": narrowed, "width": 1.0}
        answer = run(model, [step], proposer="anna", changeset_id="c1")
        assert answer["failed"] is None, answer
        own = ifcopenshell.util.element.get_type(model.by_guid(narrowed)).GlobalId
        told = {*answer["objects"], *answer["reached"]}
        assert own != shared and {own, narrowed} <= told and other not in told, answer
        assert ifcopenshell.util.element.get_type(model.by_guid(other)).GlobalId == shared
        assert (model.by_guid(narrowed).OverallWidth, model.by_guid(other).OverallWidth) == (1.0, 1.2)
        copies.append(own)
    assert copies[0] == copies[1]
    alone = run(model, [{"tool": "edit_element", "id": other, "height": 1.0}], proposer="anna")
    assert alone["failed"] is None and shared in {*alone["objects"], *alone["reached"]}, alone


def test_a_wall_built_up_in_parts_is_changed_and_built_up_again_by_the_rules_it_had() -> None:
    """Catalogue 1.142.0: taken back, made longer and built up again with ``layers`` null in one change set, and the
    parts are the same in the preview and on the server. Null is said, never supplied, and is refused alone."""
    kind = {"tool": "define_type", "name": "YV1", "kind": "wall", "width": None, "height": None,
            "predefined_type": None, "layers": [{"material": "Wood", "thickness": 0.145},
                                                {"material": "Gypsum", "thickness": 0.013}]}  # fmt: skip
    rules = [{"layer": 1, "as": "frame", "spacing": 0.6}, {"layer": 2, "as": "sheet", "width": 0.9}]
    wall = {**WALL, "start": [0, 0], "end": [6, 0], "thickness": None, "type": "new-1"}
    base = new_model()
    first = run(base, [STOREYS, kind, wall, {"tool": "layers_to_parts", "ids": ["new-2"], "layers": rules}],
                proposer="anna")  # fmt: skip
    assert first["failed"] is None, first
    guid = first["created"]["new-2"]
    again = {"tool": "layers_to_parts", "ids": [guid], "layers": None}
    steps = [{"tool": "parts_to_layers", "ids": [guid]}, {"tool": "edit_element", "id": guid, "end": [9, 0]}, again]
    assert ops_problem(steps) is None
    assert ops_problem([{"tool": "layers_to_parts", "ids": [guid]}]) is not None
    answers = []
    for _ in ("preview", "server"):
        model = ifcopenshell.file.from_string(base.to_string())
        answer = run(model, steps, proposer="anna", changeset_id="c1")
        assert answer["failed"] is None, answer
        parts = ifcopenshell.util.element.get_parts(model.by_guid(guid))
        assert len(parts) > len(ifcopenshell.util.element.get_parts(base.by_guid(guid))) > 0
        assert {part.GlobalId for part in parts} <= {*answer["objects"], *answer["reached"]}, answer
        answers.append((answer["objects"], answer["removed"]))
    assert answers[0] == answers[1]
    alone = run(ifcopenshell.file.from_string(base.to_string()), [again], proposer="anna")
    assert alone["failed"] is not None, alone


def test_the_lines_of_a_grid_axis_on_a_drawing_follow_the_axis_and_are_reached() -> None:
    """Catalogue 1.59.0: create_drawing draws the axes of a grid, by its ref too, and edit_grid renames a line with its
    axis without naming it."""
    model = new_model()
    grid = {"tool": "create_grid", "name": "Main", "container": "Level 1",
            "u_axes": [{"tag": "A", "start": [0, -1], "end": [0, 5]}],
            "v_axes": [{"tag": "1", "start": [-1, 0], "end": [7, 0]}]}  # fmt: skip
    plan = {"tool": "create_drawing", "name": "P", "identification": "A-1", "storey": "Level 1",
            "target_view": "PLAN_VIEW", "target_scale": 100,
            "camera": {"location": [3, 2, 1.2], "axis": [0, 0, -1], "ref_direction": [1, 0, 0]},
            "volume": {"width": 8, "height": 6, "near": 0, "far": 1.2},
            "axes": [{"grid": "new-1", "tag": "A", "points": [[0, -1, 1.2], [0, 5, 1.2]]}]}  # fmt: skip
    assert ops_problem([STOREYS, grid, plan]) is None
    first = run(model, [STOREYS, grid, plan], proposer="anna")
    assert first["failed"] is None, first
    (line,) = [one for one in model.by_type("IfcAnnotation") if one.ObjectType == "GRID"]
    rename = {"tool": "edit_grid", "grid": "Main", "changes": [{"tag": "A", "rename": "B"}]}
    answer = run(model, [rename], proposer="anna")
    assert answer["failed"] is None and line.Name == "B", answer
    assert line.GlobalId in {*answer["objects"], *answer["reached"]}, answer


def test_a_space_that_a_wall_divides_is_split_and_joined_again_when_the_wall_is_gone() -> None:
    """Catalogue 1.60.0: the refs are numbered as the core numbers them, the notes say what the rooms could be, and
    the space that goes is among the removed."""
    model = new_model()
    corners = [[0, 0], [6, 0], [6, 5], [0, 5], [0, 0]]
    walls = [{**WALL, "start": a, "end": b} for a, b in pairwise(corners)]
    spaces = {"tool": "create_spaces", "storey": "Level 1", "rooms": [{"at": [3, 2], "name": "R"}]}
    assert run(model, [STOREYS, *walls, spaces], proposer="anna")["failed"] is None
    kept = model.by_type("IfcSpace")[0].GlobalId
    steps = [
        {**WALL, "start": [4, 0], "end": [4, 5]},
        {"tool": "split_space", "id": kept, "rooms": [{"number": "9", "name": "Store"}]},
    ]
    assert ops_problem(steps) is None
    divided = run(model, steps, proposer="anna")
    assert divided["failed"] is None and made(model, divided, "new-2").Name == "9", divided
    new = made(model, divided, "new-2").GlobalId
    wall = made(model, divided, "new-1").GlobalId
    gone = run(model, [{"tool": "delete_elements", "ids": [wall], "confirm": True}], proposer="anna")
    assert any("join_spaces" in note for note in gone["notes"]), gone
    joined = run(model, [{"tool": "join_spaces", "ids": [kept, new]}], proposer="anna")
    assert joined["failed"] is None and new in joined["removed"] and kept in joined["objects"], joined
    assert [space.GlobalId for space in model.by_type("IfcSpace")] == [kept]


def test_a_door_in_an_assembly_made_like_another_is_reached_with_the_wall_it_stands_in() -> None:
    """Catalogue 1.62.0: update_alike_assemblies moves the wall of the other assembly, whose door the core does not
    name, so its team is asked as well."""
    model = new_model()
    column = {"tool": "create_element", "storey": "Level 1", "ifc_class": "IfcColumn", "name": "P", "at": [3, 1], "z": 0,
              "rotation": 0, "shape": {"profile": "rectangle", "x": 0.3, "y": 0.3, "depth": 3}}  # fmt: skip
    door = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door"}  # fmt: skip
    unit = {"tool": "create_assembly", "ids": ["new-1", "new-3"], "name": "U", "type_name": "U"}
    copy = {"tool": "copy_elements", "ids": ["new-4"], "dx": 0, "dy": 8, "dz": 0}
    first = run(model, [STOREYS, WALL, door, column, unit, copy], proposer="anna")
    assert first["failed"] is None, first
    wall, unit_id = (made(model, first, ref).GlobalId for ref in ("new-1", "new-4"))
    (other,) = [one for one in model.by_type("IfcDoor") if one.GlobalId != made(model, first, "new-2").GlobalId]
    moved = run(model, [{"tool": "transform_elements", "ids": [wall], "dx": 0, "dy": 1, "dz": 0}], proposer="anna")
    assert moved["failed"] is None and other.GlobalId not in {*moved["objects"], *moved["reached"]}
    before = ifcopenshell.util.placement.get_local_placement(other.ObjectPlacement)[1][3]
    alike = {"tool": "update_alike_assemblies", "id": unit_id}
    assert ops_problem([alike]) is None
    answer = run(model, [alike], proposer="anna")
    assert answer["failed"] is None, answer
    assert ifcopenshell.util.placement.get_local_placement(other.ObjectPlacement)[1][3] == pytest.approx(before + 1)
    assert other.GlobalId in {*answer["objects"], *answer["reached"]}, answer


def test_an_element_belongs_to_a_further_storey_and_is_taken_out_of_it() -> None:
    """Catalogue 1.64.0: reference_elements leaves the element where it stands and names it among what changed."""
    model = new_model()
    further = {"tool": "create_storeys_and_grid", "storeys": [{"name": "U", "elevation": 6}], "grid": None}
    first = run(model, [STOREYS, WALL, further], proposer="anna")
    assert first["failed"] is None, first
    wall = made(model, first, "new-1")
    before = ifcopenshell.util.element.get_container(wall)
    step = {"tool": "reference_elements", "ids": [wall.GlobalId], "structures": ["U"]}
    assert ops_problem([step]) is None
    answer = run(model, [step], proposer="anna")
    assert answer["failed"] is None and wall.GlobalId in answer["objects"], answer
    assert [relation.RelatingStructure.Name for relation in wall.ReferencedInStructures] == ["U"]
    assert ifcopenshell.util.element.get_container(wall) == before
    out = {**step, "structures": None, "remove": True}
    assert ops_problem([out]) is None and run(model, [out], proposer="anna")["failed"] is None
    assert not wall.ReferencedInStructures


def test_a_service_life_given_to_a_type_reaches_its_elements() -> None:
    """Catalogue 1.65.0: what the type says holds for every element of it, whose teams are asked as well."""
    model = new_model()
    kind = {"tool": "define_type", "kind": "door", "name": "D1", "width": 0.9, "height": 2.1}
    door = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door", "type": "new-2"}  # fmt: skip
    first = run(model, [STOREYS, WALL, kind, door], proposer="anna")
    assert first["failed"] is None, first
    step = {"tool": "set_service_life", "ids": [made(model, first, "new-2").GlobalId], "years": 40}
    assert ops_problem([step]) is None
    answer = run(model, [step], proposer="anna")
    assert answer["failed"] is None, answer
    assert model.by_type("IfcDoor")[0].GlobalId in {*answer["objects"], *answer["reached"]}, answer


def test_the_walls_that_follow_a_moved_wall_and_the_door_in_one_are_told() -> None:
    """Catalogue 1.67.0: follow takes the joined walls along, whose teams are asked as well."""
    model = new_model()
    side = {**WALL, "start": WALL["end"], "end": [WALL["end"][0], 5]}
    door = {"tool": "create_opening", "wall_id": "new-2", "offset": 2, "width": 0.9, "height": 2.1, "sill": 0,
            "fill": "door", "type": None}  # fmt: skip
    first = run(model, [STOREYS, WALL, side, door], proposer="anna")
    assert first["failed"] is None, first
    wall, joined = made(model, first, "new-1").GlobalId, made(model, first, "new-2").GlobalId
    step = {"tool": "transform_elements", "ids": [wall], "dx": 0, "dy": -1, "dz": 0, "follow": True}
    assert ops_problem([step]) is None
    answer = run(model, [step], proposer="anna")
    assert answer["failed"] is None, answer
    told = {*answer["objects"], *answer["reached"]}
    assert {wall, joined, model.by_type("IfcDoor")[0].GlobalId} <= told, answer


def test_a_run_gives_a_ref_for_each_stretch_each_bend_and_its_two_ends() -> None:
    """Catalogue 1.123.0: create_run's refs are counted from its path before the model is at hand, as the core gives
    them, so that a later step of the change set names what it meant."""
    run_of = {"storey": "Level 1", "ifc_class": "IfcPipeSegment", "shape": {"profile": "circle", "radius": 0.05}}
    paths = [
        [[0, 0], [4, 0]],
        [[0, 0], [4, 0], [4, 3, 1], [9, 3, 1]],
        [[0, 0, 2], [4, 0, 2], [8, 0, 2], [8, 5, 2]],  # the second point lies in the line: no bend
        [[0, 0], [10, 0], [20, 10 * math.tan(math.radians(0.49))]],
        [[0, 0], [10, 0], [20, 10 * math.tan(math.radians(0.51))]],
    ]
    for path, parts in zip(paths, (3, 7, 6, 4, 5), strict=True):
        changes: dict[str, Any] = {"ops": [dict(STOREYS)], "refs": 0}
        said = write_tools.call(changes, "create_run", {**run_of, "path": path})
        assert len(said.get("refs") or []) == parts, said
        wall = write_tools.call(changes, "create_wall", {k: v for k, v in WALL.items() if k != "tool"})
        steps = [{k: v for k, v in op.items() if k not in ("ref", "refs")} for op in changes["ops"]]
        assert ops_problem(steps) is None
        model = new_model()
        answer = run(model, steps, proposer="anna")
        assert answer["failed"] is None, answer
        assert set(answer["created"]) == {*said["refs"], wall["ref"]}
        kinds = [made(model, answer, ref).is_a() for ref in said["refs"]]
        assert kinds == sorted(kinds, key=["IfcPipeSegment", "IfcPipeFitting", "IfcDistributionPort"].index), kinds
        assert made(model, answer, wall["ref"]).is_a("IfcWall")


def test_what_a_run_is_connected_to_is_told() -> None:
    """The element whose open port a run begins at is changed too, and its team is asked."""
    model = new_model()
    first = run(model, [STOREYS, {"tool": "create_run", "storey": "Level 1", "ifc_class": "IfcPipeSegment",
        "path": [[0, 0], [4, 0]], "shape": {"profile": "circle", "radius": 0.05}}], proposer="anna")  # fmt: skip
    assert first["failed"] is None, first
    end = made(model, first, "new-3").GlobalId
    step = {"tool": "create_run", "storey": "Level 1", "ifc_class": "IfcPipeSegment", "path": [[4, 0], [4, 3]],
            "shape": {"profile": "circle", "radius": 0.05}, "from_port": end}  # fmt: skip
    assert ops_problem([step]) is None
    answer = run(model, [step], proposer="anna")
    assert answer["failed"] is None, answer
    assert end in {*answer["objects"], *answer["reached"]}, answer
