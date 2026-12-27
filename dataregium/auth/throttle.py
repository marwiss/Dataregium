# This file was generated with the assistance of an AI coding tool.
"""A growing wait after failed sign-ins, per user name, on top of the rate limit per address.

Someone with many addresses gets past the limit per address, so failures are also counted per user name, in
the store of the server's own data (``dataregium.store.logbook``), where every server process sees them. The first
attempts cost nothing; after that each failure doubles the wait, up to a ceiling. Unknown names count the same
way, so the answer says nothing about which accounts exist, and names are stored only as hashes.

The price of counting per name is that anyone can make an account wait by failing on purpose. The ceiling is
what keeps that a nuisance rather than a lockout, and nothing here ever disables an account.
"""

from __future__ import annotations

from dataregium.auth import two_step
from dataregium.ids import hash_secret
from dataregium.settings import Settings
from dataregium.store.accounts.two_step import PostgresTwoStep
from dataregium.store.accounts.users import User
from dataregium.store.protocols import SignInThrottleStore, UserStore
from dataregium.timeutil import later_iso, now_iso, parse_iso

FORGET_AFTER_SECONDS = 24 * 3600


class SignInThrottled(Exception):
    """The user name has to wait before the next attempt."""

    def __init__(self, seconds: int) -> None:
        super().__init__(f"wait {seconds} seconds")
        self.seconds = seconds


def _key(username: str) -> str:
    return hash_secret(username.strip().casefold())


def delay_after(failures: int, settings: Settings) -> int:
    """Seconds to wait after this many failures in a row: none at first, then doubling up to the ceiling."""
    over = failures - settings.sign_in_free_attempts
    if over < 0:
        return 0
    # The exponent is capped so that a very long run of failures cannot grow the number without end.
    return min(settings.sign_in_delay_seconds * 2 ** min(over, 30), settings.sign_in_max_delay_seconds)


async def wait_seconds(throttles: SignInThrottleStore, username: str) -> int:
    """How long this user name still has to wait; 0 when it may try."""
    return _left(await throttles.blocked_until(_key(username)))


def _left(until: str | None) -> int:
    if not until:
        return 0
    remaining = (parse_iso(until) - parse_iso(now_iso())).total_seconds()
    return max(0, int(remaining) + 1) if remaining > 0 else 0


async def record_failure(throttles: SignInThrottleStore, username: str, settings: Settings) -> int:
    """One more failure in a row. Answers how long the name had to wait already when it was counted, which an attempt
    sent at the same moment as others finds only here."""

    def until(failures: int) -> str | None:
        delay = delay_after(failures, settings)
        return later_iso(delay) if delay else None

    return _left(await throttles.fail(_key(username), forget_at=later_iso(FORGET_AFTER_SECONDS), until=until))


async def forget(throttles: SignInThrottleStore, username: str) -> None:
    await throttles.forget(_key(username))


async def authenticate(
    users: UserStore,
    throttles: SignInThrottleStore,
    settings: Settings,
    username: str,
    password: str,
    second: PostgresTwoStep | None = None,
    code: str = "",
) -> User | None:
    """``users.authenticate`` and the second step (F270 a) behind the wait; a wrong code counts as a failure, and the
    answer does not say which was wrong. Raises :class:`SignInThrottled` without looking at the password. An attempt
    counts as a failure from its start until it has succeeded, so that attempts sent at once do not all pass before the
    first of them is counted."""
    if not settings.sign_in_throttle_enabled:
        return await _both(users, settings, username, password, second, code)
    seconds = await wait_seconds(throttles, username) or await record_failure(throttles, username, settings)
    if seconds:
        raise SignInThrottled(seconds)
    user = await _both(users, settings, username, password, second, code)
    if user is not None:
        await forget(throttles, username)
    return user


__all__ = ["SignInThrottled", "authenticate", "delay_after", "forget", "record_failure", "wait_seconds"]


async def _both(
    users: UserStore, settings: Settings, username: str, password: str, second: PostgresTwoStep | None, code: str
) -> User | None:
    user = await users.authenticate(username, password)
    if user is None or not await two_step.passes(second, settings, user.id, code):
        return None
    return user
