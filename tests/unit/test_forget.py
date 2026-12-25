# This file was generated with the assistance of an AI coding tool.
"""A document taken out of its project's repository for good (F312 a, ADR 0045), with git itself."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest

from dataregium.repos.forget import WAITING, forget, settle, waits
from dataregium.repos.git import MAIN, Git, Person, proposal_ref
from dataregium.repos.writer import message_of

GIT = shutil.which("git")
if GIT is None:
    pytest.skip("git is not installed", allow_module_level=True)

PROJECT = "11111111-1111-4111-8111-111111111111"
WRONG = "22222222-2222-4222-8222-222222222222"
KEPT = "33333333-3333-4333-8333-333333333333"
OPEN, OTHERS = "44444444-4444-4444-8444-444444444444", "55555555-5555-4555-8555-555555555555"
WHO = Person("Anna Å", "a@users.invalid", "2026-12-25T10:00:00+00:00")


async def _commit(git: Git, repository: Path, parents: list[str], document: str, text: str, tmp: Path) -> str:
    file = tmp / "file"
    file.write_text(text, encoding="utf-8")
    blob = await git.blob(repository, file)
    tree = await git.tree(repository, parents[0] if parents else None, {f"documents/{document}/notes.txt": blob})
    said = message_of(
        title=f"Title {text}", version_number="1", message=None, document_id=document, version_index=1, base=None
    )
    return await git.commit(repository, tree, parents, WHO, WHO, said)


async def _history(tmp_path: Path) -> tuple[Git, Path, dict[str, str]]:
    git = Git(tmp_path / "git")
    repository = await git.ensure(PROJECT)
    made = {"first": await _commit(git, repository, [], KEPT, "one", tmp_path)}
    made["wrong"] = await _commit(git, repository, [made["first"]], WRONG, "SECRET", tmp_path)
    made["side"] = await _commit(git, repository, [made["wrong"]], KEPT, "side", tmp_path)
    made["second"] = await _commit(git, repository, [made["wrong"]], KEPT, "two", tmp_path)
    made["merge"] = await _commit(git, repository, [made["second"], made["side"]], KEPT, "three", tmp_path)
    await git.move_main(repository, made["merge"], None)
    made["trial"] = await _commit(git, repository, [made["merge"]], KEPT, "trial", tmp_path)
    await git.move_ref(repository, proposal_ref(OPEN), made["trial"], None)
    theirs = await _commit(git, repository, [made["merge"]], WRONG, "SECRET trial", tmp_path)
    await git.move_ref(repository, proposal_ref(OTHERS), theirs, None)
    await git.tag(repository, f"containers/{KEPT}/P01-shared", made["second"], "Kept", WHO)
    await git.tag(repository, f"containers/{WRONG}/P01-shared", made["wrong"], "Wrong", WHO)
    await git.move_ref(repository, "refs/mirror/heads/main", made["merge"], None)
    return git, repository, made


async def test_the_history_is_written_anew_without_the_document(tmp_path: Path) -> None:
    git, repository, made = await _history(tmp_path)
    changed = await forget(git, repository, WRONG)
    assert made["first"] not in changed, "what came before it keeps its id"
    assert set(changed) == {made[name] for name in ("wrong", "side", "second", "merge", "trial")}
    assert await git.head(repository) == made["merge"] and await waits(git, repository), "until the store has the ids"
    assert await settle(git, repository, changed[made["merge"]])
    assert await git.head(repository) == changed[made["merge"]] and not await waits(git, repository)

    clone = tmp_path / "clone.git"
    clone_it = [str(GIT), "clone", "-q", "--mirror", str(repository), str(clone)]
    await asyncio.to_thread(subprocess.run, clone_it, check=True)
    listed = await git.run(clone, "rev-list", "--objects", "--all")
    assert WRONG.encode() not in listed
    texts = await git.run(clone, "log", "--all", "--format=%an %aI %B")
    assert b"SECRET" not in texts and texts.count("Anna Å 2026-12-25T10:00:00Z".encode()) == 6
    assert b"was removed for good" in texts
    await git.run(clone, "fsck", "--strict")
    refs = (await git.run(clone, "for-each-ref", "--format=%(refname)")).decode().split()
    assert refs == [MAIN, proposal_ref(OPEN), f"refs/tags/containers/{KEPT}/P01-shared"]

    log = await git.log(clone, f"documents/{KEPT}", skip=0, limit=10)
    assert {entry.commit for entry in log} >= {made["first"], changed[made["second"]]}
    (merge,) = [entry for entry in log if len(entry.parents) == 2] or [await git.show(clone, changed[made["merge"]])]
    assert merge is not None and merge.parents == (changed[made["second"]], changed[made["side"]])
    kept = await git.read(clone, changed[made["trial"]], f"documents/{KEPT}/notes.txt")
    assert kept == b"trial"
    assert await forget(git, repository, WRONG) == {}, "there is nothing more to take out"


async def test_a_purge_the_store_did_not_take_leaves_the_history(tmp_path: Path) -> None:
    git, repository, made = await _history(tmp_path)
    await forget(git, repository, WRONG)
    assert not await settle(git, repository, made["merge"]), "the store still has the old main"
    assert await git.head(repository) == made["merge"] and not await waits(git, repository)
    assert (await git.run(repository, "for-each-ref", WAITING)) == b""
    with pytest.raises(ValueError, match="UUID"):
        await forget(git, repository, "../x")
