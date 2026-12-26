# This file was generated with the assistance of an AI coding tool.
"""The words that say that something is approved or signed, which an AI may not write as a status (ADR 0028).

Dataspatium's list (``src/data/approval-words.js``, its B-406), so that the same text is refused on both sides: the
words of the languages the apps have. A text that denies the approval or asks for one is none: "Not approved", "För
godkännande". What an approval is in the model itself, an IfcApproval, is held by ``dataregium.ifcgraph.approvals``.
"""

from __future__ import annotations

import json
import re
from typing import Any
from unicodedata import normalize as unicode_form

#: The stems, without accents: Swedish, Norwegian and Danish; English; German; Finnish; Icelandic and Faroese.
_APPROVE = (
    r"godkann\w*|godkand\w*|godkant\w*|godkjen\w*|godkend\w*|approv\w*|genehm\w*|freigeb\w*|freigegeb\w*|freigab\w*"
    r"|hyvaksy\w*|sam[tþ]h?ykk\w*|godkenn\w*"
)
_SIGN = (
    r"signed|signerad\w*|signerat|signeret|signert|undertecknad\w*|undertecknat|underskrev\w*|unterschrieb\w*"
    r"|unterzeichn\w*|allekirjoitet\w*|undirrita\w*"
)
_OTHER = (
    r"accepted|accepterad\w*|accepterat|akseptert|accepteret|akzeptiert|agreed|authori[sz]ed|ratified|certified"
    r"|attesterad\w*|attesterat|fastst[aä]lld\w*|faststallt|abgenommen"
)
_WORD = f"(?:{_APPROVE}|{_SIGN}|{_OTHER})"
#: What turns a word round, or puts it ahead of the person: not, un-, for, awaiting.
_NOT = r"(?:not|never|no|non|un|dis|ej|inte|icke|ikke|ikki|ekki|ei|o|utan|without|uden|uten|nicht|nie|kein\w*|ohne|un)"
_AHEAD = (
    r"(?:for|till|to be|awaiting|awaits|pending|before|needs|requires|requested|vantar pa|invantar|infor|kraver|begar"
    r"|ska|skall|bor|afventer|avventer|til|zur|zum|vor|wartet auf|ausstehend\w*|beantragt\w*)"
)
_TURNED = re.compile(
    rf"(?<!\w)(?:{_NOT} ?(?:yet |annu |an |noch |fully |helt )?"
    rf"|{_AHEAD} (?:the |an |a |die |der |das |eine )?(?:be |bli |blive |werden )?)"
    rf"{_WORD}(?: (?:pending|requested|required|needed|saknas|kravs|vantar|ausstehend))?",
    re.ASCII,
)
_AFTER = re.compile(
    r"(?<!\w)(?:approval|godkannande|genehmigung|freigabe) "
    r"(?:pending|requested|required|needed|saknas|kravs|vantar|ausstehend|erforderlich|fehlt)",
    re.ASCII,
)
_SAYS = re.compile(rf"(?<!\w){_WORD}(?!\w)", re.ASCII)
_ALONE = re.compile(_WORD, re.ASCII)
_HIDDEN = re.compile("[\u0300-\u036f\u00ad\u200b-\u200f\u2060\ufeff]")

#: The names of what holds a status, and of what says by itself that something is approved, by whom and when.
_STATUS = re.compile(r"(?<![^\W\d_])(?:[a-z0-9_]*status|state|tillstand|zustand|tilstand|tila)(?![^\W\d_])")
_NAMED = re.compile(rf"(?<!\w)(?:{_APPROVE}|{_SIGN})(?!\w)", re.ASCII)
#: A type approval is a fact about a product, and what a person has to approve, or how, is none either.
_FACT = re.compile(
    r"\b(?:typ|type|typen|bauaufsichtliche\w*|ce|product|produkt)\s?(?:godk|approv|genehm|zulass)"
    r"|(?:required|needs|requires|krav|kraver)\b",
    re.ASCII,
)
_NO = frozenset({"", "0", "false", "no", "nej", "nein", "nei", "ei", "none", "null", "n a", "na"})
_YES = frozenset({"true", "ja", "yes", "1"})
_NOT_YET = re.compile(r"(?:not|ej|inte|nicht|pending|awaiting|vantar)(?: |$)")
#: What asks for rows or shows them says nothing about them.
_ASKS = frozenset({"filter", "filters", "where", "condition", "conditions", "code", "sql", "description", "comment"})
#: The fields of an object that is a value: a typed value, a list, an enumeration, a table or a bounded value.
_VALUE = frozenset(
    {"type", "value", "enum", "list", "set", "values", "defining", "defined", "lower", "upper", "set_point", "unit"}
)


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def _plain(value: Any) -> str:
    """The same text for every way to write it: without accents and hidden signs, NOT_APPROVED and NotApproved as
    words."""
    text = _HIDDEN.sub("", unicode_form("NFKD", _text(value)))
    return re.sub(r"[\W_]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower()).strip()


def _turned_out(plain: str) -> str:
    return _TURNED.sub(" ", _AFTER.sub(" ", plain))


def approves(value: Any) -> bool:
    """Whether a status says that something is approved or signed; one that denies it or waits for it does not."""
    return isinstance(value, str) and _SAYS.search(_turned_out(_plain(value))) is not None


def field(name: str, value: Any, *, own: bool = False) -> bool:
    """Whether a field or a property with this name and value says that something is approved or signed. ``own``: the
    name is the file's own word, so that a word alone in the value says it."""
    if isinstance(value, list):
        return any(field(name, one, own=own) for one in value)
    if isinstance(value, dict):
        return set(value) <= _VALUE and any(
            field(name, one, own=own) for key, one in value.items() if key not in ("type", "unit")
        )
    if value is None:
        return False
    named, said = _plain(name), _plain(value)
    if _STATUS.search(named):
        return approves(value) or (said in _YES and _NAMED.search(named) is not None)
    if _NAMED.search(_turned_out(named)) and not _FACT.search(named):
        denied = isinstance(value, str) and _SAYS.search(said) is not None and not approves(value)
        return said not in _NO and not denied and _NOT_YET.match(said) is None
    return own and isinstance(value, str) and _ALONE.fullmatch(said) is not None


def sets(value: Any) -> bool:
    """Whether something sent, at any depth and in JSON given as text, sets a field, a property (``{name, value}``)
    or an attribute that says so."""
    if isinstance(value, str) and value.lstrip()[:1] in ("{", "["):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            return False
    if isinstance(value, list):
        return any(sets(one) for one in value)
    if not isinstance(value, dict):
        return False
    if isinstance(value.get("name"), str) and "value" in value and field(value["name"], value["value"], own=True):
        return True
    return any(key not in _ASKS and (sets(one) or field(str(key), one)) for key, one in value.items())


#: What the tools answer: the words are never repeated.
REFUSED = (
    "Only a person approves and signs, also by a status or a property that says so: leave the approval to them, and "
    "say in your answer what there is to approve"
)
