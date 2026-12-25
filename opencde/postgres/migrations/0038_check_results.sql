-- This file was generated with the assistance of an AI coding tool.
-- What the checks found in a file, by the content it had and what checked it (F293 a, step 2): the same bytes in the
-- same project are checked once, by a trial and not again by its approval. It may run again over itself, as the last
-- migration does in the upgrade check's test.
CREATE TABLE IF NOT EXISTS check_results (
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    content_key text PRIMARY KEY,
    fields jsonb NOT NULL,
    created_at iso_utc NOT NULL,
    expires_at iso_utc NOT NULL
);
CREATE INDEX IF NOT EXISTS check_results_project ON check_results (project_id);
CREATE INDEX IF NOT EXISTS check_results_expires_at ON check_results (expires_at);
