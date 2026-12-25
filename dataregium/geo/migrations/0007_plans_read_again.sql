-- This file was generated with the assistance of an AI coding tool.
-- Two kinds of GeoJSON files are read again (SA-314): those the confined reader could not read because it opened the
-- list of a national specification's requirements too late, and the comprehensive plans it took for one layer without
-- geometries. A version without a row here is read on the next round.
DELETE FROM geo.layers l
WHERE EXISTS (SELECT 1 FROM public.document_versions v WHERE v.id = l.version_id AND lower(v.file_name) LIKE '%.geojson')
  AND l.fields @> '[{"name": "feature:typ"}, {"name": "innehallstyp"}]'
  AND NOT l.fields @> '[{"name": "innehallsgrupp"}]';
DELETE FROM geo.imports i
USING public.document_versions v
WHERE v.id = i.version_id AND lower(v.file_name) LIKE '%.geojson'
  AND ((i.state = 'failed' AND i.error = 'the file could not be read')
       OR (i.state = 'done' AND i.layers = 1 AND NOT EXISTS (SELECT 1 FROM geo.layers l WHERE l.version_id = v.id)));
