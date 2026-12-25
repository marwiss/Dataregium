-- This file was generated with the assistance of an AI coding tool.
-- The geodata module's check of a comprehensive plan against Lantmäteriet's national specification Översiktsplan 1.0
-- (step 8, SA-314): a requirement may name it beside the other checks. It may run again over itself, as the last
-- migration does in the upgrade check's test.
ALTER TABLE information_requirements DROP CONSTRAINT IF EXISTS information_requirements_check_kind_check;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_check_kind_check CHECK (
    check_kind IN (
        'ifc_schema', 'step', 'gherkin', 'ids', 'geodata_readable', 'geodata_crs', 'geodata_layers', 'detaljplan_natspec',
        'oversiktsplan_natspec'
    )
);
