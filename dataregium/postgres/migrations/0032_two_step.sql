-- This file was generated with the assistance of an AI coding tool.
-- The second step of a sign-in (F270 a): a user's time-based one-time codes. The secret is sealed with the server's
-- secret key (dataregium.auth.totp); it is pending until the user has given a code from it (enabled_at), and a step once
-- used is not used again (last_step). The recovery codes are SHA-256 hashes, each removed as it is used.
CREATE TABLE user_two_step (
    user_id text PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    secret text NOT NULL,
    created_at iso_utc NOT NULL,
    enabled_at iso_utc,
    last_step bigint NOT NULL DEFAULT 0,
    recovery jsonb NOT NULL DEFAULT '[]'
);
