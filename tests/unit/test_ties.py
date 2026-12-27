# This file was generated with the assistance of an AI coding tool.
"""The rules over several instances after a merge (F288 a, SA-284): what each side kept and the merged file breaks."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

import pytest

from dataregium.ids import new_id
from dataregium.repos import threeway
from dataregium.storage import LocalStorage, make_key
from tests.conftest import FIXTURES_DIR
from tests.conftest import test_settings as make_settings

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

from dataregium.ifcgraph.service import IfcGraphService
from dataregium.ifcgraph.ties import broken

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALL = "1Xezbq735AdBO_4DerG66G"


def _side(path: Path, status: str, material: str) -> None:
    """The model with a set `Status` and a second material on the first wall, as one user gives them: the wall had
    a material already, so that each side breaks the rule of one material itself."""
    import ifcopenshell
    import ifcopenshell.api.material
    import ifcopenshell.api.pset
    import ifcopenshell.guid

    model = ifcopenshell.open(str(MODEL))
    wall = model.by_guid(WALL)
    pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Status")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Status": status})
    made = ifcopenshell.api.material.add_material(model, name=material)
    model.create_entity("IfcRelAssociatesMaterial", ifcopenshell.guid.new(), None, None, None, [wall], made)
    model.write(str(path))


@pytest.mark.skipif(not threeway.available(), reason="IFC Three-Way Merge comes with the ifc-db extra")
def test_two_sides_giving_one_wall_a_set_of_one_name_tie_it_twice(tmp_path: Path) -> None:
    base, latest, ours = tmp_path / "base.ifc", tmp_path / "latest.ifc", tmp_path / "ours.ifc"
    base.write_bytes(MODEL.read_bytes())
    _side(latest, "NEW", "Brick")
    _side(ours, "EXISTING", "Concrete")
    with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
        done = asyncio.run(
            threeway.merge(
                base=base, ours=ours, theirs=latest, folder=Path(folder), storage=tmp_path, seconds=60, memory_mb=4096
            )
        )
        assert done.path is not None and not done.conflicts
        merged = tmp_path / "merged.ifc"
        merged.write_bytes(done.path.read_bytes())
    rows = {row["key"]: row for row in broken(merged, latest, ours)}
    assert set(rows) == {f"{WALL}/Status"}, "the second material is each side's own, and not reported"
    status = rows[f"{WALL}/Status"]
    assert (status["op"], status["reason"], status["attribute"], status["base"]) == ("tie", "same-tie", None, None)
    assert (status["guid"], status["entity"]) == (WALL, "IfcWallStandardCase")
    assert status["theirs"]["values"] == ["Status = NEW"] and status["ours"]["values"] == ["Status = EXISTING"]
    assert broken(latest, latest, ours) == [], "a side's own file breaks nothing"
    assert broken(merged, merged, ours) == [], "a rule one side already broke is not reported"


async def test_a_save_does_not_wait_for_the_checks_in_the_background(tmp_path: Path) -> None:
    """The check of the version before took 21 s on 14 MB, and a merge of one second waited for it."""
    storage = LocalStorage(tmp_path / "stored")
    service = IfcGraphService(object(), storage, make_settings(tmp_path))  # type: ignore[arg-type]
    key = make_key("documents", new_id())
    storage.path(key).parent.mkdir(parents=True, exist_ok=True)
    storage.path(key).write_bytes(MODEL.read_bytes())
    asked = [{"guid": WALL, "path": None, "attribute": "Name", "op": "set", "old": None, "new": None}]
    async with service._lock:  # a check at work
        async with asyncio.timeout(60):
            assert await service.ties(MODEL, MODEL, MODEL) == []
            assert len(await service.values_of(key, "model.ifc", asked)) == 1
