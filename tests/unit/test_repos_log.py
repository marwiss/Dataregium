# This file was generated with the assistance of an AI coding tool.
"""A document's history lists no commit under one it is built on, also when all are from the same second."""

from __future__ import annotations

import asyncio
from pathlib import Path

from dataregium.repos.git import Git, Person

SERVER = Person("Dataregium", "server@users.invalid", "2026-12-25T12:00:00Z")
WHERE = "documents/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee/model.ifc"


def test_a_version_stands_above_the_ones_it_builds_on_whatever_the_page(tmp_path: Path) -> None:
    async def run() -> None:
        git = Git(tmp_path / "git")
        repository = await git.ensure("11111111-2222-4333-8444-555555555555")

        async def made(name: str, *parents: str) -> str:
            file = tmp_path / "file"
            file.write_text(name)
            tree = await git.tree(
                repository, parents[0] if parents else None, {WHERE: await git.blob(repository, file)}
            )
            return await git.commit(repository, tree, list(parents), SERVER, SERVER, f"{name}\n")

        first = await made("1")
        conflict = await made("conflict on 1", first)
        second = await made("2", first)
        third = await made("3", second)
        fourth = await made("4", third)
        await git.move_main(repository, fourth, None)
        for number in range(3):  # a branch git reads before main's
            await git.move_ref(repository, f"refs/heads/conflicts/{number}", conflict, None)

        whole = [found.commit for found in await git.log(repository, WHERE, skip=0, limit=10)]
        assert set(whole) == {first, second, third, fourth, conflict}
        assert [commit for commit in whole if commit != conflict] == [fourth, third, second, first]
        assert whole.index(conflict) < whole.index(first)
        paged = [(await git.log(repository, WHERE, skip=n, limit=1))[0].commit for n in range(5)]
        assert paged == whole

    asyncio.run(run())
