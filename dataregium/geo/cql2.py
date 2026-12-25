# This file was generated with the assistance of an AI coding tool.
"""Basic CQL2 in its text encoding (OGC 21-065, F219 c): a filter on the objects' properties, read into a tree and
written as SQL whose every name and value is a parameter.

The grammar is Basic CQL2 alone: comparisons (``=``, ``<>``, ``<``, ``<=``, ``>``, ``>=``) between a property and a
literal (a string, a number, ``TRUE`` or ``FALSE``), ``IS [NOT] NULL``, ``AND``, ``OR``, ``NOT`` and parentheses. A
property is one of the layer's queryables, named as in its file, plain or in double quotes; any other name, any other
construct, a text over ``MAX_LENGTH`` characters or ``MAX_TERMS`` terms, or nesting over ``MAX_DEPTH`` is refused with
the place it was found. Nothing of the text reaches SQL but the parameters: the names and the values go to
``jsonb``'s ``->`` and to ``to_jsonb`` as ``$n``, so a filter can only compare what the objects hold.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

MAX_LENGTH = 4096
MAX_TERMS = 200
MAX_DEPTH = 16
MAX_NUMBER = 40
COMPARISONS = ("<>", "<=", ">=", "=", "<", ">")
KEYWORDS = frozenset({"AND", "OR", "NOT", "IS", "NULL", "TRUE", "FALSE"})

_TOKEN = re.compile(
    r"""\s*(?:
        (?P<string>'(?:[^']|'')*')
      | (?P<number>-?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
      | (?P<quoted>"(?:[^"]|"")+")
      | (?P<word>[^\W\d]\w*)
      | (?P<operator><>|<=|>=|=|<|>)
      | (?P<paren>[()])
    )""",
    re.VERBOSE | re.UNICODE,
)


class FilterError(ValueError):
    """A filter the server does not read; the words say where, never echoing more than a short piece of it."""


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    at: int


def tokens(text: str) -> list[Token]:
    if len(text) > MAX_LENGTH:
        raise FilterError(f"the filter is longer than {MAX_LENGTH} characters")
    found: list[Token] = []
    place = 0
    while place < len(text):
        if text[place:].strip() == "":
            break
        match = _TOKEN.match(text, place)
        if match is None or match.end() == place:
            raise FilterError(f"the filter cannot be read at character {place + 1}")
        kind = match.lastgroup or ""
        value = match.group(kind)
        found.append(Token(kind, value, match.start(kind)))
        place = match.end()
        if len(found) > MAX_TERMS * 4:
            raise FilterError(f"the filter has more than {MAX_TERMS} terms")
    return found


class _Reader:
    def __init__(self, text: str, queryables: dict[str, str]) -> None:
        self.tokens = tokens(text)
        self.place = 0
        self.queryables = queryables
        self.terms = 0

    def peek(self) -> Token | None:
        return self.tokens[self.place] if self.place < len(self.tokens) else None

    def take(self) -> Token:
        token = self.peek()
        if token is None:
            raise FilterError("the filter ends too soon")
        self.place += 1
        return token

    def keyword(self, word: str) -> bool:
        token = self.peek()
        if token is not None and token.kind == "word" and token.text.upper() == word:
            self.place += 1
            return True
        return False

    def expression(self, depth: int = 0) -> tuple:
        if depth > MAX_DEPTH:
            raise FilterError(f"the filter nests deeper than {MAX_DEPTH}")
        left = self.conjunction(depth)
        while self.keyword("OR"):
            left = ("or", left, self.conjunction(depth))
        return left

    def conjunction(self, depth: int) -> tuple:
        left = self.negation(depth)
        while self.keyword("AND"):
            left = ("and", left, self.negation(depth))
        return left

    def negation(self, depth: int) -> tuple:
        if depth > MAX_DEPTH:
            raise FilterError(f"the filter nests deeper than {MAX_DEPTH}")
        if self.keyword("NOT"):
            return ("not", self.negation(depth + 1))
        token = self.peek()
        if token is not None and token.kind == "paren" and token.text == "(":
            self.take()
            inner = self.expression(depth + 1)
            closing = self.take()
            if closing.kind != "paren" or closing.text != ")":
                raise FilterError(f"a ')' is missing at character {closing.at + 1}")
            return inner
        return self.predicate()

    def predicate(self) -> tuple:
        self.terms += 1
        if self.terms > MAX_TERMS:
            raise FilterError(f"the filter has more than {MAX_TERMS} terms")
        name = self.property()
        if self.keyword("IS"):
            negated = self.keyword("NOT")
            if not self.keyword("NULL"):
                raise FilterError("IS is followed by NULL or NOT NULL")
            return ("null", name, negated)
        operator = self.take()
        if operator.kind != "operator":
            raise FilterError(f"a comparison is wanted at character {operator.at + 1}")
        return ("compare", name, operator.text, self.literal())

    def property(self) -> str:
        token = self.take()
        if token.kind == "quoted":
            name = token.text[1:-1].replace('""', '"')
        elif token.kind == "word" and token.text.upper() not in KEYWORDS:
            name = token.text
        else:
            raise FilterError(f"a property is wanted at character {token.at + 1}")
        if name not in self.queryables:
            raise FilterError(f"{name[:40]!r} is no queryable of the collection")
        return name

    def literal(self) -> Any:
        token = self.take()
        if token.kind == "string":
            return token.text[1:-1].replace("''", "'")
        if token.kind == "number":
            if len(token.text) > MAX_NUMBER:
                raise FilterError(f"a number longer than {MAX_NUMBER} characters at character {token.at + 1}")
            number = float(token.text)
            if not math.isfinite(number):
                raise FilterError(f"a number too large at character {token.at + 1}")
            return int(number) if number.is_integer() and re.fullmatch(r"-?\d+", token.text) else number
        if token.kind == "word" and token.text.upper() in ("TRUE", "FALSE"):
            return token.text.upper() == "TRUE"
        raise FilterError(f"a string, a number, TRUE or FALSE is wanted at character {token.at + 1}")


def parse(text: str, queryables: dict[str, str]) -> tuple:
    """The filter as a tree of tuples, its properties among ``queryables``."""
    reader = _Reader(text, queryables)
    tree = reader.expression()
    if reader.peek() is not None:
        left = reader.peek()
        raise FilterError(f"the filter goes on where it should end, at character {left.at + 1 if left else 0}")
    return tree


def to_sql(tree: tuple, parameters: list[Any]) -> str:
    """The tree as an SQL condition on ``properties``; each name and value is appended to ``parameters`` and named by
    its number, so that no text of the filter is part of the statement."""

    def add(value: Any) -> str:
        parameters.append(value)
        return f"${len(parameters)}"

    kind = tree[0]
    if kind in ("and", "or"):
        return f"({to_sql(tree[1], parameters)} {kind.upper()} {to_sql(tree[2], parameters)})"
    if kind == "not":
        return f"(NOT COALESCE({to_sql(tree[1], parameters)}, false))"
    if kind == "null":
        held = f"(properties -> {add(tree[1])}::text)"
        return (
            f"({held} IS NOT NULL AND {held} <> 'null'::jsonb)"
            if tree[2]
            else f"({held} IS NULL OR {held} = 'null'::jsonb)"
        )
    if kind == "compare":
        operator = tree[2]
        if operator not in COMPARISONS:
            raise FilterError("an unknown comparison")
        name = add(tree[1])
        value = add(tree[3])  # the value itself: the database layer's codec writes it as jsonb
        return f"(properties -> {name}::text {operator} {value}::jsonb)"
    raise FilterError("an unknown part of the filter")


#: What a condition written by ``to_sql`` holds: parentheses, the parameters' numbers, the casts and the fixed words
#: and comparisons; never a quote but the one around null, so that nothing of a filter's text can have slipped in.
_WRITTEN = re.compile(
    r"(?:[\s()]|\$\d+(?:::(?:text|jsonb))?|AND|OR|NOT|COALESCE|false|properties|->|IS|NULL|null|<>|<=|>=|=|<|>|'null'::jsonb|,)+"
)


def checked(condition: str) -> str:
    """The condition, after checking that it holds nothing but what ``to_sql`` writes: a second wall around SQL."""
    if not _WRITTEN.fullmatch(condition):
        raise FilterError("the filter could not be written safely")
    return condition
