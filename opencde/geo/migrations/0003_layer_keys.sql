-- This file was generated with the assistance of an AI coding tool.
-- The column that numbers a layer's objects in its file (SA-141): its declared integer primary key, whose values the
-- objects keep from version to version as long as the tool that writes the file keeps them, or SQLite's rowid, a row
-- number, which is null for a layer read before this.
ALTER TABLE geo.layers ADD COLUMN fid_key text;
