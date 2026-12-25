# This file was generated with the assistance of an AI coding tool.
from fastapi.testclient import TestClient

from dataregium import __version__
from dataregium.ui.i18n import LANGUAGES


def test_healthz_reports_version(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_readyz_is_503_without_database(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "graph": "unavailable", "store": "shared"}


def test_index_points_to_docs_and_versions(client: TestClient) -> None:
    response = client.get("/")
    assert response.headers["content-type"].startswith("text/html")
    assert "/docs" in response.text and "/foundation/versions" in response.text


def test_every_page_says_dataregium_and_the_version_in_any_language(client: TestClient) -> None:
    for lang in LANGUAGES:
        page = client.get("/signin", params={"lang": lang}).text
        assert '<span class="brand__name">Dataregium</span>' in page, lang
        assert f'<span class="brand__version">{__version__}</span>' in page, lang


def test_openapi_document_is_served(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "Dataregium OpenCDE server"
    assert schema["info"]["license"]["name"] == "AGPL-3.0-or-later"
