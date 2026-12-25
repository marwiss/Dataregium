-- This file was generated with the assistance of an AI coding tool.
-- The authority's decision on a container revision (F277 a, SA-285): a building committee grants or refuses a permit,
-- or asks for a supplement, on the revision that was submitted. A manager records it once; the server signs it as it
-- signs a revision's status (ADR 0039), and the signed text is kept exactly as signed. It goes with its container.
CREATE TABLE revision_decisions (
    revision_id text PRIMARY KEY REFERENCES document_revisions (id) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    case_number text NOT NULL CHECK (length(case_number) BETWEEN 1 AND 100),
    outcome text NOT NULL CHECK (outcome IN ('granted', 'refused', 'supplement_requested')),
    decided_on text NOT NULL CHECK (decided_on ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
    authority text NOT NULL CHECK (length(authority) BETWEEN 1 AND 200),
    note text CHECK (length(note) <= 4000),
    decided_by text NOT NULL,
    recorded_at iso_utc NOT NULL,
    key_id text NOT NULL REFERENCES kpl_signing_keys (key_id),
    signed text NOT NULL,
    signature text NOT NULL
);
CREATE INDEX revision_decisions_document ON revision_decisions (document_id);
CREATE INDEX revision_decisions_project ON revision_decisions (project_id);
