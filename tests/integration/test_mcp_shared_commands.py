# This file was generated with the assistance of an AI coding tool.
"""The commands Dataspatium and the server have by one name (F824 a) through the MCP endpoint: a member tries a version
against an IDS of the project and against its schema and finds the clashes of two versions, and nobody outside the
project reaches any of it."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import build_world, login_as
from tests.integration.helpers import audited, set_policy
from tests.integration.test_ifc_clash import shifted_copy
from tests.integration.test_ifc_validation import upload
from tests.integration.test_mcp_server_query import bound, tool
from tests.integration.test_web_signin import web_sign_in

pytestmark = [
    pytest.mark.integration,
    pytest.mark.security,
    pytest.mark.parametrize("store_kind", ["postgres"], indirect=True),
]
pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")

IDS = """<ids xmlns="http://standards.buildingsmart.org/IDS"><info><title>Delivery</title></info><specifications>
<specification name="A roof" ifcVersion="IFC2X3"><applicability minOccurs="1" maxOccurs="unbounded"><entity><name>
<simpleValue>IFCROOF</simpleValue></name></entity></applicability><requirements/></specification>
</specifications></ids>"""


def _ok(answer: dict[str, Any]) -> dict[str, Any]:
    assert answer["isError"] is False, answer["content"][0]["text"]
    return answer["structuredContent"]


def test_a_member_checks_a_version_and_finds_the_clashes(settings: Settings, clean_database: None) -> None:
    settings = bim_settings(settings, mcp_enabled=True, ifcgraph_clash_enabled=True, ifcgraph_validate_uploads=False)
    world = build_world(settings)
    set_policy(settings, world.project_id, "cloud")
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        walls = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
        original = upload(client, world, editor, "walls.ifc", walls)["document_id"]
        moved = upload(client, world, editor, "walls-moved.ifc", shifted_copy())["document_id"]
        ids = upload(client, world, editor, "delivery.ids", IDS.encode())["document_id"]
        ai, outsider = bound(client, world, "viewer"), bound(client, world, "outsider")

        model = {"project_id": world.project_id, "document_id": original, "version_index": None}
        asked = model | {"ids": ids, "limit": None}
        tried = _ok(tool(client, ai, "check_ids", asked))
        assert (tried["title"], tried["status"], tried["failed"]) == ("Delivery", "fail", 1), tried
        assert [row["specification"] for row in tried["results"]] == ["A roof"]
        schema = _ok(tool(client, ai, "check_schema", model | {"express_rules": True, "limit": None}))
        assert schema["errors"] == 0 and schema["truncated"] is False, schema

        not_ids = tool(client, ai, "check_ids", asked | {"ids": moved})
        assert not_ids["content"][0]["text"] == "ids is not an IDS document"
        for name, arguments in (("check_ids", asked), ("check_schema", model | {"express_rules": None, "limit": 5})):
            refused = tool(client, outsider, name, arguments)
            assert refused["isError"] is True and "no project" in refused["content"][0]["text"], name
        no_such = tool(client, ai, "check_schema", model | {"version_index": 9, "express_rules": None, "limit": None})
        assert no_such["isError"] is True

        sides = {
            "a": {"document_id": original, "version_index": None, "types": None, "where": None},
            "b": {"document_id": moved, "version_index": None, "types": ["IfcWall"], "where": None},
        }
        clashes = {"project_id": world.project_id, "mode": "intersection", "tolerance": None, "clearance": None}
        clashes |= {"group_by": None, "group_limit": None}

        def done(answer: dict[str, Any]) -> dict[str, Any]:
            deadline = time.monotonic() + 300
            while answer["isError"] is False and "job" in (told := _ok(answer)):
                assert told["state"] in ("queued", "running") and time.monotonic() < deadline, told
                job = {"project_id": world.project_id, "job": told["job"], "wait_seconds": 20}
                answer = tool(client, ai, "get_job", job)
            return answer

        found = _ok(done(tool(client, ai, "find_clashes", clashes | sides | {"limit": 1})))
        assert "groups" not in found and "group" not in found["clashes"][0]
        assert found["count"] >= 1 and (found["set_a"], found["set_b"]) == (3, 3), found
        assert found["clashes"][0]["a"]["ifc_class"].startswith("IfcWall")
        (event,) = audited(settings, "mcp.clash.started")
        job = {"project_id": world.project_id, "job": json.loads(event["details"])["clash_id"], "wait_seconds": None}
        assert _ok(tool(client, ai, "get_job", job))["count"] == found["count"]
        assert tool(client, outsider, "get_job", job)["isError"] is True

        def narrowed(name: str) -> dict[str, Any]:
            where = {"storey": name, "system": None, "property": None}
            only = clashes | sides | {"a": sides["a"] | {"where": where}, "limit": 1}
            return done(tool(client, ai, "find_clashes", only | {"group_by": "element", "group_limit": 1}))

        refused = narrowed("No such storey")
        said = refused["content"][0]["text"]
        assert refused["isError"] is True and said.startswith("the model has no storey of that name; it has ")
        grouped = _ok(narrowed(said.split("; it has ")[1].split(", ")[0]))
        assert len(grouped["groups"]) == 1 and grouped["group_count"] >= 1, grouped
        assert grouped["groups"][0]["side"] in ("a", "b") and "group" in grouped["clashes"][0]
        assert tool(client, outsider, "find_clashes", clashes | sides | {"limit": None})["isError"] is True
