# This file was generated with the assistance of an AI coding tool.
"""The OpenCDE module's rows of the doctor (ADR 0033): the BIM functions, the repositories, their history and mirrors,
and ifcmerge."""

from __future__ import annotations

import importlib.util

from opencde.admin.doctor import Check
from opencde.postgres.database import Postgres, PostgresUnavailable
from opencde.settings import Settings
from opencde.timeutil import now_iso


async def checks(settings: Settings, postgres: Postgres | None) -> list[Check]:
    """The module's rows, in the order the doctor shows them."""
    found: list[Check] = []
    if settings.bim_on:  # the BIM functions run IfcOpenShell in their workers (F59)
        ready = importlib.util.find_spec("ifcopenshell") is not None
        found.append(Check("bim", ready, "bim_ready" if ready else "bim_without_extra"))
        found.append(confinement_check())
    if settings.git_enabled:
        found.append(await git_check(settings))
        if settings.git_on and postgres is not None:
            found.append(await git_history_check(postgres))
            if settings.git_remotes_on:
                found.append(await git_remotes_check(postgres))
    if settings.merge_engine == "ifc3way":
        found.append(await ifc3way_check(settings))
    elif settings.ifcmerge_path:
        found.append(await ifcmerge_check(settings))
    return found


def confinement_check() -> Check:
    """Whether the IFC workers are shut in with Landlock (``opencde.ifcgraph.confined``, F225 a); where the system has
    none they run as before, which the row says rather than fails."""
    from opencde.confine import landlock_abi

    abi = landlock_abi()
    return Check("ifc_confinement", True, "ifc_confined" if abi else "ifc_unconfined", {"abi": abi})


async def git_check(settings: Settings) -> Check:
    """Whether the projects' repositories can be written (ADR 0030): git answers, and the server's own data is in
    PostgreSQL, as a server whose data is in the graph keeps none (F99 a)."""
    if not settings.git_on:
        return Check("git", False, "git_needs_postgres")
    from opencde.repos.git import Git, GitError

    try:
        version = await Git(settings.data_dir / "git", settings.git_path, 20).version()
    except GitError:
        return Check("git", False, "git_missing", {"path": settings.git_path})
    return Check("git", True, "git_ok", {"version": version})


_TRIAL = (
    "ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('','2026-01-01T00:00:00+00:00',(''),(''),'','','');\n"
    "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n{lines}ENDSEC;\nEND-ISO-10303-21;\n"
)


async def ifcmerge_check(settings: Settings) -> Check:
    """Whether ifcmerge merges a small model of the doctor's own: two changes to one wall, one on each side."""
    import tempfile
    from pathlib import Path

    from opencde.repos.merge import MergeError, merge

    if not settings.ifcmerge_on:
        return Check("ifcmerge", False, "ifcmerge_needs_git")
    wall = "#1=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,{name},{description},$,$,$,$,$);\n"
    sides = {
        "base.ifc": wall.format(name="'W'", description="$"),
        "theirs.ifc": wall.format(name="'Main'", description="$"),
        "ours.ifc": wall.format(name="'W'", description="'Mine'"),
    }
    with tempfile.TemporaryDirectory(prefix="ifcmerge-check-") as folder:
        root = Path(folder)
        for name, line in sides.items():
            (root / name).write_text(_TRIAL.format(lines=line), encoding="utf-8")
        (root / "merging").mkdir()
        try:
            done = await merge(
                perl=settings.perl_path,
                ifcmerge=str(settings.ifcmerge_path),
                base=root / "base.ifc",
                theirs=root / "theirs.ifc",
                ours=root / "ours.ifc",
                folder=root / "merging",
                seconds=60,
                memory_mb=settings.ifcmerge_memory_mb,
            )
        except MergeError as exc:
            return Check("ifcmerge", False, "ifcmerge_failed", {"error": str(exc)[:200]})
        merged = done.path.read_text(encoding="utf-8") if done.path is not None else ""
    if "'Main','Mine'" not in merged:
        return Check("ifcmerge", False, "ifcmerge_wrong", {"path": str(settings.ifcmerge_path)})
    return Check("ifcmerge", True, "ifcmerge_ok", {"path": str(settings.ifcmerge_path)})


async def ifc3way_check(settings: Settings) -> Check:
    """Whether IFC Three-Way Merge merges the doctor's small model, confined as a merge is (``repos.threeway``)."""
    import tempfile
    from pathlib import Path

    from opencde.repos import threeway

    if not threeway.available():
        return Check("ifc3way", False, "ifc3way_missing")
    if not settings.ifcmerge_on:
        return Check("ifc3way", False, "ifcmerge_needs_git")
    wall = "#1=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,{name},{description},$,$,$,$,$);\n"
    sides = {
        "base.ifc": wall.format(name="'W'", description="$"),
        "theirs.ifc": wall.format(name="'Main'", description="$"),
        "ours.ifc": wall.format(name="'W'", description="'Mine'"),
    }
    with tempfile.TemporaryDirectory(prefix="ifc3way-check-") as folder:
        root = Path(folder)
        for name, line in sides.items():
            (root / name).write_text(_TRIAL.format(lines=line), encoding="utf-8")
        (root / "merging").mkdir()
        try:
            done = await threeway.merge(
                base=root / "base.ifc",
                ours=root / "ours.ifc",
                theirs=root / "theirs.ifc",
                folder=root / "merging",
                storage=settings.data_dir,
                seconds=60,
                memory_mb=settings.ifcmerge_memory_mb,
            )
        except threeway.ThreeWayError as exc:
            return Check("ifc3way", False, "ifcmerge_failed", {"error": str(exc)[:200]})
        merged = done.path.read_text(encoding="utf-8") if done.path is not None else ""
    if "'Main','Mine'" not in merged:
        return Check("ifc3way", False, "ifc3way_wrong")
    return Check("ifc3way", True, "ifc3way_ok")


#: The projects with versions of text files and no repository: their history comes with ``opencde git migrate``.
WITHOUT_HISTORY = r"""
SELECT count(DISTINCT d.project_id) AS projects
FROM document_versions v JOIN documents d ON d.document_id = v.document_id
WHERE v.commit IS NULL AND lower(v.file_name) ~ '\.(ifc|ids|xml|json|geojson|csv|txt|md)$'
  AND NOT EXISTS (SELECT 1 FROM project_repos r WHERE r.project_id = d.project_id)
"""


async def git_history_check(postgres: Postgres) -> Check:
    """How many projects have versions from before their repositories, for ``opencde git migrate``."""
    try:
        row = await postgres.one(WITHOUT_HISTORY)
    except PostgresUnavailable:  # the store's own check says what is wrong with the database
        return Check("git_history", True, "git_history_unknown")
    count = int(row["projects"]) if row else 0
    return Check("git_history", True, "git_history_missing" if count else "git_history_ok", {"projects": count})


#: The projects mirrored to a forge, those whose last attempt did not push everything, and the files left out.
MIRRORS = """
SELECT project_id, status, left_out FROM project_remotes WHERE expires_at > $1 ORDER BY project_id LIMIT 10000
"""
NAMED = 5  # the files left out that the check names


async def git_remotes_check(postgres: Postgres) -> Check:
    """How the mirrors to the forges go (ADR 0032): a project whose push failed or was changed at the forge makes the
    check fail, and the files left out are named by project and path in the repository (F208 c), as each project's
    status names them all."""
    try:
        rows = await postgres.run(MIRRORS, now_iso())
    except PostgresUnavailable:
        return Check("git_remotes", True, "git_remotes_unknown")
    failing = sum(row["status"] in ("error", "changed") for row in rows)
    files = [f"{row['project_id']}:{entry['path']}" for row in rows for entry in row["left_out"] or []]
    found = {
        "projects": len(rows),
        "failing": failing,
        "left_out": len(files),
        "files": ", ".join(files[:NAMED]) + (" …" if len(files) > NAMED else "") or "-",
    }
    return Check("git_remotes", not failing, "git_remotes_failing" if failing else "git_remotes_ok", found)
