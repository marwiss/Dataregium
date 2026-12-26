# This file was generated with the assistance of an AI coding tool.
"""A wall of IFC4 and its base quantities, for the tests of what a merge leaves behind: one side measures the wall,
the other raises it, and the merged file says the height it no longer has."""

from __future__ import annotations


def models() -> tuple[str, bytes, bytes, bytes, bytes]:
    """The wall's GlobalId, the file, the file with the wall measured, with it raised, and with both."""
    import ifcopenshell
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.pset
    import ifcopenshell.api.root
    import ifcopenshell.api.spatial
    import ifcopenshell.api.unit

    api = ifcopenshell.api
    model = ifcopenshell.file(schema="IFC4")
    project = api.root.create_entity(model, "IfcProject", name="Project")
    api.unit.assign_unit(model, length={"is_metric": True, "raw": "METRES"})
    context = api.context.add_context(model, "Model")
    body = api.context.add_context(model, "Model", "Body", "MODEL_VIEW", parent=context)
    storey = api.root.create_entity(model, "IfcBuildingStorey", name="1")
    api.aggregate.assign_object(model, products=[storey], relating_object=project)
    wall = api.root.create_entity(model, "IfcWall", name="W-1")
    api.spatial.assign_container(model, products=[wall], relating_structure=storey)
    api.geometry.edit_object_placement(model, wall)
    form = api.geometry.add_wall_representation(model, body, length=5.0, height=3.0, thickness=0.2)
    api.geometry.assign_representation(model, wall, form)
    solid = model.by_type("IfcExtrudedAreaSolid")[0]

    def written() -> bytes:
        return model.to_string().encode("ascii")

    def raise_to(height: float) -> bytes:
        solid.Depth = height
        return written()

    plain = written()
    raised = raise_to(3.5)
    raise_to(3.0)
    quantities = api.pset.add_qto(model, wall, "Qto_WallBaseQuantities")
    api.pset.edit_qto(model, quantities, properties={"Height": 3.0, "Length": 5.0})
    measured = written()
    return wall.GlobalId, plain, measured, raised, raise_to(3.5)
