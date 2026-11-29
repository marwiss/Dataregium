# This file was generated with the assistance of an AI coding tool.
"""ifcmerge as the server runs it (ADR 0030, UL-48, fas 5.3): what a file must be for it, and how its answers are read.

ifcmerge itself is GPL-3.0-or-later and needs Perl with DateTime, so these tests run a stand-in written here that
answers as ifcmerge does: ``Success!`` and the merged file, or a JSON report over several lines on stdout and exit 1.
The real one is tried where ``OPENCDE_TEST_IFCMERGE`` names it (CI, the image)."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path

import pytest

from opencde.repos.merge import (
    Merged,
    MergeError,
    collapse_identities,
    environment,
    inputs,
    merge,
    normalized_copy,
    re_exported,
    shape,
    why_not,
)
from tests.conftest import FIXTURES_DIR

STAND_IN = FIXTURES_DIR / "ifcmerge_stand_in.py"


def model(*lines: str, schema: str = "IFC4") -> bytes:
    head = f"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('{schema}'));\nENDSEC;\nDATA;\n"
    return (head + "".join(line + "\n" for line in lines) + "ENDSEC;\nEND-ISO-10303-21;\n").encode()


WALL = "#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'W',$,$,$,$,$,$);"


def _shape(tmp_path: Path, data: bytes):
    path = tmp_path / f"{len(list(tmp_path.iterdir()))}.ifc"
    path.write_bytes(data)
    return shape(path)


def test_a_file_is_merged_only_when_every_line_of_its_data_is_one_instance(tmp_path: Path) -> None:
    one = _shape(tmp_path, model("#1=IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'P',$,$,$,$,$,$);", WALL))
    assert (
        one.whole
        and one.schema == "IFC4"
        and one.global_ids == {"0YvctVUKr0kugbFTf53O9L": 1, "2O2Fr$t4X7Zf8NOew3FLOH": 5}
    )
    split = _shape(tmp_path, model("#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,", "'W',$,$,$,$,$,$);"))
    spaced = _shape(tmp_path, model("#5 = IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'W',$,$,$,$,$,$);"))
    assert not split.whole, "ifcmerge reads #id=...; at the start of a line, nothing else"
    assert spaced.whole and spaced.global_ids == {"2O2Fr$t4X7Zf8NOew3FLOH": 5}, "its copy is written #id=CLASS"
    assert why_not(one, one, one) is None
    assert "whole instance" in str(why_not(one, split, one))
    assert "schema" in str(why_not(one, _shape(tmp_path, model(WALL, schema="IFC2X3")), one))


def test_a_re_export_is_never_merged(tmp_path: Path) -> None:
    base = _shape(tmp_path, model(WALL, "#6=IFCWALL('3eT96F_cnDsOufCEsotwtp',$,'V',$,$,$,$,$,$);"))
    renumbered = _shape(
        tmp_path,
        model(
            "#15=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'W',$,$,$,$,$,$);",
            "#16=IFCWALL('3eT96F_cnDsOufCEsotwtp',$,'V',$,$,$,$,$,$);",
        ),
    )
    assert re_exported(base, renumbered) and not re_exported(base, base)
    assert "re-export" in str(why_not(base, base, renumbered))


def test_ifcmerge_gets_every_instance_written_as_it_reads_one(tmp_path: Path) -> None:
    """A tool that writes ``#id= CLASS`` would have every instance changed class against IfcOpenShell's ``#id=CLASS``
    in ifcmerge's eyes; the copies it gets are written alike, and nothing else changes."""
    source = tmp_path / "spaced.ifc"
    lines = ("#1= IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'P = #2',$,$,$,$,$,$);", "#12 =\tIFCWALL($);", "#3=IFCWALL($);")
    source.write_bytes(model(*lines).replace(b"\n", b"\r\n"))
    target = tmp_path / "copy.ifc"
    assert normalized_copy(source, target) == 12
    expected = ("#1=IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'P = #2',$,$,$,$,$,$);", "#12=IFCWALL($);", lines[2])
    assert target.read_bytes() == model(*expected).replace(b"\n", b"\r\n")
    given = inputs(tmp_path, source, source, source)
    assert given.highest == (12, 12, 12) and [path.name for path in given.paths] == [
        "base.ifc",
        "theirs.ifc",
        "ours.ifc",
    ]


def test_the_actors_both_sides_made_stand_once_after_the_merge(tmp_path: Path) -> None:
    """Two change sets on one base each make the server's organisation and application: once merged, the other
    side's go into main's, whatever the application's version, and every reference follows outside the strings."""
    org = "IFCORGANIZATION($,'Dataregium',$,$,$)"
    theirs = tmp_path / "theirs.ifc"
    theirs.write_bytes(model(f"#10={org};", "#11=IFCAPPLICATION(#10,'0.1.0','Dataregium','Dataregium');"))
    merged = tmp_path / "merged.ifc"
    lines = (
        f"#10={org};",
        "#11=IFCAPPLICATION(#10,'0.1.0','Dataregium','Dataregium');",
        f"#20={org};",
        "#21=IFCAPPLICATION(#20,'0.1.1','Dataregium','Dataregium');",
        "#22=IFCPERSON($,'editor',$,$,$,$,$,$);",
        "#23=IFCPERSONANDORGANIZATION(#22,#20,$);",
        "#24=IFCOWNERHISTORY(#23,#21,$,.ADDED.,$,$,$,0);",
        "#25=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',#24,'Not #20, it''s #21',$,$,$,$,$,$);",
    )
    merged.write_bytes(model(*lines))
    assert collapse_identities(merged, theirs) == {20: 10, 21: 11}
    assert merged.read_bytes() == model(
        lines[0],
        lines[1],
        lines[4],
        "#23=IFCPERSONANDORGANIZATION(#22,#10,$);",
        "#24=IFCOWNERHISTORY(#23,#11,$,.ADDED.,$,$,$,0);",
        lines[7],
    )
    assert collapse_identities(merged, theirs) == {}, "nothing more to do"


def test_perl_gets_no_variable_that_loads_a_module(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PERL5LIB", "/tmp/evil")
    monkeypatch.setenv("PERL5OPT", "-Mevil")
    env = environment()
    assert env["TZ"] == "UTC" and env["LC_ALL"] == "C" and "PERL5LIB" not in env and "PERL5OPT" not in env


def _merge(tmp_path: Path, ours: bytes, seconds: float = 20) -> Merged:
    stand_in = STAND_IN
    files = {}
    for name, data in (("b", model(WALL)), ("t", model(WALL)), ("o", ours)):
        files[name] = tmp_path / f"{name}.ifc"
        files[name].write_bytes(data)
    folder = tmp_path / "merging"
    folder.mkdir(exist_ok=True)
    return asyncio.run(
        merge(
            perl=sys.executable,
            ifcmerge=str(stand_in),
            base=files["b"],
            theirs=files["t"],
            ours=files["o"],
            folder=folder,
            seconds=seconds,
            memory_mb=1024,
        )
    )


def test_a_merge_gives_the_merged_file(tmp_path: Path) -> None:
    done = _merge(tmp_path, model(WALL, "#6=IFCWALL($);"))
    assert done.path == tmp_path / "merging" / "merged.ifc" and done.conflicts == []
    assert done.path.read_bytes() == model(WALL, "#6=IFCWALL($);")


def test_the_conflicts_are_read_from_the_report_over_several_lines(tmp_path: Path) -> None:
    done = _merge(tmp_path, model(WALL, "/* CONFLICT */"))
    assert done.path is None and done.conflicts[0]["type"] == "attribute_conflict"
    assert done.conflicts[0]["local_value"] == "'b\x07'", "a raw control character in a value is read"


def test_an_answer_that_is_neither_is_an_error_without_the_files_text(tmp_path: Path) -> None:
    with pytest.raises(MergeError, match="exit code 1") as raised:
        _merge(tmp_path, model(WALL, "/* BROKEN */"))
    assert "BROKEN" not in str(raised.value)
    with pytest.raises(MergeError, match="exceeded"):
        _merge(tmp_path, model(WALL, "/* SLOW */"), seconds=2)


REAL = os.environ.get("OPENCDE_TEST_IFCMERGE")


@pytest.mark.skipif(not REAL or shutil.which("perl") is None, reason="OPENCDE_TEST_IFCMERGE names no ifcmerge")
def test_the_real_ifcmerge_merges_changes_to_two_attributes_and_reports_one_changed_twice(tmp_path: Path) -> None:
    """Our own fixtures: the base has a wall; main renames it and the upload changes its description, which merge;
    then both rename it, which is a conflict on the attribute, named by its index."""
    base = tmp_path / "base.ifc"
    base.write_bytes(model(WALL))
    theirs = tmp_path / "theirs.ifc"
    theirs.write_bytes(model("#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Main',$,$,$,$,$,$);"))
    ours = tmp_path / "ours.ifc"
    ours.write_bytes(model("#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'W','Described',$,$,$,$,$);"))

    def run(upload: Path, name: str, on: Path = base) -> Merged:
        folder = tmp_path / name
        folder.mkdir()
        return asyncio.run(
            merge(
                perl="perl",
                ifcmerge=str(REAL),
                base=on,
                theirs=theirs,
                ours=upload,
                folder=folder,
                seconds=60,
                memory_mb=2048,
            )
        )

    done = run(ours, "one")
    assert done.path is not None
    assert b"#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Main','Described',$,$,$,$,$);" in done.path.read_bytes()
    spaced = tmp_path / "spaced.ifc"  # a tool's #5= IFCWALL, the sides IfcOpenShell's #5=IFCWALL
    spaced.write_bytes(model(WALL.replace("#5=", "#5= ")))
    again = run(ours, "spaced", spaced)
    assert again.path is not None, again.conflicts
    assert b"#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Main','Described',$,$,$,$,$);" in again.path.read_bytes()
    both = tmp_path / "both.ifc"
    both.write_bytes(model("#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Upload',$,$,$,$,$,$);"))
    conflict = run(both, "two")
    assert conflict.path is None
    assert [(c["type"], c["entity_id"], c["attribute_index"]) for c in conflict.conflicts] == [
        ("attribute_conflict", 5, 3)
    ]


def test_a_placement_both_sides_moved_is_a_conflict_ifcmerge_would_settle_by_itself(tmp_path: Path) -> None:
    """F201 b: main and the upload each give the wall another placement; ifcmerge keeps main's without a word, and
    the server reports it. A name both renamed is ifcmerge's own conflict, and an owner history its own choice."""
    pytest.importorskip("numpy", reason="the ifc-db extra, which the merge needs, is not installed")
    from opencde.repos.merge import changed_twice, split_attributes

    assert split_attributes(b"IFCWALL('a,b',$,(#1,#2),'it''s',#5)") == [b"'a,b'", b"$", b"(#1,#2)", b"'it''s'", b"#5"]
    lines = (
        "#2=IFCOWNERHISTORY($,$,$,$,$,$,$,0);",
        "#3=IFCOWNERHISTORY($,$,$,$,$,$,$,1);",
        "#10=IFCLOCALPLACEMENT($,$);",
    )
    base = tmp_path / "base.ifc"
    base.write_bytes(model(*lines, "#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',#2,'W',$,$,#10,$,$,$);"))
    theirs = tmp_path / "theirs.ifc"
    theirs.write_bytes(
        model(*lines, "#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',#3,'Main',$,$,#20,$,$,$);", "#20=IFCLOCALPLACEMENT(#10,$);")
    )
    ours = tmp_path / "ours.ifc"
    ours.write_bytes(
        model(*lines, "#5=IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',#2,'Mine',$,$,#21,$,$,$);", "#21=IFCLOCALPLACEMENT($,$);")
    )
    found = changed_twice(base, theirs, ours)
    assert found == [
        {
            "type": "placement_conflict",
            "entity_id": 5,
            "attribute_index": 6,
            "entity_class": "IFCWALL",
            "base_value": "#10",
            "local_value": "#20",
            "remote_value": "#21",
        }
    ]
    assert changed_twice(base, theirs, theirs) == [], "one side's change alone is no conflict"


#: A rational B-spline, written as IFC writes a complex instance: its partial records in one pair of parentheses.
CURVE = (
    "#40=(IFCBOUNDEDCURVE()IFCBSPLINECURVE(2,(#41,#42,#43),.UNSPECIFIED.,.F.,.F.)"
    "IFCBSPLINECURVEWITHKNOTS((3,3),(0.,1.),.UNSPECIFIED.)IFCCURVE()IFCGEOMETRICREPRESENTATIONITEM()"
    "IFCRATIONALBSPLINECURVEWITHKNOTS(({weights}))IFCREPRESENTATIONITEM());"
)


def test_a_complex_instance_both_sides_changed_or_one_left_empty_is_never_merged(tmp_path: Path) -> None:
    """ifcmerge has been seen to exit 0 with a complex instance both sides changed written as ``#40=();`` (IfcMerge's
    case 28, L-192): the server refuses both before the merge and after it, rather than keep such a version."""
    pytest.importorskip("numpy", reason="the ifc-db extra, which the merge needs, is not installed")
    from opencde.repos.merge import Unmergeable, changed_twice, emptied

    points = ("#41=IFCCARTESIANPOINT((0.,0.));", "#42=IFCCARTESIANPOINT((1.,1.));", "#43=IFCCARTESIANPOINT((2.,0.));")
    files = {}
    for name, weights in (("base", "1.,0.7,1."), ("theirs", "1.,0.5,1."), ("ours", "1.,0.9,1.")):
        files[name] = tmp_path / f"{name}.ifc"
        files[name].write_bytes(model(*points, CURVE.format(weights=weights)))
    with pytest.raises(Unmergeable, match="complex instance"):
        changed_twice(files["base"], files["theirs"], files["ours"])
    assert changed_twice(files["base"], files["theirs"], files["base"]) == [], "one side's change is ifcmerge's"
    assert not emptied(files["ours"])
    left = tmp_path / "merged.ifc"
    left.write_bytes(model(*points, "#40=();"))
    assert emptied(left)


def test_the_doctor_tries_a_merge_of_its_own(tmp_path: Path) -> None:
    from pydantic import SecretStr

    from opencde.repos.doctor import ifcmerge_check
    from tests.conftest import test_settings

    common = {"ifcmerge_path": str(STAND_IN), "perl_path": sys.executable, "data_dir": tmp_path}
    off = test_settings(tmp_path, **common)
    assert asyncio.run(ifcmerge_check(off)).detail_key == "ifcmerge_needs_git"
    on = test_settings(
        tmp_path,
        **common,
        git_enabled=True,
        bim_enabled=True,
        store_url="postgresql://u@127.0.0.1:9/d",
        store_password=SecretStr("x" * 20),
    )
    assert on.ifcmerge_on
    assert asyncio.run(ifcmerge_check(on)).ok, "the stand-in merges"
    unmerged = tmp_path / "unmerged.py"  # one that says Success! and gives main's file back
    unmerged.write_text("import shutil, sys\nprint('Success!')\nshutil.copyfile(sys.argv[3], sys.argv[5])\n")
    wrong = asyncio.run(ifcmerge_check(on.model_copy(update={"ifcmerge_path": str(unmerged)})))
    assert (wrong.ok, wrong.detail_key) == (False, "ifcmerge_wrong")
    if REAL and shutil.which("perl"):
        right = asyncio.run(ifcmerge_check(on.model_copy(update={"ifcmerge_path": REAL, "perl_path": "perl"})))
        assert right.ok, right.detail


def test_ifcmerges_conflicts_are_named_by_the_schemas_attributes() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from opencde.repos.conflicts import _change, attribute_name

    assert (
        attribute_name("IFC4", "IFCWALL", 3) == "Name"
        and attribute_name("IFC2X3", "IfcLocalPlacement", 1) == "PlacementRelTo"
    )
    assert attribute_name("IFC4", "IFCWALL", 99) is None and attribute_name("IFC4", "IFCNOSUCH", 1) is None
    named = _change(
        {"type": "attribute_conflict", "entity_id": 5, "attribute_index": 6, "entity_class": "IFCWALL"}, "IFC4"
    )
    assert named == {"key": "#5.ObjectPlacement", "step_id": 5, "attribute": "ObjectPlacement", "op": "set"}
    gone = _change({"type": "entity_deleted_and_modified", "entity_id": 7}, "IFC4")
    assert (gone["key"], gone["op"]) == ("#7", "delete")
    assert _change({"type": "class_changed", "entity_id": 8}, "IFC4")["op"] == "class"


def test_ifcmerge_runs_shut_in_to_its_folder_where_the_system_has_landlock(tmp_path: Path) -> None:
    """The program the merge runs (Perl and ifcmerge) writes in the merge's folder and reads the system's folders, and
    opens no other file: not another project's, not a key. Linux with Landlock alone; the image and CI have it."""
    import subprocess

    from opencde.confine import landlock_abi

    pytest.importorskip("ifc_db", reason="the ifc-db extra, which the wrapper's memory limit needs, is not installed")
    perl = shutil.which("perl")
    if not landlock_abi() or perl is None:
        pytest.skip("Landlock and Perl are needed")
    folder, secret = tmp_path / "merge", tmp_path / "another-projects.ifc"
    folder.mkdir()
    secret.write_text("not for the merge")
    wrapper = [sys.executable, "-m", "opencde.repos.limited", "512", f"--within={folder}", perl, "-e"]
    wrote = subprocess.run(  # noqa: S603  # the test's own command
        [*wrapper, f'open(my $f, ">", "{folder / "merged.ifc"}") or die "no: $!"; print "ok"'],
        capture_output=True,
        text=True,
    )
    assert wrote.returncode == 0 and wrote.stdout == "ok", wrote.stderr
    read = subprocess.run(  # noqa: S603  # the test's own command
        [*wrapper, f'open(my $f, "<", "{secret}") or die "denied: $!"; print "read it"'], capture_output=True, text=True
    )
    assert read.returncode != 0 and "denied" in read.stderr and "read it" not in read.stdout


def test_the_confined_program_reads_its_installation_and_never_the_root(tmp_path: Path) -> None:
    """An interpreter outside the system's folders (uv's Python in CI, a Perl in /opt) finds its libraries under
    Landlock; a program at /bin/perl, whose folder above is the root, never opens the whole file system."""
    from opencde.repos.limited import installations

    root = Path(tmp_path.anchor)
    assert root not in installations(str(root / "bin" / "perl"), None)
    program = tmp_path / "python" / "bin" / "python3"
    script = tmp_path / "fixtures" / "stand_in.py"
    found = installations(str(program), str(script))
    assert (tmp_path / "python").resolve() in found or tmp_path / "python" in found
    assert script.resolve().parent in found
