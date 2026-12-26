# This file was generated with the assistance of an AI coding tool.
"""A version the server merged says in its metadata what does not follow its forms: one side measured the wall, the
other raised it. A version that is no merge, or that the client merged, says nothing."""

from __future__ import annotations

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, login_as
from tests.integration.test_git_repos import _metadata, _upload
from tests.integration.test_web_signin import web_sign_in
from tests.measured_wall_support import models

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")


def test_a_merged_version_says_what_does_not_follow_its_forms(merging: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = merging
    assert client.get("/.well-known/dataregium").json()["extensions"]["git"]["stale_values"] is True
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    wall, plain, measured, raised, _both = models()
    file: dict[str, Any] = {"file_name": "model.ifc"}
    first = _upload(client, world, editor, file, plain, "1")
    on_first = {**file, "document_id": first["document_id"], "base_version_index": 1}
    second = _upload(client, world, editor, on_first, measured, "2")
    third = _upload(client, world, editor, on_first, raised, "3")

    until = time.monotonic() + 120
    while "ifc_stale_values" not in (named := _metadata(client, editor, third)) and time.monotonic() < until:
        assert "ifc_stale_untried" not in named, named
        time.sleep(0.5)
    assert named["merged_with_version_index"] == ["2"]
    assert (named["ifc_stale_values"], named["ifc_stale_elements"]) == (["1"], [wall])
    for version in (first, second):
        assert not [name for name in _metadata(client, editor, version) if name.startswith("ifc_stale")]
