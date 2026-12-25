-- This file was generated with the assistance of an AI coding tool.
-- The uploads that came in through the module's own way in (F219 e, SA-189) under an Idempotency-Key: the same key
-- and the same bytes within a day give the first answer again rather than a second file. The rows expire and the
-- module's round deletes them; a project's deletion and its version's take them too.
CREATE TABLE geo.uploads (
    project_id text NOT NULL REFERENCES public.projects (project_id) ON DELETE CASCADE,
    user_id text NOT NULL,
    key text NOT NULL,
    target text NOT NULL,
    sha256 text NOT NULL,
    version_id text NOT NULL REFERENCES public.document_versions (id) ON DELETE CASCADE,
    expires_at public.iso_utc NOT NULL,
    PRIMARY KEY (project_id, user_id, key)
);
CREATE INDEX uploads_expires_at ON geo.uploads (expires_at);
