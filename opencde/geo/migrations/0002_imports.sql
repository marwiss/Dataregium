-- This file was generated with the assistance of an AI coding tool.
-- Which versions of geodata documents the module has read (F213 a, B-91): claimed while it reads one, done with how
-- many layers and objects it held, or failed with the reason, so that a file that cannot be read is not read again.
CREATE TABLE geo.imports (
    version_id text PRIMARY KEY REFERENCES public.document_versions (id) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES public.projects (project_id) ON DELETE CASCADE,
    state text NOT NULL CHECK (state IN ('running', 'done', 'failed')),
    layers integer NOT NULL DEFAULT 0,
    features integer NOT NULL DEFAULT 0,
    error text,
    started_at public.iso_utc NOT NULL,
    finished_at public.iso_utc
);
CREATE INDEX imports_project ON geo.imports (project_id);
