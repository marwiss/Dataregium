# This file was generated with the assistance of an AI coding tool.
"""The projects' repositories as a dependency of the OpenCDE module's routes (ADR 0030, ADR 0033)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from dataregium.repos.git import Git


def get_git(request: Request) -> Git | None:
    """The projects' repositories (ADR 0030), or None when the server keeps none or the process serves no module
    that keeps them."""
    return getattr(request.app.state, "git", None)


GitDep = Annotated[Git | None, Depends(get_git)]
