# This file was generated with the assistance of an AI coding tool.
"""A digital detailed plan as Lantmäteriet's national specification Detaljplan 4.1 has it (step 10 d5, F245 b, UL-97).

A delivery is a GeoJSON FeatureCollection whose ``feature:mediatyp`` is ``application/vnd.lm.detaljplan.v4+json``; its
features carry no GeoJSON geometry but their own in ``plangeometri`` and ``bestammelsegeometri``, in one of SWEREF 99's
projections. The geodata module's worker recognises such a file by that content (Dataspatium sends it as
``application/geo+json``), and :func:`read` gives its plans and provisions as two layers, so that the plan shows on
the map, with what the attributes break of the specification's requirements; the import then checks the geometries in
PostGIS (``natspec_sql``) and the check ``detaljplan_natspec`` judges the version on both.

The requirements, their levels (``stop`` or ``warning``, as the national geodata platform has them) and our words for
them are in ``natspec-detaljplan-4.1.json``, which Dataspatium copies (SA-235). A finding names the requirement and the
object by its identity when that is a UUID, else by its place in the file: never a text of the file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

MEDIA_TYPE = "application/vnd.lm.detaljplan.v4+json"
VERSION = "4.1"
REQUIREMENTS_FILE = Path(__file__).with_name("natspec-detaljplan-4.1.json")
PLAN = "detaljplan"
#: The layers a delivery gives, beside each other in the version.
PLAN_LAYER = "detaljplan"
PROVISION_LAYER = "planbestammelse"
PROVISIONS = frozenset({"användningsbestämmelse", "administrativ bestämmelse", "egenskapsbestämmelse"})
CRS = frozenset(f"EPSG:{code}" for code in range(3006, 3019))
HEIGHT = "EPSG:5613"
#: Plans begun after this day are held to the stricter requirements.
NEW_AFTER = "2021-12-31"
#: How many findings a version keeps: enough to act on, few enough to show.
MAX_FINDINGS = 200

STATUS = frozenset(
    {"påbörjad", "samråd", "granskning", "antagen", "överklagad", "tillsyn", "laga kraft", "upphävd", "avslutad"}
)
PLAN_TYPES = frozenset({"avstyckningsplan", "byggnadsplan", "detaljplan", "stadsplan"})
LEVELS = frozenset({"komplett", "ej komplett"})
RELIABILITY = frozenset({"god", "medel", "låg"})
LIMITS = frozenset({"uppåt", "nedåt"})
BODIES = frozenset({"byggnadsnämnd enligt PBL", "kommunstyrelse", "kommunfullmäktige"})
DECISIONS = frozenset(
    {"antagande av ny detaljplan", "antagande om ändring", "antagande om upphävande", "beslut om avslut"}
)
CONTENTS = frozenset({"plankarta", "beslutsprotokoll", "övrigt"})
DATA_TYPES = frozenset({"text", "decimaltal"})
VALUE_TYPES = frozenset({"min", "max", "exakt"})
UNITS = frozenset({"meter", "kvadratmeter", "kubikmeter", "procent", "grader", "antal", "år", "dB(A)"})
#: A geometry's type in the specification and the GeoJSON type of its ``position``.
GEOMETRIES = {
    "punkt": "Point",
    "linje": "LineString",
    "yta": "Polygon",
    "kropp": "MultiPolygon",
    "multipunkt": "MultiPoint",
    "multilinje": "MultiLineString",
    "multiyta": "MultiPolygon",
    "multikropp": "GeometryCollection",
    "multigeometri": "GeometryCollection",
}
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DATE_TIME = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+(?:Z|[+-][0-9]{2}:?[0-9]{2})?$")


@cache
def requirements() -> dict[str, dict[str, Any]]:
    """The requirements by id, as the shared file words them."""
    found = json.loads(REQUIREMENTS_FILE.read_text(encoding="utf-8"))["requirements"]
    return {requirement["id"]: requirement for requirement in found}


def recognised(document: Any) -> bool:
    """Whether a parsed GeoJSON document is a delivery of detailed plans."""
    return (
        isinstance(document, dict)
        and document.get("type") == "FeatureCollection"
        and document.get("feature:mediatyp") == MEDIA_TYPE
        and isinstance(document.get("features"), list)
    )


def finding(requirement: str, subject: str) -> dict[str, str]:
    return {"id": requirement, "level": requirements()[requirement]["level"], "object": subject}


@dataclass
class Read:
    """What :func:`read` made of a delivery: the plans' and provisions' rows and the findings of their attributes."""

    srid: int
    plans: list[tuple[int, dict[str, Any], str | None]] = field(default_factory=list)
    provisions: list[tuple[int, dict[str, Any], str | None]] = field(default_factory=list)
    findings: list[dict[str, str]] = field(default_factory=list)

    def add(self, requirement: str, subject: str) -> None:
        if len(self.findings) < MAX_FINDINGS and finding(requirement, subject) not in self.findings:
            self.findings.append(finding(requirement, subject))


def _subject(properties: dict[str, Any], place: int) -> str:
    identity = properties.get("objektidentitet")
    return identity.lower() if isinstance(identity, str) and _UUID.match(identity) else f"feature {place}"


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _dates(info: list[Any], key: str) -> list[str]:
    found: list[str] = []
    for entry in info:
        value = entry.get(key) if isinstance(entry, dict) else None
        values = value if isinstance(value, list) else [value]
        found += [v for v in values if isinstance(v, str) and _DATE.match(v)]
    return found


def _texts(value: Any, out: Read, subject: str, depth: int = 0) -> None:
    """BAS-006, BAS-010 and BAS-011 anywhere in an object's attributes."""
    if depth > 12:
        out.add("DP-Krav-0004", subject)
        return
    if isinstance(value, str):
        if not value.strip():
            out.add("BAS-006", subject)
    elif isinstance(value, list):
        for item in value:
            _texts(item, out, subject, depth + 1)
    elif isinstance(value, dict):
        if ("identitet" in value or "lank" in value or "namnrymd" in value) and not (
            value.get("identitet") or value.get("lank")
        ):
            out.add("BAS-010", subject)
        references = value.get("referens")
        for reference in references if isinstance(references, list) else [references]:
            if isinstance(reference, dict) and not (reference.get("identitet") or reference.get("lank")):
                out.add("BAS-010", subject)
        start, end = value.get("fran"), value.get("till")
        if isinstance(start, str) and isinstance(end, str) and start >= end:
            out.add("BAS-011", subject)
        for key, item in value.items():
            if key not in ("position",):
                _texts(item, out, subject, depth + 1)


def _geometries(
    descriptions: Any, out: Read, subject: str, missing: str, new: bool
) -> list[tuple[str, dict[str, Any]]]:
    """The object's geometries as (type, 2D GeoJSON), with what their form and metadata break."""
    if not isinstance(descriptions, list) or not descriptions:
        out.add(missing, subject)
        return []
    made: list[tuple[str, dict[str, Any]]] = []
    for description in descriptions:
        geometry = description.get("geometri") if isinstance(description, dict) else None
        if not isinstance(geometry, dict) or not isinstance(geometry.get("position"), dict):
            out.add(missing, subject)
            continue
        kind = geometry.get("typ")
        position = geometry["position"]
        if kind not in GEOMETRIES or position.get("type") != GEOMETRIES[kind]:
            out.add("DP-Krav-0006", subject)
            continue
        crs = geometry.get("koordinatsystemPlan")
        if crs not in CRS or geometry.get("hojdsystem", HEIGHT) != HEIGHT or geometry.get("dimension") not in (2, 3):
            out.add("DP-Krav-0006", subject)
            continue
        srid = int(str(crs).split(":")[1])
        if out.srid == 0:
            out.srid = srid
        elif srid != out.srid:
            out.add("DP-Krav-0006", subject)
            continue
        metadata = description.get("geometrimetadata")
        if not isinstance(metadata, dict):
            out.add("DP-Krav-0004", subject)
        else:
            if metadata.get("osakertLage") is not None:
                out.add("DP-0010", subject)
            when = metadata.get("tidpunktForLagesbestamning")
            if new and (
                not (isinstance(when, str) and _DATE_TIME.match(when)) or not metadata.get("lagesbestamningsmetodIPlan")
            ):
                out.add("DP-0010", subject)
        flat = flattened(position)
        if flat is None:
            out.add("DP-Krav-0004", subject)
            continue
        made.append((str(kind), flat))
    return made


def flattened(geometry: dict[str, Any], depth: int = 0) -> dict[str, Any] | None:
    """The GeoJSON geometry in two dimensions, or None when its coordinates are no nested lists of numbers."""
    if depth > 4:
        return None
    if geometry.get("type") == "GeometryCollection":
        members = geometry.get("geometries")
        if not isinstance(members, list):
            return None
        flat = [flattened(member, depth + 1) if isinstance(member, dict) else None for member in members]
        return None if any(m is None for m in flat) else {"type": "GeometryCollection", "geometries": flat}

    def strip(value: Any, level: int) -> Any:
        if level > 6 or not isinstance(value, list):
            raise ValueError
        if value and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in value):
            if len(value) < 2:
                raise ValueError
            return [float(value[0]), float(value[1])]
        return [strip(item, level + 1) for item in value]

    try:
        return {"type": geometry.get("type"), "coordinates": strip(geometry.get("coordinates"), 0)}
    except ValueError:
        return None


def _code(value: Any, allowed: frozenset[str], out: Read, subject: str) -> None:
    if value is not None and value not in allowed:
        out.add("DP-Krav-0006", subject)


def _common(properties: dict[str, Any], out: Read, subject: str) -> None:
    identity = properties.get("objektidentitet")
    if not (isinstance(identity, str) and _UUID.match(identity)):
        out.add("DP-Krav-0004", subject)
    since = properties.get("versionGiltigFran")
    if not (isinstance(since, str) and _DATE_TIME.match(since)):
        out.add("DP-Krav-0004", subject)
    if properties.get("versionGiltigTill") is not None:
        out.add("BAS-005", subject)
    _code(properties.get("anvandbarhet"), RELIABILITY, out, subject)
    _code(properties.get("vertikalAvgransning"), LIMITS, out, subject)
    quality = properties.get("kvalitetsbeskrivning")
    if quality is not None:
        if not isinstance(quality, dict) or not all(
            isinstance(quality.get(k), bool) for k in ("korrigeradeGranser", "kontrolleratPlaneringsunderlag")
        ):
            out.add("DP-Krav-0004", subject)
        else:
            _code(quality.get("digitaliseringsniva"), LEVELS, out, subject)
    for original in properties.get("ursprungligGeometri") or []:
        if isinstance(original, dict) and (original.get("format") is not None or original.get("typ") is not None):
            out.add("DP-0023", subject)
    _texts({k: v for k, v in properties.items() if k not in ("plangeometri", "bestammelsegeometri")}, out, subject)


def _plan(properties: dict[str, Any], place: int, out: Read) -> tuple[str | None, bool, bool]:
    """A plan's findings and rows; returns its identity, whether it was begun after 2021 and whether it is in
    force."""
    subject = _subject(properties, place)
    _common(properties, out, subject)
    for key in ("kommun", "namn", "syfte"):
        if not isinstance(properties.get(key), str):
            out.add("DP-Krav-0004", subject)
    _code(properties.get("status"), STATUS, out, subject)
    _code(properties.get("typ"), PLAN_TYPES, out, subject)
    if properties.get("status") is None or properties.get("typ") is None:
        out.add("DP-Krav-0004", subject)
    info = properties.get("beslutsinformation")
    if not isinstance(info, list) or not info or not all(isinstance(entry, dict) for entry in info):
        out.add("DP-Krav-0004", subject)
        info = []
    for entry in info:
        _code(entry.get("instansInomKommunen"), BODIES, out, subject)
        _code(entry.get("beslutstyp"), DECISIONS, out, subject)
        for document in entry.get("beslutshandling") or []:
            contents = document.get("innehall") if isinstance(document, dict) else None
            if not isinstance(contents, list) or not contents:
                out.add("DP-Krav-0004", subject)
            else:
                for content in contents:
                    _code(content, CONTENTS, out, subject)
    begun = _dates(info, "datumPaborjat")
    new = bool(begun) and min(begun) > NEW_AFTER
    in_force = properties.get("status") == "laga kraft"
    if in_force:
        if not _text(properties.get("beteckning")) or not isinstance(properties.get("planbeskrivning"), dict):
            out.add("DP-0005", subject)
        if not isinstance(properties.get("kvalitetsbeskrivning"), dict):
            out.add("DP-0005", subject)
        maps = [
            document
            for entry in info
            for document in entry.get("beslutshandling") or []
            if isinstance(document, dict) and "plankarta" in (document.get("innehall") or [])
        ]
        if not maps:
            out.add("DP-0014", subject)
        wanted = ("diarienummerKommun", "beslutstyp", "beslutshandling", "datumAntagande", "datumLagakraft",
                  "genomforandetid", "genomforandetidStartar")  # fmt: skip
        if not any(all(entry.get(key) not in (None, [], "") for key in wanted) for entry in info):
            out.add("DP-0017", subject)
    geometries = _geometries(properties.get("plangeometri"), out, subject, "DP-Krav-0002", new)
    if any(kind not in ("yta", "kropp") for kind, _ in geometries):
        out.add("DP-0004", subject)
    if properties.get("vertikalAvgransning") is not None and any(kind != "yta" for kind, _ in geometries):
        out.add("DP-0016", subject)
    identity = properties.get("objektidentitet")
    shown = {key: properties.get(key) for key in ("objektidentitet", "kommun", "beteckning", "namn", "status", "typ")}
    for kind, geometry in geometries:
        if kind in ("yta", "kropp"):
            row = {**shown, "feature:typ": PLAN, "paborjadEfter2021": new}
            out.plans.append((len(out.plans) + 1, row, json.dumps(geometry)))
    return (identity.lower() if isinstance(identity, str) else None), new, in_force


def _provision(properties: dict[str, Any], place: int, plans: dict[str, tuple[bool, bool]], out: Read) -> None:
    subject = _subject(properties, place)
    _common(properties, out, subject)
    reference = properties.get("planbestammelsekatalogreferens")
    if not (isinstance(reference, str) and _UUID.match(reference)) or not isinstance(
        properties.get("bestammelseformulering"), str
    ):
        out.add("DP-Krav-0004", subject)
    plan = properties.get("detaljplan")
    known = plans.get(plan.lower()) if isinstance(plan, str) else None
    if known is None:
        out.add("DP-Krav-0005", subject)
    new, in_force = known or (False, False)
    if in_force and not isinstance(properties.get("kvalitetsbeskrivning"), dict):
        out.add("DP-0005", subject)
    if in_force and new and not isinstance(properties.get("planbestammelsebeskrivning"), dict):
        out.add("DP-0012", subject)
    for value in properties.get("bestammelsevarde") or []:
        if not isinstance(value, dict) or value.get("datatyp") not in DATA_TYPES:
            out.add("DP-Krav-0006", subject)
            continue
        _code(value.get("vardetyp"), VALUE_TYPES, out, subject)
        _code(value.get("enhet"), UNITS, out, subject)
        if value["datatyp"] == "decimaltal" and (value.get("vardetyp") is None or value.get("enhet") is None):
            out.add("DP-0009", subject)
    geometries = _geometries(properties.get("bestammelsegeometri"), out, subject, "DP-Krav-0003", new)
    if any(kind not in ("punkt", "linje", "yta", "kropp") for kind, _ in geometries):
        out.add("DP-0018", subject)
    if properties.get("vertikalAvgransning") is not None and any(kind == "kropp" for kind, _ in geometries):
        out.add("DP-0015", subject)
    shown = {key: properties.get(key) for key in ("objektidentitet", "feature:typ", "detaljplan")}
    for _kind, geometry in geometries:
        row = {
            **shown,
            "planbestammelsekatalogreferens": reference.lower() if isinstance(reference, str) else None,
            "bestammelseformulering": properties.get("bestammelseformulering"),
            "paborjadEfter2021": new,
        }
        out.provisions.append((len(out.provisions) + 1, row, json.dumps(geometry)))


def read(document: dict[str, Any]) -> Read:
    """The delivery's plans and provisions as rows of two layers, in the plans' SWEREF 99 projection, and what their
    attributes break of the specification."""
    out = Read(srid=0)
    features = document["features"]
    plans: dict[str, tuple[bool, bool]] = {}
    provisions: list[tuple[int, dict[str, Any]]] = []
    for place, feature in enumerate(features, start=1):
        properties = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(properties, dict) or feature.get("type") != "Feature":
            out.add("DP-Krav-0004", f"feature {place}")
            continue
        kind = properties.get("feature:typ")
        if kind == PLAN:
            identity, new, in_force = _plan(properties, place, out)
            if identity is not None:
                plans[identity] = (new, in_force)
        elif kind in PROVISIONS:
            provisions.append((place, properties))
        else:
            out.add("DP-Krav-0004", _subject(properties, place))
    if not plans:
        out.add("DP-Krav-0002", "the delivery")
    for place, properties in provisions:
        _provision(properties, place, plans, out)
    counted = {identity: 0 for identity in plans}
    for _place, properties in provisions:
        plan = properties.get("detaljplan")
        if isinstance(plan, str) and plan.lower() in counted:
            counted[plan.lower()] += 1
    for identity, (_new, in_force) in plans.items():
        if in_force and not counted[identity]:
            out.add("DP-0005", identity)
    out.srid = out.srid or 3006
    return out


#: DP-Krav-0017 against the installation's copy of Boverket's catalogue (F255 a; ``catalogue.py``), on the
#: provisions' layer ($1): a provision whose reference is not in the catalogue, or whose wording is not the catalogue's.
CATALOGUE_SQL = """
SELECT DISTINCT 'DP-Krav-0017' AS requirement, f.properties->>'objektidentitet' AS id
FROM geo.features f
WHERE f.layer_id = $1
  AND NOT EXISTS (
      SELECT 1 FROM geo.plan_provisions c
      WHERE c.id = f.properties->>'planbestammelsekatalogreferens'
        AND c.wording = f.properties->>'bestammelseformulering'
  )
"""
#: The geometries' checks in PostGIS, in the plans' own projection, on the two layers of one version ($1: plans'
#: layer, $2: provisions' layer, $3: the projection): each row a requirement and the object it finds.
NATSPEC_SQL = """
WITH p AS (
    SELECT f.properties->>'objektidentitet' AS id, (f.properties->>'paborjadEfter2021')::boolean AS new,
           ST_Transform(f.geom, $3::integer) AS g
    FROM geo.features f WHERE f.layer_id = $1 AND f.geom IS NOT NULL
), b AS (
    SELECT f.fid, f.properties->>'objektidentitet' AS id, f.properties->>'detaljplan' AS plan,
           f.properties->>'feature:typ' AS kind, (f.properties->>'paborjadEfter2021')::boolean AS new,
           ST_Transform(f.geom, $3::integer) AS g
    FROM geo.features f WHERE f.layer_id = $2 AND f.geom IS NOT NULL
), broken AS (
    SELECT 'DP-Krav-0018' AS requirement, id FROM p WHERE NOT ST_IsValid(g)
    UNION ALL SELECT 'DP-Krav-0018', id FROM b WHERE NOT ST_IsValid(g) OR NOT ST_IsSimple(g)
), vp AS (SELECT * FROM p WHERE ST_IsValid(g)), vb AS (SELECT * FROM b WHERE ST_IsValid(g) AND ST_IsSimple(g))
SELECT requirement, id FROM broken
UNION ALL
SELECT 'DP-0003', vb.id FROM vb JOIN vp ON lower(vp.id) = lower(vb.plan)
WHERE NOT ST_Covers(ST_Buffer(vp.g, 0.1), vb.g)
UNION ALL
SELECT 'DP-0002', vp.id FROM vp
WHERE ST_Area(ST_Difference(ST_Buffer(vp.g, -0.1), coalesce(
    (SELECT ST_Union(vb.g) FROM vb WHERE lower(vb.plan) = lower(vp.id) AND ST_Dimension(vb.g) = 2),
    'GEOMETRYCOLLECTION EMPTY'::geometry))) > 0.01
UNION ALL
SELECT CASE WHEN a.new THEN 'DP-Krav-0011' ELSE 'DP-Krav-0012' END, a.id
FROM vb a JOIN vb c ON a.fid < c.fid AND lower(a.plan) = lower(c.plan) AND a.kind = c.kind
WHERE ST_Dimension(a.g) = 2 AND ST_Dimension(c.g) = 2
  AND ST_DWithin(a.g, c.g, CASE WHEN a.new THEN 0.4 ELSE 1.9 END) AND ST_Distance(a.g, c.g) >= 0.1
UNION ALL
SELECT CASE WHEN a.new THEN 'DP-Krav-0013' ELSE 'DP-Krav-0014' END, a.id
FROM vb a JOIN vb c ON a.fid < c.fid AND lower(a.plan) = lower(c.plan) AND a.kind = c.kind
WHERE ST_Dimension(a.g) = 2 AND ST_Dimension(c.g) = 2 AND ST_Overlaps(a.g, c.g)
  AND ST_Area(ST_Intersection(a.g, c.g)) < 5
LIMIT 200
"""


def subject_of(identity: Any) -> str:
    """An object as a finding names it: its identity when that is a UUID, else nothing of it."""
    return identity.lower() if isinstance(identity, str) and _UUID.match(identity) else "an object"


def judged(findings: list[dict[str, str]]) -> tuple[str, str | None]:
    """The status and the words of a version's findings (F249 a): ``failed`` when a requirement that stops a delivery
    fails, ``passed`` otherwise, its warnings in the words."""
    if not findings:
        return "passed", None
    stops = [f for f in findings if f.get("level") == "stop"]
    ordered = stops + [f for f in findings if f.get("level") != "stop"]
    words = "; ".join(f"{f['level']}: {f['id']} ({f['object']})" for f in ordered[:50])
    if len(ordered) > 50:
        words += f"; and {len(ordered) - 50} more"
    return ("failed" if stops else "passed"), words
