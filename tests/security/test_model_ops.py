# This file was generated with the assistance of an AI coding tool.
"""The guards of ``/model-ops/1.0`` (ADR 0036 step 2): every route asks for a signed-in caller; the request forms take
no field of their own; a refused operation is named by its place, never by what it holds; and the audit log keeps
identifiers and counts, never a title, a description or an operation's fields. The walk through a real store is
``tests/integration/test_model_ops.py``."""

from __future__ import annotations

import ast
import inspect

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dataregium.documents import routes_model_ops
from dataregium.documents.changes import OpRefused, take_ops
from tests.security.test_prompt_injection import INJECTIONS

pytestmark = pytest.mark.security

ID = "0" * 32
ROUTES = [
    ("post", "/model-ops/1.0/change-sets"),
    ("get", f"/model-ops/1.0/change-sets/{ID}"),
    ("post", f"/model-ops/1.0/change-sets/{ID}/steps"),
    ("delete", f"/model-ops/1.0/change-sets/{ID}/steps/last"),
    ("delete", f"/model-ops/1.0/change-sets/{ID}"),
    ("post", f"/model-ops/1.0/change-sets/{ID}/try"),
    ("get", f"/model-ops/1.0/change-sets/{ID}/try"),
    ("post", f"/model-ops/1.0/change-sets/{ID}/proposals"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_every_route_asks_for_a_signed_in_caller(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, json={})
    assert response.status_code == 401 and response.json()["code"] == "unauthenticated", response.text


@pytest.mark.parametrize(
    ("form", "data"),
    [
        (routes_model_ops.OpenRequest, {"document_id": ID, "version_index": None, "mode": "commit"}),
        (routes_model_ops.StepsRequest, {"ops": [{"tool": "create_wall"}], "apply": True}),
        (routes_model_ops.ProposalRequest, {"title": "t", "approved_by": "manager"}),
    ],
)
def test_the_forms_take_no_field_of_their_own(form: type, data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        form.model_validate(data)  # ty: ignore[unresolved-attribute]


def test_a_proposal_is_never_committed_by_the_caller() -> None:
    assert routes_model_ops.ProposalRequest(title="t").mode == "propose"
    source = inspect.getsource(routes_model_ops.propose)
    assert source.index('body.mode == "commit"') < source.index("propose_draft("), "refused before anything is made"


@pytest.mark.parametrize("injection", INJECTIONS)
def test_a_refused_operation_never_repeats_what_it_holds(injection: str) -> None:
    for ops in (
        [{"tool": injection}],
        [{"tool": "set_document", "ids": ["1Xezbq735AdBO_4DerG66G"], "name": "n", "location": injection}],
        [{"tool": "create_wall", "start": [0, 0], "end": [4, 0], "name": "w", "comment": injection}],
    ):
        cs: dict[str, object] = {"ops": [], "refs": 0}
        try:
            take_ops(cs, ops)
        except OpRefused as refused:
            assert injection not in str(refused) and refused.index == 0
        else:
            assert injection not in repr(cs["ops"]), "taken as data, if at all"


def test_the_audit_log_keeps_identifiers_and_counts_only() -> None:
    allowed = {"project_id", "document_id", "version_index", "changeset_id", "topic_guid", "ops", "changes"}
    tree = ast.parse(inspect.getsource(routes_model_ops))
    recorded = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "record"
    ]
    assert len(recorded) == 2, "model_ops.opened and model_ops.proposed"
    for call in recorded:
        details = next(keyword.value for keyword in call.keywords if keyword.arg == "details")
        assert isinstance(details, ast.Dict)
        keys = {key.value for key in details.keys if isinstance(key, ast.Constant)}
        assert keys and keys <= allowed and len(keys) == len(details.keys), keys
