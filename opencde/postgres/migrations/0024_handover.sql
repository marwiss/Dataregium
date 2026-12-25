-- This file was generated with the assistance of an AI coding tool.
-- A project's handover to operation (ADR 0035, K17, F250 a-F253 a; PLAN step 10 e). A manager closes the project:
-- the latest published revision of its containers goes to the project's asset, and the rest is kept read-only until
-- retain_until. A closed project makes every member a viewer where a role is read for a change (member_role); what a
-- member sees is unchanged, since the visibility functions read the membership's own role. A server administrator
-- may reopen it; the row stays with reopened_at set, and what was handed over stays handed over.
CREATE TABLE project_handovers (
    project_id text PRIMARY KEY REFERENCES projects (project_id) ON DELETE CASCADE,
    closed_at iso_utc NOT NULL,
    closed_by text NOT NULL,
    retain_until text NOT NULL CHECK (retain_until ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
    reason text,
    organisation_id text,
    asset_id text,
    model_id text,
    reopened_at iso_utc,
    reopened_by text,
    reopen_reason text
);
CREATE INDEX project_handovers_asset ON project_handovers (asset_id) WHERE asset_id IS NOT NULL;

-- What became of each container at the latest closing: handed over with its published revision, or kept as it stood.
CREATE TABLE handover_containers (
    project_id text NOT NULL REFERENCES project_handovers (project_id) ON DELETE CASCADE,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    handed_over boolean NOT NULL,
    at iso_utc NOT NULL,
    revision_id text,
    revision_number integer,
    code text,
    state text,
    version_index integer,
    PRIMARY KEY (project_id, document_id)
);
CREATE INDEX handover_containers_document ON handover_containers (document_id);

-- Whether the project is closed now.
CREATE FUNCTION project_closed(project text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT EXISTS (SELECT 1 FROM project_handovers h WHERE h.project_id = project AND h.reopened_at IS NULL)
$$;

-- The role a member acts with: a viewer's in a closed project (F250 a).
CREATE FUNCTION member_role(project text, given text) RETURNS text
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN project_closed(project) THEN 'viewer' ELSE given END
$$;

-- open, closed, or expired once retain_until has passed (F251 a: the server marks it and never deletes by itself).
CREATE FUNCTION handover_state(project text) RETURNS text
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN h.project_id IS NULL THEN 'open'
        WHEN h.retain_until < to_char(timezone('UTC', now()), 'YYYY-MM-DD') THEN 'expired'
        ELSE 'closed'
    END
    FROM (SELECT project AS id) x
    LEFT JOIN project_handovers h ON h.project_id = x.id AND h.reopened_at IS NULL
$$;
