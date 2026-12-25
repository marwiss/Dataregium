# This file was generated with the assistance of an AI coding tool.
"""The web session's cookie: on https it is ``__Host-``, Secure, HttpOnly, SameSite=Strict with ``Path=/`` and no
``Domain``, so that neither a subdomain nor plain http can set or overwrite it; on http, as in development, it keeps
its plain name, since a browser keeps no Secure cookie there."""

from __future__ import annotations

import pytest
from starlette.responses import Response

from dataregium.store.accounts.sessions import clear_session_cookie, cookie_name, set_session_cookie
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test

pytestmark = pytest.mark.security


def test_on_https_the_session_cookie_is_a_host_cookie() -> None:
    settings = make_settings(public_url="https://cde.example.org")
    response = Response()
    set_session_cookie(response, "token", settings)
    cookie = response.headers["set-cookie"]
    assert cookie_name(settings) == "__Host-dataregium_session" and cookie.startswith(
        "__Host-dataregium_session=token;"
    )
    lowered = cookie.lower()
    assert "secure" in lowered and "httponly" in lowered and "samesite=strict" in lowered and "path=/" in lowered
    assert "domain=" not in lowered
    cleared = Response()
    clear_session_cookie(cleared, settings)
    gone = cleared.headers["set-cookie"].lower()
    assert gone.startswith("__host-dataregium_session=") and "max-age=0" in gone and "secure" in gone, "deleted as set"


def test_on_http_the_session_cookie_keeps_its_plain_name() -> None:
    settings = make_settings(public_url="http://testserver")
    response = Response()
    set_session_cookie(response, "token", settings)
    cookie = response.headers["set-cookie"]
    assert cookie_name(settings) == "dataregium_session" and cookie.startswith("dataregium_session=token;")
    assert "secure" not in cookie.lower()
