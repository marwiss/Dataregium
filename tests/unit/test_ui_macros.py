# This file was generated with the assistance of an AI coding tool.
"""The form building blocks write each attribute apart from the next (dataregium/ui/templates)."""

import re
from html.parser import HTMLParser

import pytest

from dataregium.ui.templating import _env

IMPORTS = (
    '{% from "components.html" import button, field with context %}'
    '{% from "admin/_macros.html" import checkbox, select_field, textarea_field with context %}'
)
GLUED = re.compile(r'"[a-z-]+=|\b(?:checked|required|autofocus|formnovalidate)[a-z]')


def _attributes(html: str, tag: str) -> dict[str, str | None]:
    found: list[dict[str, str | None]] = []

    class Reader(HTMLParser):
        def handle_starttag(self, name: str, attrs: list[tuple[str, str | None]]) -> None:
            if name == tag:
                found.append(dict(attrs))

    Reader().feed(html)
    return found[0]


@pytest.mark.parametrize(
    ("call", "tag", "expected"),
    [
        ('checkbox("x", "X", checked=true, hint="Help")', "input", {"checked", "aria-describedby"}),
        (
            'field("x", "X", required=true, autofocus=true, minlength=2, maxlength=9, hint="Help")',
            "input",
            {"required", "autofocus", "minlength", "maxlength", "aria-describedby"},
        ),
        (
            'select_field("x", "X", [("a", "A")], required=true, hint="Help")',
            "select",
            {"required", "aria-describedby"},
        ),
        (
            'textarea_field("x", "X", maxlength=9, required=true, hint="Help")',
            "textarea",
            {"required", "rows", "maxlength", "aria-describedby"},
        ),
        ('button("X", name="a", value="b", formnovalidate=true)', "button", {"name", "value", "formnovalidate"}),
    ],
)
def test_no_attribute_runs_into_the_next(call: str, tag: str, expected: set[str]) -> None:
    html = _env.from_string(IMPORTS + "{{ " + call + " }}").render()
    assert expected <= set(_attributes(html, tag)), html
    assert not GLUED.search(html), html
