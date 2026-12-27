# This file was generated with the assistance of an AI coding tool.
"""A list of documents on a page (F352 a): the latest changed first, 50 at a time, and a search in titles and file
names."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from dataregium.store.documents.versions import VersionRecord

PER_PAGE = 50
MAX_QUERY = 100


@dataclass(frozen=True)
class Listed:
    records: list[VersionRecord]
    page: int
    pages: int
    count: int  # how many the search found, on all pages


def listed(records: Iterable[VersionRecord], query: str = "", page: int = 1) -> Listed:
    """One page of the documents every word of ``query`` is in; a page past the end is the last one."""
    words = query.casefold().split()
    found = [
        record for record in records if all(word in f"{record.title}\n{record.file_name}".casefold() for word in words)
    ]
    found.sort(key=lambda record: record.creation_date, reverse=True)
    pages = max(1, -(-len(found) // PER_PAGE))
    page = min(max(page, 1), pages)
    return Listed(found[(page - 1) * PER_PAGE : page * PER_PAGE], page, pages, len(found))
