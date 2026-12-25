# This file was generated with the assistance of an AI coding tool.
"""Draws the README's banner, docs/images/banner-<language>-<light|dark>.svg, in the server's own mark and colours.

The picture says what the server is for: a model, a map, documents and issues joined by one server. Laid out as
Dataspatium's banner is, whose tools/readme_art.py this follows. Run after a change here: python tools/readme_art.py
"""

from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "images"
W, H = 1280, 420
MARK = (
    '<path d="M14.26 13.67 17.74 11.11M14.26 18.33 17.74 20.89"/>'
    '<circle cx="11.1" cy="16" r="2.6"/><circle cx="20.9" cy="8.78" r="2.6"/><circle cx="20.9" cy="23.22" r="2.6"/>'
)
THEMES = {
    "light": {
        "bg": "#f7f6f2", "edge": "#d9d6ce", "text": "#1f252e", "muted": "#545c69", "accent": "#2b6cb0",
        "sheet": "#ffffff", "side": "#c6c2b9", "line": "#c6c2b9", "soft": "#cfe0f3", "park": "#b9dfae",
        "home": "#ffe58a", "road": "#dedbd3", "wall": "#f1ede4", "shade": "#d8d2c4", "roof": "#c8553d",
        "case": "#3b4757", "front": "#2c3644", "top": "#526175", "lamp": "#7ee0a1", "slot": "#1d2530",
    },
    "dark": {
        "bg": "#0d1117", "edge": "#30363d", "text": "#e6e9ee", "muted": "#a9b1bd", "accent": "#63a4ff",
        "sheet": "#161c25", "side": "#3a4452", "line": "#3a4452", "soft": "#1f3d63", "park": "#2f6137",
        "home": "#8a7526", "road": "#39414d", "wall": "#d9d5cb", "shade": "#aaa596", "roof": "#cf5f46",
        "case": "#5b6a7e", "front": "#465365", "top": "#76869b", "lamp": "#7ee0a1", "slot": "#1d2530",
    },
}  # fmt: skip
WORDS = {
    "sv": (
        "Ett gemensamt underlag",
        "från plan till förvaltning",
        "Server för OpenCDE och geodata, hos dig eller på nätet.",
        "En modell, en karta, dokument och ärenden hänger ihop genom en server.",
    ),
    "en": (
        "One shared source",
        "from plan to operation",
        "OpenCDE and geodata server, on your computer or online.",
        "A model, a map, documents and issues are joined by one server.",
    ),
    "da": (
        "Ét fælles grundlag",
        "fra plan til drift",
        "Server til OpenCDE og geodata, hos dig eller på nettet.",
        "En model, et kort, dokumenter og sager hænger sammen gennem én server.",
    ),
    "nb": (
        "Ett felles grunnlag",
        "fra plan til forvaltning",
        "Server for OpenCDE og geodata, hos deg eller på nettet.",
        "En modell, et kart, dokumenter og saker henger sammen gjennom én server.",
    ),
    "nn": (
        "Eitt felles grunnlag",
        "frå plan til forvalting",
        "Tenar for OpenCDE og geodata, hos deg eller på nettet.",
        "Ein modell, eit kart, dokument og saker heng saman gjennom éin tenar.",
    ),
    "fi": (
        "Yksi yhteinen aineisto",
        "kaavasta ylläpitoon",
        "OpenCDE- ja paikkatietopalvelin, omasi tai verkossa.",
        "Malli, kartta, asiakirjat ja asiat liittyvät toisiinsa yhden palvelimen kautta.",
    ),
    "is": (
        "Sameiginleg gögn",
        "frá skipulagi til reksturs",
        "OpenCDE- og landupplýsingaþjónn, hjá þér eða á netinu.",
        "Líkan, kort, skjöl og mál tengjast um einn þjón.",
    ),
    "de": (
        "Eine gemeinsame Grundlage",
        "vom Plan bis zum Betrieb",
        "Server für OpenCDE und Geodaten, bei Ihnen oder im Netz.",
        "Ein Modell, eine Karte, Dokumente und Issues sind durch einen Server verbunden.",
    ),
    "fo": (
        "Eitt felags grundarlag",
        "frá ætlan til rakstur",
        "OpenCDE- og geodátaambætari, hjá tær ella á netinum.",
        "Eitt modell, eitt kort, skjøl og mál hanga saman gjøgnum ein ambætara.",
    ),
    "kl": (
        "Paasissutissat ataatsimut",
        "pilersaarummiit ingerlatsinermut",
        "OpenCDE-server geodatallu, qarasaasianni internettimiluunniit.",
        "Ilusiliaq, nunap assinga, allakkiat suliassallu serverikkut ataqatigiipput.",
    ),
}
FONT = "Inter, 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, 'Helvetica Neue', Arial, sans-serif"
SCALE, CX, CY = 25.0, 1000, 232
AWAY, HALF = 7.0, 2.3  # how far a tile's middle stands from the server's, and half its side

Point = tuple[float, float, float]


def at(x: float, y: float, z: float = 0.0) -> str:
    """A point of the ground (the server in the middle, z up) on the picture."""
    return f"{CX + (x - y) * 0.866 * SCALE:.1f},{CY + (x + y) * 0.5 * SCALE - z * SCALE:.1f}"


def shape(points: list[Point], fill: str, stroke: str = "none", width: float = 1.0) -> str:
    corners = " ".join(at(*point) for point in points)
    return (
        f'<polygon points="{corners}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"/>'
    )


def flat(x0: float, y0: float, x1: float, y1: float, z: float, fill: str) -> str:
    return shape([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], fill)


def box(x0: float, y0: float, x1: float, y1: float, z0: float, z1: float, colours: tuple[str, str, str]) -> list[str]:
    """A box by its left side, its right side and its top."""
    left, right, top = colours
    return [
        shape([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], left),
        shape([(x1, y1, z0), (x1, y0, z0), (x1, y0, z1), (x1, y1, z1)], right),
        flat(x0, y0, x1, y1, z1, top),
    ]


def link(x: float, y: float, c: dict[str, str]) -> str:
    """The line from the server to a tile, as in the mark."""
    a, b = at(x * 0.3, y * 0.3), at(x * 0.62, y * 0.62)
    (x1, y1), (x2, y2) = a.split(","), b.split(",")
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c["accent"]}" stroke-width="6" '
        'stroke-linecap="round" stroke-dasharray="1 13"/>'
    )


def tile(x: float, y: float, c: dict[str, str]) -> list[str]:
    return box(x - HALF, y - HALF, x + HALF, y + HALF, -0.35, 0, (c["side"], c["side"], c["sheet"]))


def model(x: float, y: float, c: dict[str, str]) -> list[str]:
    out = [*tile(x, y, c), flat(x - 2, y - 2, x + 2, y + 2, 0, c["park"])]
    x0, x1, y0, y1, eave, ridge = x - 1.3, x + 1.3, y - 1.0, y + 1.0, 1.2, 2.3
    out.append(shape([(x1, y1, 0), (x1, y0, 0), (x1, y0, eave), (x1, y, ridge), (x1, y1, eave)], c["shade"]))
    out.append(shape([(x0, y1, 0), (x1, y1, 0), (x1, y1, eave), (x0, y1, eave)], c["wall"]))
    out.append(shape([(x - 0.3, y1, 0), (x + 0.3, y1, 0), (x + 0.3, y1, 0.9), (x - 0.3, y1, 0.9)], c["accent"]))
    lower = eave - 0.15
    edge = [(x0 - 0.2, y1 + 0.25, lower), (x1 + 0.2, y1 + 0.25, lower), (x1 + 0.2, y, ridge), (x0 - 0.2, y, ridge)]
    return [*out, shape(edge, c["roof"])]


def plan(x: float, y: float, c: dict[str, str]) -> list[str]:
    return [
        *tile(x, y, c),
        flat(x - 2, y - 2, x + 2, y + 2, 0, c["road"]),
        flat(x - 2, y - 2, x - 0.3, y - 0.3, 0, c["home"]),
        flat(x + 0.3, y - 2, x + 2, y - 0.3, 0, c["soft"]),
        flat(x - 2, y + 0.3, x - 0.3, y + 2, 0, c["park"]),
        flat(x + 0.3, y + 0.3, x + 2, y + 2, 0, c["home"]),
    ]


def documents(x: float, y: float, c: dict[str, str]) -> list[str]:
    out = [*tile(x, y, c), flat(x - 1.7, y - 1.7, x + 1.7, y - 0.9, 0, c["accent"])]
    return [
        *out,
        *(flat(x - 1.7, y + d, x + e, y + d + 0.35, 0, c["line"]) for d, e in ((-0.4, 1.7), (0.4, 1.7), (1.2, 0.4))),
    ]


def issues(x: float, y: float, c: dict[str, str]) -> list[str]:
    """A speech bubble that stands on its tile."""
    px, py = (float(v) for v in at(x, y).split(","))
    lines = "".join(f'<path d="M{px - 21:.1f} {py - d:.1f}h{w}"/>' for d, w in ((52, 42), (38, 26)))
    bubble = f"M{px:.1f} {py:.1f}l-9 -20h-15a9 9 0 0 1 -9 -9v-32a9 9 0 0 1 9 -9h48a9 9 0 0 1 9 9v32a9 9 0 0 1 -9 9h-15z"
    return [
        *tile(x, y, c),
        flat(x - 1.7, y - 1.7, x + 1.7, y + 1.7, 0, c["soft"]),
        f'<path d="{bubble}" fill="{c["accent"]}"/>',
        f'<g stroke="{c["sheet"]}" stroke-width="5" stroke-linecap="round">{lines}</g>',
    ]


def server(c: dict[str, str]) -> list[str]:
    out = box(-1.7, -1.7, 1.7, 1.7, -0.2, 0, (c["accent"],) * 3)
    for level in range(3):
        z = level * 1.45
        out += box(-1.4, -1.4, 1.4, 1.4, z, z + 1.25, (c["case"], c["front"], c["top"]))
        out.append(
            shape([(-1.1, 1.4, z + 0.5), (0.5, 1.4, z + 0.5), (0.5, 1.4, z + 0.75), (-1.1, 1.4, z + 0.75)], c["slot"])
        )
        out.append(
            shape([(0.8, 1.4, z + 0.45), (1.1, 1.4, z + 0.45), (1.1, 1.4, z + 0.8), (0.8, 1.4, z + 0.8)], c["lamp"])
        )
    return out


def banner(lang: str, theme: str) -> str:
    c, (first, second, small, label) = THEMES[theme], WORDS[lang]
    back, right, left, near = (-AWAY, 0.0), (0.0, -AWAY), (0.0, AWAY), (AWAY, 0.0)
    art = [*model(*back, c), *plan(*right, c), *(link(x, y, c) for x, y in (back, right))]
    art += [*server(c), *documents(*left, c), *issues(*near, c), *(link(x, y, c) for x, y in (left, near))]
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="Dataregium. {first} {second}. {label}">',
            "  <!-- Drawn by tools/readme_art.py -->",
            f'  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="20" fill="{c["bg"]}" stroke="{c["edge"]}" '
            'stroke-width="2"/>',
            '  <g transform="translate(72 88)"><rect width="76" height="76" rx="17" fill="#2b6cb0"/>'
            '<g transform="scale(2.375)" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" '
            f'stroke-linejoin="round">{MARK}</g></g>',
            f'  <g font-family="{FONT}">',
            f'    <text x="172" y="147" font-size="62" font-weight="700" fill="{c["text"]}">Dataregium</text>',
            f'    <text x="72" y="232" font-size="36" font-weight="600" fill="{c["text"]}">{first}</text>',
            f'    <text x="72" y="278" font-size="36" font-weight="600" fill="{c["accent"]}">{second}</text>',
            f'    <text x="72" y="330" font-size="23" fill="{c["muted"]}">{small}</text>',
            "  </g>",
            *("  " + part for part in art),
            "</svg>",
            "",
        ]
    )


if __name__ == "__main__":
    for language in WORDS:
        for look in THEMES:
            (OUT / f"banner-{language}-{look}.svg").write_text(banner(language, look), encoding="utf-8", newline="\n")
