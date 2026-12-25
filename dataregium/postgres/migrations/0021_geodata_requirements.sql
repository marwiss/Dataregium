-- This file was generated with the assistance of an AI coding tool.
-- Checks of geodata for information requirements (ADR 0035, F241, F245 a; PLAN step 10 d4): the geodata module's
-- three, that the file can be read, that its layers are in the coordinate system the requirement names, and that it
-- has the layers and fields the requirement lists. A check's options are kept with the requirement and frozen with a
-- shared revision's copy; null where a check has none, as in a backup from before them.
ALTER TABLE information_requirements DROP CONSTRAINT information_requirements_check_kind_check;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_check_kind_check CHECK (
    check_kind IN ('ifc_schema', 'step', 'gherkin', 'ids', 'geodata_readable', 'geodata_crs', 'geodata_layers')
);
ALTER TABLE information_requirements ADD COLUMN check_options jsonb;
ALTER TABLE revision_requirements ADD COLUMN check_options jsonb;
