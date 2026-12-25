-- This file was generated with the assistance of an AI coding tool.
-- The server's signature on a container revision's status (ADR 0039, F265 a): a manager has a shared or published
-- revision signed, once per state, with the key that signs the control plans' verifikat (kpl_signing_keys). The signed
-- text is kept exactly as signed (RFC 8785), so that anyone can verify it; it goes with its container.
CREATE TABLE revision_signatures (
    revision_id text NOT NULL REFERENCES document_revisions (id) ON DELETE CASCADE,
    state text NOT NULL CHECK (state IN ('shared', 'published')),
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    key_id text NOT NULL REFERENCES kpl_signing_keys (key_id),
    signed text NOT NULL,
    signature text NOT NULL,
    signed_at iso_utc NOT NULL,
    PRIMARY KEY (revision_id, state)
);
CREATE INDEX revision_signatures_document ON revision_signatures (document_id);
CREATE INDEX revision_signatures_project ON revision_signatures (project_id);
