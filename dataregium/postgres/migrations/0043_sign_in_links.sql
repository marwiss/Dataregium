-- This file was generated with the assistance of an AI coding tool.
-- The local engine's way in without a password (F310 b): what the start file sends the browser with, kept as its
-- SHA-256, good once and for two minutes. No other server makes one. It may run again over itself, as the last
-- migration does in the upgrade check's test.
CREATE TABLE IF NOT EXISTS sign_in_links (
    token_hash text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at iso_utc NOT NULL,
    expires_at iso_utc NOT NULL
);
CREATE INDEX IF NOT EXISTS sign_in_links_user ON sign_in_links (user_id);
CREATE INDEX IF NOT EXISTS sign_in_links_expires_at ON sign_in_links (expires_at);
