# This file was generated with the assistance of an AI coding tool.
"""What a member asks of one element, looked up in a file of facts instead of a graph (tier 2, PLAN 18).

    python -m dataregium.ifcgraph.facts MODEL OUT [--memory-mb N] [--max-entities N]

The worker runs IFC-DB's conversion on the file and puts its records, the very ones the graph of tier 3 is given, in a
small SQLite database: the nodes with their classes and values, and the references. ``entity`` and
``element_properties`` answer from it as IFC-DB's named queries of the same names answer from the graph, so that a
client reads one form in both tiers; only what the graph adds for itself, as a model id or a box, is not there. The
file is written once per content and read with a lookup by GlobalId, whatever the size of the model.

Exit code 0 is an answer, with the counts as a JSON line on stdout; 2 an error with a JSON line on stderr.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import sqlite3
import sys
import tempfile
from collections.abc import Callable, Generator, Iterator, Mapping
from pathlib import Path
from typing import Any

from ifc_db.queries import MAX_ROWS, QUERIES, NamedQuery, json_value
from ifc_db.records import read_records

SCHEMA = """
CREATE TABLE classes (class TEXT PRIMARY KEY, labels TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE nodes (step INTEGER PRIMARY KEY, class TEXT NOT NULL, global_id TEXT, props TEXT NOT NULL);
CREATE TABLE refs (a INTEGER NOT NULL, type TEXT NOT NULL, b INTEGER NOT NULL, position TEXT);
"""
INDEXES = """
CREATE INDEX nodes_global_id ON nodes (global_id) WHERE global_id IS NOT NULL;
CREATE INDEX nodes_class ON nodes (class);
CREATE INDEX refs_a ON refs (a, type);
CREATE INDEX refs_b ON refs (b, type);
"""
#: A property's value and its IFC type, by the attribute its class keeps it in.
VALUES = {
    "IfcPropertySingleValue": "NominalValue",
    "IfcPropertyEnumeratedValue": "EnumerationValues",
    "IfcPropertyListValue": "ListValues",
}


def write_facts(model: Path, out: Path, *, max_entities: int) -> dict[str, int]:
    """Convert ``model`` and write its facts to ``out``. Returns how many nodes and references went in."""
    from ifc_db.convert import write_jsonl

    nodes = references = 0
    labels: dict[str, str] = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as folder, contextlib.closing(sqlite3.connect(out)) as database:
        records = Path(folder) / "records.jsonl"
        write_jsonl(model, records, lossless=True, max_entities=max_entities)
        database.executescript("PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;" + SCHEMA)
        for batch in read_records(records):
            rows = []
            for entity in batch.entities:
                props = {**entity.props, **entity.points}
                name = str(props["ifc_class"])
                labels.setdefault(name, json.dumps(entity.labels))
                rows.append((entity.step, name, props.get("GlobalId"), json.dumps(props, ensure_ascii=False)))
            database.executemany("INSERT INTO nodes VALUES (?, ?, ?, ?)", rows)
            links = [(ref.a, ref.type, ref.b, json.dumps(ref.position)) for ref in batch.references]
            database.executemany("INSERT INTO refs VALUES (?, ?, ?, ?)", links)
            nodes += len(rows)
            references += len(links)
        database.executemany("INSERT INTO classes VALUES (?, ?)", labels.items())
        database.executescript(INDEXES)
        database.commit()
    return {"nodes": nodes, "references": references}


# -- answering ------------------------------------------------------------------------------------------------------


@contextlib.contextmanager
def _open(path: Path) -> Generator[sqlite3.Connection]:
    with contextlib.closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as database:
        yield database


def _of_class(database: sqlite3.Connection, name: str) -> set[str]:
    """The classes in the file that are ``name`` or a subclass of it."""
    return {row[0] for row in database.execute("SELECT class, labels FROM classes") if name in json.loads(row[1])}


def _linked(database: sqlite3.Connection, step: int, *, back: bool) -> list[dict[str, Any]]:
    mine, other = ("b", "a") if back else ("a", "b")
    rows = database.execute(
        f"SELECT r.type, n.step, n.global_id, n.class FROM refs r JOIN nodes n ON n.step = r.{other} "  # noqa: S608  # nosec B608
        f"WHERE r.{mine} = ? ORDER BY r.rowid",
        (step,),
    )
    return [{"attribute": kind, "step_id": of, "global_id": guid, "class": name} for kind, of, guid, name in rows]


def _entity(database: sqlite3.Connection, global_id: str) -> list[dict[str, Any]]:
    found = database.execute(
        "SELECT step, class, props FROM nodes WHERE global_id = ? ORDER BY step", (global_id,)
    ).fetchall()
    return [
        {
            "global_id": global_id,
            "class": name,
            "step_id": step,
            "attributes": {**json.loads(props), "step_id": step},
            "references": _linked(database, step, back=False),
            "referenced_by": _linked(database, step, back=True),
        }
        for step, name, props in found
    ]


def _sources(database: sqlite3.Connection, step: int, by_type: bool) -> list[int]:
    """The property sets of an object: its own, or those of its type."""
    relation, attribute = (
        ("IfcRelDefinesByType", "RELATING_TYPE")
        if by_type
        else ("IfcRelDefinesByProperties", "RELATING_PROPERTY_DEFINITION")
    )
    relations = _of_class(database, relation)
    sets = _of_class(database, "IfcPropertySet")
    found: dict[int, None] = {}
    for rel, name in database.execute(
        "SELECT n.step, n.class FROM refs r JOIN nodes n ON n.step = r.a WHERE r.b = ? AND r.type = 'RELATED_OBJECTS'",
        (step,),
    ).fetchall():
        if name not in relations:
            continue
        ends = _to(database, rel, attribute)
        if by_type:
            ends = [end for kind, _ in ends for end in _to(database, kind, "HAS_PROPERTY_SETS")]
        found.update(dict.fromkeys(end for end, kind in ends if kind in sets))
    return list(found)


def _to(database: sqlite3.Connection, step: int, attribute: str) -> list[tuple[int, str]]:
    return database.execute(
        "SELECT n.step, n.class FROM refs r JOIN nodes n ON n.step = r.b WHERE r.a = ? AND r.type = ? ORDER BY r.rowid",
        (step, attribute),
    ).fetchall()


def _element_properties(database: sqlite3.Connection, global_id: str) -> list[dict[str, Any]]:
    objects = _of_class(database, "IfcObject")
    found = database.execute("SELECT step, class FROM nodes WHERE global_id = ? ORDER BY step", (global_id,)).fetchall()
    rows: list[dict[str, Any]] = []
    for step, name in found:
        if name not in objects:
            continue
        for source, by_type in (("occurrence", False), ("type", True)):
            named = [
                (json.loads(props).get("Name"), one)
                for one in _sources(database, step, by_type)
                for (props,) in database.execute("SELECT props FROM nodes WHERE step = ?", (one,))
            ]
            for pset, one in sorted(named, key=lambda item: (item[0] is None, item[0] or "", item[1])):
                rows += [{"pset": pset, "source": source, **value} for value in _properties(database, one)]
    return rows


def _properties(database: sqlite3.Connection, pset: int) -> Iterator[dict[str, Any]]:
    kinds = _of_class(database, "IfcProperty")
    for name, props in database.execute(
        "SELECT n.class, n.props FROM refs r JOIN nodes n ON n.step = r.b "
        "WHERE r.a = ? AND r.type = 'HAS_PROPERTIES' ORDER BY r.rowid",
        (pset,),
    ).fetchall():
        if name in kinds:
            values, attribute = json.loads(props), VALUES.get(name, "")
            yield {
                "property": values.get("Name"),
                "value": values.get(attribute),
                "type": values.get(f"{attribute}__type"),
            }


_ANSWERS: dict[str, Callable[[sqlite3.Connection, str], list[dict[str, Any]]]] = {
    "entity": _entity,
    "element-properties": _element_properties,
}
#: The named queries that need no graph, in the library's own words.
FROM_THE_FILE: dict[str, NamedQuery] = {name: query for name, query in QUERIES.items() if name in _ANSWERS}


def answer(path: Path, name: str, values: Mapping[str, str | None], *, max_rows: int = MAX_ROWS) -> dict[str, Any]:
    """One of :data:`FROM_THE_FILE` with parameters its ``bind`` has checked, in the form ``run_query`` answers in.
    Blocking: run it in a thread."""
    query = FROM_THE_FILE[name]
    with _open(path) as database:
        found = _ANSWERS[name](database, str(values["global_id"]))
    if query.shape is not None:
        found = [query.shape(row) for row in found]
    rows = [[json_value(row.get(column)) for column in query.columns] for row in found[:max_rows]]
    return {"name": name, "columns": list(query.columns), "rows": rows, "truncated": len(found) > max_rows}


def names(path: Path) -> dict[str, dict[str, Any]]:
    """By GlobalId, the ``name`` of every product, and of a storey its ``elevation`` in metres too, for the nodes of
    the glTF. None where the file gives none. Blocking: run it in a thread."""
    found: dict[str, dict[str, Any]] = {}
    with _open(path) as database:
        storeys = _of_class(database, "IfcBuildingStorey")
        for name in sorted(_of_class(database, "IfcProduct")):
            for global_id, props in database.execute("SELECT global_id, props FROM nodes WHERE class = ?", (name,)):
                values = json.loads(props)
                found[str(global_id)] = {"name": values.get("Name")}
                if name in storeys:
                    found[str(global_id)]["elevation"] = values.get("elevation_m")
    return found


def main(argv: list[str] | None = None) -> int:
    from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

    parser = argparse.ArgumentParser(prog="dataregium-facts")
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    parser.add_argument("--max-entities", type=int, default=5_000_000)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        counts = write_facts(args.model, args.out, max_entities=args.max_entities)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(counts) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
