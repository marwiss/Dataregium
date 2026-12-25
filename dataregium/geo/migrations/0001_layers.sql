-- This file was generated with the assistance of an AI coding tool.
-- The geodata module's layers (F211 a, F212 a, F214 a, ADR 0033): its tables in the schema geo, apart from the
-- server's own, so that a server without the module never gets them and removing it is one schema. PostGIS is where
-- the database has it: the postgis image makes it in the database's own schema, and a database without it gets it
-- there; its own table, spatial_ref_sys, belongs to the extension, which the server's backup leaves to it.

CREATE EXTENSION IF NOT EXISTS postgis;

-- A layer of a version of a geodata document: a GeoPackage's content table, or a GeoJSON file's one layer. Its name
-- and its fields come from the file and are data, never an identifier in SQL.
CREATE TABLE geo.layers (
    id text PRIMARY KEY,
    project_id text NOT NULL REFERENCES public.projects (project_id) ON DELETE CASCADE,
    version_id text NOT NULL REFERENCES public.document_versions (id) ON DELETE CASCADE,
    document_id text NOT NULL,
    version_index integer NOT NULL,
    name text NOT NULL,
    title text,
    srid integer NOT NULL,
    geometry_type text,
    fields jsonb NOT NULL DEFAULT '[]',
    bbox double precision[],
    feature_count integer NOT NULL DEFAULT 0,
    created_at public.iso_utc NOT NULL,
    UNIQUE (version_id, name)
);
CREATE INDEX layers_project ON geo.layers (project_id);
CREATE INDEX layers_document ON geo.layers (document_id, version_index);

-- A layer's objects, its geometry in EPSG:4326 for the API's CRS84, its properties as they came.
CREATE TABLE geo.features (
    layer_id text NOT NULL REFERENCES geo.layers (id) ON DELETE CASCADE,
    fid bigint NOT NULL,
    properties jsonb NOT NULL DEFAULT '{}',
    geom geometry(Geometry, 4326),
    PRIMARY KEY (layer_id, fid)
);
CREATE INDEX features_geom ON geo.features USING gist (geom);
