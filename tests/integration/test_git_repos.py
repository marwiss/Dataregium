# This file was generated with the assistance of an AI coding tool.
"""A git repository per project (ADR 0030, UL-48, fas 5.2): each version of a text file is a commit on its project's
main, made in the version's transaction, and a file that is not text gets none. PostgreSQL alone (F99 a)."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_documents_api import completion_status, save_metadata, start_upload, upload_file
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
GIT = shutil.which("git")
if GIT is None:
    pytest.skip("git is not installed", allow_module_level=True)


@pytest.fixture
def git_client(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    settings = settings.model_copy(update={"git_enabled": True})
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _git(settings: Settings, project_id: str, *args: str) -> str:
    repository = settings.data_dir / "git" / f"{project_id}.git"
    run = subprocess.run(  # noqa: S603
        [str(GIT), "--git-dir", str(repository), *args], capture_output=True, check=True
    )
    return run.stdout.decode("utf-8")  # as the bytes are: a text mode would read CRLF as LF


def _upload(client: TestClient, world: World, session: Any, file: dict[str, Any], data: bytes, version: str) -> dict:
    started = start_upload(client, session, [{"session_file_id": "f", **file}])
    instructions = save_metadata(
        client, started["upload_ui_url"], world.project_id, {"title_0": "Plan", "version_0": version}
    )
    plan = client.post(
        instructions, json={"files": [{"session_file_id": "f", "size_in_bytes": len(data)}]}, headers=session.headers
    ).json()
    return upload_file(client, session, plan["documents_to_upload"][0], data)


def _metadata(client: TestClient, session: Any, version: dict[str, Any]) -> dict[str, list[str]]:
    response = client.get(version["links"]["document_version_metadata"]["url"], headers=session.headers)
    return {entry["name"]: entry["value"] for entry in response.json()["metadata"]}


def test_every_version_of_a_text_file_is_a_commit_on_the_projects_main(
    git_client: tuple[TestClient, World, Settings],
) -> None:
    client, world, settings = git_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    first = _upload(client, world, editor, {"file_name": "notes.txt"}, b"first\r\n", "1")
    document_id = first["document_id"]
    commit = _metadata(client, editor, first)["git_commit"][0]
    assert len(commit) == 40
    path = f"documents/{document_id}/notes.txt"
    assert _git(settings, world.project_id, "cat-file", "blob", f"{commit}:{path}") == "first\r\n", "the bytes as sent"

    second = _upload(
        client,
        world,
        editor,
        {"file_name": "notes.txt", "document_id": document_id, "base_version_index": 1, "message": "Second\x07 line\n"},
        b"second\n",
        "2",
    )
    again = _metadata(client, editor, second)["git_commit"][0]
    log = _git(settings, world.project_id, "log", "--format=%H %P|%an|%ae|%B", "main")
    assert log.startswith(
        f"{again} {commit}|editor|{world.users['editor']}@users.invalid|Plan: version 2\n\nSecond line\n"
    )
    assert (
        "Dataregium-Document: " + document_id in log and "Dataregium-Version: 2" in log and "Dataregium-Base: 1" in log
    )

    # Another document of the project goes on the same main; a file that is not text gets no commit.
    model = _upload(client, world, editor, {"file_name": "other.json"}, b'{"a": 1}', "1")
    other = _metadata(client, editor, model)["git_commit"][0]
    assert _git(settings, world.project_id, "rev-parse", "main").strip() == other
    assert _git(settings, world.project_id, "rev-parse", f"{other}^").strip() == again
    tree = _git(settings, world.project_id, "ls-tree", "-r", "--name-only", "main").split()
    assert tree == sorted([path, f"documents/{model['document_id']}/data.json"])
    binary = _upload(client, world, editor, {"file_name": "plan.pdf"}, b"%PDF-1.7\n\0\0", "1")
    assert "git_commit" not in _metadata(client, editor, binary)
    assert _git(settings, world.project_id, "rev-parse", "main").strip() == other

    # The repository goes with its project.
    repository = settings.data_dir / "git" / f"{world.project_id}.git"
    admin = login_with_scope(client, world, "admin", "profile admin")
    assert repository.is_dir()
    assert client.delete(f"/admin/api/projects/{world.project_id}", headers=admin.headers).status_code == 204
    assert not repository.exists() and not list((settings.data_dir / "git").glob(".trash-*"))


def test_a_server_whose_data_is_in_the_graph_keeps_no_repositories(settings: Settings) -> None:
    graph = settings.model_copy(update={"git_enabled": True, "store_url": None})
    assert graph.git_on is False and settings.model_copy(update={"git_enabled": True}).git_on is True


def test_a_backup_holds_the_repositories_and_restores_them(
    git_client: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    from dataregium import backup as backups
    from dataregium.bootstrap import make_postgres, make_storage
    from dataregium.postgres import tables
    from dataregium.repos.git import Git
    from dataregium.storage import LocalStorage

    client, world, settings = git_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    commit = _metadata(client, editor, _upload(client, world, editor, {"file_name": "notes.txt"}, b"one\n", "1"))
    head = commit["git_commit"][0]

    async def round_trip() -> None:
        postgres = make_postgres(settings)
        assert postgres is not None
        try:
            git = Git(settings.data_dir / "git")
            manifest = await backups.export(None, make_storage(settings), tmp_path / "b", postgres=postgres, git=git)
            assert manifest.repos == 1 and f"git/{world.project_id}.bundle" in manifest.checksums
            await tables.wipe(postgres)
            elsewhere = Git(tmp_path / "again" / "git")
            again = LocalStorage(tmp_path / "again")
            await backups.restore(None, again, tmp_path / "b", postgres=postgres, git=elsewhere)
            assert await elsewhere.head(elsewhere.repository(world.project_id)) == head
            await tables.wipe(postgres)
            with pytest.raises(backups.BackupError, match="repositories"):
                await backups.restore(None, LocalStorage(tmp_path / "third"), tmp_path / "b", postgres=postgres)
        finally:
            await postgres.close()

    asyncio.run(round_trip())


def test_the_versions_from_before_the_repositories_get_their_history(settings: Settings, clean_database: None) -> None:
    """``dataregium git migrate`` builds main from a project's versions of text files in the order they were made, and
    the next upload goes on from it; a second run leaves the project as it is."""
    from dataregium.bootstrap import make_postgres, make_storage
    from dataregium.repos.doctor import git_history_check
    from dataregium.repos.git import Git
    from dataregium.repos.migrate import migrate

    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        first = _upload(client, world, editor, {"file_name": "notes.txt"}, b"one\n", "1")
        file = {"file_name": "notes.txt", "document_id": first["document_id"]}
        _upload(client, world, editor, file, b"two\n", "2")
        _upload(client, world, editor, {"file_name": "plan.pdf"}, b"%PDF-1.7\n\0", "1")
        assert "git_commit" not in _metadata(client, editor, first), "no repositories yet"
    on = settings.model_copy(update={"git_enabled": True})
    git = Git(on.data_dir / "git")

    async def run() -> tuple[Any, Any, Any, Any]:
        postgres = make_postgres(on)
        assert postgres is not None
        try:
            before = await git_history_check(postgres)
            done = await migrate(git, postgres, make_storage(on))
            again = await migrate(git, postgres, make_storage(on), world.project_id)
            return before, done, again, await git_history_check(postgres)
        finally:
            await postgres.close()

    before, done, again, after = asyncio.run(run())
    assert before.params["projects"] == 1 and after.params["projects"] == 0
    migrated = next(d for d in done if d.project_id == world.project_id)
    assert (migrated.commits, migrated.passed_over, migrated.skipped) == (2, 1, None)
    assert again[0].skipped == "has a repository"
    log = _git(on, world.project_id, "log", "--format=%an|%s", "main")
    assert log == "editor|Plan: version 2\neditor|Plan: version 1\n"
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        third = _upload(client, world, editor, file, b"three\n", "3")
        commit = _metadata(client, editor, third)["git_commit"][0]
        assert _git(on, world.project_id, "rev-parse", f"{commit}^").strip() == migrated.head


def test_an_upload_on_an_older_base_is_merged_with_the_versions_since(settings: Settings, clean_database: None) -> None:
    """Fas 5.3 with IFC Three-Way Merge (F227 b): an upload on version 1 when the latest is 2 becomes
    version 3, a merge commit of main and a side commit that holds the upload as it came on version 1's commit; and
    a collision is 412 with the conflicts in the approval's form."""
    pytest.importorskip("ifc3way", reason="the ifc-db extra is not installed")
    from tests.conftest import FIXTURES_DIR
    from tests.integration.conftest import bim_settings

    on = bim_settings(settings, ifcgraph_validate_uploads=False).model_copy(update={"git_enabled": True})
    data = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        first = _upload(client, world, editor, {"file_name": "model.ifc"}, data, "1")
        on_first = {"file_name": "model.ifc", "document_id": first["document_id"], "base_version_index": 1}
        second = _upload(client, world, editor, on_first, data.replace(b"'YVT-A'", b"'Main'"), "2")
        mine = data.replace(b"'YVT-B'", b"'Mine'")
        third = _upload(client, world, editor, {**on_first, "message": "My wall"}, mine, "3")
        assert third["version_index"] == 3
        meta = _metadata(client, editor, third)
        assert meta["merged_with_version_index"] == ["2"] and meta["base_version_index"] == ["1"]
        commit = meta["git_commit"][0]
        parents = _git(on, world.project_id, "rev-list", "--parents", "-n", "1", commit).split()
        assert parents[:2] == [commit, _metadata(client, editor, second)["git_commit"][0]] and len(parents) == 3
        side = parents[2]
        path = f"documents/{first['document_id']}/model.ifc"
        assert (
            _git(on, world.project_id, "rev-parse", f"{side}^").strip()
            == _metadata(client, editor, first)["git_commit"][0]
        )
        assert b"'Mine'" in _git(on, world.project_id, "cat-file", "blob", f"{side}:{path}").encode(), (
            "the upload as it came"
        )
        assert "Dataregium-Merged-With: 2" in _git(on, world.project_id, "log", "-1", "--format=%B", commit)

        # A collision: the upload renames the wall main renamed, #242.
        started = start_upload(client, editor, [{"session_file_id": "f", **on_first}])
        instructions = save_metadata(
            client, started["upload_ui_url"], world.project_id, {"title_0": "Plan", "version_0": "4"}
        )
        colliding = data.replace(b"'YVT-A'", b"'CONFLICT'")
        plan = client.post(
            instructions,
            json={"files": [{"session_file_id": "f", "size_in_bytes": len(colliding)}]},
            headers=editor.headers,
        ).json()["documents_to_upload"][0]
        for part in plan["upload_file_parts"]:
            chunk = colliding[part["content_range_start"] : part["content_range_end"] + 1]
            assert client.put(part["url"], content=chunk, headers=editor.headers).status_code == 200
        refused = client.post(plan["upload_completion"]["url"], headers=editor.headers)
        assert completion_status(refused) == 412, refused.text
        body = refused.json()
        assert body["code"] == "version_conflict" and body["conflicts"] == ["#242.Name"]
        detail = body["conflict_details"][0]
        assert (detail["key"], detail["op"], detail["attribute"], detail["version_index"]) == (
            "#242.Name",
            "set",
            "Name",
            3,
        )
        assert str(detail["entity"]).startswith("Ifc"), "the class as the schema spells it"
        assert detail["reason"] == "attribute_conflict", "the merge's kind of conflict"
        assert body["merge"] == {"base_version_index": 1, "latest_version_index": 3}


def test_an_upload_that_changes_a_complex_instance_main_changed_too_is_never_merged(
    settings: Settings, clean_database: None
) -> None:
    """A complex instance both sides changed (L-192) is a conflict on the whole record, which no version keeps."""
    pytest.importorskip("ifc3way", reason="the ifc-db extra is not installed")
    from tests.conftest import FIXTURES_DIR
    from tests.integration.conftest import bim_settings

    on = bim_settings(settings, ifcgraph_validate_uploads=False).model_copy(update={"git_enabled": True})
    curve = (
        b"#498=IFCCARTESIANPOINT((0.,0.));\n#499=IFCCARTESIANPOINT((1.,1.));\n#500=IFCCARTESIANPOINT((2.,0.));\n"
        b"#501=(IFCBOUNDEDCURVE()IFCBSPLINECURVE(2,(#498,#499,#500),.UNSPECIFIED.,.F.,.F.)"
        b"IFCBSPLINECURVEWITHKNOTS((3,3),(0.,1.),.UNSPECIFIED.)IFCCURVE()IFCGEOMETRICREPRESENTATIONITEM()"
        b"IFCRATIONALBSPLINECURVEWITHKNOTS((1.,0.7,1.))IFCREPRESENTATIONITEM());\n"
    )
    plain = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
    at = plain.index(b"ENDSEC;", plain.index(b"DATA;"))
    data = plain[:at] + curve + plain[at:]
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        first = _upload(client, world, editor, {"file_name": "model.ifc"}, data, "1")
        on_first = {"file_name": "model.ifc", "document_id": first["document_id"], "base_version_index": 1}
        _upload(client, world, editor, on_first, data.replace(b"(1.,0.7,1.)", b"(1.,0.5,1.)"), "2")
        mine = data.replace(b"(1.,0.7,1.)", b"(1.,0.9,1.)")
        started = start_upload(client, editor, [{"session_file_id": "f", **on_first}])
        instructions = save_metadata(
            client, started["upload_ui_url"], world.project_id, {"title_0": "Plan", "version_0": "3"}
        )
        plan = client.post(
            instructions,
            json={"files": [{"session_file_id": "f", "size_in_bytes": len(mine)}]},
            headers=editor.headers,
        ).json()["documents_to_upload"][0]
        for part in plan["upload_file_parts"]:
            chunk = mine[part["content_range_start"] : part["content_range_end"] + 1]
            assert client.put(part["url"], content=chunk, headers=editor.headers).status_code == 200
        refused = client.post(plan["upload_completion"]["url"], headers=editor.headers)
        assert completion_status(refused) == 412, refused.text
        body = refused.json()
        assert body["conflicts"] == ["#501"] and body["conflict_details"][0]["op"] == "class", body


def test_the_merge_gives_two_walls_renamed_apart_both_names(settings: Settings, clean_database: None) -> None:
    """Main renames one wall and an upload on version 1 another, and version 3 has both names."""
    pytest.importorskip("ifc3way", reason="the ifc-db extra is not installed")
    from tests.conftest import FIXTURES_DIR
    from tests.integration.conftest import bim_settings

    on = bim_settings(settings, ifcgraph_validate_uploads=False).model_copy(update={"git_enabled": True})
    data = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        first = _upload(client, world, editor, {"file_name": "model.ifc"}, data, "1")
        on_first = {"file_name": "model.ifc", "document_id": first["document_id"], "base_version_index": 1}
        _upload(client, world, editor, on_first, data.replace(b"'YVT-A'", b"'Main'"), "2")
        third = _upload(client, world, editor, on_first, data.replace(b"'YVT-B'", b"'Mine'"), "3")
        merged = client.get(third["links"]["document_version_download"]["url"], headers=editor.headers).content
        assert b"'Main'" in merged and b"'Mine'" in merged
        assert _metadata(client, editor, third)["merged_with_version_index"] == ["2"]


def test_two_uploads_giving_one_wall_a_set_of_one_name_are_not_merged(
    settings: Settings, clean_database: None, tmp_path: Path
) -> None:
    """F288 a, SA-284 (Dataspatium's H4): main and an upload on version 1 each give a wall a set `Status`; each file
    has one, the merge would have two, and the upload gets 412 with the tie in the conflicts' form."""
    pytest.importorskip("ifc3way", reason="the ifc-db extra is not installed")
    from tests.conftest import FIXTURES_DIR
    from tests.integration.conftest import bim_settings
    from tests.unit.test_ties import WALL, _side

    on = bim_settings(settings, ifcgraph_validate_uploads=False).model_copy(update={"git_enabled": True})
    data = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
    folder = tmp_path
    _side(folder / "main.ifc", "NEW", "Brick")
    _side(folder / "mine.ifc", "EXISTING", "Concrete")
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        first = _upload(client, world, editor, {"file_name": "model.ifc"}, data, "1")
        on_first = {"file_name": "model.ifc", "document_id": first["document_id"], "base_version_index": 1}
        _upload(client, world, editor, on_first, (folder / "main.ifc").read_bytes(), "2")
        mine = (folder / "mine.ifc").read_bytes()
        started = start_upload(client, editor, [{"session_file_id": "f", **on_first}])
        instructions = save_metadata(
            client, started["upload_ui_url"], world.project_id, {"title_0": "Plan", "version_0": "3"}
        )
        plan = client.post(
            instructions, json={"files": [{"session_file_id": "f", "size_in_bytes": len(mine)}]}, headers=editor.headers
        ).json()["documents_to_upload"][0]
        for part in plan["upload_file_parts"]:
            chunk = mine[part["content_range_start"] : part["content_range_end"] + 1]
            assert client.put(part["url"], content=chunk, headers=editor.headers).status_code == 200
        refused = client.post(plan["upload_completion"]["url"], headers=editor.headers)
        assert completion_status(refused) == 412, refused.text
        body = refused.json()
        assert body["code"] == "version_conflict" and body["origin"] == "merge"
        assert body["conflicts"] == [f"{WALL}/Status"]
        (detail,) = body["conflict_details"]
        assert (detail["op"], detail["reason"], detail["guid"], detail["version_index"]) == ("tie", "same-tie", WALL, 2)
        assert detail["attribute"] is None and detail["base"] is None
        assert detail["theirs"]["values"] == ["Status = NEW"] and detail["ours"]["values"] == ["Status = EXISTING"]
        assert body["merge"] == {"base_version_index": 1, "latest_version_index": 2}
