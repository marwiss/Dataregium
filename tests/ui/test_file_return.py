# This file was generated with the assistance of an AI coding tool.
"""The way back for an app opened as a file, in a real browser (F322 b, ADR 0049): a file gets the answer once and only
after the person's yes; a web page never does. No database is needed: the page reads none."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from dataregium.main import create_app
from tests.conftest import test_settings as make_settings

_playwright = pytest.importorskip("playwright.sync_api", reason="browser tests need `uv sync --group ui`")

pytestmark = pytest.mark.ui

ANSWER = "/return-to-file?code=c-1&state=s-1"
# The app's side: it says that it is there, and notes what it is sent and from where.
APP = """<!doctype html><title>app</title><script>
const got = [];
addEventListener("message", (event) => {
  got.push({ ...event.data, origin: event.origin });
  if (QUIET) return;
  if (event.data.type === "dataregium-file-hello") {
    event.source.postMessage({ type: "dataregium-file-here", id: "another" }, event.origin);
    event.source.postMessage({ type: "dataregium-file-here", id: event.data.id }, event.origin);
    event.source.postMessage({ type: "dataregium-file-here", id: event.data.id }, event.origin);
  } else event.source.postMessage({ type: "dataspatium-oauth-ack", id: event.data.id }, event.origin);
});
</script>"""


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    url = f"http://127.0.0.1:{port}"
    settings = make_settings(tmp_path_factory.mktemp("data"), public_url=url)
    app = create_app(settings.model_copy(update={"file_return_enabled": True}), startup_wait_seconds=0)
    running = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=running.run, daemon=True)
    thread.start()
    until = time.monotonic() + 30
    while not running.started and time.monotonic() < until:
        time.sleep(0.05)
    yield url
    running.should_exit = True
    thread.join(10)


@pytest.fixture(scope="module")
def browser() -> Iterator[object]:
    with _playwright.sync_playwright() as playwright:
        started = playwright.chromium.launch()
        yield started
        started.close()


def _opened(browser, address: str, server: str):
    page = browser.new_context(locale="en-GB").new_page()
    page.goto(address)
    with page.expect_popup() as popup:
        page.evaluate("url => { window.open(url, 'signin', 'popup,width=500,height=600'); }", server + ANSWER)
    popup.value.wait_for_selector("[data-answer=yes]")
    return page, popup.value


def _file(tmp_path: Path, quiet: str = "false") -> str:
    app = tmp_path / "app.html"
    app.write_text(APP.replace("QUIET", quiet), encoding="utf-8")
    return app.as_uri()


def test_a_file_gets_the_answer_once_after_a_yes(browser, server: str, tmp_path: Path) -> None:
    page, popup = _opened(browser, _file(tmp_path), server)
    assert popup.url == f"{server}/return-to-file", "the code is out of the address bar"
    assert page.evaluate("got.length") == 0, "nothing before the yes"
    with popup.expect_event("close"):
        popup.click("[data-answer=yes]")
    got = page.evaluate("got")
    assert [message["type"] for message in got] == ["dataregium-file-hello", "dataspatium-oauth-callback"]
    assert got[1]["url"] == server + ANSWER and got[1]["id"] == got[0]["id"]
    assert {message["origin"] for message in got} == {server}


def test_a_no_sends_nothing(browser, server: str, tmp_path: Path) -> None:
    page, popup = _opened(browser, _file(tmp_path), server)
    popup.click("[data-answer=no]")
    popup.wait_for_selector("[data-step=refused]:visible")
    assert page.evaluate("got") == []


def test_a_web_page_never_gets_the_answer(browser, server: str, tmp_path: Path) -> None:
    """Another website that opens the sign-in and answers just as the app does has an origin of its own."""
    context = browser.new_context(locale="en-GB")
    site = "http://localhost:8099"
    context.route(
        f"{site}/**", lambda route: route.fulfill(content_type="text/html", body=APP.replace("QUIET", "false"))
    )
    page = context.new_page()
    page.goto(f"{site}/")
    with page.expect_popup() as opened:
        page.evaluate("url => { window.open(url, 'signin', 'popup'); }", server + ANSWER)
    popup = opened.value
    popup.click("[data-answer=yes]")
    popup.wait_for_selector("[data-step=lost]:visible", timeout=15000)
    assert [message["type"] for message in page.evaluate("got")] == ["dataregium-file-hello"]


def test_an_app_that_is_gone_is_said_in_plain_words(browser, server: str) -> None:
    page = browser.new_context(locale="en-GB").new_page()
    page.goto(server + ANSWER)
    page.wait_for_selector("[data-step=lost]:visible")
    assert "c-1" not in page.content()
