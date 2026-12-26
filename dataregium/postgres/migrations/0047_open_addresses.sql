-- This file was generated with the assistance of an AI coding tool.
-- The fixed address of a type library or an IDS, which gives the version opened last (F331, ADR 0050). A version of an
-- uploaded library is opened as a document's is (ADR 0046), so open_files holds both, and the view opened_files reads
-- either, without what is in the trash. An address is made before anything is open, since it is written in the file, and
-- answers when a version is. every_version opens each later version of a document or a library as it is made, with the
-- title and the licence of the one opened last.
ALTER TABLE open_files ALTER COLUMN project_id DROP NOT NULL;
ALTER TABLE open_files ALTER COLUMN version_id DROP NOT NULL;
ALTER TABLE open_files ADD COLUMN IF NOT EXISTS library_id text;
ALTER TABLE open_files ADD COLUMN IF NOT EXISTS library_version integer;
ALTER TABLE open_files DROP CONSTRAINT IF EXISTS open_files_library;
ALTER TABLE open_files ADD CONSTRAINT open_files_library FOREIGN KEY (library_id, library_version)
    REFERENCES type_library_versions (library_id, version_index) ON DELETE CASCADE;
ALTER TABLE open_files DROP CONSTRAINT IF EXISTS open_files_one;
ALTER TABLE open_files ADD CONSTRAINT open_files_one CHECK (
    (version_id IS NOT NULL AND project_id IS NOT NULL AND library_id IS NULL AND library_version IS NULL)
    OR (version_id IS NULL AND project_id IS NULL AND library_id IS NOT NULL AND library_version IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS open_files_library_version ON open_files (library_id, library_version);

CREATE TABLE IF NOT EXISTS open_addresses (
    id text PRIMARY KEY,
    document_id text UNIQUE REFERENCES document_rows (document_id) ON DELETE CASCADE,
    library_id text UNIQUE REFERENCES type_libraries (id) ON DELETE CASCADE,
    every_version boolean NOT NULL DEFAULT false,
    made_at iso_utc NOT NULL,
    made_by text NOT NULL,
    CHECK ((document_id IS NULL) <> (library_id IS NULL))
);

CREATE OR REPLACE VIEW opened_files AS
SELECT o.id, o.title, o.licence, o.opened_at, o.opened_by, o.project_id, v.document_id, NULL::text AS library_id,
       v.version_index, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.commit
FROM open_files o
JOIN document_versions v ON v.id = o.version_id
JOIN documents d ON d.document_id = v.document_id
UNION ALL
SELECT o.id, o.title, o.licence, o.opened_at, o.opened_by, NULL, NULL, o.library_id,
       l.version_index, l.file_name, l.size_in_bytes, l.sha256, l.storage_key, NULL
FROM open_files o
JOIN type_library_versions l ON l.library_id = o.library_id AND l.version_index = o.library_version;
