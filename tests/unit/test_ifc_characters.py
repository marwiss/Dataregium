# This file was generated with the assistance of an AI coding tool.
"""Letters written straight into an IFC file, in UTF-8 or Windows-1252, survive the workers: IfcOpenShell alone leaves
them out without a word, and a model changed on the server would lose them from every name."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from dataregium.ifcgraph import characters
from dataregium.ifcgraph.characters import WITHOUT, as_standard, as_the_standard_writes
from dataregium.ifcgraph.confined import File, wrap
from tests.conftest import FIXTURES_DIR

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALL = "1Xezbq735AdBO_4DerG66G"
NAME = "Vägg åÅÖ é €"


def test_letters_are_written_as_the_standard_writes_them() -> None:
    plain = b"#1=IFCWALL('V\\X2\\00E4\\X0\\gg');"
    assert as_the_standard_writes(plain) is plain, "a file in ASCII is as it was"
    assert as_the_standard_writes("#1=IFCWALL('Vägg');".encode()) == plain
    assert as_the_standard_writes("#1=IFCWALL('Vägg');".encode("cp1252")) == plain
    assert as_the_standard_writes("\ufeff'€å'".encode()) == b"'\\X2\\20AC00E5\\X0\\'", (
        "the byte order mark is no letter"
    )
    assert as_the_standard_writes("'\U0001f3e0'".encode()) == b"'\\X4\\0001F3E0\\X0\\'", "beyond the first plane"
    halves = b"'\\X2\\00E4D83CDFE0\\X0\\'"
    assert as_the_standard_writes(halves) == b"'\\X4\\000000E40001F3E0\\X0\\'", "the two halves of UTF-16"
    alone = b"'\\X2\\D83C\\X0\\'"
    assert as_the_standard_writes(alone) == alone, "a half alone is no character"
    assert as_the_standard_writes(b"'\x81'") == b"'\\X2\\0081\\X0\\'", "a byte Windows-1252 leaves undefined"


@pytest.fixture(params=["utf-8", "cp1252", "halves"])
def straight(request: pytest.FixtureRequest, tmp_path: Path) -> tuple[Path, str]:
    """The model with a wall's name written so that IfcOpenShell leaves letters out, and the name."""
    text = MODEL.read_text(encoding="ascii")
    assert text.count("'YVT-A'") >= 1
    name = NAME if request.param == "cp1252" else NAME + " \U0001f3e0"
    if request.param == "halves":
        written = b"\\X2\\" + name.encode("utf-16-be").hex().upper().encode() + b"\\X0\\"
    else:
        written = name.encode(request.param)
    path = tmp_path / "data" / "straight.ifc"
    path.parent.mkdir()
    path.write_bytes(text.encode().replace(b"'YVT-A'", b"'" + written + b"'"))
    return path, name


def run_worker(tmp_path: Path, *command: str) -> str:
    with tempfile.TemporaryDirectory() as scratch:
        wrapped = wrap([sys.executable, "-m", *command], Path(scratch), tmp_path / "data")
        done = subprocess.run(wrapped, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)  # noqa: S603
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_a_change_leaves_the_other_names_whole(straight: tuple[Path, str], tmp_path: Path) -> None:
    ifcopenshell = pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    path, name = straight
    before = path.read_bytes()
    with tempfile.TemporaryDirectory(prefix="ifcgraph-") as job:
        changes, out = Path(job) / "changes.json", Path(job) / "out.ifc"
        change = {"guid": WALL, "attribute": "Description", "op": "set", "new": "Ytterväg"}
        changes.write_text(json.dumps({"changes": [change]}), encoding="utf-8")
        answer = json.loads(run_worker(tmp_path, "dataregium.ifcgraph.apply", File(path), File(changes), File(out)))
        assert answer["applied"] == 1 and answer["problems"] == [], answer
        assert out.read_bytes().isascii(), "written as the standard writes it"
        model = ifcopenshell.open(str(out))
    assert model.by_guid(WALL).Name == name and model.by_guid(WALL).Description == "Ytterväg"
    whole = ifcopenshell.open(str(MODEL))
    assert [one.id() for one in model] == [one.id() for one in whole], "every instance, by its own number"
    assert path.read_bytes() == before, "the uploaded file is as it was"


def test_the_file_and_its_change_differ_in_the_change_alone(straight: tuple[Path, str], tmp_path: Path) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    path, _name = straight
    coded = tmp_path / "data" / "coded.ifc"
    coded.write_bytes(as_the_standard_writes(path.read_bytes()))
    report = json.loads(run_worker(tmp_path, "dataregium.ifcgraph.diff", File(path), File(coded)))
    assert not report.get("changed") and not report.get("added") and not report.get("removed"), report


def test_a_file_that_cannot_be_read_is_still_refused(tmp_path: Path) -> None:
    """The text is read another way than a file, and a broken one is no empty model."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    answers = []
    code = (
        "import sys, ifcopenshell\nfrom dataregium.ifcgraph.characters import read_every_character\n"
        "read_every_character()\n"
        "try:\n    print(len(list(ifcopenshell.open(sys.argv[1]))))\n"
        "except Exception as exc:\n    print(type(exc).__name__)\n"
    )
    for name in ("Vagg", "Vägg"):
        path = tmp_path / f"{name.encode().hex()}.ifc"
        path.write_bytes(f"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC9'));\nENDSEC;\nDATA;\n#1=X('{name}');".encode())
        done = subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, check=True)  # noqa: S603
        answers.append(done.stdout.strip())
    assert answers[0] == answers[1] and not answers[0].isdigit(), answers


def test_a_letter_across_two_chunks_is_one_letter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text = "ISO-10303-21;\n" + "'åäö€' " * 20
    path = tmp_path / "chunks.ifc"
    path.write_bytes(b"\xef\xbb\xbf" + text.encode())
    for size in (1024, 7, 2):
        monkeypatch.setattr(characters, "_CHUNK", size)
        monkeypatch.setattr(characters, "_straight", lambda _path: True)
        with as_standard(path) as copy:
            assert copy.read_bytes() == as_the_standard_writes(text.encode()), size
        assert not copy.exists()


def test_the_file_is_judged_as_it_was_uploaded() -> None:
    assert {"ifc_db.validation", "dataregium.ifcgraph.rules"} <= WITHOUT
