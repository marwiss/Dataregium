# This file was generated with the assistance of an AI coding tool.
"""A GitHub App as the mirror's credentials (ADR 0032, F206 c): a token per push, for one repository, for an hour.

The server signs a JSON Web Token of ten minutes with the app's private key (RS256, with ``cryptography``, which the
mirror already has), asks GitHub for the app's installation on the repository, and for an installation token limited to
that repository and to writing its contents. The token lives only for the push; neither it, the JWT nor the key is
logged, stored or shown, and only api.github.com is asked, over https.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from dataregium.timeutil import now as clock

API = "https://api.github.com"
HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Dataregium"}
#: GitHub refuses a JWT that lives longer than ten minutes, and one dated in the future; a minute of leeway for clocks.
LIFETIME = 540
LEEWAY = 60
TIMEOUT = 20.0
#: GitHub's names of owners and repositories, which go into the API's paths.
_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,99})")


class AppRefused(RuntimeError):
    """GitHub, or the app's configuration, refused a token; the words never hold a token or the key."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def jwt(app_id: int, key_pem: bytes, now: float | None = None) -> str:
    """The app's JSON Web Token: issued a minute back, for nine minutes, signed RS256 with the app's key."""
    key = serialization.load_pem_private_key(key_pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise AppRefused("the GitHub App's key is not an RSA private key")
    moment = int(now if now is not None else clock().timestamp())
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = {"iat": moment - LEEWAY, "exp": moment + LIFETIME, "iss": str(app_id)}
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    signed = f"{header}.{body}".encode("ascii")
    return f"{header}.{body}.{_b64(key.sign(signed, padding.PKCS1v15(), hashes.SHA256()))}"


def repository_of(url: str) -> tuple[str, str]:
    """The owner and the name of a GitHub repository from its checked https address."""
    parts = urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "").lower() != "github.com":
        raise AppRefused("the GitHub App pushes to https://github.com alone")
    segments = [segment for segment in parts.path.split("/") if segment]
    if len(segments) != 2:
        raise AppRefused("a GitHub repository's address is https://github.com/<owner>/<name>")
    owner, name = segments[0], segments[1].removesuffix(".git")
    if not (_NAME.fullmatch(owner) and _NAME.fullmatch(name)):
        raise AppRefused("a GitHub owner or repository name has letters, digits, '.', '_' and '-' alone")
    return owner, name


async def installation_token(
    app_id: int, key_file: Path, url: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> str:
    """A token of the app's installation on the repository at ``url``, limited to it and to writing its contents."""
    owner, name = repository_of(url)
    try:
        key_pem = await asyncio.to_thread(key_file.read_bytes)
    except OSError:
        raise AppRefused("the GitHub App's key file cannot be read") from None
    bearer = {"Authorization": f"Bearer {jwt(app_id, key_pem)}", **HEADERS}
    async with httpx.AsyncClient(base_url=API, timeout=TIMEOUT, follow_redirects=False, transport=transport) as client:
        found = await client.get(f"/repos/{owner}/{name}/installation", headers=bearer)
        if found.status_code != 200:
            raise AppRefused(f"the app is not installed on {owner}/{name} (GitHub answered {found.status_code})")
        installation = _number(found.json(), "id")
        made = await client.post(
            f"/app/installations/{installation}/access_tokens",
            headers=bearer,
            json={"repositories": [name], "permissions": {"contents": "write", "metadata": "read"}},
        )
        if made.status_code != 201:
            raise AppRefused(f"GitHub gave no token for {owner}/{name} (it answered {made.status_code})")
        token = made.json().get("token")
    if not isinstance(token, str) or not token:
        raise AppRefused("GitHub's answer held no token")
    return token


async def revoke(token: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Give an installation's token back once its push is done, so that it does not live out its hour. A failure
    is nothing to stop for: the token ends within the hour anyway."""
    headers = {"Authorization": f"Bearer {token}", **HEADERS}
    try:
        async with httpx.AsyncClient(
            base_url=API, timeout=TIMEOUT, follow_redirects=False, transport=transport
        ) as client:
            await client.delete("/installation/token", headers=headers)
    except httpx.HTTPError:
        return


def _number(body: Any, key: str) -> int:
    value = body.get(key) if isinstance(body, dict) else None
    if not isinstance(value, int):
        raise AppRefused("GitHub's answer was not the expected one")
    return value
