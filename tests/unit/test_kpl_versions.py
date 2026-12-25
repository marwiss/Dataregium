# This file was generated with the assistance of an AI coding tool.
"""An IFC version's control plans (F266 d, F268 a): an IfcWorkPlan's GlobalId expanded to the plan topic's UUID, and
the worker's reading of the plans."""

from __future__ import annotations

import uuid

import pytest

from dataregium.kpl.versions import expand


def test_a_global_id_expands_to_the_uuid_it_encodes() -> None:
    ifcopenshell_guid = pytest.importorskip("ifcopenshell.guid", reason="the ifc-db extra is not installed")
    for _ in range(50):
        made = uuid.uuid4()
        assert expand(ifcopenshell_guid.compress(made.hex)) == str(made)
    assert expand("0" * 22) == str(uuid.UUID(int=0))
    for wrong in ("4" + "0" * 21, "0" * 21, "0" * 21 + "!", "0" * 23, ""):
        with pytest.raises(ValueError):
            expand(wrong)


def test_the_worker_names_the_work_plans_and_nothing_else() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell.api.root

    from dataregium.ifcgraph.work_plans import MAX_PLANS, work_plans
    from tests.unit.test_ifc_ops import new_model

    model = new_model()
    assert work_plans(model) == []
    plans = [ifcopenshell.api.root.create_entity(model, ifc_class="IfcWorkPlan", name=f"P{n}") for n in range(25)]
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcWorkSchedule", name="Not a plan")
    assert work_plans(model) == [plan.GlobalId for plan in plans][:MAX_PLANS]


def test_the_verifikats_own_signature_routes_are_gone_and_the_rest_stay() -> None:
    """F266 d, SA-254: the JWS in BCF replaced them; the projects and the properties stay."""
    from fastapi.routing import APIRoute

    from dataregium.kpl.routes import router

    routes = {(next(iter(r.methods)), r.path) for r in router.routes if isinstance(r, APIRoute)}
    assert routes == {
        ("GET", "/kpl/1.0/projects"),
        ("GET", "/kpl/1.0/projects/{project_id}/topics/{topic_id}/properties"),
        ("PUT", "/kpl/1.0/projects/{project_id}/topics/{topic_id}/properties"),
    }
