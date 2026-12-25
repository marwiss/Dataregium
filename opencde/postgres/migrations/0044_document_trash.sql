-- This file was generated with the assistance of an AI coding tool.
-- The trash for documents that ended up in the wrong place (F312 a, ADR 0045). The rows stay in document_rows with
-- when, by whom and why; documents becomes the view of those that are not in the trash, so that every statement that
-- reads or writes a document passes by what is there without knowing of it. What belongs to the whole project (its
-- files, its deletion, the backup) reads document_rows. A column added later is added to document_rows, and the view
-- made anew. It may run again over itself, as the last migration does in the upgrade check's test.
DO $$
BEGIN
    IF to_regclass('document_rows') IS NULL THEN
        ALTER TABLE documents RENAME TO document_rows;
    END IF;
END
$$;
ALTER TABLE document_rows ADD COLUMN IF NOT EXISTS trashed_at iso_utc;
ALTER TABLE document_rows ADD COLUMN IF NOT EXISTS trashed_by text;
ALTER TABLE document_rows ADD COLUMN IF NOT EXISTS trash_reason text;
CREATE OR REPLACE VIEW documents AS SELECT * FROM document_rows WHERE trashed_at IS NULL;
CREATE INDEX IF NOT EXISTS document_rows_trash ON document_rows (project_id) WHERE trashed_at IS NOT NULL;

-- A document in the trash does not hold its information identifier: another may take it, and putting it back is then
-- refused.
DROP INDEX IF EXISTS documents_information_id;
CREATE UNIQUE INDEX documents_information_id ON document_rows (project_id, information_id)
    WHERE information_id IS NOT NULL AND trashed_at IS NULL;

-- The latest version of each document, made on the table before it was renamed.
CREATE OR REPLACE VIEW document_heads (project_id, document_id, version_index, storage_key) AS
    SELECT DISTINCT ON (v.document_id) d.project_id, v.document_id, v.version_index, v.storage_key
    FROM document_versions v JOIN documents d ON d.document_id = v.document_id
    ORDER BY v.document_id, v.version_index DESC;
