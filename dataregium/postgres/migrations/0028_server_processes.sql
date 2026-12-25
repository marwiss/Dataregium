-- This file was generated with the assistance of an AI coding tool.
-- The installation's processes (ADR 0033): which roles each serves, its version, when it started and when it was last
-- seen, for the administration's overview and its links to a module's pages. Each process writes its row in every
-- round of the cleaner and removes it when it stops; a row expires a few rounds after it was last written.
CREATE TABLE server_processes (
    process_id text PRIMARY KEY,
    roles text[] NOT NULL,
    version text NOT NULL,
    started_at iso_utc NOT NULL,
    seen_at iso_utc NOT NULL,
    expires_at iso_utc NOT NULL
);
CREATE INDEX server_processes_expires ON server_processes (expires_at);
