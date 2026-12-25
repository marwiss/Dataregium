# This file was generated with the assistance of an AI coding tool.
"""Whether a sign-in passes its second step (F270 a): a user who has turned two-step on gives a code from the app, or
one of the recovery codes once; a user who has not passes as before. A step once used is not good again."""

from __future__ import annotations

from dataregium.auth import totp
from dataregium.settings import Settings
from dataregium.store.accounts.two_step import PostgresTwoStep


def keys(settings: Settings) -> tuple[str, str]:
    return settings.secret_key.get_secret_value(), settings.secret_key_previous.get_secret_value()


async def passes(store: PostgresTwoStep | None, settings: Settings, user_id: str, code: str) -> bool:
    if store is None:
        return True
    held = await store.get(user_id)
    if held is None or not held.enabled:
        return True
    code = code.strip()
    if not code:
        return False
    if totp.looks_like_recovery(code):
        return await store.use_recovery(user_id, totp.recovery_hash(code)) is not None
    try:
        current, previous = keys(settings)
        secret = totp.unseal(current, held.sealed, previous)
    except (totp.SealError, ValueError):
        return False
    step = totp.matching_step(secret, code)
    return step is not None and await store.use_step(user_id, step)


async def missing(store: PostgresTwoStep | None, settings: Settings, user_id: str, is_admin: bool) -> bool:
    """Whether a user still has to turn the second step on before the server lets them in: an administrator to the
    administration with ``two_step_for_admins`` (F271 a), anyone to the pages and the OAuth2 page with
    ``two_step_for_all`` (F274 a); only where the server keeps second steps (PostgreSQL)."""
    if store is None or not (settings.two_step_for_all or (is_admin and settings.two_step_for_admins)):
        return False
    held = await store.get(user_id)
    return held is None or not held.enabled
