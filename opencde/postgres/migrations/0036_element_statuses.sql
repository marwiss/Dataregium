-- This file was generated with the assistance of an AI coding tool.
-- The status of each element of the building on site (F278 a, SA-285): a journal per information model of what a
-- performer or a role above records, an element by its GlobalId, a status of the template's element_status_codes,
-- when and why. Entries are only added; client_id makes a retry add nothing. seq numbers them per model, from 1, and
-- is the cursor. It may run again over itself, as the last migration does in the upgrade check's test.
CREATE TABLE IF NOT EXISTS element_statuses (
    id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    model_id text NOT NULL REFERENCES information_models (id) ON DELETE CASCADE,
    seq bigint NOT NULL CHECK (seq >= 1),
    global_id text NOT NULL CHECK (global_id ~ '^[0-9A-Za-z_$]{22}$'),
    status text NOT NULL CHECK (length(status) BETWEEN 1 AND 40),
    at iso_utc NOT NULL,
    recorded_at iso_utc NOT NULL,
    user_id text NOT NULL,
    username text NOT NULL,
    team_id text REFERENCES teams (id) ON DELETE SET NULL,
    client_id text NOT NULL CHECK (length(client_id) = 36),
    note text CHECK (length(note) <= 4000),
    UNIQUE (model_id, seq),
    UNIQUE (model_id, username, client_id)
);
CREATE INDEX IF NOT EXISTS element_statuses_project ON element_statuses (project_id);
