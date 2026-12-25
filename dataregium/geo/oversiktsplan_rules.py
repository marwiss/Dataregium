# This file was generated with the assistance of an AI coding tool.
"""What a comprehensive plan breaks of Lantmäteriet's national specification Översiktsplan 1.0 (step 8, SA-314).

:func:`judge` reads the plan's, the decisions' and the contents' attributes, and ``NATSPEC_SQL`` the contents'
geometries once they are in PostGIS; the check ``oversiktsplan_natspec`` judges the version on both. The requirements,
their levels and our words for them are in ``natspec-oversiktsplan-1.0.json``. A finding names the requirement and the
object by its identity when that is a UUID, else by its place in the file: never a text of the file.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import Any

VERSION = "1.0"
REQUIREMENTS_FILE = Path(__file__).with_name("natspec-oversiktsplan-1.0.json")
#: How many findings a version keeps, those that stop a delivery first.
MAX_FINDINGS = 200
SCHEMA = "ÖP-X01"
#: Plans begun after this day are digital from the start (OP-052).
DIGITAL_AFTER = "2026-12-31"
#: Two parts of a line that turn back on themselves by this many degrees or less are a spike (ÖP-X05).
SPIKE = math.cos(math.radians(12))

ADOPTED = frozenset(
    {
        "antagen",
        "fastställd som aktuell",
        "fastställd som inaktuell",
        "angivet innehåll fastställt som inaktuellt",
        "ersatt av ny plan",
    }
)
STATEMENT = "länsstyrelsens granskningsyttrande"
ASSESSMENT = "miljökonsekvensbeskrivning"
EARLIER_PLAN = "översiktsplan"
BASES = frozenset({STATEMENT, ASSESSMENT, EARLIER_PLAN})
#: The content types that have neither precision nor complementing type (OP-JSON-061).
BARE = frozenset({"teknisk infrastruktur", "sjöfart", "vägtrafik", "järnväg", "luftfart"})
ENERGY = "energiproduktion"
#: The groups of Boverket's catalogue that a rule names.
BOUNDARY = "plangeometri"
AREA = "område"
LAND_USE = "mark- och vattenanvändning"
DIRECTION = "utvecklingsinriktning"
INTEREST = "riksintressen enligt 3 och 4 kap. mb"
INTERESTS = frozenset({INTEREST, "riksintresse kommunens ställningstagande"})
_BOTH = frozenset(
    {
        "övriga förhållanden av väsentlig betydelse",
        "konsekvenser",
        "särskilt värdefulla byggnadsverk, allmänna platser och bebyggelseområden",
        "miljökvalitetsnormer enligt 5 kap. mb",
    }
)
#: The groups whose contents, in an adopted plan, refer to a section of the type Ställningstagande or Beskrivning.
SECTIONS = {
    "OP-048": (
        "ställningstagande",
        _BOTH
        | {
            "avvikelse från regionplan",
            "bostadsförsörjning",
            "klimatrelaterade risker",
            "landsbygdsutveckling i strandnära läge",
            LAND_USE,
            "mellankommunala och regionala intressen",
            "mål, planer och program",
            DIRECTION,
            "riksintresse kommunens ställningstagande",
        },
    ),
    "OP-050": ("beskrivning", _BOTH | {INTEREST}),
}

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
_BOOKMARK = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
_CODE = re.compile(r"[0-9]{4}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?[0-9]*(?:Z|[+-][0-9]{2}:[0-9]{2})"
)

# ---- the schema's values (ÖP-X01) ----------------------------------------------------------------------------------

Holds = Callable[[Any], bool]


def _string(value: Any) -> bool:
    return isinstance(value, str)


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _uuid(value: Any) -> bool:
    return isinstance(value, str) and _UUID.fullmatch(value) is not None


def _day(value: Any) -> bool:
    if not isinstance(value, str) or _DAY.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _time(value: Any) -> bool:
    if not isinstance(value, str) or _TIME.fullmatch(value) is None:
        return False
    try:
        datetime.fromisoformat(value[:19])
    except ValueError:
        return False
    return True


def _bool(value: Any) -> bool:
    return isinstance(value, bool)


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _any(value: Any) -> bool:
    return True


def _one_of(*words: str) -> Holds:
    return lambda value: isinstance(value, str) and value in words


def _list(holds: Holds) -> Holds:
    return lambda value: isinstance(value, list) and bool(value) and all(holds(item) for item in value)


def _object(required: dict[str, Holds], optional: dict[str, Holds] | None = None) -> Holds:
    """An object with each of the required fields, none but those and the optional, and each as it is to be."""
    known = {**(optional or {}), **required}
    return lambda value: (
        isinstance(value, dict)
        and required.keys() <= value.keys()
        and all(key in known and known[key](item) for key, item in value.items())
    )


_VALUE = _object({"varde": _text, "vardereferens": _uuid, "grupp": _text, "gruppreferens": _uuid})
_REFERENCE = _object(
    {"identitet": _string, "producentensIdentitet": _string, "tidsstampel": _time, "avser": _text},
    {"namnrymd": _string, "lank": _string},
)
_DOCUMENT = _object({"namn": _text, "externReferens": _REFERENCE}, {"kortnamn": _text, "specifikReferens": _text})
_SECTION = _object({"avsnittstyp": _VALUE, "avsnittsbokmarke": _list(_text), "dokument": _DOCUMENT})
_COMMON: dict[str, Holds] = {"feature:typ": _string, "objektidentitet": _uuid, "versionGiltigFran": _time}
_VERSION: dict[str, Holds] = {"objektversion": _whole, "versionGiltigTill": _time}
_PLAN = _object(
    {
        **_COMMON,
        "kommunkod": _string,  # its form is OP-JSON-004
        "kommunnamn": _text,
        "planhandelse": _VALUE,
        "datumPlanhandelse": _day,
        "datumPaborjat": _day,
        "digitaltUrsprung": _bool,
        "underlag": _list(_object({"underlagstyp": _VALUE, "underlag": _list(_DOCUMENT)})),
    },
    {
        **_VERSION,
        "beslut": _uuid,
        "planensTitel": _text,
        "digitaliseringsbeskrivning": _text,
        "dokument": _list(_SECTION),
    },
)
_DECISION = _object(
    {
        **_COMMON,
        "beslutandeOrganisation": _object({}, {"organisationsnamn": _text, "organisationsnummer": _text}),
        "diarienummer": _text,
        "handelse": _list(_object({"handelsetyp": _one_of("fattat", "överklagat", "laga kraft"), "datum": _day})),
        "paverkar": _list(_object({"identitet": _uuid}, {"objekttyp": _one_of("oversiktsplan", "innehallOP")})),
    },
    {
        **_VERSION,
        "beslutandeInstans": _one_of("kommunfullmäktige"),
        "rubrik": _text,
        "innehall": _text,
        "beslutsdokument": _list(_DOCUMENT),
        "underlagsmaterial": _list(_DOCUMENT),
        "arkividentitet": _text,
    },
)


def _measured(value: Any) -> bool:
    """The rest of a geometry, whose type, projection and position the reader has judged."""
    return (
        isinstance(value, dict)
        and value.get("dimension") in (2, 3)
        and value.get("hojdsystem", "EPSG:5613") == "EPSG:5613"
    )


_CONTENT = _object(
    {
        **_COMMON,
        "oversiktsplan": _uuid,
        "innehallstyp": _VALUE,
        "planhandelse": _VALUE,
        "datumPlanhandelse": _day,
        "underErsattning": _bool,
        "illustrativaGranser": lambda value: value is True,
    },
    {
        **_VERSION,
        "beslut": _uuid,
        "anvandningsstatus": _text,
        "kompletterandeInnehallstyp": _VALUE,
        "datumPaborjat": _day,
        "namn": _text,
        "precisering": _text,
        "geometri": _measured,
        "vertikalAvgransning": _one_of("nedåt", "uppåt"),
        "berorAnnatInnehall": _list(_uuid),
        "utbyggnadsordning": _text,
        "sambandsniva": _list(_VALUE),
        "presentationsskala": _whole,
        "externReferens": _list(_REFERENCE),
        "dokument": _list(_SECTION),
    },
)

# ---- the findings --------------------------------------------------------------------------------------------------


@cache
def requirements() -> dict[str, dict[str, Any]]:
    """The requirements by id, as the shared file words them."""
    found = json.loads(REQUIREMENTS_FILE.read_text(encoding="utf-8"))["requirements"]
    return {requirement["id"]: requirement for requirement in found}


def finding(requirement: str, subject: str) -> dict[str, str]:
    return {"id": requirement, "level": requirements()[requirement]["level"], "object": subject}


class _Findings:
    """Each requirement and object once, no more of a requirement than a version keeps in all."""

    def __init__(self) -> None:
        self.found: dict[tuple[str, str], None] = {}
        self.counted: Counter[str] = Counter()

    def add(self, requirement: str, subject: str) -> None:
        if (requirement, subject) not in self.found and self.counted[requirement] < MAX_FINDINGS:
            self.found[requirement, subject] = None
            self.counted[requirement] += 1

    def kept(self) -> list[dict[str, str]]:
        made = [finding(requirement, subject) for requirement, subject in self.found]
        return sorted(made, key=lambda f: f["level"] != "stop")[:MAX_FINDINGS]


def _fold(value: Any) -> str:
    return " ".join(value.split()).lower() if isinstance(value, str) else ""


def _word(value: Any, key: str = "varde") -> str:
    """A catalogue value's word, or its group's, to compare; "" for what is none."""
    return _fold(value.get(key)) if isinstance(value, dict) else ""


def group(properties: dict[str, Any]) -> str:
    return _word(properties.get("innehallstyp"), "grupp")


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _lines(geometry: dict[str, Any]) -> Iterator[tuple[list[list[float]], bool]]:
    """The lines of a two-dimensional GeoJSON geometry the reader has found sound, and whether each is a ring."""
    for member in _dicts(geometry.get("geometries")):
        yield from _lines(member)
    kind, coordinates = geometry["type"], geometry.get("coordinates") or []
    if kind == "LineString":
        yield coordinates, False
    elif kind in ("MultiLineString", "Polygon"):
        yield from ((line, kind == "Polygon") for line in coordinates)
    elif kind == "MultiPolygon":
        yield from ((ring, True) for polygon in coordinates for ring in polygon)


def spiked(geometry: dict[str, Any]) -> bool:
    """Whether a line of the geometry turns back on itself by 12 degrees or less."""
    for line, ring in _lines(geometry):
        points: list[list[float]] = []
        for point in line:
            if not points or math.dist(points[-1], point) > 0.001:
                points.append(point)
        if ring and len(points) > 1 and math.dist(points[0], points[-1]) <= 0.001:
            points.pop()
        if len(points) < 3:
            continue
        for place in range(0 if ring else 1, len(points) if ring else len(points) - 1):
            (ax, ay), (bx, by), (cx, cy) = points[place - 1], points[place], points[(place + 1) % len(points)]
            lengths = math.hypot(ax - bx, ay - by) * math.hypot(cx - bx, cy - by)
            if lengths and ((ax - bx) * (cx - bx) + (ay - by) * (cy - by)) / lengths >= SPIKE:
                return True
    return False


Object = tuple[str, dict[str, Any], dict[str, Any] | None]


def subject(properties: dict[str, Any], place: int) -> str:
    identity = properties.get("objektidentitet")
    return identity.lower() if isinstance(identity, str) and _uuid(identity) else f"feature {place}"


def judge(plans: list[Object], decisions: list[Object], contents: list[Object]) -> list[dict[str, str]]:
    """What the attributes break, of each object as its name, its properties and its geometry in two dimensions."""
    out = _Findings()
    if len(plans) != 1:
        out.add("OP-JSON-001", "the delivery")
    for objects, holds in ((plans, _PLAN), (decisions, _DECISION), (contents, _CONTENT)):
        for name, properties, _geometry in objects:
            if not holds(properties):
                out.add(SCHEMA, name)
            for section in _dicts(properties.get("dokument")):
                marks = section.get("avsnittsbokmarke")
                if any(_text(m) and not _BOOKMARK.fullmatch(m) for m in (marks if isinstance(marks, list) else [])):
                    out.add("OP-JSON-003", name)
    name, plan, _geometry = plans[0] if plans else ("the delivery", {}, None)
    _plan(name, plan, decisions, contents, out)
    _contents(plan, contents, out)
    known = {n for n, _properties, _geometry in contents}
    for decision, properties, _geometry in decisions:
        affected = _dicts(properties.get("paverkar"))
        identities = {_fold(item.get("identitet")) for item in affected}
        kinds = {item.get("objekttyp") for item in affected if isinstance(item.get("objekttyp"), str)}
        if (name in identities or "oversiktsplan" in kinds) and (identities & known or "innehallOP" in kinds):
            out.add("OP-JSON-005", decision)
    return out.kept()


def _plan(name: str, plan: dict[str, Any], decisions: list[Object], contents: list[Object], out: _Findings) -> None:
    code = plan.get("kommunkod")
    if isinstance(code, str) and not _CODE.fullmatch(code):
        out.add("OP-JSON-004", name)
    digital = plan.get("digitaltUrsprung")
    adopted = _word(plan.get("planhandelse")) in ADOPTED
    bases = {_word(basis.get("underlagstyp")) for basis in _dicts(plan.get("underlag")) if basis.get("underlag")}
    groups = Counter(group(properties) for _name, properties, _geometry in contents)
    if bases - BASES - {""}:
        out.add("OP-JSON-062", name)
    if digital is False:
        if EARLIER_PLAN not in bases or groups[BOUNDARY] != 1:
            out.add("OP-JSON-032", name)
        linked = any(properties.get("dokument") for _name, properties, _geometry in contents)
        if decisions or plan.get("beslut") or plan.get("dokument") or linked:
            out.add("OP-JSON-036", name)
        begun = plan.get("datumPaborjat")
        if isinstance(begun, str) and _day(begun) and begun > DIGITAL_AFTER:
            out.add("OP-052", name)
    if adopted:
        if not {STATEMENT, ASSESSMENT} <= bases:
            out.add("OP-JSON-042", name)
        if digital is True and not decisions:
            out.add("OP-JSON-044", name)
        if digital is True and not all(groups[wanted] for wanted in (BOUNDARY, LAND_USE, DIRECTION)):
            out.add("OP-046", name)


def _contents(plan: dict[str, Any], contents: list[Object], out: _Findings) -> None:
    linked = plan.get("digitaltUrsprung") is True and _word(plan.get("planhandelse")) in ADOPTED
    alike: dict[tuple[str, str, str], list[tuple[str, bool]]] = defaultdict(list)
    for name, properties, geometry in contents:
        kind, complement = _word(properties.get("innehallstyp")), _word(properties.get("kompletterandeInnehallstyp"))
        of = group(properties)
        alike[of, kind, complement].append((name, geometry is not None))
        if kind == ENERGY:
            out.add("OP-JSON-060", name)
        if kind in BARE and (properties.get("precisering") or properties.get("kompletterandeInnehallstyp")):
            out.add("OP-JSON-061", name)
        if of in INTERESTS and not properties.get("externReferens"):
            out.add("OP-040", name)
        if geometry is None:
            if of in (BOUNDARY, AREA):
                out.add("OP-JSON-034" if of == BOUNDARY else "OP-JSON-038", name)
        else:
            if of in (BOUNDARY, AREA) and geometry["type"] not in ("Polygon", "MultiPolygon"):
                out.add("OP-054", name)
            if of in INTERESTS and len(geometry.get("geometries") or geometry.get("coordinates") or []) > 1:
                if geometry["type"].startswith("Multi") or geometry["type"] == "GeometryCollection":
                    out.add("OP-056", name)
            if spiked(geometry):
                out.add("ÖP-X05", name)
        if linked:
            sections = {_word(section.get("avsnittstyp")) for section in _dicts(properties.get("dokument"))}
            for requirement, (wanted, groups) in SECTIONS.items():
                if of in groups and wanted not in sections:
                    out.add(requirement, name)
    for (_of, kind, _complement), found in alike.items():
        if kind and len(found) > 1 and not any(drawn for _name, drawn in found):
            for name, _drawn in found:
                out.add("OP-057", name)


#: The contents' geometries in PostGIS ($1: the contents' layers, $2: their projection, $3: the group of the plan's
#: boundary, $4: that of land and water use): a line that crosses itself, and a use outside the boundary. A geometry
#: collection is left out: the functions do not take one.
NATSPEC_SQL = """
WITH c AS (
    SELECT f.properties->>'objektidentitet' AS id, lower(f.properties->>'innehallsgrupp') AS kind,
           ST_Transform(f.geom, $2::integer) AS g
    FROM geo.features f
    WHERE f.layer_id = ANY($1::text[]) AND f.geom IS NOT NULL AND GeometryType(f.geom) <> 'GEOMETRYCOLLECTION'
), tried AS MATERIALIZED (
    SELECT id, kind, g, CASE WHEN ST_IsValid(g) THEN ST_IsSimple(g) ELSE false END AS sound FROM c
), boundary AS MATERIALIZED (
    SELECT ST_Buffer(ST_Union(g), 0.1) AS g FROM tried WHERE sound AND kind = $3 AND ST_Dimension(g) = 2
)
SELECT 'ÖP-X04' AS requirement, id FROM tried WHERE NOT sound AND ST_Dimension(g) > 0
UNION ALL
SELECT 'OP-055', tried.id FROM tried, boundary
WHERE tried.sound AND tried.kind = $4 AND boundary.g IS NOT NULL AND NOT ST_Covers(boundary.g, tried.g)
LIMIT 200
"""
