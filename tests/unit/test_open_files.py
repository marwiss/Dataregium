# This file was generated with the assistance of an AI coding tool.
"""What an IFC file says of people, shown before a version is made openly available (B-142, ADR 0046)."""

from __future__ import annotations

import io

from dataregium.documents import open_files
from dataregium.documents.routes_open_files import Licence

HEADER = b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('a.ifc','2026-12-25T10:00:00',\n (%s),(''),'p','o','');\n"


def _people(author: bytes, *rows: bytes) -> list[str]:
    return open_files.people(
        io.BytesIO(HEADER % author + b"FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n" + b"\n".join(rows))
    )


def test_the_header_the_persons_and_their_addresses_are_found() -> None:
    found = _people(
        b"'Eva (KTH) O''Neil'",
        b"#1=IFCPERSON($,'\\X2\\00C5\\X0\\berg','Bo',$,$,$,$,$);",
        b"#2= IFCPERSON('user','User',$,$,$,$,$,$);",
        b"#3=IFCTELECOMADDRESS(.OFFICE.,$,$,$,$,$,('bo@example.org'),$,$);",
        b"#4=IFCORGANIZATION($,'Example AB',$,$,$);",
        b"#5=IFCPERSON($,'\\X2\\00C5\\X0\\berg','Bo',$,$,$,$,$);",
    )
    assert found == ["Eva (KTH) O'Neil", "Åberg Bo", "bo@example.org"], "the neutral user is nobody, and each once"


def test_a_file_without_names_or_that_is_no_step_gives_none() -> None:
    assert _people(b"''", b"#1=IFCWALL($);") == []
    assert open_files.people(io.BytesIO(b"\x00\x01 not a STEP file")) == []


def test_the_list_ends() -> None:
    rows = [b"#%d=IFCPERSON($,'P%d',$,$,$,$,$,$);" % (n, n) for n in range(1, 200)]
    assert len(_people(b"''", *rows)) == open_files.MOST_NAMED


def test_every_licence_of_the_api_has_its_address() -> None:
    assert set(Licence.__args__) == set(open_files.LICENCES)
