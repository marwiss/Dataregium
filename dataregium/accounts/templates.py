# This file was generated with the assistance of an AI coding tool.
"""Project templates (KPL-5, Dataspatium's B-102): the BCF lists a project gets when it is made from one.

"Kontrollplan PBL" is a control plan per PBL 10 kap. 6 § in its wording from 1 July 2026: a topic is a control point,
a deviation, a notice to the committee, a site visit or a waste check; its status says how the check went; its labels
name the egenskapskrav 1 to 11, the method and who checks; and its stages follow the building. A
project ansvarig adapts the lists afterwards as for any project.
"""

from __future__ import annotations

from dataregium.postgres.database import Postgres

KONTROLLPLAN_PBL = "kontrollplan-pbl"

#: The egenskapskrav by their numbers, 1 to 11 in the wording from 1 July 2026; their names are the law's and the
#: client's to show.
REQUIREMENTS = tuple(f"Egenskapskrav {number}" for number in range(1, 12))

TEMPLATES: dict[str, dict[str, list[str]]] = {
    KONTROLLPLAN_PBL: {
        "topic_type": ["Kontrollpunkt", "Avvikelse", "Anmälan till nämnden", "Arbetsplatsbesök", "Avfall"],
        "topic_status": ["Ej kontrollerad", "Godkänd", "Ej godkänd", "Avvikelse åtgärdad", "Utgår"],
        "topic_label": [
            "Kontrollplan",  # the server signs every comment on a topic with it (F266 d)
            *REQUIREMENTS,
            "Mätning",
            "Okulärt",
            "Provning",
            "Foto",
            "Besiktning",
            "Egenkontroll",
            "Sakkunnig",
            "Kontrollorgan",
        ],
        "stage": [
            "Före start",
            "Grund",
            "Stomme",
            "Klimatskal",
            "Installationer",
            "Före inbyggnad",
            "Före slutsamråd",
        ],
    }
}


def extensions(template: str | None, given: dict[str, list[str]] | None) -> dict[str, list[str]] | None:
    """The BCF lists of a new project: the template's, with any the request gives in their place."""
    if template is None:
        return given
    if template not in TEMPLATES:
        raise ValueError(f"no such template: {template}")
    return {**TEMPLATES[template], **(given or {})}


async def mark(postgres: Postgres | None, project_id: str, template: str | None) -> None:
    """Remember the template a project was made from; the control plans' project list names it."""
    if postgres is not None and template is not None:
        await postgres.execute("UPDATE projects SET template = $2 WHERE project_id = $1", project_id, template)
