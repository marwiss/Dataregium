# This file was generated with the assistance of an AI coding tool.
"""The runs of heavy work on a model (ADR 0043): what the service does for them, on the rows of ``store/jobs/runs.py``.

A run is an order for what the server does already. A change to propose is a topic with its trial, a check is a
version's check, and the run follows that job. Only a change that is tried without being proposed is done here: the same
trial, its result kept on the run for the one who ordered it, and nothing left on a topic, in the repository or among
the files.
"""

from __future__ import annotations

import contextlib
import json
from typing import TYPE_CHECKING, Any

from dataregium.logging import get_logger
from dataregium.store.jobs import runs
from dataregium.store.jobs.conversions import STATE_FAILED

if TYPE_CHECKING:
    from dataregium.ifcgraph.service import IfcGraphService

log = get_logger(__name__)

CANCELLED = "it was cancelled by the one who ordered it or a manager"
#: How many bytes of memory a worker takes for a byte of the file it changes or checks: 6 measured (UL-105), and room.
MEMORY_PER_BYTE = 8


def max_file_bytes(memory_mb: int) -> int:
    return memory_mb * 1024 * 1024 // MEMORY_PER_BYTE


def task_name(row: dict[str, Any]) -> str:
    """The name of the task that does the run's work in the server's queue."""
    if row["job_id"] is None:
        return f"ifcrun-{row['run_id']}"
    return f"{'ifcproposal' if row['kind'] == runs.CHANGE else 'ifcvalidation'}-{row['job_id']}"


def start(service: IfcGraphService, run_id: str) -> None:
    service.background(_try(service, run_id), name=f"ifcrun-{run_id}")


async def resume(service: IfcGraphService, waiting_here: set[str], given_up: str) -> None:
    if service.postgres is None:
        return
    for run_id in await runs.interrupted(service.postgres, given_up):
        if f"ifcrun-{run_id}" not in waiting_here:
            start(service, run_id)


async def _try(service: IfcGraphService, run_id: str) -> None:
    """Try one change set without proposing it; what it found may quote the file, so only the outcome is logged."""
    from dataregium.ifcgraph.service import _failure

    postgres = service.postgres
    if postgres is None:
        return
    async with service._lock:
        row = await runs.claim(postgres, run_id)
        if row is None:  # cancelled or gone while it waited
            return
        key = str(row["storage_key"])
        try:
            fields = await service._try_change_set(
                run_id,
                str(row["project_id"]),
                json.loads(row["change_set"]),
                key,
                author=str(row["author"]),
                branch=False,
            )
            fields.pop("storage_key")
            await runs.finish(postgres, run_id, fields, None)
            log.info("ifc_run_done", run_id=run_id, state=fields["state"])
        except Exception as exc:
            log.warning("ifc_run_failed", run_id=run_id, error=type(exc).__name__)
            await runs.finish(postgres, run_id, None, str(_failure(exc)["error"]))
        finally:
            with contextlib.suppress(ValueError, OSError):  # held open (Windows): it goes with the row
                service.storage.delete(key)


async def cancel(service: IfcGraphService, row: dict[str, Any]) -> bool:
    """End a run that is not over, with its worker; False when another server process is doing it. A proposal stays
    on its topic with a trial that says it was cancelled, and a version keeps no half report."""
    postgres = service.postgres
    if postgres is None:
        return False
    if not await service.stop(task_name(row)) and row["state"] == runs.RUNNING:
        return False
    fresh = await runs.get(
        postgres, user_id=str(row["reader"]), project_id=str(row["project_id"]), run_id=str(row["run_id"])
    )
    if fresh is None or fresh["state"] not in runs.UNFINISHED:  # it was over before it was stopped
        return True
    await runs.cancel(postgres, str(row["run_id"]))
    if row["job_id"] is not None and row["kind"] == runs.CHANGE:
        await service._set_proposal(str(row["job_id"]), STATE_FAILED, error=CANCELLED)
    elif row["job_id"] is not None:
        await postgres.execute("DELETE FROM validations WHERE id = $1 AND version_id IS NOT NULL", row["job_id"])
    return True
