-- This file was generated with the assistance of an AI coding tool.
-- What is taken out of an IFC file once, for a server without a graph (tier 2, PLAN 18): its geometry records and the
-- facts of its elements, by the project and the content. The files' keys follow from extract_id. It may run again
-- over itself, as the last migration does in the upgrade check's test.
CREATE TABLE IF NOT EXISTS model_extracts (
    extract_id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    content_key text NOT NULL UNIQUE,
    state text NOT NULL,
    geometry_error text,
    facts_error text,
    created_at iso_utc NOT NULL,
    started_at iso_utc,
    expires_at iso_utc NOT NULL
);
CREATE INDEX IF NOT EXISTS model_extracts_project ON model_extracts (project_id);
CREATE INDEX IF NOT EXISTS model_extracts_expires_at ON model_extracts (expires_at);
