-- This file was generated with the assistance of an AI coding tool.
-- What a detailed plan breaks of Lantmäteriet's national specification (step 10 d5, F245 b): the findings of its
-- attributes and geometries, each a requirement's id, its level and the object, read by the check detaljplan_natspec;
-- null for a file that is no detailed plan.
ALTER TABLE geo.imports ADD COLUMN natspec jsonb;
