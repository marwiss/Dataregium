# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a revision's status (ADR 0039, F265 a) against misuse: the routes want a token first, a
revision id is a plain id and never a path, the request gives nothing to the signed text, and a revision's text names
its kind, so that the key that signs control plans' verifikat cannot be made to vouch for one as the other."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.documents import routes_revision_signatures
from dataregium.kpl import routes as kpl_routes
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings

pytestmark = pytest.mark.security


def test_the_routes_want_a_token_first_and_a_plain_revision_id(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        url = f"/documents/1.0/projects/{'0' * 32}/containers/{'1' * 32}/revisions/{'2' * 32}/signature"
        assert client.get(url).status_code == 401
        assert client.post(url).status_code == 401
        for hostile in ("..%2F..%2Fetc", "a%20b", "x" * 65, "%27%20OR%201%3D1"):
            wrong = url.replace("2" * 32, hostile)
            assert client.post(wrong).status_code in (401, 404, 422), hostile


def test_the_signed_text_is_the_servers_and_names_its_kind() -> None:
    """The route takes no body, and its signed text is built from the stored revision and names its kind; a
    verifikat's names none, so a client that checks ``kind`` first never takes one for the other."""
    source = inspect.getsource(routes_revision_signatures.revision_sign)
    tree = ast.parse(source.strip())
    function = tree.body[0]
    assert isinstance(function, ast.AsyncFunctionDef)
    taken = {argument.arg for argument in function.args.args}
    assert taken == {
        "request", "principal", "project_id", "document_id", "revision_id", "users", "postgres", "settings",
        "audit_log",
    }, "no body, no query"  # fmt: skip
    assert "request.json" not in source and "request.body" not in source
    assert routes_revision_signatures.KIND == "container_revision_status" and '"kind": KIND' in source
    assert "kind" in _signed_keys(routes_revision_signatures.revision_sign)
    assert "kind" not in _signed_keys(kpl_routes.sign_comment), "a verifikat v1 has no kind"


def _signed_keys(route: object) -> set[str]:
    """The keys of the object a route hands to ``signing.canonical``."""
    tree = ast.parse(inspect.getsource(route).strip())  # ty: ignore[invalid-argument-type]
    (call,) = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "canonical"
    ]
    (given,) = call.args
    assert isinstance(given, ast.Dict)
    return {key.value for key in given.keys if isinstance(key, ast.Constant)}
