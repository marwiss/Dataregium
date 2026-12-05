-- This file was generated with the assistance of an AI coding tool.
-- A container's lock while one person edits it (ADR 0035, F256 a-F258 a; PLAN step 10 f). The holder alone writes
-- to the container through the extension until the lock is released or expires; a manager may release anyone's.
-- An expired lock binds nobody and is deleted by the cleaner.
CREATE TABLE container_locks (
    document_id text PRIMARY KEY REFERENCES documents (document_id) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    user_id text NOT NULL,
    username text NOT NULL,
    taken_at iso_utc NOT NULL,
    expires_at iso_utc NOT NULL,
    note text
);
CREATE INDEX container_locks_project ON container_locks (project_id);
CREATE INDEX container_locks_expires ON container_locks (expires_at);
