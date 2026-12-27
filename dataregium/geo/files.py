# This file was generated with the assistance of an AI coding tool.
"""The geodata module's own way in for its files, on a server without the OpenCDE module (F219 e, SA-189).

Where the OpenCDE module is installed its Documents API is the way in, and every address here is 404. Without it a
member who may upload (an editor or a manager, as for the Documents API) sends a GeoPackage or a GeoJSON file as the
body of one request to ``…/files`` (a new file) or ``…/files/{file_id}/versions`` (a new version of one), and the
module reads it into its layers in its next round. A file is a document of the project in the server's own tables,
so that the OpenCDE module, installed later, finds them as its documents. The body's type is told by its first bytes
and must be the one ``Content-Type`` names; ``Content-Digest`` (RFC 9530) or ``?sha256=`` is checked when given;
``Idempotency-Key`` gives the first answer again for the same key and bytes within a day. The name the client gives is
shown and gives the type, and never reaches a path: the stored file has a key of the server's own. ``DELETE`` follows
``If-Match``. Every query starts at the caller's membership of the project; a project the caller is no member of is
404.
"""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from dataregium import audit
from dataregium.accounts.roles import Role, may_upload
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, client_ip
from dataregium.errors import wrong_field
from dataregium.etag import etag_for
from dataregium.geo.routes import _base, _database, _project
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.storage import TooLargeError, make_key
from dataregium.timeutil import later_iso, now_iso

router = APIRouter(prefix="/geo/1.0/projects/{project_id}/files", tags=["Geodata (extension)"])

#: The types a file may have, by its name's ending.
TYPES = {"gpkg": "application/geopackage+sqlite3", "geojson": "application/geo+json"}
#: The headers of the requests here that a browser client sends (CORS).
REQUEST_HEADERS = ("If-Match", "Content-Digest", "Idempotency-Key")
SQLITE = b"SQLite format 3\x00"
KEPT_SECONDS = 24 * 3600
MAX_LISTED = 1000
_NAME = re.compile(r"^[^/\\\x00-\x1f\x7f]{1,200}\.(gpkg|geojson)$", re.IGNORECASE)
_KEY = re.compile(r"^[\x21-\x7e]{1,255}$")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_DIGEST = re.compile(r"(?:^|,)\s*sha-256\s*=\s*:([A-Za-z0-9+/]{43}=):")

#: The role the member acts with: a viewer's in a closed project (K17).
ROLE = "SELECT member_role(project_id, role) AS role FROM memberships WHERE user_id = $1 AND project_id = $2"
DOCUMENT_INSERT = """
INSERT INTO documents (document_id, project_id, title, created_at, latest_index)
SELECT $1, p.project_id, $3, $4, 1 FROM projects p WHERE p.project_id = $2
RETURNING latest_index AS index
"""
#: The next version of a file of the project, its row locked while the number is taken; only by a member inside its
#: container's team, or a manager (ADR 0035, K14).
DOCUMENT_NEXT = """
UPDATE documents d SET latest_index = d.latest_index + 1
WHERE d.project_id = $1 AND d.document_id = $2
  AND EXISTS (
      SELECT 1 FROM memberships m
      WHERE m.project_id = d.project_id AND m.user_id = $3 AND container_insider(d.team_id, m.role, m.user_id)
  )
RETURNING d.latest_index AS index, d.title
"""
VERSION_INSERT = """
INSERT INTO document_versions (id, document_id, version_index, version_number, creation_date, title, file_name,
                               size_in_bytes, sha256, storage_key, author, uploaded_by, metadata)
SELECT $1, $2, $3::integer, $3::text, $4, $5, $6, $7::bigint, $8, $9, u.username, u.id, '[]'::jsonb
FROM users u WHERE u.id = $10
RETURNING id
"""
#: The key's row, or nothing while another upload holds the key; one whose day is over is taken anew.
UPLOAD_INSERT = """
INSERT INTO geo.uploads AS u (project_id, user_id, key, target, sha256, version_id, expires_at)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (project_id, user_id, key) DO UPDATE
    SET target = EXCLUDED.target, sha256 = EXCLUDED.sha256, version_id = EXCLUDED.version_id,
        expires_at = EXCLUDED.expires_at
    WHERE u.expires_at <= $8
RETURNING u.version_id
"""
UPLOAD = """
SELECT u.target, u.sha256, v.document_id, v.version_index
FROM memberships m
JOIN geo.uploads u ON u.project_id = m.project_id AND u.user_id = m.user_id
JOIN document_versions v ON v.id = u.version_id
WHERE m.user_id = $1 AND m.project_id = $2 AND u.key = $3 AND u.expires_at > $4
"""
#: The uploads whose day is over, which the module's round deletes.
EXPIRED = "DELETE FROM geo.uploads WHERE expires_at <= $1"
#: A project's geodata files with their latest version, as the caller, a member, sees them (ADR 0035).
FILES = r"""
SELECT d.document_id, d.title, d.created_at, v.id AS version_id, v.version_index, v.file_name, v.size_in_bytes,
       v.sha256, v.creation_date, i.state, i.error
FROM memberships m
JOIN documents d ON d.project_id = m.project_id
JOIN LATERAL (
    SELECT x.id, x.version_index, x.file_name, x.size_in_bytes, x.sha256, x.creation_date FROM document_versions x
    WHERE x.document_id = d.document_id AND version_visible(x.revision_id, d.team_id, m.role, m.user_id)
    ORDER BY x.version_index DESC LIMIT 1
) v ON true
LEFT JOIN geo.imports i ON i.version_id = v.id
WHERE m.user_id = $1 AND m.project_id = $2
  AND (lower(v.file_name) LIKE '%.gpkg' OR lower(v.file_name) LIKE '%.geojson')
ORDER BY d.created_at, d.document_id
LIMIT $3
"""
#: One file's versions, newest first, with what the module read of each.
VERSIONS = r"""
SELECT d.document_id, d.title, d.created_at, v.id AS version_id, v.version_index, v.file_name, v.size_in_bytes,
       v.sha256, v.creation_date, v.storage_key, i.state, i.error
FROM memberships m
JOIN documents d ON d.project_id = m.project_id
JOIN document_versions v ON v.document_id = d.document_id
    AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
LEFT JOIN geo.imports i ON i.version_id = v.id
WHERE m.user_id = $1 AND m.project_id = $2 AND d.document_id = $3
  AND (lower(v.file_name) LIKE '%.gpkg' OR lower(v.file_name) LIKE '%.geojson')
ORDER BY v.version_index DESC
"""
LAYERS = """
SELECT l.version_id, l.name, l.srid, l.feature_count, l.bbox
FROM memberships m JOIN geo.layers l ON l.project_id = m.project_id
JOIN documents d ON d.document_id = l.document_id
JOIN document_versions v ON v.id = l.version_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE m.user_id = $1 AND m.project_id = $2 AND l.document_id = $3
ORDER BY l.version_index DESC, l.name
"""
#: The file and, by the keys that refer to it, its versions, their layers, objects, claims and uploads.
DELETE = """
DELETE FROM documents d USING memberships m
WHERE m.user_id = $1 AND m.project_id = d.project_id AND d.project_id = $2 AND d.document_id = $3
  AND container_insider(d.team_id, m.role, m.user_id)
"""

FileId = Annotated[str, "the file's id"]


class _KeyTaken(Exception):
    """Another upload with the same Idempotency-Key committed first: this one's rows go back."""


def here(settings: Any) -> bool:
    """Whether the way in is this module's: on a server without the OpenCDE module, whose Documents API it is else."""
    return "cde" not in settings.modules


def _type_of(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower()


def _etag(version_id: str) -> str:
    return f'"{version_id}"'


def _state(row: dict[str, Any]) -> str:
    return row["state"] or "waiting"


async def _role(database: Any, user_id: str, project_id: str) -> Role | None:
    row = await database.one(ROLE, user_id, project_id)
    return Role(row["role"]) if row else None


async def _member(settings: Any, postgres: Any, user_id: str, project_id: str, *, writes: bool = False) -> Any:
    """The database, once the way in is this module's and the caller a member who may do what is asked."""
    if not here(settings):
        raise HTTPException(404, "Files come in through the Documents API on this server")
    database = _database(postgres)
    role = await _role(database, user_id, project_id)
    if role is None:
        raise HTTPException(404, "Project not found")
    if writes and not may_upload(role):
        raise HTTPException(403, "Only an editor or a manager of the project adds or removes its files")
    return database


def _version(base: str, row: dict[str, Any], layers: list[dict[str, Any]]) -> dict[str, Any]:
    """A version as the list and the file give it: its bytes, its state and, once read, its layers and extent."""
    kind = _type_of(row["file_name"])
    own = [layer for layer in layers if layer["version_id"] == row["version_id"]]
    boxes = [layer["bbox"] for layer in own if layer["bbox"]]
    version: dict[str, Any] = {
        "version_index": row["version_index"],
        "file_name": row["file_name"],
        "size_in_bytes": row["size_in_bytes"],
        "sha256": row["sha256"],
        "content_type": TYPES[kind],
        "created_at": row["creation_date"],
        "etag": _etag(row["version_id"]),
        "state": _state(row),
        "error": row["error"] if row["state"] == "failed" else None,
        "bbox": (
            [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
            if boxes
            else None
        ),
        "layers": [
            {
                "name": layer["name"],
                "source_epsg": layer["srid"] or None,
                "features": layer["feature_count"],
                "collection": f"{base}/collections/{row['document_id']}.{layer['name']}?version={row['version_index']}",
            }
            for layer in own
        ],
    }
    return version


def _file(base: str, rows: list[dict[str, Any]], layers: list[dict[str, Any]]) -> dict[str, Any]:
    """A file with its versions, newest first; its ``etag`` is its latest version's."""
    latest = rows[0]
    href = f"{base}/files/{latest['document_id']}"
    return {
        "file_id": latest["document_id"],
        "name": latest["title"],
        "created_at": latest["created_at"],
        "etag": _etag(latest["version_id"]),
        "versions": [_version(base, row, layers) for row in rows],
        "links": [
            {"rel": "self", "type": "application/json", "href": href, "title": "This file"},
            {"rel": "collection", "type": "application/json", "href": f"{base}/files", "title": "The files"},
        ],
    }


async def _versions(database: Any, user_id: str, project_id: str, file_id: str) -> list[dict[str, Any]]:
    if not is_uuid(file_id):
        raise HTTPException(404, "File not found")
    rows = await database.run(VERSIONS, user_id, project_id, normalize_guid(file_id))
    if not rows:
        raise HTTPException(404, "File not found")
    return rows


def _checked_name(name: str) -> str:
    name = name.strip()
    if not _NAME.fullmatch(name):
        raise wrong_field("name: a file name of at most 200 characters that ends in .gpkg or .geojson", "name")
    return name


def _digest(request: Request, sha256: str | None) -> str | None:
    """The SHA-256 the client says the body has, from ``Content-Digest`` or ``?sha256=``, in hex; None if neither."""
    header = request.headers.get("content-digest")
    if header is not None:
        found = _DIGEST.search(header)
        if found is None:
            raise wrong_field("Content-Digest: sha-256=:<base64>: is the digest taken here", "Content-Digest")
        return base64.b64decode(found.group(1)).hex()
    if sha256 is not None:
        if not _SHA256.fullmatch(sha256):
            raise wrong_field("sha256: 64 hexadecimal digits", "sha256")
        return sha256.lower()
    return None


def _of_its_type(head: bytes, kind: str) -> bool:
    """Whether the body's first bytes are those of its type: SQLite's header for a GeoPackage, an object for GeoJSON."""
    if kind == "gpkg":
        return head.startswith(SQLITE)
    return head.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n").startswith(b"{")


async def _receive(
    request: Request,
    storage: Any,
    settings: Any,
    kind: str,
) -> tuple[str, int, str]:
    """The body streamed into the storage under a key of the server's own; returns the key, the size and the SHA-256.
    The file is removed again when anything about it is refused."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != TYPES[kind]:
        raise HTTPException(415, f"A .{kind} file is sent as {TYPES[kind]}")
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > settings.geo_max_file_bytes:
        raise HTTPException(413, f"A file is at most {settings.geo_max_file_bytes} bytes")
    key = make_key("documents", new_id(), kind)
    hashed = hashlib.sha256()
    head = bytearray()

    async def chunks() -> AsyncIterator[bytes]:
        async for chunk in request.stream():
            hashed.update(chunk)
            if len(head) < 64:
                head.extend(chunk[: 64 - len(head)])
            yield chunk

    try:
        size = await storage.write_stream(key, chunks(), settings.geo_max_file_bytes)
    except TooLargeError:
        raise HTTPException(413, f"A file is at most {settings.geo_max_file_bytes} bytes") from None
    if size == 0 or not _of_its_type(bytes(head), kind):
        storage.delete(key)
        raise HTTPException(415, f"The body is not a {'GeoPackage' if kind == 'gpkg' else 'GeoJSON file'}")
    return key, size, hashed.hexdigest()


async def _stored(
    request: Request,
    principal: Any,
    database: Any,
    storage: Any,
    settings: Any,
    audit_log: Any,
    project_id: str,
    file_id: str | None,
    name: str | None,
    sha256: str | None,
    idempotency_key: str | None,
) -> JSONResponse:
    """A new file (``file_id`` None) or a new version of one, from the request's body."""
    if idempotency_key is not None and not _KEY.fullmatch(idempotency_key):
        raise wrong_field("Idempotency-Key: 1 to 255 visible ASCII characters", "Idempotency-Key")
    expected = _digest(request, sha256)
    if file_id is None:
        named = _checked_name(name or "")
        kind = _type_of(named)
    else:
        rows = await _versions(database, principal.user_id, project_id, file_id)
        kind = _type_of(rows[0]["file_name"])
        named = _checked_name(name) if name is not None else rows[0]["file_name"]
        if _type_of(named) != kind:
            raise HTTPException(415, f"A new version of this file is a .{kind} file too")
    target = "new" if file_id is None else normalize_guid(file_id)
    key, size, digest = await _receive(request, storage, settings, kind)
    if expected is not None and expected != digest:
        storage.delete(key)
        raise HTTPException(400, "The body's SHA-256 is not the one the request gives")
    base = _base(settings, project_id)
    if idempotency_key is not None:
        earlier = await database.one(UPLOAD, principal.user_id, project_id, idempotency_key, now_iso())
        if earlier is not None:
            storage.delete(key)
            return await _again(database, principal.user_id, project_id, base, earlier, target, digest)
    document_id = new_id() if file_id is None else normalize_guid(file_id)
    version_id = new_id()
    now = now_iso()

    async def work(tx: Any) -> int:
        if file_id is None:
            taken = await tx.one(DOCUMENT_INSERT, document_id, project_id, named, now)
        else:
            taken = await tx.one(DOCUMENT_NEXT, project_id, document_id, principal.user_id)
        if taken is None:
            raise HTTPException(404, "File not found")
        index = int(taken["index"])
        made = await tx.one(
            VERSION_INSERT, version_id, document_id, index, now, named, named, size, digest, key, principal.user_id
        )
        if made is None:
            raise HTTPException(404, "Project not found")
        if idempotency_key is not None:
            kept = await tx.one(
                UPLOAD_INSERT,
                project_id,
                principal.user_id,
                idempotency_key,
                target,
                digest,
                version_id,
                later_iso(KEPT_SECONDS),
                now,
            )
            if kept is None:
                raise _KeyTaken  # the same key, at the same moment: the first one's answer below
        return index

    try:
        index = await database.write(work)
    except _KeyTaken:
        storage.delete(key)
        earlier = await database.one(UPLOAD, principal.user_id, project_id, idempotency_key, now_iso())
        if earlier is None:
            raise HTTPException(409, "Another upload with this Idempotency-Key is under way") from None
        return await _again(database, principal.user_id, project_id, base, earlier, target, digest)
    except BaseException:
        storage.delete(key)
        raise
    await audit.record(
        audit_log,
        "geo.file.created" if file_id is None else "geo.file.version_added",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": project_id, "file_id": document_id, "version_index": index, "size_in_bytes": size},
    )
    return await _answer(database, principal.user_id, project_id, base, document_id, index)


async def _answer(
    database: Any, user_id: str, project_id: str, base: str, document_id: str, index: int
) -> JSONResponse:
    """201 with the version that came in, and the file at Location."""
    rows = await _versions(database, user_id, project_id, document_id)
    row = next(row for row in rows if row["version_index"] == index)
    body = {"file_id": document_id, "name": row["title"], **_version(base, row, [])}
    return JSONResponse(body, status_code=201, headers={"Location": f"{base}/files/{document_id}"})


async def _again(
    database: Any, user_id: str, project_id: str, base: str, earlier: dict[str, Any], target: str, digest: str
) -> JSONResponse:
    """The first answer for an Idempotency-Key used again with the same bytes, or 422 for other bytes or another
    file (draft-ietf-httpapi-idempotency-key-header)."""
    if earlier["sha256"] != digest or earlier["target"] != target:
        raise HTTPException(422, "This Idempotency-Key was used for another body or another file")
    return await _answer(database, user_id, project_id, base, earlier["document_id"], earlier["version_index"])


@router.post("", status_code=201, summary="Add a geodata file to the project")
@limiter.limit(RATE_UPLOAD)
async def add_file(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: str,
    settings: SettingsDep,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    name: Annotated[str, Query(max_length=300)],
    sha256: Annotated[str | None, Query()] = None,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    """The body is the file, a GeoPackage or a GeoJSON file; its first version is read in the module's next round."""
    project_id = _project(project_id)
    database = await _member(settings, postgres, principal.user_id, project_id, writes=True)
    return await _stored(
        request, principal, database, storage, settings, audit_log, project_id, None, name, sha256, idempotency_key
    )


@router.post("/{file_id}/versions", status_code=201, summary="Add a version of a geodata file")
@limiter.limit(RATE_UPLOAD)
async def add_version(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: str,
    file_id: FileId,
    settings: SettingsDep,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    name: Annotated[str | None, Query(max_length=300)] = None,
    sha256: Annotated[str | None, Query()] = None,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    """The body is the file's next version, of the same type."""
    project_id = _project(project_id)
    database = await _member(settings, postgres, principal.user_id, project_id, writes=True)
    return await _stored(
        request, principal, database, storage, settings, audit_log, project_id, file_id, name, sha256, idempotency_key
    )


@router.get("", summary="The project's geodata files")
async def list_files(
    principal: DocumentsPrincipal, project_id: str, settings: SettingsDep, postgres: PostgresDep
) -> JSONResponse:
    """Each file with its latest version and what the module read of it, the first 1000 by when they came."""
    project_id = _project(project_id)
    database = await _member(settings, postgres, principal.user_id, project_id)
    base = _base(settings, project_id)
    files = []
    for row in await database.run(FILES, principal.user_id, project_id, MAX_LISTED):
        layers = await database.run(LAYERS, principal.user_id, project_id, row["document_id"])
        files.append(
            {
                "file_id": row["document_id"],
                "name": row["title"],
                "created_at": row["created_at"],
                "etag": _etag(row["version_id"]),
                "latest": _version(base, row, layers),
                "links": [{"rel": "self", "type": "application/json", "href": f"{base}/files/{row['document_id']}"}],
            }
        )
    return JSONResponse({"files": files, "links": [{"rel": "self", "href": f"{base}/files"}]})


@router.get("/{file_id}", summary="A geodata file and its versions")
async def get_file(
    principal: DocumentsPrincipal, project_id: str, file_id: FileId, settings: SettingsDep, postgres: PostgresDep
) -> JSONResponse:
    project_id = _project(project_id)
    database = await _member(settings, postgres, principal.user_id, project_id)
    rows = await _versions(database, principal.user_id, project_id, file_id)
    layers = await database.run(LAYERS, principal.user_id, project_id, rows[0]["document_id"])
    return JSONResponse(_file(_base(settings, project_id), rows, layers))


@router.delete("/{file_id}", status_code=204, summary="Remove a geodata file and its layers")
async def delete_file(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: str,
    file_id: FileId,
    settings: SettingsDep,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    if_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The file, its versions, their stored bytes and the layers read from them. With ``If-Match`` only while the
    file is as the caller saw it: its ``etag`` (its latest version's), or the ETag of its ``GET``; else 412."""
    project_id = _project(project_id)
    database = await _member(settings, postgres, principal.user_id, project_id, writes=True)
    rows = await _versions(database, principal.user_id, project_id, file_id)
    if if_match is not None:
        layers = await database.run(LAYERS, principal.user_id, project_id, rows[0]["document_id"])
        shown = JSONResponse(_file(_base(settings, project_id), rows, layers)).body
        tags = {_etag(rows[0]["version_id"]), etag_for(bytes(shown))}
        given = {value.strip().removeprefix("W/") for value in if_match.split(",")}
        if "*" not in given and not tags & given:
            raise HTTPException(412, "The file changed since its etag was read")
    document_id = rows[0]["document_id"]
    await database.execute(DELETE, principal.user_id, project_id, document_id)
    for row in rows:
        storage.delete(row["storage_key"])
    await audit.record(
        audit_log,
        "geo.file.deleted",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": project_id, "file_id": document_id, "versions": len(rows)},
    )
    return Response(status_code=204)


async def forget_expired(postgres: Any) -> int:
    """The uploads whose day is over."""
    return await postgres.execute(EXPIRED, now_iso())
