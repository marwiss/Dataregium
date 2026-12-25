-- This file was generated with the assistance of an AI coding tool.
-- Information containers (ADR 0035, B-104, B-107, B-108; PLAN step 10 a): a document is a container. Its information
-- identifier is built from the fields of its project's template and can be corrected; document_id stays its identity.
-- Every new column takes NULL, so that a backup from before restores and a graph's documents move as they are; the
-- routes read NULL as the empty value (path NULL is the root).
ALTER TABLE documents ADD COLUMN information_id text;
ALTER TABLE documents ADD COLUMN fields jsonb;
ALTER TABLE documents ADD COLUMN description text;
ALTER TABLE documents ADD COLUMN container_type text;
ALTER TABLE documents ADD COLUMN classification text;
ALTER TABLE documents ADD COLUMN path text;
ALTER TABLE documents ADD COLUMN team_id text REFERENCES teams (id) ON DELETE SET NULL;
CREATE UNIQUE INDEX documents_information_id ON documents (project_id, information_id) WHERE information_id IS NOT NULL;
CREATE INDEX documents_path ON documents (project_id, path COLLATE "C");

-- A project's template for its containers (B-107): the identifier's fields and code lists, status codes, revision
-- rule, classification system and container types, as one document the routes validate. A project without a row has
-- the neutral template.
CREATE TABLE container_templates (
    project_id text PRIMARY KEY REFERENCES projects (project_id) ON DELETE CASCADE,
    body jsonb NOT NULL,
    etag text NOT NULL,
    updated_by text NOT NULL,
    updated_at iso_utc NOT NULL
);
