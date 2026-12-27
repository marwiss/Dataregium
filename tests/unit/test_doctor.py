# This file was generated with the assistance of an AI coding tool.
"""`dataregium doctor`: the clock (SNTP parsing, no network needed), the headers, and the command itself."""

import struct
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from dataregium.admin import doctor
from dataregium.admin.doctor import (
    NTP_EPOCH_OFFSET,
    Check,
    backup_check,
    clock_check,
    headers_check,
    listen_check,
    ntp_offset_from_response,
    ntp_offset_seconds,
)
from dataregium.cli import app
from dataregium.timeutil import now
from tests.conftest import test_settings as settings_for_tests


def _response(server_unix_time: float) -> bytes:
    seconds = int(server_unix_time)
    fraction = int((server_unix_time - seconds) * 2**32)
    return bytes(40) + struct.pack("!II", seconds + NTP_EPOCH_OFFSET, fraction)


def test_offset_is_measured_against_the_middle_of_the_round_trip() -> None:
    sent, received = 1_000_000.0, 1_000_000.2
    assert ntp_offset_from_response(_response(1_000_000.1), sent, received) == pytest.approx(0.0, abs=1e-6)
    assert ntp_offset_from_response(_response(1_000_003.6), sent, received) == pytest.approx(3.5, abs=1e-6)
    assert ntp_offset_from_response(b"short", sent, received) is None


async def test_unreachable_server_and_no_server_do_not_fail_the_check() -> None:
    assert ntp_offset_seconds("127.0.0.1", timeout=0.2) is None  # nothing listens on UDP 123 here, or it is refused

    nothing = await clock_check("")
    assert nothing.ok and nothing.detail.startswith("not checked")


GOOD_HEADERS = {
    "x-content-type-options": "nosniff",
    "content-security-policy": "default-src 'none'",
    "referrer-policy": "no-referrer",
}


def _answering(headers: dict[str, str]) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _request: httpx.Response(200, headers=headers))


async def test_the_headers_check_names_what_is_missing() -> None:
    settings = settings_for_tests()
    assert (await headers_check(settings, _answering(GOOD_HEADERS))).ok
    partial = await headers_check(settings, _answering({"referrer-policy": "no-referrer"}))
    assert not partial.ok
    assert "x-content-type-options" in partial.detail and "content-security-policy" in partial.detail


async def test_production_also_wants_hsts_from_the_proxy() -> None:
    settings = settings_for_tests(
        environment="production", public_url="https://cde.example.org", graph_password="x" * 20
    )
    assert not (await headers_check(settings, _answering(GOOD_HEADERS))).ok
    with_hsts = {**GOOD_HEADERS, "strict-transport-security": "max-age=31536000"}
    assert (await headers_check(settings, _answering(with_hsts))).ok


async def test_no_server_is_not_a_failure_but_a_bad_certificate_is() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def bad_certificate(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate has expired", request=request)

    nobody = await headers_check(settings_for_tests(), httpx.MockTransport(refuse))
    assert nobody.ok and nobody.detail.startswith("not checked")
    assert not (await headers_check(settings_for_tests(), httpx.MockTransport(bad_certificate))).ok


def test_the_command_reports_every_check_and_fails_without_a_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for name, value in {
        "ENVIRONMENT": "development",
        "TIER": "experimental",  # its own data in the graph (F75 b)
        "PUBLIC_URL": "http://127.0.0.1:9",
        "GRAPH_URI": "bolt://127.0.0.1:9",
        "GRAPH_PASSWORD": "not-the-password-of-anything",
        "GRAPH_CONNECT_TIMEOUT_SECONDS": "1",
        "NTP_SERVER": "",
        "DATA_DIR": str(tmp_path),
    }.items():
        monkeypatch.setenv(f"DATAREGIUM_{name}", value)
    result = CliRunner().invoke(app, ["doctor"])
    assert result.exit_code == 1, result.output
    for line in (
        "OK      Public URL",
        "FAIL    Graph database",
        "FAIL    Schema",
        "OK      Storage",
        "OK      CORS",
        "OK      Security headers: not checked",
        "OK      Clock against NTP: not checked",
    ):
        assert line in result.output, result.output


def test_a_check_speaks_the_language_it_is_asked_for_and_english_elsewhere() -> None:
    check = Check("rate_limits", True, "rate_limits_on")
    assert check.name == "Rate limits" and check.detail == "enabled", "the command line and the administration API"
    assert check.name_in("sv") == "Gränser för antal anrop" and check.detail_in("sv") == "påslagna"
    filled = Check("headers", True, "headers_present", {"url": "https://cde.example.org/healthz"})
    assert filled.detail_in("is") == "til staðar á https://cde.example.org/healthz"
    assert Check("version", True, value="2.5.0").detail_in("fi") == "2.5.0"


def test_the_local_engine_is_told_where_it_listens(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """F77 a: on the loopback, on its container's own interfaces, or a failure for the setting outside a container,
    which serve refuses."""
    local = {"environment": "local", "public_url": "http://127.0.0.1:8000", "cors_origins": ["null"]}
    monkeypatch.setattr(doctor, "in_a_container", lambda: False)
    loopback = listen_check(settings_for_tests(tmp_path, **local, local_in_container=False))
    assert loopback.ok and loopback.detail == "on the loopback only"
    outside = listen_check(settings_for_tests(tmp_path, **local, local_in_container=True))
    assert not outside.ok and "runs in no container" in outside.detail
    monkeypatch.setattr(doctor, "in_a_container", lambda: True)
    inside = listen_check(settings_for_tests(tmp_path, **local, local_in_container=True))
    assert inside.ok and inside.detail.startswith("on its container's own interfaces")
    assert outside.detail_in("sv").startswith("DATAREGIUM_LOCAL_IN_CONTAINER är satt")


def test_the_command_checks_only_what_its_process_serves(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """ADR 0033: the geodata module's process beside the OpenCDE server runs its own rows and reads the files it is
    given read-only, without the OpenCDE server's rows (L-216); without --role the process serves everything."""
    monkeypatch.setenv("DATAREGIUM_ROLES", "[]")  # recorded, so that what --role sets is undone after the test
    monkeypatch.delenv("DATAREGIUM_ROLES")
    for name, value in {
        "ENVIRONMENT": "development",
        "TIER": "bim-gis",
        "PUBLIC_URL": "http://127.0.0.1:9",
        "STORE_URL": "postgresql://dataregium@127.0.0.1:9/dataregium",
        "GRAPH_CONNECT_TIMEOUT_SECONDS": "1",
        "MODULES": '["cde","geo"]',
        "GIT_ENABLED": "true",
        "IFC_DB_ENABLED": "false",
        "NTP_SERVER": "",
        "DATA_DIR": str(tmp_path),
    }.items():
        monkeypatch.setenv(f"DATAREGIUM_{name}", value)
    geo = CliRunner().invoke(app, ["doctor", "--role", "geo"])
    assert "Geodata module" in geo.output and f"OK      Storage: {tmp_path} is readable" in geo.output, geo.output
    assert "APIs offered" not in geo.output and "Repositories of the projects" not in geo.output, geo.output
    monkeypatch.delenv("DATAREGIUM_ROLES")
    every = CliRunner().invoke(app, ["doctor"])
    for row in ("APIs offered", "Repositories of the projects", "Geodata module", f"{tmp_path} is writable"):
        assert row in every.output, every.output


def test_the_last_whole_backup_is_named_and_a_late_one_warned_of(tmp_path: Path) -> None:
    """F341 a: by the name a whole backup has; one that is being written, or was interrupted, does not count."""
    assert backup_check(settings_for_tests(tmp_path)).detail_key == "backup_unwatched"
    assert settings_for_tests(tmp_path, backup_dir="").backup_dir is None, "an empty line is not the current folder"
    settings = settings_for_tests(tmp_path, backup_dir=tmp_path / "backups")
    assert backup_check(settings).detail_key == "backup_unread"
    (tmp_path / "backups").mkdir()

    def make(days: float, before: str = "", after: str = "") -> None:
        name = f"dataregium-backup-{now() - timedelta(days=days):%Y%m%dT%H%M%SZ}"
        folder = tmp_path / "backups" / f"{before}{name}{after}"
        folder.mkdir()
        (folder / "manifest.json").write_bytes(b"x" * 1_500_000)

    make(0, before=".")
    none = backup_check(settings)
    assert none.detail_key == "backup_none" and none.warning and none.word == "WARN" and none.ok
    make(3)
    late = backup_check(settings)
    assert late.detail_key == "backup_late" and late.warning and "more than two days" in late.detail
    make(1, after=".tar.age")
    fine = backup_check(settings)
    assert fine.word == "OK" and fine.params["count"] == 2 and "1.5 MB, 2 kept" in fine.detail
