-- This file was generated with the assistance of an AI coding tool.
-- A STEP patch as a proposal (F282 a): a project whose topics take whole files as their snippet takes patches too,
-- as a new project does.
UPDATE projects
SET extensions = jsonb_set(extensions, '{snippet_type}', (extensions -> 'snippet_type') || '["DataregiumIfcPatch"]'::jsonb)
WHERE jsonb_typeof(extensions -> 'snippet_type') = 'array'
  AND extensions -> 'snippet_type' ? 'DataregiumIfcFile'
  AND NOT extensions -> 'snippet_type' ? 'DataregiumIfcPatch';
