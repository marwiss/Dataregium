# This file was generated with the assistance of an AI coding tool.
"""The GitHub App as the mirror's credentials (F206 c): the JWT, the repository's address and the installation token."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from dataregium.repos.github_app import AppRefused, installation_token, jwt, repository_of, revoke
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test

APP_ID = 5970423  # the app's id is not a secret; its key is the test's own


def _key(tmp_path: Path) -> tuple[Path, rsa.RSAPrivateKey]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path = tmp_path / "app.pem"
    path.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return path, key


def _part(text: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))


def test_the_jwt_is_rs256_for_nine_minutes_and_verifies_with_the_apps_key(tmp_path: Path) -> None:
    path, key = _key(tmp_path)
    token = jwt(APP_ID, path.read_bytes(), now=1_000_000)
    header, claims, signature = token.split(".")
    assert _part(header) == {"alg": "RS256", "typ": "JWT"}
    assert _part(claims) == {"iat": 1_000_000 - 60, "exp": 1_000_000 + 540, "iss": str(APP_ID)}
    raw = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
    key.public_key().verify(raw, f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())


def test_only_a_github_repositorys_address_names_owner_and_name() -> None:
    assert repository_of("https://github.com/marwiss/Dataregium-spegelprov.git") == ("marwiss", "Dataregium-spegelprov")
    for wrong in (
        "https://gitlab.com/marwiss/plans",
        "http://github.com/marwiss/plans",
        "https://github.com/marwiss",
        "https://github.com/marwiss/plans/extra",
        "https://github.com/mar%2Fwiss/plans",
    ):
        with pytest.raises(AppRefused):
            repository_of(wrong)


def test_the_token_is_asked_for_one_repository_and_writing_its_contents(tmp_path: Path) -> None:
    path, _key_object = _key(tmp_path)
    asked: list[tuple[str, str, dict | None, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        asked.append((request.method, request.url.path, body, request.headers["authorization"]))
        if request.url.path == "/repos/marwiss/plans/installation":
            return httpx.Response(200, json={"id": 77})
        return httpx.Response(201, json={"token": "ghs_the-installations-token", "expires_at": "2026-11-29T00:00:00Z"})

    token = asyncio.run(
        installation_token(APP_ID, path, "https://github.com/marwiss/plans", transport=httpx.MockTransport(answer))
    )
    assert token == "ghs_the-installations-token"
    assert [(method, url) for method, url, _, _ in asked] == [
        ("GET", "/repos/marwiss/plans/installation"),
        ("POST", "/app/installations/77/access_tokens"),
    ]
    assert asked[1][2] == {"repositories": ["plans"], "permissions": {"contents": "write", "metadata": "read"}}
    assert all(auth.startswith("Bearer ey") for *_, auth in asked), "the app's JWT, never a stored token"


def test_a_refusal_says_what_without_any_token(tmp_path: Path) -> None:
    path, _key_object = _key(tmp_path)
    missing = httpx.MockTransport(lambda request: httpx.Response(404, json={"message": "Not Found"}))
    with pytest.raises(AppRefused, match="not installed on marwiss/plans") as caught:
        asyncio.run(installation_token(APP_ID, path, "https://github.com/marwiss/plans", transport=missing))
    assert "ey" not in str(caught.value) and "BEGIN" not in str(caught.value)
    with pytest.raises(AppRefused, match="key file cannot be read"):
        asyncio.run(installation_token(APP_ID, tmp_path / "none.pem", "https://github.com/marwiss/plans"))


def test_the_app_is_on_only_with_the_mirrors_github_and_its_id_and_key(tmp_path: Path) -> None:
    on = {
        "store_url": "postgresql://x@127.0.0.1:9/x",
        "git_enabled": True,
        "git_remotes_enabled": True,
        "git_remote_hosts": ["github.com"],
        "git_github_app_id": APP_ID,
        "git_github_app_key_file": tmp_path / "app.pem",
    }
    assert make_settings(tmp_path, **on).github_app_on
    assert not make_settings(tmp_path, **{**on, "git_github_app_key_file": None}).github_app_on
    assert not make_settings(tmp_path, **{**on, "git_remote_hosts": ["gitlab.com"]}).github_app_on
    assert not make_settings(tmp_path, **{**on, "git_remotes_enabled": False}).github_app_on


def test_the_token_is_given_back_after_the_push_and_a_failure_is_no_stop() -> None:
    """The security review's L5: the installation's token goes back at once rather than living out its hour."""
    asked: list[tuple[str, str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append((request.method, request.url.path, request.headers["authorization"]))
        return httpx.Response(204)

    asyncio.run(revoke("ghs_the-installations-token", transport=httpx.MockTransport(answer)))
    assert asked == [("DELETE", "/installation/token", "Bearer ghs_the-installations-token")]

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    asyncio.run(revoke("ghs_x", transport=httpx.MockTransport(broken)))  # no exception
