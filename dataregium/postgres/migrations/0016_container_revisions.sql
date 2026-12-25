-- This file was generated with the assistance of an AI coding tool.
-- The containers' revisions and journal (ADR 0035, B-105, F233 a, F234 a; PLAN step 10 b). A revision has a code, a
-- status and a state (wip, shared, published); its versions are commits. Archive is the journal and the revisions
-- that were replaced, never a state.
CREATE TABLE document_revisions (
    id text PRIMARY KEY,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    number integer NOT NULL CHECK (number >= 1),
    code text,
    status text,
    state text NOT NULL CHECK (state IN ('wip', 'shared', 'published')),
    created_at iso_utc NOT NULL,
    created_by text NOT NULL,
    changed_at iso_utc NOT NULL,
    changed_by text NOT NULL,
    UNIQUE (document_id, number)
);

-- A version names its revision. Deferred, so that a backup's rows go in table by table in one transaction.
ALTER TABLE document_versions ADD COLUMN revision_id text
    REFERENCES document_revisions (id) ON DELETE SET NULL DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX document_versions_revision ON document_versions (revision_id);

-- Who moved a revision and when (K7), for the project's members; the user name is kept as it was, as an author is.
-- seq orders a container's rows, since two can share a millisecond.
CREATE TABLE container_journal (
    id text PRIMARY KEY,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    seq integer NOT NULL,
    at iso_utc NOT NULL,
    username text NOT NULL,
    action text NOT NULL,
    from_state text,
    to_state text,
    revision_number integer,
    code text,
    status text,
    outcome text,
    reason text,
    version_index integer,
    commit text,
    tag text,
    UNIQUE (document_id, seq)
);

-- Every document there is becomes one revision holding its versions (F234 a): shared, or published where a version
-- was published, so that no member loses what it sees.
INSERT INTO document_revisions (id, document_id, number, code, status, state, created_at, created_by, changed_at,
                                changed_by)
SELECT gen_random_uuid()::text, d.document_id, 1,
       CASE WHEN published.held THEN 'C01' ELSE 'P01' END, NULL,
       CASE WHEN published.held THEN 'published' ELSE 'shared' END,
       d.created_at, 'migration', d.created_at, 'migration'
FROM documents d
CROSS JOIN LATERAL (
    SELECT EXISTS (
        SELECT 1 FROM document_versions v JOIN publications p ON p.version_id = v.id WHERE v.document_id = d.document_id
    ) AS held
) published
WHERE EXISTS (SELECT 1 FROM document_versions v WHERE v.document_id = d.document_id);

UPDATE document_versions v SET revision_id = r.id
FROM document_revisions r WHERE r.document_id = v.document_id;

INSERT INTO container_journal (id, document_id, seq, at, username, action, to_state, revision_number, code)
SELECT gen_random_uuid()::text, r.document_id, 1, r.created_at, 'migration', 'migrated', r.state, r.number, r.code
FROM document_revisions r;
