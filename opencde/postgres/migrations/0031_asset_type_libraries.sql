-- This file was generated with the assistance of an AI coding tool.
-- Type libraries at an asset's level (ADR 0038, F261 a; PLAN 12): an uploaded library of one of an organisation's
-- assets, kept by the organisation's managers and reached from the files of the projects linked to that asset. An
-- organisation's library names no asset; an asset's names both, so that it goes with either.
ALTER TABLE type_libraries ADD COLUMN asset_id text;
ALTER TABLE type_libraries ADD CONSTRAINT type_libraries_asset FOREIGN KEY (asset_id, organisation_id)
    REFERENCES assets (id, organisation_id) ON DELETE CASCADE;
ALTER TABLE type_libraries DROP CONSTRAINT type_libraries_level_check;
ALTER TABLE type_libraries ADD CONSTRAINT type_libraries_level_check
    CHECK (level IN ('server', 'organisation', 'asset', 'project', 'team', 'file', 'user'));
ALTER TABLE type_libraries DROP CONSTRAINT type_libraries_check;
ALTER TABLE type_libraries ADD CONSTRAINT type_libraries_check CHECK (
    (level = 'server' AND project_id IS NULL AND organisation_id IS NULL AND user_id IS NULL AND document_id IS NULL
        AND asset_id IS NULL AND name IS NOT NULL)
    OR (level = 'organisation' AND organisation_id IS NOT NULL AND asset_id IS NULL AND project_id IS NULL
        AND document_id IS NULL AND name IS NOT NULL)
    OR (level = 'asset' AND organisation_id IS NOT NULL AND asset_id IS NOT NULL AND project_id IS NULL
        AND user_id IS NULL AND document_id IS NULL AND name IS NOT NULL)
    OR (level = 'user' AND user_id IS NOT NULL AND asset_id IS NULL AND project_id IS NULL AND document_id IS NULL
        AND name IS NOT NULL)
    OR (level = 'project' AND project_id IS NOT NULL AND document_id IS NOT NULL AND team_id IS NULL
        AND container_id IS NULL AND asset_id IS NULL)
    OR (level = 'team' AND project_id IS NOT NULL AND document_id IS NOT NULL AND team_id IS NOT NULL
        AND container_id IS NULL AND asset_id IS NULL)
    OR (level = 'file' AND project_id IS NOT NULL AND document_id IS NOT NULL AND container_id IS NOT NULL
        AND container_id <> document_id AND asset_id IS NULL)
);
CREATE INDEX type_libraries_asset_id ON type_libraries (asset_id) WHERE asset_id IS NOT NULL;
