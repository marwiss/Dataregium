-- This file was generated with the assistance of an AI coding tool.
-- The geodata module's check of a detailed plan against Lantmäteriet's national specification Detaljplan 4.1
-- (step 10 d5, F245 b): a requirement may name it beside the other checks.
ALTER TABLE information_requirements DROP CONSTRAINT information_requirements_check_kind_check;
ALTER TABLE information_requirements ADD CONSTRAINT information_requirements_check_kind_check CHECK (
    check_kind IN (
        'ifc_schema', 'step', 'gherkin', 'ids', 'geodata_readable', 'geodata_crs', 'geodata_layers', 'detaljplan_natspec'
    )
);
