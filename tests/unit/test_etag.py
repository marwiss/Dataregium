# This file was generated with the assistance of an AI coding tool.
"""The ETag middleware: a JSON GET gets the ETag of its body, unless its route set one of its own, which then answers
If-None-Match; a route's ETag is what its If-Match is checked against (the information containers, ADR 0035)."""

from __future__ import annotations

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from dataregium.etag import ETagMiddleware, etag_for


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(ETagMiddleware)

    @app.get("/documents/derived")
    def derived() -> dict[str, int]:
        return {"a": 1}

    @app.get("/documents/own")
    def own(response: Response) -> dict[str, int]:
        response.headers["ETag"] = '"mine"'
        return {"a": 1}

    return app


def test_a_routes_own_etag_stands_and_the_rest_get_their_bodys() -> None:
    client = TestClient(_app())
    derived = client.get("/documents/derived")
    assert derived.headers["etag"] == etag_for(derived.content)
    own = client.get("/documents/own")
    assert own.headers["etag"] == '"mine"'
    again = client.get("/documents/own", headers={"If-None-Match": '"mine"'})
    assert again.status_code == 304 and again.headers["etag"] == '"mine"'
    assert client.get("/documents/own", headers={"If-None-Match": etag_for(own.content)}).status_code == 200
