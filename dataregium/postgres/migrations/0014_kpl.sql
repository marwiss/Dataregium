-- This file was generated with the assistance of an AI coding tool.
-- Control plans (F229 a, F230 a, Dataspatium's B-102): the fields of a control point that BCF has no place for, the
-- server's signing keys, and the signed verifikat, which the server keeps as it signed it.

-- The template a project was made from ("kontrollplan-pbl"), which set its BCF lists; null for most projects.
ALTER TABLE projects ADD COLUMN template text;

-- The committee's decision a published version carries (KPL-6): its case number and date, both optional.
ALTER TABLE publications ADD COLUMN decision_case text;
ALTER TABLE publications ADD COLUMN decision_date text;

-- One set of properties per topic, replaced whole; the ETag guards a write against a stale read.
CREATE TABLE kpl_properties (
    topic_guid text PRIMARY KEY REFERENCES topics (guid) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    properties jsonb NOT NULL,
    etag text NOT NULL,
    updated_by text NOT NULL,
    updated_at iso_utc NOT NULL
);
CREATE INDEX kpl_properties_project ON kpl_properties (project_id);

-- The public halves of the keys the server signs with. A key is never deleted, so that a signature made with it can
-- still be verified after the key is replaced; the private half is a file of its own, never in the database.
CREATE TABLE kpl_signing_keys (
    key_id text PRIMARY KEY,
    algorithm text NOT NULL CHECK (algorithm = 'Ed25519'),
    public_key text NOT NULL,
    created_at iso_utc NOT NULL,
    retired_at iso_utc
);

-- A signature is added once and never changed: the signed text exactly as signed (RFC 8785), so that anyone can verify
-- it. It names its comment rather than refer to it, so that a project's deletion takes it with the project alone.
CREATE TABLE kpl_signatures (
    comment_guid text PRIMARY KEY,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    topic_guid text NOT NULL,
    key_id text NOT NULL REFERENCES kpl_signing_keys (key_id),
    signed text NOT NULL,
    signature text NOT NULL,
    signed_at iso_utc NOT NULL
);
CREATE INDEX kpl_signatures_topic ON kpl_signatures (project_id, topic_guid);
