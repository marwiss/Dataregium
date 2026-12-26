-- This file was generated with the assistance of an AI coding tool.
-- The base quantities and room boundaries of a version the server merged that do not follow its forms, kept as
-- long as the version is: how many, at most 50 GlobalIds of the elements, and untried, why nothing could be said. count is
-- null then. It may run again over itself, as the last migration does in the upgrade check's test.
CREATE TABLE IF NOT EXISTS version_stale_values (
    version_id text PRIMARY KEY REFERENCES document_versions (id) ON DELETE CASCADE,
    count integer,
    elements text[] NOT NULL DEFAULT '{}',
    untried text,
    untried_count integer NOT NULL DEFAULT 0,
    created_at iso_utc NOT NULL
);
