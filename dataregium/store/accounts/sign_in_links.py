# This file was generated with the assistance of an AI coding tool.
"""The local engine's way in without a password (F310 b): a secret the start file makes on this computer and sends the
browser with. It is kept as its SHA-256 alone, good once and for a short while (PostgreSQL alone)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from dataregium.deps import PostgresDep
from dataregium.ids import hash_secret, new_secret
from dataregium.postgres.database import Postgres
from dataregium.store.accounts.two_step import PostgresTwoStep
from dataregium.store.accounts.users import User
from dataregium.store.protocols import UserStore
from dataregium.timeutil import later_iso, now_iso

LIFETIME_SECONDS = 120
MAX_LENGTH = 128
CREATE = "INSERT INTO sign_in_links (token_hash, user_id, created_at, expires_at) VALUES ($1, $2, $3, $4)"
#: Taken by whoever deletes the row, so that two requests at once cannot both have it.
TAKE = "DELETE FROM sign_in_links WHERE token_hash = $1 RETURNING user_id, expires_at"


class PostgresSignInLinks:
    def __init__(self, postgres: Postgres) -> None:
        self.postgres = postgres

    async def create(self, user_id: str) -> str:
        token = new_secret()
        await self.postgres.execute(CREATE, hash_secret(token), user_id, now_iso(), later_iso(LIFETIME_SECONDS))
        return token

    async def take(self, token: str) -> str | None:
        """The user the secret signs in; None when it was used, has expired or was never made."""
        if not token or len(token) > MAX_LENGTH:
            return None
        row = await self.postgres.one(TAKE, hash_secret(token))
        return str(row["user_id"]) if row and str(row["expires_at"]) > now_iso() else None


async def owner(users: UserStore, second: PostgresTwoStep | None) -> User | None:
    """Whom the local engine signs in without a password: its first administrator. None when that account has the
    second step on, since whoever turned it on is still asked for it (F307 b)."""
    administrators = [user for user in await users.search(limit=1000) if user.is_admin and not user.disabled]
    if not administrators:
        return None
    first = min(administrators, key=lambda user: (user.created_at, user.id))
    return first if await signs_in_without(second, first) else None


async def signs_in_without(second: PostgresTwoStep | None, user: User) -> bool:
    held = await second.get(user.id) if second is not None else None
    return not user.disabled and (held is None or not held.enabled)


def sign_in_links(postgres: PostgresDep) -> PostgresSignInLinks | None:
    return PostgresSignInLinks(postgres) if postgres is not None else None


SignInLinksDep = Annotated[PostgresSignInLinks | None, Depends(sign_in_links)]
