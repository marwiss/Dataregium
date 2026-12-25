# This file was generated with the assistance of an AI coding tool.
"""release.json, the facts of a release for those who run the server, and the notes' paragraph on going back: from
facts.py run in this release's image and in the one before, the tag, the commit and the images' digests checked with
``docker buildx imagetools inspect``. Standard library only; run by release.yml:

    python manifest.py --current now.json --previous before.json --tag v0.7.3 --previous-tag v0.7.2 \
        --commit SHA --image ghcr.io/marwiss/dataregium --digest sha256:… --gherkin-digest sha256:… \
        --out release.json --notes notes.md

The first release has none before it: ``--previous`` and ``--previous-tag`` are then left out.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

FORM = "dataregium-release/1"
NOTHING: dict[str, Any] = {"postgres": [], "geo": [], "settings": [], "defaults": {}, "routes": []}
TAG = re.compile(r"^v\d+\.\d+\.\d+$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")


def _added(before: list[str], after: list[str]) -> list[str]:
    return sorted(set(after) - set(before))


def _migrations(before: list[str], after: list[str]) -> dict[str, Any]:
    return {"before": len(before), "after": len(after), "added": [name for name in after if name not in before]}


def manifest(
    current: dict[str, Any],
    previous: dict[str, Any] | None,
    *,
    tag: str,
    previous_tag: str | None,
    commit: str,
    image: str,
    digest: str,
    gherkin_digest: str,
) -> dict[str, Any]:
    """The facts of the release beside those of the one before it, None for the first."""
    if (previous is None) != (previous_tag is None):
        raise ValueError("the previous release is not in its form: its facts and its tag go together")
    first = previous is None
    previous = previous or NOTHING
    for value, form, what in (
        (tag, TAG, "tag"),
        (previous_tag or tag, TAG, "previous tag"),
        (commit, COMMIT, "commit"),
        (digest, DIGEST, "digest"),
        (gherkin_digest, DIGEST, "gherkin digest"),
    ):
        if not form.match(value):
            raise ValueError(f"the {what} is not in its form: {value!r}")
    version = tag.removeprefix("v")
    if current["version"] != version:
        raise ValueError(f"the image says {current['version']}, the tag {tag}")
    migrations = {
        "postgres": _migrations(previous["postgres"], current["postgres"]),
        "geo": _migrations(previous["geo"], current["geo"]),
    }
    added = migrations["postgres"]["added"] + [f"geo/{name}" for name in migrations["geo"]["added"]]
    before, after = previous["defaults"], current["defaults"]
    changed = sorted(name for name in set(before) & set(after) if before[name] != after[name])
    return {
        "form": FORM,
        "release": version,
        "tag": tag,
        "commit": commit,
        "previous": None if first else {"release": previous["version"], "tag": previous_tag},
        "images": {
            "default": {"name": f"{image}:{version}", "digest": digest},
            "gherkin": {"name": f"{image}:{version}-gherkin", "digest": gherkin_digest},
        },
        "migrations": migrations,
        # There are no down migrations: a release with migrations is undone with the backup taken before it.
        "reversible": not added,
        "previous_reads_database": not added,
        "settings": {
            "added": _added(previous["settings"], current["settings"]),
            "removed": _added(current["settings"], previous["settings"]),
            "changed_defaults": {name: {"before": before[name], "after": after[name]} for name in changed},
        },
        "routes": {
            "added": _added(previous["routes"], current["routes"]),
            "removed": _added(current["routes"], previous["routes"]),
        },
        "going_back": going_back(version, None if first else previous["version"], added),
    }


def going_back(version: str, previous: str | None, added: list[str]) -> str:
    """The notes' paragraph on going back to the release before (Servern's point 4)."""
    if previous is None:
        return (
            f"{version} is the first release. A server that ran a version from before it goes back with the backup taken "
            "before the upgrade, restored with `dataregium restore`."
        )
    if not added:
        return (
            f"{version} adds no migrations: {previous} starts on the database as {version} leaves it, so going back "
            "is starting the image before."
        )
    return (
        f"{version} applies the migrations {', '.join(added)}. {previous} refuses to start on a database that has "
        f"them, so going back to {previous} needs the backup taken before the upgrade, restored with "
        "`dataregium restore`."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("current", "previous", "out", "notes"):
        parser.add_argument(f"--{name}", type=Path, required=name != "previous")
    for name in ("tag", "previous-tag", "commit", "image", "digest", "gherkin-digest"):
        parser.add_argument(f"--{name}", required=name != "previous-tag")
    args = parser.parse_args()
    built = manifest(
        json.loads(args.current.read_text(encoding="utf-8")),
        json.loads(args.previous.read_text(encoding="utf-8")) if args.previous else None,
        tag=args.tag,
        previous_tag=args.previous_tag,
        commit=args.commit,
        image=args.image,
        digest=args.digest,
        gherkin_digest=args.gherkin_digest,
    )
    args.out.write_text(json.dumps(built, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    with args.notes.open("a", encoding="utf-8") as notes:
        notes.write(f"\n### Going back\n\n{built['going_back']}\n\nThe release's facts are in `release.json`.\n")


if __name__ == "__main__":
    main()
