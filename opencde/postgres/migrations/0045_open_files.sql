-- This file was generated with the assistance of an AI coding tool.
-- The versions a project's manager has made openly available (B-142, ADR 0046): whoever has the address reads the title
-- and the licence and fetches the file, without signing in. A row is one decision on one version, which its withdrawal
-- deletes; the file is the version's own. It may run again over itself.
CREATE TABLE IF NOT EXISTS open_files (
    id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    version_id text NOT NULL UNIQUE REFERENCES document_versions (id) ON DELETE CASCADE,
    title text NOT NULL,
    licence text NOT NULL CHECK (licence IN ('CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0')),
    opened_at iso_utc NOT NULL,
    opened_by text NOT NULL
);
CREATE INDEX IF NOT EXISTS open_files_project ON open_files (project_id);
