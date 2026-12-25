# This file was generated with the assistance of an AI coding tool.
"""A document taken out of its project's history for good (F312 a, ADR 0045).

A project's repository keeps every document on one main, so to forget one is to write that history anew without its
folder: ``git fast-export`` gives the commits, without the files' content, the folder's changes and the document's own
messages are left out, and ``git fast-import`` writes them. Each commit has one after it, also one that is empty now, with
the same author and times, and a commit from before the document came keeps its id. The new branches stand under
``refs/forget/`` until ``settle`` moves the real ones to them, after the store has the new ids: a process that stops in
between leaves both, and the upkeep settles by the store's word. The old commits go with the next full packing.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterator
from pathlib import Path

from dataregium.ids import is_uuid, normalize_guid
from dataregium.repos.git import MAIN, SHA, Git, GitError, remove_tree
from dataregium.repos.writer import trailers

WAITING = "refs/forget/"
MIRROR = "refs/mirror/"
SECONDS = 1800.0
_MARK = re.compile(rb"mark :([0-9]+)\n")
_OBJECT = re.compile(rb"^object ([0-9a-f]{40})$", re.MULTILINE)


async def _refs(git: Git, repository: Path, *prefixes: str) -> dict[str, tuple[str, str]]:
    """Each ref with what it names and, for an annotated tag, the commit behind it."""
    out = await git.run(repository, "for-each-ref", "--format=%(refname) %(objectname) %(*objectname)", *prefixes)
    found = {}
    for line in out.decode("ascii", "replace").splitlines():
        name, named, behind = [*line.split(" "), ""][:3]
        found[name] = (named, behind or named)
    return found


def _lines(stream: bytes) -> Iterator[tuple[bytes, bytes | None]]:
    """The stream's lines, a ``data`` line with the bytes it announces."""
    at = 0
    while at < len(stream):
        end = stream.index(b"\n", at) + 1
        line, at = stream[at:end], end
        if line.startswith(b"data "):
            size = int(line[5:])
            yield line, stream[at : at + size]
            at += size
        else:
            yield line, None


def without(stream: bytes, document_id: str) -> tuple[bytes, dict[str, str]]:
    """The exported history without the document, its branches under ``refs/forget/``, and each mark's old commit."""
    folder = f"documents/{document_id}/".encode()
    said = f"A document was removed for good\n\nDataregium-Document: {document_id}\n".encode()
    out: list[bytes] = []
    marks: dict[str, str] = {}
    mark = ""
    for line, content in _lines(stream):
        if content is not None:
            if trailers(content.decode("utf-8", "replace")).get("Document") == document_id:
                content = said
            out += [b"data %d\n" % len(content), content]
        elif line.startswith((b"commit refs/", b"reset refs/")):
            word, _, name = line.partition(b" ")
            out.append(word + b" " + WAITING.encode() + name.removeprefix(b"refs/"))
        elif found := _MARK.fullmatch(line):
            mark = found[1].decode()
            out.append(line)
        elif line.startswith(b"original-oid "):
            marks[mark] = line.split()[1].decode()
        elif line.startswith(b"M ") and line.split(b" ", 3)[3].startswith(folder):
            continue
        elif line.startswith(b"D ") and line[2:].startswith(folder):
            continue
        else:
            out.append(line)
    return b"".join(out), marks


async def forget(git: Git, repository: Path, document_id: str) -> dict[str, str]:
    """Write the history without the document and return the new id of each commit that got one. Under the project's
    lock, and followed by ``settle``. The document's own tags and branches go at once."""
    if not is_uuid(document_id):
        raise ValueError("a document's folder is named by its UUID")
    document_id = normalize_guid(document_id)
    slow = Git(git.root, git.executable, max(git.timeout, SECONDS))
    await _drop(git, repository, WAITING)
    for name, (named, _) in (await _refs(git, repository, "refs/heads/proposals/", "refs/heads/conflicts/")).items():
        if trailers(await git.message(repository, named)).get("Document") == document_id:
            await git.delete_ref(repository, name, named)
    await _drop(git, repository, f"refs/tags/containers/{document_id}/")
    branches = await _refs(git, repository, "refs/heads/")
    folder = f"documents/{document_id}"
    if not branches or not await git.run(repository, "rev-list", "-1", "--branches", "--", folder):
        return {}

    exported = await slow.run(repository, "fast-export", "--no-data", "--show-original-ids", "--reencode=no", *branches)
    stream, marks = without(exported, document_id)
    aside = Path(tempfile.mkdtemp(prefix=".new-", dir=git.root))
    try:
        written = aside / "marks"
        await slow.run(repository, "fast-import", "--quiet", "--force", f"--export-marks={written}", stdin=stream)
        pairs = (line.split() for line in written.read_text("ascii").splitlines())
        new = {marks[mark.removeprefix(":")]: commit for mark, commit in pairs if mark.removeprefix(":") in marks}
    finally:
        remove_tree(aside, missing_ok=True)
    for name, (tag, commit) in (await _refs(git, repository, "refs/tags/")).items():
        if commit not in new:
            raise GitError("a tag names a commit outside the project's branches")
        if new[commit] != commit:
            body = await git.run(repository, "cat-file", "tag", tag)
            body = _OBJECT.sub(b"object " + new[commit].encode(), body, count=1)
            made = (await git.run(repository, "hash-object", "-t", "tag", "-w", "--stdin", stdin=body)).decode().strip()
            await git.run(repository, "update-ref", WAITING + name.removeprefix("refs/"), made)
    return {old: commit for old, commit in new.items() if commit != old}


async def waits(git: Git, repository: Path) -> bool:
    return bool(await _refs(git, repository, WAITING))


async def settle(git: Git, repository: Path, head: str | None) -> bool:
    """Move the branches and tags to the history written without the document, when ``head``, main as the store has
    it, is that history's; else what waits is dropped. The mirror to a forge starts over. True when they moved."""
    waiting = await _refs(git, repository, WAITING)
    if not waiting:
        return False
    main = waiting.get(WAITING + MAIN.removeprefix("refs/"))
    if main is None or head is None or not SHA.fullmatch(head) or main[1] != head:
        await _drop(git, repository, WAITING)
        return False
    moves = [f"update refs/{name.removeprefix(WAITING)} {named}\n" for name, (named, _) in waiting.items()]
    gone = [f"delete {name}\n" for name in (*waiting, *await _refs(git, repository, MIRROR))]
    await git.run(repository, "update-ref", "--stdin", stdin="".join([*moves, *gone]).encode("ascii"))
    return True


async def _drop(git: Git, repository: Path, prefix: str) -> None:
    if names := await _refs(git, repository, prefix):
        await git.run(
            repository, "update-ref", "--stdin", stdin="".join(f"delete {name}\n" for name in names).encode("ascii")
        )
