# This file was generated with the assistance of an AI coding tool.
"""The geodata module reads the projects' geodata files into its layers (F213 a, B-91, ADR 0033).

In each round of its cleaner it looks for versions of GeoPackage documents that it has not read, in the server's own
tables, so that the OpenCDE module needs to know nothing of it. A version is claimed in ``geo.imports``, read by the
worker in a process of its own into a file of records, and its layers and objects go into PostGIS in one transaction,
transformed to EPSG:4326; a file that cannot be read is marked failed with the reason, and not read again.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dataregium.geo import catalogue, detaljplan, oversiktsplan, oversiktsplan_rules
from dataregium.ids import new_id
from dataregium.logging import get_logger
from dataregium.timeutil import now_iso
from dataregium.visible import line

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx
    from dataregium.settings import Settings
    from dataregium.storage import LocalStorage

log = get_logger(__name__)

#: The variables of the server's environment a worker keeps: the system's own, never the server's settings, so that a
#: file made to take over the reader finds no password, key or address of the database in its process (Martin:
#: security first, also for the geodata server).
KEPT = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")
BATCH = 1000
#: Versions in a round, so that a round ends in good time.
PER_ROUND = 5
PENDING = r"""
SELECT v.id, d.project_id, v.document_id, v.version_index, v.storage_key, v.file_name
FROM document_versions v JOIN documents d ON d.document_id = v.document_id
WHERE (lower(v.file_name) LIKE '%.gpkg' OR lower(v.file_name) LIKE '%.geojson') AND v.storage_key IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM geo.imports i WHERE i.version_id = v.id)
ORDER BY v.creation_date, v.id
LIMIT $1
"""
CLAIM = """
INSERT INTO geo.imports (version_id, project_id, state, started_at) VALUES ($1, $2, 'running', $3)
ON CONFLICT (version_id) DO NOTHING RETURNING version_id
"""
FAILED = "UPDATE geo.imports SET state = 'failed', error = $2, finished_at = $3 WHERE version_id = $1"
DONE = """
UPDATE geo.imports SET state = 'done', layers = $2, features = $3, error = NULL, finished_at = $4, natspec = $5::jsonb
WHERE version_id = $1
"""
#: A claim left by a process that stopped: read again on the next round.
LEFT = "DELETE FROM geo.imports WHERE state = 'running'"
LAYER = """
INSERT INTO geo.layers (id, project_id, version_id, document_id, version_index, name, title, srid, geometry_type,
                        fields, created_at, fid_key)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11, $12)
"""
FEATURES = """
INSERT INTO geo.features (layer_id, fid, properties, geom)
SELECT $1, f.fid, f.properties::jsonb,
       CASE WHEN f.wkb IS NULL THEN NULL ELSE ST_Transform(ST_SetSRID(ST_GeomFromWKB(f.wkb), $2), 4326) END
FROM unnest($3::bigint[], $4::text[], $5::bytea[]) AS f(fid, properties, wkb)
"""
#: A GeoJSON file's objects: their geometries as GeoJSON text, in CRS84 or the code the file names (F219 d).
FEATURES_GEOJSON = """
INSERT INTO geo.features (layer_id, fid, properties, geom)
SELECT $1, f.fid, f.properties::jsonb,
       CASE WHEN f.geometry IS NULL THEN NULL
            ELSE ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(f.geometry), $2), 4326) END
FROM unnest($3::bigint[], $4::text[], $5::text[]) AS f(fid, properties, geometry)
"""
SUMMARY = """
UPDATE geo.layers l SET feature_count = s.n, bbox = ARRAY[s.xmin, s.ymin, s.xmax, s.ymax]
FROM (SELECT layer_id, count(*) AS n, ST_XMin(ST_Extent(geom)) AS xmin, ST_YMin(ST_Extent(geom)) AS ymin,
             ST_XMax(ST_Extent(geom)) AS xmax, ST_YMax(ST_Extent(geom)) AS ymax
      FROM geo.features WHERE layer_id = ANY($1::text[]) GROUP BY layer_id) s
WHERE l.id = s.layer_id
"""


async def forget_left(postgres: Postgres) -> int:
    """Claims a stopped process left, so that their versions are read again."""
    return await postgres.execute(LEFT)


def may_read(settings: Settings) -> bool:
    """Whether the worker may read the files here: confined by Landlock, or unconfined outside production or where
    ``DATAREGIUM_GEO_ALLOW_UNCONFINED`` says so. In production without it the files wait, unread, and the doctor says
    why (the security review's M3)."""
    return confinement() > 0 or not settings.is_production or settings.geo_allow_unconfined


@functools.cache
def confinement() -> int:
    """Landlock's ABI version on this system, asked once a process."""
    from dataregium.confine import landlock_abi

    return landlock_abi()


async def each_round(postgres: Postgres, storage: LocalStorage, settings: Settings) -> int:
    """Read the versions not read yet, a few a round; returns how many were read."""
    if not may_read(settings):
        return 0
    done = 0
    for version in await postgres.run(PENDING, PER_ROUND):
        if await read_version(postgres, storage, settings, version):
            done += 1
    return done


async def read_version(postgres: Postgres, storage: LocalStorage, settings: Settings, version: dict[str, Any]) -> bool:
    """Claim a version, read its file and load its layers; returns whether they went in."""
    if not await postgres.one(CLAIM, version["id"], version["project_id"], now_iso()):
        return False  # another process has it
    with tempfile.TemporaryDirectory(prefix="geo-import-") as folder:
        records = Path(folder) / "records.jsonl"
        try:
            path = storage.path(version["storage_key"])
            if not path.is_file():
                raise RuntimeError("the version's file is not in the storage")
            await _worker(path, records, settings, version["file_name"])
            layers, features, natspec = await postgres.write(lambda tx: _load(tx, version, records))
        except (RuntimeError, ValueError, OSError) as exc:
            said = "the file could not be read" if isinstance(exc, OSError) else line(str(exc))  # never a path
            await postgres.execute(FAILED, version["id"], said[:500], now_iso())
            log.warning("geo_import_failed", version_id=version["id"], error_type=type(exc).__name__)
            return False
        except Exception as exc:  # the database refused the file's content: its code alone, never its words
            code = getattr(exc, "sqlstate", None) or type(exc).__name__
            await postgres.execute(
                FAILED, version["id"], f"the database refused the file's content ({code})", now_iso()
            )
            log.warning("geo_import_refused", version_id=version["id"], error_type=type(exc).__name__)
            return False
    judged = json.dumps(natspec, ensure_ascii=False) if natspec is not None else None
    await postgres.execute(DONE, version["id"], layers, features, now_iso(), judged)
    log.info("geo_imported", version_id=version["id"], layers=layers, features=features)
    return True


async def _worker(source: Path, target: Path, settings: Settings, file_name: str = "") -> None:
    geojson = file_name.lower().endswith(".geojson")
    command = [
        sys.executable,
        "-m",
        "dataregium.geo.worker",
        str(source),
        str(target),
        "--memory-mb",
        str(settings.geo_import_memory_mb),
        "--max-features",
        str(settings.geo_max_features),
        "--confine",
        *(["--format=geojson", f"--name={Path(file_name).stem[:200] or 'features'}"] if geojson else []),
    ]
    process = await asyncio.create_subprocess_exec(
        *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, env=worker_environment()
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=settings.geo_import_timeout_seconds)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise RuntimeError(f"reading the file exceeded {settings.geo_import_timeout_seconds} s") from None
    lines = stdout.decode("utf-8", "replace").strip().splitlines()
    answer: dict[str, Any] = {}
    with contextlib.suppress(ValueError, IndexError):
        answer = json.loads(lines[-1])
    if process.returncode != 0 or not answer.get("ok"):
        raise RuntimeError(answer.get("error") or f"the reader ended with exit code {process.returncode}")


def worker_environment() -> dict[str, str]:
    """The worker's environment: the system's variables alone, with glibc's malloc on two arenas, since every arena
    reserves address space that the memory limit counts."""
    environment = {name: os.environ[name] for name in KEPT if name in os.environ}
    environment["MALLOC_ARENA_MAX"] = "2"
    return environment


def _records(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line)


async def _load(tx: Tx, version: dict[str, Any], records: Path) -> tuple[int, int, dict[str, Any] | None]:
    """The layers and objects of the records into PostGIS, and a detailed plan's findings with those of its
    geometries; called again if PostgreSQL runs the transaction anew."""
    layer: dict[str, Any] | None = None
    made: list[str] = []
    named: dict[str, str] = {}
    natspec: dict[str, Any] | None = None
    batch: list[list[Any]] = []
    texts = False  # the batch holds GeoJSON's geometries as text, not WKB
    features = 0

    async def flush() -> None:
        nonlocal batch
        if layer is None or not batch:
            return
        fids = [row[0] for row in batch]
        properties = [json.dumps(row[1], ensure_ascii=False) for row in batch]
        if texts:
            await tx.execute(FEATURES_GEOJSON, layer["id"], layer["srid"], fids, properties, [r[2] for r in batch])
        else:
            wkbs = [bytes.fromhex(row[2]) if row[2] is not None else None for row in batch]
            await tx.execute(FEATURES, layer["id"], layer["srid"], fids, properties, wkbs)
        batch = []

    for record in _records(records):
        if "natspec" in record:
            natspec = dict(record["natspec"])
        elif "layer" in record:
            await flush()
            facts = record["layer"]
            layer = {"id": new_id(), "srid": int(facts["srid"])}
            made.append(layer["id"])
            named[str(facts["name"])] = layer["id"]
            await tx.execute(
                LAYER,
                layer["id"],
                version["project_id"],
                version["id"],
                version["document_id"],
                version["version_index"],
                facts["name"],
                facts.get("title"),
                layer["srid"],
                facts.get("geometry_type"),
                json.dumps(facts.get("fields") or [], ensure_ascii=False),
                now_iso(),
                facts.get("key"),
            )
        elif ("f" in record or "g" in record) and layer is not None:
            if texts != ("g" in record):
                await flush()
                texts = "g" in record
            batch.append(record["g"] if texts else record["f"])
            features += 1
            if len(batch) >= BATCH:
                await flush()
    await flush()
    if made:
        await tx.execute(SUMMARY, made)
    if natspec is not None:
        natspec["findings"] = await _geometries_judged(tx, natspec, named)
    return len(made), features, natspec


async def _geometries_judged(tx: Tx, natspec: dict[str, Any], named: dict[str, str]) -> list[dict[str, str]]:
    """A plan's findings with those PostGIS makes of its geometries (``NATSPEC_SQL`` of its specification)."""
    findings = [f for f in natspec.get("findings") or [] if isinstance(f, dict)]
    if natspec.get("specification") == oversiktsplan.SPECIFICATION:
        contents = [i for name, i in named.items() if name.startswith(oversiktsplan.CONTENT_LAYER)]
        kinds = (oversiktsplan_rules.BOUNDARY, oversiktsplan_rules.LAND_USE)
        for row in await tx.run(oversiktsplan_rules.NATSPEC_SQL, contents, int(natspec["srid"]), *kinds):
            found = oversiktsplan_rules.finding(str(row["requirement"]), detaljplan.subject_of(row["id"]))
            if found not in findings and len(findings) < oversiktsplan_rules.MAX_FINDINGS:
                findings.append(found)
        return findings
    plans, provisions = named.get(detaljplan.PLAN_LAYER), named.get(detaljplan.PROVISION_LAYER)
    if plans is None or provisions is None:
        return findings
    rows = await tx.run(detaljplan.NATSPEC_SQL, plans, provisions, int(natspec.get("srid") or 3006))
    held = await catalogue.held(tx)
    natspec["catalogue"] = held[0] if held else None  # DP-Krav-0017 is checked only with the catalogue (F255 a)
    if held:
        rows += await tx.run(detaljplan.CATALOGUE_SQL, provisions)
    for row in rows:
        found = detaljplan.finding(str(row["requirement"]), detaljplan.subject_of(row["id"]))
        if found not in findings and len(findings) < detaljplan.MAX_FINDINGS:
            findings.append(found)
    return findings
