-- This file was generated with the assistance of an AI coding tool.
-- Heavy work on a model, ordered by a member and done one at a time (ADR 0043). job_id is the proposal or the check a
-- run ordered, whose state is the run's; a change that is only tried has its change set and its result here. storage_key
-- is the file a trial makes while it runs. It may run again over itself, as the last migration does in the upgrade
-- check's test.
CREATE TABLE IF NOT EXISTS ifc_runs (
    run_id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    author text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('change', 'check')),
    order_key text NOT NULL,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    version_index integer NOT NULL,
    propose boolean NOT NULL DEFAULT false,
    topic_guid text,
    job_id text,
    storage_key text,
    change_set text,
    result jsonb,
    error text,
    state text NOT NULL,
    created_at iso_utc NOT NULL,
    started_at iso_utc,
    finished_at iso_utc,
    expires_at iso_utc NOT NULL
);
CREATE INDEX IF NOT EXISTS ifc_runs_project ON ifc_runs (project_id, created_at);
CREATE INDEX IF NOT EXISTS ifc_runs_order ON ifc_runs (user_id, order_key);
CREATE INDEX IF NOT EXISTS ifc_runs_document ON ifc_runs (document_id);
CREATE INDEX IF NOT EXISTS ifc_runs_expires_at ON ifc_runs (expires_at);
-- An administrator's no for one project; null is as the server's setting says.
ALTER TABLE projects ADD COLUMN IF NOT EXISTS ifc_runs_off boolean;
