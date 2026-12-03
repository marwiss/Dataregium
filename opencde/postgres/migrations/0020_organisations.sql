-- This file was generated with the assistance of an AI coding tool.
-- Organisations and assets (ADR 0035, F243, F244; PLAN step 10 d3; K15): records at server level that the server's
-- administrator keeps. An asset is one organisation's; users and teams are members of one or more organisations; a
-- project names its organisation and, if it has one, its asset. An organisation's managers keep its requirements
-- (OIR) and its assets' (AIR), which reach the containers of its projects as the project's own do. The references
-- from projects and requirements are deferred, so that a backup's rows go in table by table in one transaction.
CREATE TABLE organisations (
    id text PRIMARY KEY,
    name text NOT NULL UNIQUE,
    description text,
    created_at iso_utc NOT NULL,
    created_by text NOT NULL,
    updated_at iso_utc NOT NULL,
    updated_by text NOT NULL
);

CREATE TABLE organisation_members (
    organisation_id text NOT NULL REFERENCES organisations (id) ON DELETE CASCADE,
    user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('member', 'manager')),
    since iso_utc NOT NULL,
    PRIMARY KEY (organisation_id, user_id)
);
CREATE INDEX organisation_members_user ON organisation_members (user_id);

CREATE TABLE organisation_teams (
    organisation_id text NOT NULL REFERENCES organisations (id) ON DELETE CASCADE,
    team_id text NOT NULL REFERENCES teams (id) ON DELETE CASCADE,
    since iso_utc NOT NULL,
    PRIMARY KEY (organisation_id, team_id)
);
CREATE INDEX organisation_teams_team ON organisation_teams (team_id);

CREATE TABLE assets (
    id text PRIMARY KEY,
    organisation_id text NOT NULL REFERENCES organisations (id) ON DELETE CASCADE,
    name text NOT NULL,
    description text,
    created_at iso_utc NOT NULL,
    created_by text NOT NULL,
    updated_at iso_utc NOT NULL,
    updated_by text NOT NULL,
    UNIQUE (organisation_id, name),
    UNIQUE (id, organisation_id)
);

ALTER TABLE projects ADD COLUMN organisation_id text
    REFERENCES organisations (id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE projects ADD COLUMN asset_id text;
ALTER TABLE projects ADD CONSTRAINT projects_asset_of_organisation FOREIGN KEY (asset_id, organisation_id)
    REFERENCES assets (id, organisation_id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE projects ADD CONSTRAINT projects_asset_with_organisation CHECK (asset_id IS NULL OR organisation_id IS NOT NULL);
CREATE INDEX projects_organisation ON projects (organisation_id);

-- OIR and AIR are the organisation's: no project, no team, and no IDS check until an organisation holds IDS files.
ALTER TABLE information_requirements DROP CONSTRAINT information_requirements_level_check;
ALTER TABLE information_requirements DROP CONSTRAINT information_requirements_check;
ALTER TABLE information_requirements ALTER COLUMN project_id DROP NOT NULL;
ALTER TABLE information_requirements ADD COLUMN organisation_id text
    REFERENCES organisations (id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE information_requirements ADD COLUMN asset_id text;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_asset FOREIGN KEY (asset_id, organisation_id)
    REFERENCES assets (id, organisation_id) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_owner CHECK (
    CASE level
        WHEN 'PIR' THEN project_id IS NOT NULL AND team_id IS NULL AND organisation_id IS NULL AND asset_id IS NULL
        WHEN 'EIR' THEN project_id IS NOT NULL AND team_id IS NOT NULL AND organisation_id IS NULL AND asset_id IS NULL
        WHEN 'OIR' THEN project_id IS NULL AND team_id IS NULL AND organisation_id IS NOT NULL AND asset_id IS NULL
                         AND check_kind <> 'ids'
        WHEN 'AIR' THEN project_id IS NULL AND team_id IS NULL AND organisation_id IS NOT NULL AND asset_id IS NOT NULL
                         AND check_kind <> 'ids'
        ELSE false
    END
);
CREATE UNIQUE INDEX information_requirements_organisation_code ON information_requirements (organisation_id, code)
    WHERE project_id IS NULL;
