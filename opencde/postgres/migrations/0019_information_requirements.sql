-- This file was generated with the assistance of an AI coding tool.
-- Information requirements (ADR 0035, F241, F242 c, F244; PLAN step 10 d2; K15): a requirement is there only where
-- its owner is, the project's (PIR) or an appointment's, a team's (EIR); OIR and AIR follow with the organisations.
-- Each has a check, which says the file types it is for. A requirement reaches the containers in its scope; while a
-- revision is in wip the team adds one or takes one out with a reason, and when it is shared the set is frozen on it,
-- with each requirement as it was and its result then.
CREATE TABLE information_requirements (
    id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    level text NOT NULL CHECK (level IN ('PIR', 'EIR')),
    team_id text REFERENCES teams (id) ON DELETE CASCADE,
    code text NOT NULL,
    title text NOT NULL,
    description text,
    check_kind text NOT NULL CHECK (check_kind IN ('ifc_schema', 'step', 'gherkin', 'ids')),
    ids_document_id text REFERENCES documents (document_id) ON DELETE SET NULL,
    container_types jsonb NOT NULL DEFAULT '[]',
    classifications jsonb NOT NULL DEFAULT '[]',
    retired_at iso_utc,
    created_at iso_utc NOT NULL,
    created_by text NOT NULL,
    updated_at iso_utc NOT NULL,
    updated_by text NOT NULL,
    UNIQUE (project_id, code),
    CHECK ((level = 'EIR') = (team_id IS NOT NULL))
);

-- A revision's own choices while in wip (added, or taken out with a reason), and its whole set once frozen, with the
-- requirement as it was (level, code, title, check) and its result on the revision's latest version. A revision is
-- frozen when requirements_frozen_at is set, also when it had no requirements.
CREATE TABLE revision_requirements (
    revision_id text NOT NULL REFERENCES document_revisions (id) ON DELETE CASCADE,
    requirement_id text NOT NULL REFERENCES information_requirements (id) ON DELETE CASCADE,
    source text NOT NULL CHECK (source IN ('scope', 'added')),
    applies boolean NOT NULL,
    reason text,
    level text,
    code text,
    title text,
    check_kind text,
    ids_document_id text,
    status text CHECK (status IN ('passed', 'failed', 'not_checked', 'not_applicable')),
    detail text,
    checked_at iso_utc,
    version_index integer,
    PRIMARY KEY (revision_id, requirement_id)
);
CREATE INDEX revision_requirements_requirement ON revision_requirements (requirement_id);

ALTER TABLE document_revisions ADD COLUMN requirements_frozen_at iso_utc;

-- The container's journal names the requirement a choice was about.
ALTER TABLE container_journal ADD COLUMN requirement_id text;
