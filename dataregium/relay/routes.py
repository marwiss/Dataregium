# This file was generated with the assistance of an AI coding tool.
"""``/app/1.0``: the app's side of the relay (ADR 0048), mounted while ``DATAREGIUM_APP_RELAY_ENABLED`` is true.

The app says which commands it has, asks for the next one, watches the one it runs and answers it. Only
``/app/1.0/allowed`` takes the app's ordinary token, so that the app knows whether to offer the relay at all. The rest
takes the relay's own. A tab or a command of another account is as unknown as one that never was.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium.auth.dependencies import PrincipalDep, TokensDep
from dataregium.auth.resources import APP_API
from dataregium.deps import SettingsDep
from dataregium.ids import hash_secret
from dataregium.relay.auth import ServePrincipal, allowed
from dataregium.relay.content import answer_content
from dataregium.relay.state import AnotherTab, Relay, Run, TabGone

TAG = "Relay to the app (extension)"
MAX_WAIT = 25.0
MAX_COMMANDS = 1000
MAX_ERROR = 4000

router = APIRouter(prefix=APP_API, tags=[TAG])

TabId = Annotated[str, Query(max_length=100, description="The tab, as the catalogue's answer named it")]
Wait = Annotated[float, Query(ge=0, le=60, description="Seconds to wait; at most 25 are waited")]


class Command(BaseModel):
    """A command of the app; what else it says of itself is passed on as it is."""

    model_config = ConfigDict(extra="allow")

    name: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,100}$")
    writes: bool | None = None
    sends: bool | None = None


class Catalog(BaseModel):
    commands: list[Command] = Field(max_length=MAX_COMMANDS)
    tab: str | None = Field(None, max_length=100)
    take_over: bool = False


class Answer(BaseModel):
    ok: bool
    result: Any = None
    error: str | None = None
    tab: str = Field(max_length=100)


class TabBody(BaseModel):
    tab: str = Field(max_length=100)


def relay_of(request: Request) -> Relay:
    return request.app.state.app_relay


def _unknown(exc: Exception) -> HTTPException:
    return HTTPException(409 if isinstance(exc, AnotherTab) else 404, str(exc))


def _state(run: Run) -> JSONResponse:
    return JSONResponse({"id": run.id, "name": run.name, "state": run.state}, headers={"Cache-Control": "no-store"})


@router.get("/allowed", summary="Whether the signed-in user may use the relay to the app (extension)")
async def is_allowed(principal: PrincipalDep, settings: SettingsDep) -> dict[str, bool]:
    """The one address of the relay that takes the app's ordinary token."""
    return {"allowed": allowed(settings, principal.username)}


@router.post("/commands/catalog", summary="Say which commands the tab has (extension)")
async def register(request: Request, caller: ServePrincipal, body: Catalog) -> dict[str, Any]:
    """Connects the tab, or replaces its commands when ``tab`` is the connected one. ``409`` when another tab of the
    same user is connected, unless ``take_over`` is true."""
    commands = [command.model_dump() for command in body.commands]
    try:
        tab = relay_of(request).register(caller.user_id, commands, body.tab, body.take_over)
    except AnotherTab as exc:
        raise _unknown(exc) from None
    return {"tab": tab, "registered": len(commands)}


@router.delete("/commands/catalog", status_code=204, summary="Turn the relay off for the tab (extension)")
async def leave(request: Request, caller: ServePrincipal, tab: TabId) -> Response:
    """Every command that waits or runs ends, and the AI program is told that the person turned it off."""
    relay_of(request).leave(caller.user_id, tab)
    return Response(status_code=204)


@router.get("/commands/next", summary="The next command for the tab (extension)")
async def next_command(
    request: Request, caller: ServePrincipal, tokens: TokensDep, tab: TabId, wait: Wait = 0
) -> JSONResponse:
    """Waits for a command and hands it out once; an empty object when none came. ``404`` when the tab is not known
    (it was silent for a minute, or the server restarted): send the catalogue again. ``409`` when another tab took
    over. A command the tab took and never answered ends here, as lost."""
    relay = relay_of(request)
    left = min(wait, MAX_WAIT)
    try:
        while (run := await relay.next(caller.user_id, tab, left)) is not None:
            if await tokens.family_user(run.asker) != caller.user_id:  # signed out since it asked
                relay.withdraw(caller.user_id, run)
                left = 0
                continue
            if await request.is_disconnected():
                relay.put_back(caller.user_id, run)
                break
            client = {"id": client_mark(run.asker), "name": run.program}
            answer = {"id": run.id, "name": run.name, "args": run.args, "client": client}
            return JSONResponse(answer, headers={"Cache-Control": "no-store"})
    except (TabGone, AnotherTab) as exc:
        raise _unknown(exc) from None
    return JSONResponse({}, headers={"Cache-Control": "no-store"})


def client_mark(asker: str) -> str:
    """What the app tells one sign-in of a program from another by, without the sign-in's own id."""
    return hash_secret(f"app-relay:{asker}")[:32]


@router.get("/commands/{run_id}", summary="A command the tab runs (extension)")
async def watch(request: Request, caller: ServePrincipal, run_id: str, tab: TabId, wait: Wait = 0) -> JSONResponse:
    """Its state: ``cancelling`` when the tab should stop it. It also tells the relay that the tab is there."""
    try:
        return _state(await relay_of(request).watch(caller.user_id, tab, run_id, min(wait, MAX_WAIT)))
    except TabGone as exc:
        raise _unknown(exc) from None


@router.post("/commands/{run_id}/result", summary="Answer a command (extension)")
async def answer(request: Request, caller: ServePrincipal, run_id: str, body: Answer) -> JSONResponse:
    """The first answer counts; the same again is accepted and changes nothing."""
    content = answer_content(body.ok, body.result, (body.error or "")[:MAX_ERROR])
    try:
        run = relay_of(request).answer(caller.user_id, body.tab, run_id, content)
    except TabGone as exc:
        raise _unknown(exc) from None
    return _state(run)


@router.post("/commands/{run_id}/cancel", summary="Stop a command (extension)")
async def cancel(request: Request, caller: ServePrincipal, run_id: str, body: TabBody) -> JSONResponse:
    try:
        return _state(relay_of(request).stop_from_app(caller.user_id, body.tab, run_id))
    except TabGone as exc:
        raise _unknown(exc) from None
