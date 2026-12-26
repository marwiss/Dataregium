# This file was generated with the assistance of an AI coding tool.
"""The way back from signing in for an app opened as a file (F322 b, ADR 0049), on the local engine alone.

A file has no address a redirect can lead to, so the server's own page takes the answer and hands it to the window that
opened the sign-in. A file's origin is ``null``, which any other file has too, so the page asks the person first.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response

from dataregium.ui.templating import render
from dataregium.web.dependencies import NO_STORE

FILE_RETURN_PATH = "/return-to-file"

router = APIRouter(tags=["Web UI"], include_in_schema=False)


@router.get(FILE_RETURN_PATH, summary="Back to an app opened as a file")
async def file_return_page(request: Request) -> Response:
    """The page never writes what the address carries: its script reads the address once the person has said yes."""
    answered = "code" in request.query_params or "error" in request.query_params
    request.state.page_query = {}  # the language links would repeat the code
    return render(request, "web/file_return.html", {"answered": answered}, headers=NO_STORE)
