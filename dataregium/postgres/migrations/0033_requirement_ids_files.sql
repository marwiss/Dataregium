-- This file was generated with the assistance of an AI coding tool.
-- An organisation's IDS file on its OIR or AIR (SA-261): the requirement holds the file itself, as
-- {"name", "sha256", "size", "uploaded_at", "storage_key"}; the storage key is the server's own, under requirements/.
-- A project's requirements keep naming one of the project's IDS containers instead and leave this empty.
ALTER TABLE information_requirements ADD COLUMN ids_file jsonb;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_ids_file
    CHECK (ids_file IS NULL OR (check_kind = 'ids' AND project_id IS NULL));
-- An OIR or AIR may now check against IDS: the owner rule of 0020 without its "check_kind <> 'ids'".
ALTER TABLE information_requirements DROP CONSTRAINT information_requirements_owner;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_owner CHECK (
    CASE level
        WHEN 'PIR' THEN project_id IS NOT NULL AND team_id IS NULL AND organisation_id IS NULL AND asset_id IS NULL
        WHEN 'EIR' THEN project_id IS NOT NULL AND team_id IS NOT NULL AND organisation_id IS NULL AND asset_id IS NULL
        WHEN 'OIR' THEN project_id IS NULL AND team_id IS NULL AND organisation_id IS NOT NULL AND asset_id IS NULL
        WHEN 'AIR' THEN project_id IS NULL AND team_id IS NULL AND organisation_id IS NOT NULL AND asset_id IS NOT NULL
        ELSE false
    END
);
