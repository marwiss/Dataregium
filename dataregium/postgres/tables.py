# This file was generated with the assistance of an AI coding tool.
"""The store's tables as a whole (ADR 0029): each table's rows out as JSON documents and back in, for the backup;
whether the tables are empty and emptying them, for the restore and the seed.

``TABLES`` names every table the migrations make, parents before children, with the migration that makes it: rows
put back in this order meet their foreign keys (a document's versions in the order of their index, so that one comes
after the version it derives from), and a backup taken at an earlier migration puts back the tables that migration
had. A table's rows go out as ``to_jsonb`` gives them, by column name, a page at a time in the order of their key,
from one snapshot of the database, and come back through ``jsonb_populate_recordset``, so that a table holds again
what it held, whichever columns it has. A unit test checks that ``TABLES`` and ``WIPE`` name every table of the
migrations; a table they do not know is refused, never left out. The ledger of the migrations is not among them: a
restore makes its own by migrating, up to the backup's migration before the rows go in and the rest after.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from dataregium.postgres.database import Postgres, Tx
from dataregium.postgres.schema import applied, migrate, migrate_in, migrations

PAGE = 1000
MAX_BATCH_BYTES = 16 * 1024 * 1024
#: The migrations' own ledger, which is not a table of the server's data.
LEDGER = "schema_migrations"


@dataclass(frozen=True)
class Table:
    name: str
    since: int  # the migration that makes it
    out: str  # its rows as JSON documents (``data``), a page at a time: $1 skipped, $2 at most
    put: str  # rows given as one JSON array of documents by column name


USERS_OUT = "SELECT to_jsonb(t) AS data FROM users t ORDER BY t.id OFFSET $1 LIMIT $2"
USERS_IN = "INSERT INTO users SELECT * FROM jsonb_populate_recordset(NULL::users, $1::jsonb)"
PROJECTS_OUT = "SELECT to_jsonb(t) AS data FROM projects t ORDER BY t.project_id OFFSET $1 LIMIT $2"
PROJECTS_IN = "INSERT INTO projects SELECT * FROM jsonb_populate_recordset(NULL::projects, $1::jsonb)"
MEMBERSHIPS_OUT = "SELECT to_jsonb(t) AS data FROM memberships t ORDER BY t.user_id, t.project_id OFFSET $1 LIMIT $2"
MEMBERSHIPS_IN = "INSERT INTO memberships SELECT * FROM jsonb_populate_recordset(NULL::memberships, $1::jsonb)"
TEAMS_OUT = "SELECT to_jsonb(t) AS data FROM teams t ORDER BY t.id OFFSET $1 LIMIT $2"
TEAMS_IN = "INSERT INTO teams SELECT * FROM jsonb_populate_recordset(NULL::teams, $1::jsonb)"
TEAM_MEMBERS_OUT = "SELECT to_jsonb(t) AS data FROM team_members t ORDER BY t.team_id, t.user_id OFFSET $1 LIMIT $2"
TEAM_MEMBERS_IN = "INSERT INTO team_members SELECT * FROM jsonb_populate_recordset(NULL::team_members, $1::jsonb)"
WEB_SESSIONS_OUT = "SELECT to_jsonb(t) AS data FROM web_sessions t ORDER BY t.id OFFSET $1 LIMIT $2"
WEB_SESSIONS_IN = "INSERT INTO web_sessions SELECT * FROM jsonb_populate_recordset(NULL::web_sessions, $1::jsonb)"
OAUTH_CLIENTS_OUT = "SELECT to_jsonb(t) AS data FROM oauth_clients t ORDER BY t.client_id OFFSET $1 LIMIT $2"
OAUTH_CLIENTS_IN = """
INSERT INTO oauth_clients SELECT * FROM jsonb_populate_recordset(NULL::oauth_clients, $1::jsonb)
"""
AUTHORIZATION_CODES_OUT = """
SELECT to_jsonb(t) AS data FROM authorization_codes t ORDER BY t.code_hash OFFSET $1 LIMIT $2
"""
AUTHORIZATION_CODES_IN = """
INSERT INTO authorization_codes SELECT * FROM jsonb_populate_recordset(NULL::authorization_codes, $1::jsonb)
"""
ACCESS_TOKENS_OUT = "SELECT to_jsonb(t) AS data FROM access_tokens t ORDER BY t.token_hash OFFSET $1 LIMIT $2"
ACCESS_TOKENS_IN = """
INSERT INTO access_tokens SELECT * FROM jsonb_populate_recordset(NULL::access_tokens, $1::jsonb)
"""
REFRESH_TOKENS_OUT = "SELECT to_jsonb(t) AS data FROM refresh_tokens t ORDER BY t.token_hash OFFSET $1 LIMIT $2"
REFRESH_TOKENS_IN = """
INSERT INTO refresh_tokens SELECT * FROM jsonb_populate_recordset(NULL::refresh_tokens, $1::jsonb)
"""
DOCUMENTS_OUT = "SELECT to_jsonb(t) AS data FROM documents t ORDER BY t.document_id OFFSET $1 LIMIT $2"
#: With what is in the trash: since migration 0044 ``documents`` is a view without it, over the table document_rows.
DOCUMENT_ROWS = "document_rows"
DOCUMENT_ROWS_OUT = "SELECT to_jsonb(t) AS data FROM document_rows t ORDER BY t.document_id OFFSET $1 LIMIT $2"
DOCUMENTS_IN = "INSERT INTO documents SELECT * FROM jsonb_populate_recordset(NULL::documents, $1::jsonb)"
DOCUMENT_VERSIONS_OUT = """
SELECT to_jsonb(t) AS data FROM document_versions t ORDER BY t.document_id, t.version_index OFFSET $1 LIMIT $2
"""
DOCUMENT_VERSIONS_IN = """
INSERT INTO document_versions SELECT * FROM jsonb_populate_recordset(NULL::document_versions, $1::jsonb)
"""
PUBLICATIONS_OUT = "SELECT to_jsonb(t) AS data FROM publications t ORDER BY t.id OFFSET $1 LIMIT $2"
PUBLICATIONS_IN = "INSERT INTO publications SELECT * FROM jsonb_populate_recordset(NULL::publications, $1::jsonb)"
UPLOAD_SESSIONS_OUT = "SELECT to_jsonb(t) AS data FROM upload_sessions t ORDER BY t.id OFFSET $1 LIMIT $2"
UPLOAD_SESSIONS_IN = """
INSERT INTO upload_sessions SELECT * FROM jsonb_populate_recordset(NULL::upload_sessions, $1::jsonb)
"""
UPLOAD_PARTS_OUT = "SELECT to_jsonb(t) AS data FROM upload_parts t ORDER BY t.id OFFSET $1 LIMIT $2"
UPLOAD_PARTS_IN = "INSERT INTO upload_parts SELECT * FROM jsonb_populate_recordset(NULL::upload_parts, $1::jsonb)"
SELECTION_SESSIONS_OUT = "SELECT to_jsonb(t) AS data FROM selection_sessions t ORDER BY t.id OFFSET $1 LIMIT $2"
SELECTION_SESSIONS_IN = """
INSERT INTO selection_sessions SELECT * FROM jsonb_populate_recordset(NULL::selection_sessions, $1::jsonb)
"""
TOPICS_OUT = "SELECT to_jsonb(t) AS data FROM topics t ORDER BY t.guid OFFSET $1 LIMIT $2"
TOPICS_IN = "INSERT INTO topics SELECT * FROM jsonb_populate_recordset(NULL::topics, $1::jsonb)"
RELATED_TOPICS_OUT = """
SELECT to_jsonb(t) AS data FROM related_topics t ORDER BY t.topic_guid, t.related_guid OFFSET $1 LIMIT $2
"""
RELATED_TOPICS_IN = """
INSERT INTO related_topics SELECT * FROM jsonb_populate_recordset(NULL::related_topics, $1::jsonb)
"""
HEADER_FILES_OUT = "SELECT to_jsonb(t) AS data FROM header_files t ORDER BY t.id OFFSET $1 LIMIT $2"
HEADER_FILES_IN = "INSERT INTO header_files SELECT * FROM jsonb_populate_recordset(NULL::header_files, $1::jsonb)"
DOCUMENT_REFERENCES_OUT = "SELECT to_jsonb(t) AS data FROM document_references t ORDER BY t.guid OFFSET $1 LIMIT $2"
DOCUMENT_REFERENCES_IN = """
INSERT INTO document_references SELECT * FROM jsonb_populate_recordset(NULL::document_references, $1::jsonb)
"""
COMMENTS_OUT = "SELECT to_jsonb(t) AS data FROM comments t ORDER BY t.guid OFFSET $1 LIMIT $2"
COMMENTS_IN = "INSERT INTO comments SELECT * FROM jsonb_populate_recordset(NULL::comments, $1::jsonb)"
VIEWPOINTS_OUT = "SELECT to_jsonb(t) AS data FROM viewpoints t ORDER BY t.guid OFFSET $1 LIMIT $2"
VIEWPOINTS_IN = "INSERT INTO viewpoints SELECT * FROM jsonb_populate_recordset(NULL::viewpoints, $1::jsonb)"
COMPONENTS_OUT = "SELECT to_jsonb(t) AS data FROM components t ORDER BY t.id OFFSET $1 LIMIT $2"
COMPONENTS_IN = "INSERT INTO components SELECT * FROM jsonb_populate_recordset(NULL::components, $1::jsonb)"
BITMAPS_OUT = "SELECT to_jsonb(t) AS data FROM bitmaps t ORDER BY t.guid OFFSET $1 LIMIT $2"
BITMAPS_IN = "INSERT INTO bitmaps SELECT * FROM jsonb_populate_recordset(NULL::bitmaps, $1::jsonb)"
BCF_DOCUMENTS_OUT = "SELECT to_jsonb(t) AS data FROM bcf_documents t ORDER BY t.guid OFFSET $1 LIMIT $2"
BCF_DOCUMENTS_IN = """
INSERT INTO bcf_documents SELECT * FROM jsonb_populate_recordset(NULL::bcf_documents, $1::jsonb)
"""
BCF_EVENTS_OUT = "SELECT to_jsonb(t) AS data FROM bcf_events t ORDER BY t.id OFFSET $1 LIMIT $2"
BCF_EVENTS_IN = "INSERT INTO bcf_events SELECT * FROM jsonb_populate_recordset(NULL::bcf_events, $1::jsonb)"
CONVERSIONS_OUT = "SELECT to_jsonb(t) AS data FROM conversions t ORDER BY t.id OFFSET $1 LIMIT $2"
CONVERSIONS_IN = "INSERT INTO conversions SELECT * FROM jsonb_populate_recordset(NULL::conversions, $1::jsonb)"
#: A precheck is no version and is gone after a day (ADR 0021), so a backup, which is kept longer, never has it.
VALIDATIONS_OUT = """
SELECT to_jsonb(t) AS data FROM validations t WHERE t.expires_at IS NULL ORDER BY t.id OFFSET $1 LIMIT $2
"""
VALIDATIONS_IN = "INSERT INTO validations SELECT * FROM jsonb_populate_recordset(NULL::validations, $1::jsonb)"
PROPOSALS_OUT = "SELECT to_jsonb(t) AS data FROM proposals t ORDER BY t.id OFFSET $1 LIMIT $2"
IFC_COPIES_OUT = "SELECT to_jsonb(t) AS data FROM ifc_copies t ORDER BY t.copy_id OFFSET $1 LIMIT $2"
IFC_COPIES_IN = "INSERT INTO ifc_copies SELECT * FROM jsonb_populate_recordset(NULL::ifc_copies, $1::jsonb)"
PROJECT_REMOTES_OUT = "SELECT to_jsonb(t) AS data FROM project_remotes t ORDER BY t.project_id OFFSET $1 LIMIT $2"
PROJECT_REMOTES_IN = """
INSERT INTO project_remotes SELECT * FROM jsonb_populate_recordset(NULL::project_remotes, $1::jsonb)
"""
PROPOSALS_IN = "INSERT INTO proposals SELECT * FROM jsonb_populate_recordset(NULL::proposals, $1::jsonb)"
CLASHES_OUT = "SELECT to_jsonb(t) AS data FROM clashes t ORDER BY t.id OFFSET $1 LIMIT $2"
CLASHES_IN = "INSERT INTO clashes SELECT * FROM jsonb_populate_recordset(NULL::clashes, $1::jsonb)"
MERGES_OUT = "SELECT to_jsonb(t) AS data FROM merges t ORDER BY t.id OFFSET $1 LIMIT $2"
MERGES_IN = "INSERT INTO merges SELECT * FROM jsonb_populate_recordset(NULL::merges, $1::jsonb)"
CHANGE_SET_DRAFTS_OUT = """
SELECT to_jsonb(t) AS data FROM change_set_drafts t ORDER BY t.changeset_id OFFSET $1 LIMIT $2
"""
CHANGE_SET_DRAFTS_IN = """
INSERT INTO change_set_drafts SELECT * FROM jsonb_populate_recordset(NULL::change_set_drafts, $1::jsonb)
"""
AUDIT_EVENTS_OUT = "SELECT to_jsonb(t) AS data FROM audit_events t ORDER BY t.id OFFSET $1 LIMIT $2"
AUDIT_EVENTS_IN = "INSERT INTO audit_events SELECT * FROM jsonb_populate_recordset(NULL::audit_events, $1::jsonb)"
REQUEST_LOG_ENTRIES_OUT = "SELECT to_jsonb(t) AS data FROM request_log_entries t ORDER BY t.id OFFSET $1 LIMIT $2"
REQUEST_LOG_ENTRIES_IN = """
INSERT INTO request_log_entries SELECT * FROM jsonb_populate_recordset(NULL::request_log_entries, $1::jsonb)
"""
SIGN_IN_THROTTLES_OUT = "SELECT to_jsonb(t) AS data FROM sign_in_throttles t ORDER BY t.key OFFSET $1 LIMIT $2"
SIGN_IN_THROTTLES_IN = """
INSERT INTO sign_in_throttles SELECT * FROM jsonb_populate_recordset(NULL::sign_in_throttles, $1::jsonb)
"""
PROJECT_PERFORMERS_OUT = (
    "SELECT to_jsonb(t) AS data FROM project_performers t ORDER BY t.user_id, t.project_id OFFSET $1 LIMIT $2"
)
PROJECT_PERFORMERS_IN = """
INSERT INTO project_performers SELECT * FROM jsonb_populate_recordset(NULL::project_performers, $1::jsonb)
"""
KPL_PROPERTIES_OUT = "SELECT to_jsonb(t) AS data FROM kpl_properties t ORDER BY t.topic_guid OFFSET $1 LIMIT $2"
KPL_PROPERTIES_IN = """
INSERT INTO kpl_properties SELECT * FROM jsonb_populate_recordset(NULL::kpl_properties, $1::jsonb)
"""
KPL_SIGNING_KEYS_OUT = "SELECT to_jsonb(t) AS data FROM kpl_signing_keys t ORDER BY t.key_id OFFSET $1 LIMIT $2"
KPL_SIGNING_KEYS_IN = """
INSERT INTO kpl_signing_keys SELECT * FROM jsonb_populate_recordset(NULL::kpl_signing_keys, $1::jsonb)
"""
KPL_SIGNATURES_OUT = "SELECT to_jsonb(t) AS data FROM kpl_signatures t ORDER BY t.comment_guid OFFSET $1 LIMIT $2"
KPL_SIGNATURES_IN = """
INSERT INTO kpl_signatures SELECT * FROM jsonb_populate_recordset(NULL::kpl_signatures, $1::jsonb)
"""
CONTAINER_TEMPLATES_OUT = (
    "SELECT to_jsonb(t) AS data FROM container_templates t ORDER BY t.project_id OFFSET $1 LIMIT $2"
)
CONTAINER_TEMPLATES_IN = """
INSERT INTO container_templates SELECT * FROM jsonb_populate_recordset(NULL::container_templates, $1::jsonb)
"""
DOCUMENT_REVISIONS_OUT = "SELECT to_jsonb(t) AS data FROM document_revisions t ORDER BY t.id OFFSET $1 LIMIT $2"
DOCUMENT_REVISIONS_IN = """
INSERT INTO document_revisions SELECT * FROM jsonb_populate_recordset(NULL::document_revisions, $1::jsonb)
"""
CONTAINER_JOURNAL_OUT = "SELECT to_jsonb(t) AS data FROM container_journal t ORDER BY t.id OFFSET $1 LIMIT $2"
CONTAINER_JOURNAL_IN = """
INSERT INTO container_journal SELECT * FROM jsonb_populate_recordset(NULL::container_journal, $1::jsonb)
"""
INFORMATION_MODELS_OUT = "SELECT to_jsonb(t) AS data FROM information_models t ORDER BY t.id OFFSET $1 LIMIT $2"
INFORMATION_MODELS_IN = """
INSERT INTO information_models SELECT * FROM jsonb_populate_recordset(NULL::information_models, $1::jsonb)
"""
INFORMATION_MODEL_MEMBERS_OUT = (
    "SELECT to_jsonb(t) AS data FROM information_model_members t ORDER BY t.model_id, t.document_id OFFSET $1 LIMIT $2"
)
INFORMATION_MODEL_MEMBERS_IN = """
INSERT INTO information_model_members
SELECT * FROM jsonb_populate_recordset(NULL::information_model_members, $1::jsonb)
"""
INFORMATION_MODEL_JOURNAL_OUT = (
    "SELECT to_jsonb(t) AS data FROM information_model_journal t ORDER BY t.id OFFSET $1 LIMIT $2"
)
INFORMATION_MODEL_JOURNAL_IN = """
INSERT INTO information_model_journal
SELECT * FROM jsonb_populate_recordset(NULL::information_model_journal, $1::jsonb)
"""
ORGANISATIONS_OUT = "SELECT to_jsonb(t) AS data FROM organisations t ORDER BY t.id OFFSET $1 LIMIT $2"
ORGANISATIONS_IN = "INSERT INTO organisations SELECT * FROM jsonb_populate_recordset(NULL::organisations, $1::jsonb)"
ORGANISATION_MEMBERS_OUT = (
    "SELECT to_jsonb(t) AS data FROM organisation_members t ORDER BY t.organisation_id, t.user_id OFFSET $1 LIMIT $2"
)
ORGANISATION_MEMBERS_IN = (
    "INSERT INTO organisation_members SELECT * FROM jsonb_populate_recordset(NULL::organisation_members, $1::jsonb)"
)
ORGANISATION_TEAMS_OUT = (
    "SELECT to_jsonb(t) AS data FROM organisation_teams t ORDER BY t.organisation_id, t.team_id OFFSET $1 LIMIT $2"
)
ORGANISATION_TEAMS_IN = (
    "INSERT INTO organisation_teams SELECT * FROM jsonb_populate_recordset(NULL::organisation_teams, $1::jsonb)"
)
ASSETS_OUT = "SELECT to_jsonb(t) AS data FROM assets t ORDER BY t.id OFFSET $1 LIMIT $2"
ASSETS_IN = "INSERT INTO assets SELECT * FROM jsonb_populate_recordset(NULL::assets, $1::jsonb)"
PROJECT_HANDOVERS_OUT = "SELECT to_jsonb(t) AS data FROM project_handovers t ORDER BY t.project_id OFFSET $1 LIMIT $2"
PROJECT_HANDOVERS_IN = (
    "INSERT INTO project_handovers SELECT * FROM jsonb_populate_recordset(NULL::project_handovers, $1::jsonb)"
)
HANDOVER_CONTAINERS_OUT = (
    "SELECT to_jsonb(t) AS data FROM handover_containers t ORDER BY t.project_id, t.document_id OFFSET $1 LIMIT $2"
)
HANDOVER_CONTAINERS_IN = (
    "INSERT INTO handover_containers SELECT * FROM jsonb_populate_recordset(NULL::handover_containers, $1::jsonb)"
)
CONTAINER_LOCKS_OUT = "SELECT to_jsonb(t) AS data FROM container_locks t ORDER BY t.document_id OFFSET $1 LIMIT $2"
CONTAINER_LOCKS_IN = (
    "INSERT INTO container_locks SELECT * FROM jsonb_populate_recordset(NULL::container_locks, $1::jsonb)"
)
INFORMATION_REQUIREMENTS_OUT = (
    "SELECT to_jsonb(t) AS data FROM information_requirements t ORDER BY t.id OFFSET $1 LIMIT $2"
)
INFORMATION_REQUIREMENTS_IN = """
INSERT INTO information_requirements
SELECT * FROM jsonb_populate_recordset(NULL::information_requirements, $1::jsonb)
"""
REVISION_REQUIREMENTS_OUT = "SELECT to_jsonb(t) AS data FROM revision_requirements t ORDER BY t.revision_id, t.requirement_id OFFSET $1 LIMIT $2"
REVISION_REQUIREMENTS_IN = """
INSERT INTO revision_requirements SELECT * FROM jsonb_populate_recordset(NULL::revision_requirements, $1::jsonb)
"""
REVISION_SIGNATURES_OUT = (
    "SELECT to_jsonb(t) AS data FROM revision_signatures t ORDER BY t.revision_id, t.state OFFSET $1 LIMIT $2"
)
REVISION_SIGNATURES_IN = (
    "INSERT INTO revision_signatures SELECT * FROM jsonb_populate_recordset(NULL::revision_signatures, $1::jsonb)"
)
SERVER_PROCESSES_OUT = "SELECT to_jsonb(t) AS data FROM server_processes t ORDER BY t.process_id OFFSET $1 LIMIT $2"
SERVER_PROCESSES_IN = (
    "INSERT INTO server_processes SELECT * FROM jsonb_populate_recordset(NULL::server_processes, $1::jsonb)"
)
REVISION_DECISIONS_OUT = (
    "SELECT to_jsonb(t) AS data FROM revision_decisions t ORDER BY t.revision_id OFFSET $1 LIMIT $2"
)
REVISION_DECISIONS_IN = (
    "INSERT INTO revision_decisions SELECT * FROM jsonb_populate_recordset(NULL::revision_decisions, $1::jsonb)"
)
ELEMENT_STATUSES_OUT = "SELECT to_jsonb(t) AS data FROM element_statuses t ORDER BY t.id OFFSET $1 LIMIT $2"
ELEMENT_STATUSES_IN = (
    "INSERT INTO element_statuses SELECT * FROM jsonb_populate_recordset(NULL::element_statuses, $1::jsonb)"
)
#: Nothing: what the checks found is found again, and some of it is a precheck's.
CHECK_RESULTS_OUT = """
SELECT to_jsonb(t) AS data FROM check_results t WHERE false ORDER BY t.content_key OFFSET $1 LIMIT $2
"""
CHECK_RESULTS_IN = "INSERT INTO check_results SELECT * FROM jsonb_populate_recordset(NULL::check_results, $1::jsonb)"
MODEL_EXTRACTS_OUT = "SELECT to_jsonb(t) AS data FROM model_extracts t ORDER BY t.extract_id OFFSET $1 LIMIT $2"
#: A run and what it found are gone after seven days (ADR 0043), and a backup is kept longer: none is in it.
IFC_RUNS_OUT = "SELECT to_jsonb(t) AS data FROM ifc_runs t WHERE false ORDER BY t.run_id OFFSET $1 LIMIT $2"
IFC_RUNS_IN = "INSERT INTO ifc_runs SELECT * FROM jsonb_populate_recordset(NULL::ifc_runs, $1::jsonb)"
VERSION_DIFFS_OUT = "SELECT to_jsonb(t) AS data FROM version_diffs t ORDER BY t.version_id OFFSET $1 LIMIT $2"
VERSION_DIFFS_IN = "INSERT INTO version_diffs SELECT * FROM jsonb_populate_recordset(NULL::version_diffs, $1::jsonb)"
OPEN_ADDRESSES_OUT = "SELECT to_jsonb(t) AS data FROM open_addresses t ORDER BY t.id OFFSET $1 LIMIT $2"
OPEN_ADDRESSES_IN = "INSERT INTO open_addresses SELECT * FROM jsonb_populate_recordset(NULL::open_addresses, $1::jsonb)"
VERSION_STALE_VALUES_OUT = """
SELECT to_jsonb(t) AS data FROM version_stale_values t ORDER BY t.version_id OFFSET $1 LIMIT $2
"""
VERSION_STALE_VALUES_IN = """
INSERT INTO version_stale_values SELECT * FROM jsonb_populate_recordset(NULL::version_stale_values, $1::jsonb)
"""
MODEL_EXTRACTS_IN = "INSERT INTO model_extracts SELECT * FROM jsonb_populate_recordset(NULL::model_extracts, $1::jsonb)"
USER_TWO_STEP_OUT = "SELECT to_jsonb(t) AS data FROM user_two_step t ORDER BY t.user_id OFFSET $1 LIMIT $2"
USER_TWO_STEP_IN = """
INSERT INTO user_two_step SELECT * FROM jsonb_populate_recordset(NULL::user_two_step, $1::jsonb)
"""
VERSION_SIGNATURES_OUT = (
    "SELECT to_jsonb(t) AS data FROM version_signatures t ORDER BY t.version_id, t.topic_guid OFFSET $1 LIMIT $2"
)
VERSION_SIGNATURES_IN = (
    "INSERT INTO version_signatures SELECT * FROM jsonb_populate_recordset(NULL::version_signatures, $1::jsonb)"
)
TYPE_LIBRARIES_OUT = "SELECT to_jsonb(t) AS data FROM type_libraries t ORDER BY t.id OFFSET $1 LIMIT $2"
TYPE_LIBRARIES_IN = "INSERT INTO type_libraries SELECT * FROM jsonb_populate_recordset(NULL::type_libraries, $1::jsonb)"
TYPE_LIBRARY_VERSIONS_OUT = (
    "SELECT to_jsonb(t) AS data FROM type_library_versions t ORDER BY t.library_id, t.version_index OFFSET $1 LIMIT $2"
)
TYPE_LIBRARY_VERSIONS_IN = """
INSERT INTO type_library_versions SELECT * FROM jsonb_populate_recordset(NULL::type_library_versions, $1::jsonb)
"""
TYPE_LIBRARY_TYPES_OUT = (
    "SELECT to_jsonb(t) AS data FROM type_library_types t ORDER BY "
    "coalesce(t.document_id, ''), coalesce(t.library_id, ''), t.version_index OFFSET $1 LIMIT $2"
)
TYPE_LIBRARY_TYPES_IN = """
INSERT INTO type_library_types SELECT * FROM jsonb_populate_recordset(NULL::type_library_types, $1::jsonb)
"""
SIGN_IN_LINKS_OUT = "SELECT to_jsonb(t) AS data FROM sign_in_links t ORDER BY t.token_hash OFFSET $1 LIMIT $2"
SIGN_IN_LINKS_IN = "INSERT INTO sign_in_links SELECT * FROM jsonb_populate_recordset(NULL::sign_in_links, $1::jsonb)"
OPEN_FILES_OUT = "SELECT to_jsonb(t) AS data FROM open_files t ORDER BY t.id OFFSET $1 LIMIT $2"
OPEN_FILES_IN = "INSERT INTO open_files SELECT * FROM jsonb_populate_recordset(NULL::open_files, $1::jsonb)"
PROJECT_REPOS_OUT = "SELECT to_jsonb(t) AS data FROM project_repos t ORDER BY t.project_id OFFSET $1 LIMIT $2"
PROJECT_REPOS_IN = """
INSERT INTO project_repos SELECT * FROM jsonb_populate_recordset(NULL::project_repos, $1::jsonb)
"""

TABLES: tuple[Table, ...] = (
    Table("users", 1, USERS_OUT, USERS_IN),
    Table("projects", 1, PROJECTS_OUT, PROJECTS_IN),
    Table("memberships", 1, MEMBERSHIPS_OUT, MEMBERSHIPS_IN),
    Table("teams", 1, TEAMS_OUT, TEAMS_IN),
    Table("team_members", 1, TEAM_MEMBERS_OUT, TEAM_MEMBERS_IN),
    Table("web_sessions", 1, WEB_SESSIONS_OUT, WEB_SESSIONS_IN),
    Table("oauth_clients", 2, OAUTH_CLIENTS_OUT, OAUTH_CLIENTS_IN),
    Table("authorization_codes", 2, AUTHORIZATION_CODES_OUT, AUTHORIZATION_CODES_IN),
    Table("access_tokens", 2, ACCESS_TOKENS_OUT, ACCESS_TOKENS_IN),
    Table("refresh_tokens", 2, REFRESH_TOKENS_OUT, REFRESH_TOKENS_IN),
    Table("documents", 3, DOCUMENTS_OUT, DOCUMENTS_IN),
    Table("document_versions", 3, DOCUMENT_VERSIONS_OUT, DOCUMENT_VERSIONS_IN),
    Table("publications", 3, PUBLICATIONS_OUT, PUBLICATIONS_IN),
    Table("upload_sessions", 3, UPLOAD_SESSIONS_OUT, UPLOAD_SESSIONS_IN),
    Table("upload_parts", 3, UPLOAD_PARTS_OUT, UPLOAD_PARTS_IN),
    Table("selection_sessions", 3, SELECTION_SESSIONS_OUT, SELECTION_SESSIONS_IN),
    Table("topics", 4, TOPICS_OUT, TOPICS_IN),
    Table("related_topics", 4, RELATED_TOPICS_OUT, RELATED_TOPICS_IN),
    Table("header_files", 4, HEADER_FILES_OUT, HEADER_FILES_IN),
    Table("document_references", 4, DOCUMENT_REFERENCES_OUT, DOCUMENT_REFERENCES_IN),
    Table("comments", 4, COMMENTS_OUT, COMMENTS_IN),
    Table("viewpoints", 4, VIEWPOINTS_OUT, VIEWPOINTS_IN),
    Table("components", 4, COMPONENTS_OUT, COMPONENTS_IN),
    Table("bitmaps", 4, BITMAPS_OUT, BITMAPS_IN),
    Table("bcf_documents", 4, BCF_DOCUMENTS_OUT, BCF_DOCUMENTS_IN),
    Table("bcf_events", 4, BCF_EVENTS_OUT, BCF_EVENTS_IN),
    Table("conversions", 5, CONVERSIONS_OUT, CONVERSIONS_IN),
    Table("validations", 5, VALIDATIONS_OUT, VALIDATIONS_IN),
    Table("proposals", 5, PROPOSALS_OUT, PROPOSALS_IN),
    Table("clashes", 5, CLASHES_OUT, CLASHES_IN),
    Table("merges", 5, MERGES_OUT, MERGES_IN),
    Table("change_set_drafts", 5, CHANGE_SET_DRAFTS_OUT, CHANGE_SET_DRAFTS_IN),
    Table("audit_events", 6, AUDIT_EVENTS_OUT, AUDIT_EVENTS_IN),
    Table("request_log_entries", 6, REQUEST_LOG_ENTRIES_OUT, REQUEST_LOG_ENTRIES_IN),
    Table("sign_in_throttles", 6, SIGN_IN_THROTTLES_OUT, SIGN_IN_THROTTLES_IN),
    Table("project_repos", 9, PROJECT_REPOS_OUT, PROJECT_REPOS_IN),
    Table("ifc_copies", 10, IFC_COPIES_OUT, IFC_COPIES_IN),
    Table("project_remotes", 11, PROJECT_REMOTES_OUT, PROJECT_REMOTES_IN),
    Table("project_performers", 13, PROJECT_PERFORMERS_OUT, PROJECT_PERFORMERS_IN),
    Table("kpl_properties", 14, KPL_PROPERTIES_OUT, KPL_PROPERTIES_IN),
    Table("kpl_signing_keys", 14, KPL_SIGNING_KEYS_OUT, KPL_SIGNING_KEYS_IN),
    Table("kpl_signatures", 14, KPL_SIGNATURES_OUT, KPL_SIGNATURES_IN),
    Table("container_templates", 15, CONTAINER_TEMPLATES_OUT, CONTAINER_TEMPLATES_IN),
    Table("document_revisions", 16, DOCUMENT_REVISIONS_OUT, DOCUMENT_REVISIONS_IN),
    Table("container_journal", 16, CONTAINER_JOURNAL_OUT, CONTAINER_JOURNAL_IN),
    Table("information_models", 18, INFORMATION_MODELS_OUT, INFORMATION_MODELS_IN),
    Table("information_model_members", 18, INFORMATION_MODEL_MEMBERS_OUT, INFORMATION_MODEL_MEMBERS_IN),
    Table("information_model_journal", 18, INFORMATION_MODEL_JOURNAL_OUT, INFORMATION_MODEL_JOURNAL_IN),
    Table("information_requirements", 19, INFORMATION_REQUIREMENTS_OUT, INFORMATION_REQUIREMENTS_IN),
    Table("revision_requirements", 19, REVISION_REQUIREMENTS_OUT, REVISION_REQUIREMENTS_IN),
    Table("organisations", 20, ORGANISATIONS_OUT, ORGANISATIONS_IN),
    Table("organisation_members", 20, ORGANISATION_MEMBERS_OUT, ORGANISATION_MEMBERS_IN),
    Table("organisation_teams", 20, ORGANISATION_TEAMS_OUT, ORGANISATION_TEAMS_IN),
    Table("assets", 20, ASSETS_OUT, ASSETS_IN),
    Table("project_handovers", 24, PROJECT_HANDOVERS_OUT, PROJECT_HANDOVERS_IN),
    Table("handover_containers", 24, HANDOVER_CONTAINERS_OUT, HANDOVER_CONTAINERS_IN),
    Table("container_locks", 25, CONTAINER_LOCKS_OUT, CONTAINER_LOCKS_IN),
    Table("type_libraries", 26, TYPE_LIBRARIES_OUT, TYPE_LIBRARIES_IN),
    Table("type_library_versions", 26, TYPE_LIBRARY_VERSIONS_OUT, TYPE_LIBRARY_VERSIONS_IN),
    Table("type_library_types", 26, TYPE_LIBRARY_TYPES_OUT, TYPE_LIBRARY_TYPES_IN),
    Table("revision_signatures", 27, REVISION_SIGNATURES_OUT, REVISION_SIGNATURES_IN),
    Table("server_processes", 28, SERVER_PROCESSES_OUT, SERVER_PROCESSES_IN),
    Table("version_signatures", 30, VERSION_SIGNATURES_OUT, VERSION_SIGNATURES_IN),
    Table("user_two_step", 32, USER_TWO_STEP_OUT, USER_TWO_STEP_IN),
    Table("revision_decisions", 35, REVISION_DECISIONS_OUT, REVISION_DECISIONS_IN),
    Table("element_statuses", 36, ELEMENT_STATUSES_OUT, ELEMENT_STATUSES_IN),
    Table("check_results", 38, CHECK_RESULTS_OUT, CHECK_RESULTS_IN),
    Table("model_extracts", 39, MODEL_EXTRACTS_OUT, MODEL_EXTRACTS_IN),
    Table("ifc_runs", 40, IFC_RUNS_OUT, IFC_RUNS_IN),
    Table("version_diffs", 41, VERSION_DIFFS_OUT, VERSION_DIFFS_IN),
    Table("sign_in_links", 43, SIGN_IN_LINKS_OUT, SIGN_IN_LINKS_IN),
    Table("open_files", 45, OPEN_FILES_OUT, OPEN_FILES_IN),
    Table("version_stale_values", 46, VERSION_STALE_VALUES_OUT, VERSION_STALE_VALUES_IN),
    Table("open_addresses", 47, OPEN_ADDRESSES_OUT, OPEN_ADDRESSES_IN),
)
BY_NAME = {table.name: table for table in TABLES}
#: Every table at once, for ``restore --force`` and ``seed --reset``, into a database with every migration.
WIPE = """
TRUNCATE users, projects, memberships, teams, team_members, web_sessions, oauth_clients, authorization_codes,
         access_tokens, refresh_tokens, document_rows, document_versions, publications, upload_sessions, upload_parts,
         selection_sessions, topics, related_topics, header_files, document_references, comments, viewpoints,
         components, bitmaps, bcf_documents, bcf_events, conversions, validations, proposals, clashes, merges,
         change_set_drafts, audit_events, request_log_entries, sign_in_throttles, project_repos, ifc_copies,
         project_remotes, project_performers, kpl_properties, kpl_signing_keys, kpl_signatures, container_templates,
         document_revisions, container_journal, information_models, information_model_members,
         information_model_journal, information_requirements, revision_requirements,
         organisations, organisation_members, organisation_teams, assets, project_handovers, handover_containers,
         container_locks, type_libraries, type_library_versions, type_library_types, revision_signatures,
         server_processes, version_signatures, user_two_step, revision_decisions, element_statuses,
         check_results, model_extracts, ifc_runs, version_diffs, sign_in_links,
         open_files, version_stale_values, open_addresses
CASCADE
"""
#: The tables of the database's own schema, but those an extension owns (PostGIS's spatial_ref_sys, ADR 0033).
PRESENT = """
SELECT c.relname AS tablename
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')
  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
"""
COLUMNS = """
SELECT table_name, column_name, is_nullable = 'NO' AS required
FROM information_schema.columns
WHERE table_schema = current_schema()
"""
#: What a restore reports by table when PostgreSQL refuses a row: a constraint, or a value its column does not take.
REFUSED = ("IntegrityConstraintViolationError", "DataError")


async def present(postgres: Postgres | Tx) -> set[str]:
    """The tables the database has: those of the migrations it has had, and whatever else is there. A backup and
    everything that asks here call the documents' table ``documents``, whichever name it has."""
    return {"documents" if name == DOCUMENT_ROWS else name for name in await _names(postgres)}


async def _names(postgres: Postgres | Tx) -> set[str]:
    return {row["tablename"] for row in await postgres.run(PRESENT)}


async def _outs(postgres: Postgres | Tx) -> dict[str, str]:
    """What reads each of the server's tables that the database has, parents first."""
    names = await _names(postgres)
    outs = {table.name: table.out for table in TABLES if table.name in names or table.name == "documents"}
    if DOCUMENT_ROWS in names:
        outs["documents"] = DOCUMENT_ROWS_OUT
    elif "documents" not in names:
        del outs["documents"]
    return outs


async def unknown(postgres: Postgres | Tx) -> list[str]:
    """The tables the database has that ``TABLES`` does not name: a newer release's, or what else is there."""
    return sorted(await present(postgres) - BY_NAME.keys() - {LEDGER})


async def columns(postgres: Postgres) -> dict[str, dict[str, bool]]:
    """Each table's columns, and whether a row must have a value in it (``NOT NULL``)."""
    found: dict[str, dict[str, bool]] = {}
    for row in await postgres.run(COLUMNS):
        found.setdefault(row["table_name"], {})[row["column_name"]] = bool(row["required"])
    if DOCUMENT_ROWS in found:  # the view of the same name says nothing of what a row must have
        found["documents"] = found.pop(DOCUMENT_ROWS)
    return found


async def is_empty(postgres: Postgres) -> bool:
    """Whether every table of the server's that the database has is empty: all of them before the first migration.
    The registry of the running processes is not data: a server that runs has its row there."""
    for name, statement in (await _outs(postgres)).items():
        if name != "server_processes" and await postgres.run(statement, 0, 1):
            return False
    return True


async def wipe(postgres: Postgres) -> None:
    """Empty every table; the caller has migrated the database, so that it has them all. A module's tables in a
    schema of its own that refer to them go too (ADR 0033)."""
    await postgres.execute(WIPE)


async def dump(postgres: Postgres, emit: Callable[[str, dict[str, Any]], None]) -> int:
    """Hand ``emit`` every row of every table as ``(table, document)``, parents first, from one snapshot of the
    database; returns how many. A table ``TABLES`` does not know is refused rather than left out."""

    async def work(tx: Tx) -> int:
        await tx.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        there = await present(tx)
        strange = sorted(there - BY_NAME.keys() - {LEDGER})
        if strange:
            raise ValueError(f"the database has tables this server does not know: {', '.join(strange)}")
        count = 0
        for name, statement in (await _outs(tx)).items():
            skip = 0
            while True:
                rows = await tx.run(statement, skip, PAGE)
                for row in rows:
                    emit(name, row["data"])
                count += len(rows)
                if len(rows) < PAGE:
                    break
                skip += PAGE
        return count

    return await postgres.write(work)


async def load(
    postgres: Postgres,
    rows: Callable[[], Iterable[tuple[str, dict[str, Any]]]],
    *,
    until: int | None = None,
    replace: bool = False,
) -> int:
    """Put ``rows`` (``(table, document)``, parents first) into the empty tables of a database that has no migration
    after ``until``, the backup's (every one this server ships when None): the database is migrated up to ``until``,
    the rows go in, in one transaction, and the later migrations then run over them as over any database. With
    ``replace`` the server's tables are first emptied, or made anew where the database or this server has had later
    migrations than the backup, and all of it is one transaction: a restore that fails leaves the database as it was. A
    server that ran over tables made anew must be started again, as its connections know the old ones. ``rows`` is called again when
    PostgreSQL runs the transaction anew. Returns how many went in."""
    shipped = len(migrations())
    version = shipped if until is None else until
    if version > shipped:
        raise ValueError(f"the backup was taken at migration {version:04d}, after this server's {shipped:04d}")
    had = await applied(postgres)
    if replace:
        newer = any(number > shipped for number in had)  # going back to this release: its tables are the server's too
        if not newer and (strange := await unknown(postgres)):
            raise ValueError(f"the database has tables this server does not know: {', '.join(strange)}")

        async def anew(tx: Tx) -> int:
            if version == shipped and not newer:  # the tables are the backup's own, and a running server keeps its hold
                await migrate_in(tx)
                await tx.execute(WIPE)
                return await _put(tx, rows(), version)
            await tx.execute(BESIDE)
            await tx.execute(DROP)
            await migrate_in(tx, until=version)
            count = await _put(tx, rows(), version)
            # The foreign keys that wait for the end are checked now: PostgreSQL alters no table with a check waiting.
            await tx.execute("SET CONSTRAINTS ALL IMMEDIATE")
            await migrate_in(tx)
            await tx.execute(AGAIN)
            return count

        return await postgres.write(anew)
    later = sorted(number for number in had if number > version)
    if later:
        named = ", ".join(f"{number:04d}" for number in later)
        raise ValueError(
            f"the database has migrations after the backup's {version:04d} ({named}): restore into a new database"
        )
    await migrate(postgres, until=version)

    async def work(tx: Tx) -> int:
        return await _put(tx, rows(), version)

    count = await postgres.write(work)
    await migrate(postgres)
    return count


async def _put(tx: Tx, rows: Iterable[tuple[str, dict[str, Any]]], version: int) -> int:
    count = 0
    for table, batch in _batches(rows, version):
        statement = table.put
        try:
            await tx.execute(statement, batch)
        except Exception as exc:
            if not any(kind.__name__ in REFUSED for kind in type(exc).__mro__):
                raise
            raise ValueError(f"PostgreSQL refused the rows of {table.name}: {type(exc).__name__}") from None
        count += len(batch)
    return count


#: What a module's tables in a schema of its own point at the server's with (ADR 0033): how to empty each table, and how
#: to make its foreign key again once the server's are there anew. A column of one of the server's domains is its plain
#: type meanwhile. The names are the catalogue's, quoted by PostgreSQL.
BESIDE = """
CREATE TEMPORARY TABLE restore_beside ON COMMIT DROP AS
SELECT 'TRUNCATE ' || k.conrelid::regclass::text || ' CASCADE' AS empty,
       'ALTER TABLE ' || k.conrelid::regclass::text || ' ADD CONSTRAINT ' || quote_ident(k.conname) || ' '
           || pg_get_constraintdef(k.oid) AS again
FROM pg_constraint k
JOIN pg_class own ON own.oid = k.conrelid
JOIN pg_class other ON other.oid = k.confrelid
WHERE k.contype = 'f' AND k.conparentid = 0
  AND other.relnamespace = current_schema()::regnamespace AND own.relnamespace <> other.relnamespace
UNION ALL
SELECT 'ALTER TABLE ' || a.attrelid::regclass::text || ' ALTER COLUMN ' || quote_ident(a.attname) || ' TYPE '
           || t.typbasetype::regtype::text,
       'ALTER TABLE ' || a.attrelid::regclass::text || ' ALTER COLUMN ' || quote_ident(a.attname) || ' TYPE '
           || t.oid::regtype::text
FROM pg_attribute a
JOIN pg_class own ON own.oid = a.attrelid
JOIN pg_type t ON t.oid = a.atttypid
WHERE t.typtype = 'd' AND NOT a.attisdropped AND own.relkind IN ('r', 'p')
  AND t.typnamespace = current_schema()::regnamespace AND own.relnamespace <> t.typnamespace
"""
#: Empties those, and takes away the server's own tables, views, functions and domains, with the ledger; an extension's stay.
DROP = """
DO $$
DECLARE
    here constant oid := current_schema()::regnamespace;
    statement text;
BEGIN
    FOR statement IN SELECT empty FROM restore_beside LOOP
        EXECUTE statement;
    END LOOP;
    FOR statement IN
        SELECT 'DROP TABLE IF EXISTS ' || c.oid::regclass::text || ' CASCADE' FROM pg_class c
        WHERE c.relnamespace = here AND c.relkind IN ('r', 'p') AND NOT EXISTS (
            SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
    LOOP
        EXECUTE statement;
    END LOOP;
    FOR statement IN
        SELECT 'DROP VIEW IF EXISTS ' || c.oid::regclass::text || ' CASCADE' FROM pg_class c
        WHERE c.relnamespace = here AND c.relkind = 'v' AND NOT EXISTS (
            SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype = 'e')
    LOOP
        EXECUTE statement;
    END LOOP;
    FOR statement IN
        SELECT 'DROP ROUTINE IF EXISTS ' || p.oid::regprocedure::text || ' CASCADE' FROM pg_proc p
        WHERE p.pronamespace = here AND NOT EXISTS (
            SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
    LOOP
        EXECUTE statement;
    END LOOP;
    FOR statement IN
        SELECT 'DROP DOMAIN IF EXISTS ' || t.oid::regtype::text || ' CASCADE' FROM pg_type t
        WHERE t.typnamespace = here AND t.typtype = 'd' AND NOT EXISTS (
            SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_type'::regclass AND d.objid = t.oid AND d.deptype = 'e')
    LOOP
        EXECUTE statement;
    END LOOP;
END $$
"""
AGAIN = """
DO $$
DECLARE
    statement text;
BEGIN
    FOR statement IN SELECT again FROM restore_beside LOOP
        EXECUTE statement;
    END LOOP;
END $$
"""


def _batches(rows: Iterable[tuple[str, dict[str, Any]]], version: int) -> Iterator[tuple[Table, list[dict[str, Any]]]]:
    """The rows in batches of one table each, of at most ``PAGE`` rows and about ``MAX_BATCH_BYTES``, in their
    order; a table this server does not know at ``version`` is refused."""
    current: Table | None = None
    batch: list[dict[str, Any]] = []
    size = 0
    for name, row in rows:
        table = BY_NAME.get(name)
        if table is None or table.since > version:
            raise ValueError(f"the backup holds rows of a table this server does not have at {version:04d}: {name!r}")
        if current is not None and batch and (table is not current or len(batch) >= PAGE or size >= MAX_BATCH_BYTES):
            yield current, batch
            batch, size = [], 0
        current = table
        batch.append(row)
        size += len(json.dumps(row, separators=(",", ":")))
    if current is not None and batch:
        yield current, batch
