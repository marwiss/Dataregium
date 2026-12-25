# This file was generated with the assistance of an AI coding tool.
"""A user's second step of a sign-in (F270 a), in PostgreSQL: the sealed secret, whether it is on, the last step used
and the recovery codes' hashes (``dataregium.auth.totp``). Without the server's own data in PostgreSQL there is none."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends

from dataregium.deps import PostgresDep
from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso

GET = "SELECT secret, enabled_at, recovery FROM user_two_step WHERE user_id = $1"
#: A new secret, pending; one that is on is not replaced this way.
BEGIN = """
INSERT INTO user_two_step (user_id, secret, created_at) VALUES ($1, $2, $3)
ON CONFLICT (user_id) DO UPDATE SET secret = EXCLUDED.secret, created_at = EXCLUDED.created_at, last_step = 0,
    recovery = '[]'
WHERE user_two_step.enabled_at IS NULL
RETURNING user_id
"""
ENABLE = """
UPDATE user_two_step SET enabled_at = $2, last_step = $3, recovery = $4::jsonb
WHERE user_id = $1 AND enabled_at IS NULL AND secret = $5
RETURNING user_id
"""
#: The step taken once: a later step only, so that a code seen once is not good again.
USE_STEP = """
UPDATE user_two_step SET last_step = $2 WHERE user_id = $1 AND enabled_at IS NOT NULL AND last_step < $2
RETURNING user_id
"""
USE_RECOVERY = """
UPDATE user_two_step SET recovery = recovery - $2::text WHERE user_id = $1 AND enabled_at IS NOT NULL AND recovery ? $2
RETURNING jsonb_array_length(recovery) AS left
"""
DISABLE = "DELETE FROM user_two_step WHERE user_id = $1 RETURNING user_id"


@dataclass(frozen=True)
class TwoStep:
    sealed: str
    enabled: bool
    recovery_left: int


class PostgresTwoStep:
    def __init__(self, postgres: Postgres) -> None:
        self.postgres = postgres

    async def get(self, user_id: str) -> TwoStep | None:
        row = await self.postgres.one(GET, user_id)
        if row is None:
            return None
        recovery = row["recovery"]
        hashes = json.loads(recovery) if isinstance(recovery, str) else list(recovery or [])
        return TwoStep(row["secret"], row["enabled_at"] is not None, len(hashes))

    async def begin(self, user_id: str, sealed: str) -> bool:
        """A pending secret; False when two-step is on already."""
        return await self.postgres.one(BEGIN, user_id, sealed, now_iso()) is not None

    async def enable(self, user_id: str, sealed: str, step: int, recovery_hashes: list[str]) -> bool:
        """On, from the pending secret ``sealed`` that the user's first code proved; False if it changed meanwhile."""
        return await self.postgres.one(ENABLE, user_id, now_iso(), step, recovery_hashes, sealed) is not None

    async def use_step(self, user_id: str, step: int) -> bool:
        return await self.postgres.one(USE_STEP, user_id, step) is not None

    async def use_recovery(self, user_id: str, code_hash: str) -> int | None:
        """How many recovery codes are left after this one; None when it is not one of them."""
        row = await self.postgres.one(USE_RECOVERY, user_id, code_hash)
        return None if row is None else int(row["left"])

    async def disable(self, user_id: str) -> bool:
        return await self.postgres.one(DISABLE, user_id) is not None


def two_step_store(postgres: PostgresDep) -> PostgresTwoStep | None:
    return PostgresTwoStep(postgres) if postgres is not None else None


TwoStepDep = Annotated[PostgresTwoStep | None, Depends(two_step_store)]
