-- This file was generated with the assistance of an AI coding tool.
-- Information models as sets of containers (ADR 0035, F240 a, F242 c; PLAN step 10 d1; K16): a model is the
-- project's, with a name, a description and a responsible team, and any container of the project can be in several
-- (federation). Membership is the container's, not its revision's, so it changes without a new revision; every change
-- is a row in the model's journal.
CREATE TABLE information_models (
    id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    name text NOT NULL,
    description text,
    team_id text REFERENCES teams (id) ON DELETE SET NULL,
    created_at iso_utc NOT NULL,
    created_by text NOT NULL,
    updated_at iso_utc NOT NULL,
    updated_by text NOT NULL,
    UNIQUE (project_id, name)
);

CREATE TABLE information_model_members (
    model_id text NOT NULL REFERENCES information_models (id) ON DELETE CASCADE,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    added_at iso_utc NOT NULL,
    added_by text NOT NULL,
    PRIMARY KEY (model_id, document_id)
);
CREATE INDEX information_model_members_document ON information_model_members (document_id);

-- seq orders a model's rows, since two can share a millisecond; the user name is kept as it was.
CREATE TABLE information_model_journal (
    id text PRIMARY KEY,
    model_id text NOT NULL REFERENCES information_models (id) ON DELETE CASCADE,
    seq integer NOT NULL,
    at iso_utc NOT NULL,
    username text NOT NULL,
    action text NOT NULL CHECK (action IN ('created', 'changed', 'added', 'removed')),
    document_id text,
    UNIQUE (model_id, seq)
);
