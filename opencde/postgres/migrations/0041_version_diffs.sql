-- This file was generated with the assistance of an AI coding tool.
-- What a version of an IFC document changed since the IFC version before it (F300 d), kept as long as the version is:
-- the comparison packed, and the GlobalIds in it, by which an element's history is found. from_index is null for the
-- document's first. A row of another form is computed again. It may run again over itself, as the last migration does
-- in the upgrade check's test.
CREATE TABLE IF NOT EXISTS version_diffs (
    version_id text PRIMARY KEY REFERENCES document_versions (id) ON DELETE CASCADE,
    from_index integer,
    form integer NOT NULL,
    guids text[] NOT NULL DEFAULT '{}',
    report text,
    error text,
    created_at iso_utc NOT NULL
);
