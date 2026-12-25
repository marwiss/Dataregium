# This file was generated with the assistance of an AI coding tool.
"""A large file kept in parts in its project's repository (F802 a, P-2161): cut by content, joined to the same bytes."""

from __future__ import annotations

import asyncio
import io
import random
import subprocess
import sys
from pathlib import Path

import pytest

from dataregium.repos import parts, remote
from dataregium.repos.git import IN_PARTS, Git, GitError, Person
from dataregium.repos.upkeep import upkeep

PROJECT = "11111111-2222-4333-8444-555555555555"
WHERE = "documents/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee/model.ifc"
SERVER = Person("Dataregium", "server@users.invalid", "2026-12-25T12:00:00Z")


def model(rows: int = 20_000, first: int = 1) -> list[bytes]:
    made = random.Random(7)  # noqa: S311  the same file each time
    return [b"HEADER;\n", *(b"#%d=IFCX(#%d,%d.);\n" % (first + n, first, made.randrange(10**9)) for n in range(rows))]


def cut(content: bytes) -> tuple[parts.Order, list[tuple[str, bytes]]]:
    order = parts.Order()
    return order, list(parts.split(io.BytesIO(content), order))


@pytest.mark.parametrize(
    "content",
    [
        b"".join(model()),
        b"".join(model()).replace(b"\n", b"\r\n") + b"no line end",
        b"#1=IFCX((" + b"1.,2.,3.," * 300_000 + b"));\nEND;\n",  # one instance of 2.7 MB
        b"x" * (parts.MOST * 2 + 5),
        b"\n" * 5000,
        b"",
    ],
    ids=["rows", "crlf", "long-instance", "one-line", "empty-lines", "empty"],
)
def test_the_parts_are_the_files_own_bytes(content: bytes) -> None:
    order, found = cut(content)
    assert b"".join(part for _, part in found) == content and all(len(part) <= parts.MOST for _, part in found)
    assert len({name for name, _ in found}) == len(found)
    out = io.BytesIO()
    again = parts.Order.read(order.written())
    parts.join(again, (part for _, part in found), out)
    assert out.getvalue() == content and again == order


def test_a_small_change_and_other_ids_leave_the_cuts_where_they_were() -> None:
    rows = model()
    before = dict(cut(b"".join(rows))[1])
    changed = [*rows]
    changed[9000] = b"#8999=IFCY('new');\n"
    changed.insert(9500, b"#30000=IFCZ('one more');\n")
    after = dict(cut(b"".join(changed))[1])
    assert len(before) > 10 and sum(before.get(name) != part for name, part in after.items()) <= 3
    assert list(dict(cut(b"".join(model(first=700)))[1])) == list(before), "written anew with other ids"


def test_an_order_of_another_form_is_refused() -> None:
    order, found = cut(b"one\ntwo\n")
    for wrong in (b"", b"something else 1 2\n", order.written().replace(b"parts/", b"../../"), b"\xff"):
        with pytest.raises(parts.PartsError):
            parts.Order.read(wrong)
    with pytest.raises(parts.PartsError):
        parts.join(order, [found[0][1] + b"x"], None)


def test_a_file_above_the_limit_goes_in_and_out_of_the_repository(tmp_path: Path) -> None:
    async def run() -> None:
        git = Git(tmp_path / "git", split_above=100_000)
        repository = await git.ensure(PROJECT)
        rows = model()
        small, large, larger = (tmp_path / name for name in ("small", "large", "larger"))
        small.write_bytes(b"".join(rows[:100]))
        large.write_bytes(b"".join(rows))
        larger.write_bytes(b"".join([*rows[:7000], b"#90000=IFCNEW();\n", *rows[7000:]]))
        commits: list[str] = []
        for file in (large, small, larger, large):  # in parts from the first, whole, and in parts again
            head = commits[-1] if commits else None
            tree = await git.tree(repository, head, {WHERE: await git.blob(repository, file), "notes.txt": NOTE})
            commits.append(await git.commit(repository, tree, commits[-1:], SERVER, SERVER, "A version\n"))
        await git.move_main(repository, commits[-1], None)

        async def proved() -> None:
            for commit, file in zip(commits, (large, small, larger, large), strict=True):
                assert await git.holds(repository, commit, WHERE)
                out = tmp_path / "out"
                await git.blob_to(repository, commit, WHERE, out)
                assert out.read_bytes() == file.read_bytes()
                assert await git.same(repository, commit, WHERE, file)
                assert not await git.same(repository, commit, WHERE, tmp_path / "other")

        (tmp_path / "other").write_bytes(b"another")
        await proved()
        assert not await git.holds(repository, commits[0], "documents"), "a folder that is no file"
        listed = (await git.run(repository, "ls-tree", "-r", "--name-only", commits[1])).decode().split()
        assert listed == [WHERE, "notes.txt"], "no part of the version before is left"
        assert (repository / IN_PARTS).exists()
        done = await upkeep(git)
        assert done.repacked == 1
        await proved()
        assert len(await git.log(repository, WHERE, skip=0, limit=10)) == 4

        # A forge takes it: no part is above its limit, and nothing is left out.
        mirrored = await remote.mirror(git, repository, await remote.sources(git, repository), parts.MOST)
        assert mirrored.left_out == [] and mirrored.refs == {"refs/heads/main": commits[-1]}

        # The one who clones it joins the parts with the script beside them.
        folder = tmp_path / "clone"
        for name in (await git.run(repository, "ls-tree", "-r", "--name-only", f"{commits[-1]}:{WHERE}")).split():
            held = folder / name.decode()
            held.parent.mkdir(parents=True, exist_ok=True)
            held.write_bytes(await git.read(repository, commits[-1], f"{WHERE}/{name.decode()}"))
        command = [sys.executable, "-I", str(folder / "join.py"), str(tmp_path / "joined.ifc")]
        await asyncio.to_thread(subprocess.run, command, check=True, timeout=60)
        assert (tmp_path / "joined.ifc").read_bytes() == large.read_bytes()

    NOTE = ""  # the notes' blob, set below

    async def prepared() -> None:
        nonlocal NOTE
        git = Git(tmp_path / "git")
        repository = await git.ensure(PROJECT)
        (tmp_path / "note").write_bytes(b"note\n")
        NOTE = await git.blob(repository, tmp_path / "note")

    asyncio.run(prepared())
    asyncio.run(run())


def test_parts_that_do_not_give_the_file_are_not_given_out(tmp_path: Path) -> None:
    async def run() -> None:
        git = Git(tmp_path / "git", split_above=1000)
        repository = await git.ensure(PROJECT)
        file = tmp_path / "large"
        file.write_bytes(b"".join(model(2000)))
        folder = await git.blob(repository, file)
        order = parts.Order.read(await git.run(repository, "cat-file", "blob", f"{folder}:{parts.ORDER}"))
        order.names.pop()
        (tmp_path / "order").write_bytes(order.written())
        wrong = await git.blob(repository, tmp_path / "order") if len(order.written()) <= 1000 else None
        assert wrong is not None
        whole = await git.tree(repository, None, {WHERE: folder})
        tree = await git.tree(repository, whole, {f"{WHERE}/{parts.ORDER}": wrong})
        with pytest.raises(GitError):
            await git.blob_to(repository, tree, WHERE, tmp_path / "out")

    asyncio.run(run())
