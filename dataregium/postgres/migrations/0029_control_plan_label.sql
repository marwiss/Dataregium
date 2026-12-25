-- This file was generated with the assistance of an AI coding tool.
-- The control plan's label (F266 d): the server signs every comment on a topic labelled "Kontrollplan", and the
-- template kontrollplan-pbl now has the label first. A project made from the template before gets it too.
UPDATE projects
SET extensions = jsonb_set(
    extensions, '{topic_label}', '["Kontrollplan"]'::jsonb || COALESCE(extensions -> 'topic_label', '[]'::jsonb)
)
WHERE template = 'kontrollplan-pbl'
  AND NOT (COALESCE(extensions -> 'topic_label', '[]'::jsonb) ? 'Kontrollplan');
