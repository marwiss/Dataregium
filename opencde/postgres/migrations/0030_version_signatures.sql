-- This file was generated with the assistance of an AI coding tool.
-- An IFC version's signature (F266 d, F268 a): when a version holds a control plan whose topic has the label
-- "Kontrollplan", the server signs it as a JWS kept in a BCF document the topic references. One row per version and
-- plan topic; previous names the SHA-256 of the document's last signed version's JWS, so the chain can be followed.
CREATE TABLE version_signatures (
    version_id text NOT NULL REFERENCES document_versions (id) ON DELETE CASCADE,
    topic_guid text NOT NULL REFERENCES topics (guid) ON DELETE CASCADE,
    project_id text NOT NULL REFERENCES projects (project_id) ON DELETE CASCADE,
    document_id text NOT NULL REFERENCES documents (document_id) ON DELETE CASCADE,
    version_index integer NOT NULL,
    key_id text NOT NULL REFERENCES kpl_signing_keys (key_id),
    jws_sha256 text NOT NULL,
    bcf_document_guid text NOT NULL,
    signed_at iso_utc NOT NULL,
    PRIMARY KEY (version_id, topic_guid)
);
CREATE INDEX version_signatures_document ON version_signatures (document_id, topic_guid, version_index);
CREATE INDEX version_signatures_project ON version_signatures (project_id);
