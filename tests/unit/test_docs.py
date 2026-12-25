# This file was generated with the assistance of an AI coding tool.
"""The documentation stays whole: links resolve, and the translations keep up with English.

English is the source under ``docs/en/``. Until the owner says otherwise only Swedish is kept complete
(B-81): every English page has its Swedish translation with the same shape, as every key has its Swedish
text in ``test_i18n.py``. The other languages may lag; a page they lack is read in English.
"""

import re
from pathlib import Path

import pytest

from dataregium.ui.i18n import LANGUAGE_NAMES

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
ENGLISH = DOCS / "en"
LANGUAGES = ("sv", "da", "nb", "nn", "fi", "is")
#: The translations kept complete for now (B-81).
COMPLETE = ("sv",)

FENCED = re.compile(r"^[ \t]*```.*?^[ \t]*```[ \t]*$", re.DOTALL | re.MULTILINE)
#: A fence that names a language, which opens a block and never closes one.
OPENING = re.compile(r"^[ \t]*```\S", re.MULTILINE)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|src=\"([^\"]+)\"")
SETTING = re.compile(r"DATAREGIUM_[A-Z0-9_]+")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def english_pages() -> list[str]:
    """The pages every language has; the README is translated too but lives beside them."""
    return sorted(p.relative_to(ENGLISH).as_posix() for p in ENGLISH.rglob("*.md") if p.name != "README.md")


def markdown_files() -> list[Path]:
    top_level = [ROOT / name for name in ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md")]
    return top_level + sorted(DOCS.rglob("*.md"))


def relative_targets(text: str) -> list[str]:
    """Link and image targets of a page, leaving out code, other sites and anchors on the page."""
    prose = INLINE_CODE.sub("", FENCED.sub("", text))
    targets = [first or second for first, second in LINK.findall(prose)]
    return [
        target.split("#", 1)[0] for target in targets if not target.startswith(("http://", "https://", "mailto:", "#"))
    ]


def shape(text: str) -> dict[str, object]:
    """What a translation must keep: its sections, tables, code lines and settings."""
    fenced = FENCED.findall(text)
    prose = FENCED.sub("", text)
    return {
        "headings": len(re.findall(r"^#{1,6} ", prose, re.MULTILINE)),
        "table rows": len(re.findall(r"^[ \t]*\|", prose, re.MULTILINE)),
        "code blocks": len(fenced),
        "code lines": sum(block.count("\n") for block in fenced),
        "settings": sorted(set(SETTING.findall(text))),
    }


def test_the_english_pages_are_found() -> None:
    pages = english_pages()
    assert {"client-guide.md", "quickstart.md", "deploy/local.md", "architecture.md"} <= set(pages)


@pytest.mark.parametrize("path", markdown_files(), ids=lambda path: path.relative_to(ROOT).as_posix())
def test_relative_links_point_at_something(path: Path) -> None:
    broken = [target for target in relative_targets(read(path)) if not (path.parent / target).exists()]
    assert not broken, f"{path.relative_to(ROOT)} links to what does not exist: {broken}"


@pytest.mark.parametrize(
    "path", [ROOT / "README.md", *sorted(DOCS.glob("*/README.md"))], ids=lambda path: path.parent.name
)
def test_the_readmes_banner_and_links_in_html_are_there(path: Path) -> None:
    text = read(path)
    named = [name for name in re.findall(r'(?:src|srcset|href)="([^"]+)"', text) if not name.startswith("https://")]
    assert any("banner-" in name for name in named)
    headings = {"#" + h.lower().replace(" ", "-") for h in re.findall(r"^## (.+)$", text, re.MULTILINE)}
    broken = [name for name in named if name not in headings and not (path.parent / name).exists()]
    assert not broken, f"{path.relative_to(ROOT)} names what does not exist: {broken}"


@pytest.mark.parametrize("path", markdown_files(), ids=lambda path: path.relative_to(ROOT).as_posix())
def test_no_code_block_opens_inside_another(path: Path) -> None:
    """A fence that names a language inside a block closes nothing, and the prose before it turns into code."""
    blocks = [block.split("\n", 1) for block in FENCED.findall(read(path))]
    nested = [first for first, rest in blocks if OPENING.search(rest)]
    assert not nested, f"{path.relative_to(ROOT)} opens a code block inside another: {nested}"


@pytest.mark.parametrize("lang", COMPLETE)
@pytest.mark.parametrize("page", english_pages())
def test_every_page_has_its_translation_and_keeps_its_shape(lang: str, page: str) -> None:
    translation = DOCS / lang / page
    assert translation.is_file(), f"docs/{page} has no translation in docs/{lang}/"
    assert shape(read(translation)) == shape(read(ENGLISH / page))


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translation_has_no_page_without_a_source(lang: str) -> None:
    folder = DOCS / lang
    extra = {path.relative_to(folder).as_posix() for path in folder.rglob("*.md")} - set(english_pages())
    assert extra <= {"README.md"}, f"docs/{lang}/ has pages English does not: {extra}"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_a_translated_page_links_to_the_translation(lang: str) -> None:
    """A link from a translated page goes to the same language when that page is translated."""
    folder = DOCS / lang
    translated = {(ENGLISH / page).resolve() for page in english_pages()}
    for path in folder.rglob("*.md"):
        for target in relative_targets(read(path)):
            assert (path.parent / target).resolve() not in translated, (
                f"{path.relative_to(ROOT)} links to the English {target}; link to docs/{lang}/ instead"
            )


MERMAID = re.compile(r"^[ \t]*```mermaid\n(.*?)^[ \t]*```", re.DOTALL | re.MULTILINE)
# Words a Mermaid flowchart keeps for itself. A node with such a name stops GitHub from drawing the diagram at all.
FLOWCHART_WORDS = re.compile(
    r"\b(graph|flowchart|subgraph|end|style|linkStyle|classDef|class|click|call|href|default)\b"
)


@pytest.mark.parametrize("path", markdown_files(), ids=lambda path: path.relative_to(ROOT).as_posix())
def test_no_node_of_a_flowchart_has_a_name_mermaid_keeps(path: Path) -> None:
    for diagram in MERMAID.findall(read(path)):
        lines = [line.strip() for line in diagram.splitlines()]
        if not lines[0].startswith(("flowchart", "graph")):
            continue
        for line in lines[1:]:
            if line == "end" or line.startswith("subgraph "):
                continue
            without_labels = re.sub(r'"[^"]*"', "", line)
            found = FLOWCHART_WORDS.search(without_labels)
            assert found is None, f"{path.relative_to(ROOT)}: a node is called {found.group(1)!r}: {line}"


def test_the_languages_stand_in_alphabetical_order() -> None:
    """By their own names, in every README and in the pages' menu (B-144)."""
    order = "Dansk Deutsch English Føroyskt Íslenska Kalaallisut Norsk bokmål Norsk nynorsk Suomi Svenska"
    for page in (ROOT / "README.md", *sorted((ROOT / "docs").glob("*/README.md"))):
        (line,) = [line for line in page.read_text(encoding="utf-8").splitlines() if "Kalaallisut" in line]
        assert re.sub(r"<[^>]+>", "", line).replace(" · ", " ").strip() == order, page
    assert [name for name in LANGUAGE_NAMES.values() if name not in order] == []
    assert sorted(LANGUAGE_NAMES.values(), key=order.index) == list(LANGUAGE_NAMES.values())


def test_every_readme_links_martins_other_ifc_repositories() -> None:
    """The same buttons under the languages in each of the repositories, in alphabetical order (B-147)."""
    names = "Dataregium Dataspatium IFC-3Way-Merge IFC-DB IFC-Examples IFC-Model-Ops IFC-Schema-Viewer".split()
    for page in (ROOT / "README.md", *sorted((ROOT / "docs").glob("*/README.md"))):
        lines = page.read_text(encoding="utf-8").splitlines()
        title = next(n for n, line in enumerate(lines) if "Kalaallisut" in line) + 4
        assert lines[title].endswith(":<br>"), page
        for name, row in zip(names, lines[title + 1 :], strict=False):
            assert f'alt="{name}"' in row, page
            assert (f'<a href="https://github.com/marwiss/{name}">' in row) == (name != "Dataregium"), page
            pictures = re.findall(r'src(?:set)?="([^"]+)"', row)
            assert [Path(picture).stem.rpartition("-")[2] for picture in pictures] == ["dark", "light"], page
            assert all((page.parent / picture).is_file() for picture in pictures), page
        assert lines[title + 1 + len(names)] == "</p>", page


def test_the_pictures_of_the_app_are_in_a_language_the_reader_knows() -> None:
    """Swedish in the Nordic READMEs but the Icelandic, German in the German but the model in Dataspatium, which is not in
    German yet, and English in the others (B-145)."""
    swedish = {"da", "fi", "fo", "kl", "nb", "nn"}
    for page in (ROOT / "README.md", *sorted((ROOT / "docs").glob("*/README.md"))):
        shown = set(re.findall(r"images/readme-([a-z]{2})-", page.read_text(encoding="utf-8")))
        german = {"de", "en"} if page.parent.name == "de" else None
        assert shown == (german or {"sv" if page.parent == ROOT or page.parent.name in swedish else "en"}), page
