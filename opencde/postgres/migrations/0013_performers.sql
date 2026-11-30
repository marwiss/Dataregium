-- This file was generated with the assistance of an AI coding tool.
-- Control plans (F228 a, Dataspatium's B-102): the commenter, a member who reads the whole project and comments, as a
-- building committee does; and the performer, a contractor or an expert, who is no member at all. A performer reaches
-- the topics assigned to it in the BCF API alone, so every other area, which reads through memberships, gives it
-- nothing without a change of its own.
ALTER TABLE memberships DROP CONSTRAINT memberships_role_check;
ALTER TABLE memberships ADD CONSTRAINT memberships_role_check
    CHECK (role IN ('viewer', 'commenter', 'contributor', 'editor', 'manager'));

CREATE TABLE project_performers (
    user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    since iso_utc NOT NULL,
    PRIMARY KEY (user_id, project_id)
);
CREATE INDEX project_performers_project ON project_performers (project_id);
