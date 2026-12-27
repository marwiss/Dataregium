# This file was generated with the assistance of an AI coding tool.
"""Browser sessions.

The APIs never use cookies (Foundation API 2.2) and the pages never accept
bearer tokens; this module is the pages' side. A session is a 256-bit random
cookie value that the graph stores only as a SHA-256 hash, bound to one user,
with an absolute lifetime and an idle timeout. Signing out deletes it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Response

from dataregium.deps import GraphDep, PostgresDep, SettingsDep
from dataregium.graph.graph import Graph
from dataregium.ids import hash_secret, new_secret
from dataregium.settings import Settings
from dataregium.store.accounts.users import PUBLIC_FIELDS, User, _user
from dataregium.store.protocols import WebSessionStore
from dataregium.timeutil import later_iso, now_iso

COOKIE_NAME = "dataregium_session"
#: The name on https: a browser keeps a ``__Host-`` cookie only when it is Secure, has ``Path=/`` and no ``Domain``,
#: so that neither a subdomain nor plain http can set or overwrite the session.
SECURE_COOKIE_NAME = "__Host-" + COOKIE_NAME
MAX_COOKIE_LENGTH = 128


@dataclass(frozen=True)
class WebUser:
    user: User
    session_hash: str


class WebSessionRepository:
    def __init__(self, graph: Graph, *, ttl_seconds: int, idle_seconds: int) -> None:
        self.graph = graph
        self.ttl_seconds = ttl_seconds
        self.idle_seconds = idle_seconds

    async def create(self, user_id: str, ip: str | None) -> str:
        """Start a session for the user; returns the cookie value (shown to the browser only)."""
        token = new_secret()
        await self.graph.run(
            """
            MATCH (u:User {id: $user_id})
            CREATE (s:WebSession {id: $id, created_at: $now, expires_at: $expires_at, idle_expires_at: $idle, ip: $ip})
            CREATE (s)-[:FOR]->(u)
            """,
            user_id=user_id,
            id=hash_secret(token),
            now=now_iso(),
            expires_at=later_iso(self.ttl_seconds),
            idle=later_iso(self.idle_seconds),
            ip=ip,
        )
        return token

    async def resolve(self, token: str) -> WebUser | None:
        """The signed-in user for a cookie value, extending the idle timeout; None when it is not valid."""
        if not token or len(token) > MAX_COOKIE_LENGTH:
            return None
        session_hash = hash_secret(token)
        row = await self.graph.one(
            f"""
            MATCH (s:WebSession {{id: $id}})-[:FOR]->(u:User)
            WHERE s.expires_at > $now AND s.idle_expires_at > $now AND NOT coalesce(u.disabled, false)
            SET s.idle_expires_at = $idle
            RETURN {PUBLIC_FIELDS} AS user
            """,
            id=session_hash,
            now=now_iso(),
            idle=later_iso(self.idle_seconds),
        )
        return WebUser(user=_user(row["user"]), session_hash=session_hash) if row else None

    async def delete(self, token: str) -> None:
        await self.graph.run("MATCH (s:WebSession {id: $id}) DETACH DELETE s", id=hash_secret(token))

    async def delete_for_user(self, user_id: str, *, keep: str | None = None) -> int:
        """End the user's sessions, all but the one whose id is ``keep``."""
        counters = await self.graph.write(
            lambda tx: tx.counters(
                "MATCH (s:WebSession)-[:FOR]->(:User {id: $user_id}) WHERE $keep IS NULL OR s.id <> $keep "
                "DETACH DELETE s",
                user_id=user_id,
                keep=keep,
            )
        )
        return counters.nodes_deleted

    async def live(self, *, user_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        """Live sessions, newest first, of one user or, for the administrators, of all: the id (the cookie's hash),
        the user, when it began, when it ends and the address."""
        return await self.graph.run(
            """
            MATCH (s:WebSession)-[:FOR]->(u:User)
            WHERE s.expires_at > $now AND s.idle_expires_at > $now AND ($user_id IS NULL OR u.id = $user_id)
            RETURN s.id AS id, u.id AS user_id, u.username AS username, s.created_at AS created_at,
                   s.expires_at AS expires_at, s.idle_expires_at AS idle_expires_at, s.ip AS ip
            ORDER BY s.created_at DESC
            LIMIT $limit
            """,
            now=now_iso(),
            user_id=user_id,
            limit=limit,
        )

    async def delete_by_id(self, session_id: str) -> bool:
        """End the session the listing shows by its id."""
        counters = await self.graph.write(
            lambda tx: tx.counters("MATCH (s:WebSession {id: $id}) DETACH DELETE s", id=session_id)
        )
        return counters.nodes_deleted > 0


def _https(settings: Settings) -> bool:
    return settings.public_url.startswith("https://")


def cookie_name(settings: Settings) -> str:
    """The session cookie's name: with the ``__Host-`` prefix on https, where the cookie is Secure."""
    return SECURE_COOKIE_NAME if _https(settings) else COOKIE_NAME


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    """HttpOnly, SameSite=Strict, Secure and ``__Host-`` on https, limited to the absolute session lifetime."""
    response.set_cookie(
        cookie_name(settings),
        token,
        max_age=settings.web_session_ttl_seconds,
        httponly=True,
        secure=_https(settings),
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(cookie_name(settings), path="/", secure=_https(settings), httponly=True, samesite="strict")


def web_sessions(graph: GraphDep, postgres: PostgresDep, settings: SettingsDep) -> WebSessionStore:
    from dataregium.store.accounts.postgres import web_session_store  # it imports this module

    return web_session_store(graph, postgres, settings)


WebSessionsDep = Annotated[WebSessionStore, Depends(web_sessions)]
