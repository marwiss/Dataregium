-- This file was generated with the assistance of an AI coding tool.
-- Type libraries at every level (ADR 0038, F260, F261 a; PLAN 12). A library is an IFC file of types that a change
-- set's append_type, update_type and lift_type name by its id. Its level says who keeps it and which files reach it:
-- the server's (its administrator; every file), an organisation's (its managers; the files of the projects linked to
-- it), a project's (its managers; the project's files), a team's (its responsible; the team's files), a file's
-- (whoever may change that container; that file) and a user's (the user; the files that user changes, seen by the
-- user alone). A project's, a team's and a file's library is a container of the project (document_id), with its
-- versions, visibility and journal; the others are uploaded files, kept as type_library_versions. This migration
-- holds every level; the routes take them in turn.
CREATE TABLE type_libraries (
    id text PRIMARY KEY,
    level text NOT NULL CHECK (level IN ('server', 'organisation', 'project', 'team', 'file', 'user')),
    project_id text REFERENCES projects (project_id) ON DELETE CASCADE,
    organisation_id text REFERENCES organisations (id) ON DELETE CASCADE,
    team_id text REFERENCES teams (id) ON DELETE CASCADE,
    container_id text REFERENCES documents (document_id) ON DELETE CASCADE,
    user_id text REFERENCES users (id) ON DELETE CASCADE,
    document_id text REFERENCES documents (document_id) ON DELETE CASCADE,
    name text,
    added_by text NOT NULL,
    added_at iso_utc NOT NULL,
    CHECK (
        (level = 'server' AND project_id IS NULL AND organisation_id IS NULL AND user_id IS NULL AND document_id IS NULL
            AND name IS NOT NULL)
        OR (level = 'organisation' AND organisation_id IS NOT NULL AND project_id IS NULL AND document_id IS NULL
            AND name IS NOT NULL)
        OR (level = 'user' AND user_id IS NOT NULL AND project_id IS NULL AND document_id IS NULL AND name IS NOT NULL)
        OR (level = 'project' AND project_id IS NOT NULL AND document_id IS NOT NULL AND team_id IS NULL
            AND container_id IS NULL)
        OR (level = 'team' AND project_id IS NOT NULL AND document_id IS NOT NULL AND team_id IS NOT NULL
            AND container_id IS NULL)
        OR (level = 'file' AND project_id IS NOT NULL AND document_id IS NOT NULL AND container_id IS NOT NULL
            AND container_id <> document_id)
    )
);
CREATE UNIQUE INDEX type_libraries_container ON type_libraries (
    level, document_id, coalesce(team_id, ''), coalesce(container_id, '')
) WHERE document_id IS NOT NULL;
CREATE INDEX type_libraries_project ON type_libraries (project_id) WHERE project_id IS NOT NULL;
CREATE INDEX type_libraries_organisation ON type_libraries (organisation_id) WHERE organisation_id IS NOT NULL;
CREATE INDEX type_libraries_user ON type_libraries (user_id) WHERE user_id IS NOT NULL;

-- The versions of an uploaded library (the server's, an organisation's, a user's): a new upload is a new version, and
-- the ones before stay, since a model's types name the version they came from.
CREATE TABLE type_library_versions (
    library_id text NOT NULL REFERENCES type_libraries (id) ON DELETE CASCADE,
    version_index integer NOT NULL CHECK (version_index >= 1),
    file_name text NOT NULL,
    size_in_bytes bigint NOT NULL,
    sha256 text NOT NULL,
    storage_key text NOT NULL,
    uploaded_by text NOT NULL,
    uploaded_at iso_utc NOT NULL,
    PRIMARY KEY (library_id, version_index)
);

-- The types of a library's version, as the worker read them from its file, so that the list and the types are
-- answered without opening the file again. A version's file never changes, so a row is never stale. It is of a
-- container's version (document_id) or of an uploaded library's (library_id), and goes with it.
CREATE TABLE type_library_types (
    document_id text REFERENCES documents (document_id) ON DELETE CASCADE,
    library_id text REFERENCES type_libraries (id) ON DELETE CASCADE,
    version_index integer NOT NULL,
    types jsonb NOT NULL,
    read_at iso_utc NOT NULL,
    CHECK ((document_id IS NULL) <> (library_id IS NULL))
);
CREATE UNIQUE INDEX type_library_types_one ON type_library_types (
    coalesce(document_id, ''), coalesce(library_id, ''), version_index
);
