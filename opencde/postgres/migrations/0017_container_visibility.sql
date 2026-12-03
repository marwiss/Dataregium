-- This file was generated with the assistance of an AI coding tool.
-- Who sees a container's work in progress (ADR 0035, B-106, F235 a; PLAN step 10 c; K8, K9, K14): its team and the
-- project's managers. A container without a team (a project without teams counts as one team) is the whole project's.
-- Every read of a document's versions for a member asks version_visible, so that the rule is in one place.

-- Whether a member with the role is inside the container's team: a manager, the team's responsible or one of its
-- members, or anyone when the container has no team.
CREATE FUNCTION container_insider(team text, member_role text, member text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT team IS NULL
        OR member_role = 'manager'
        OR EXISTS (
            SELECT 1 FROM teams t
            WHERE t.id = team
              AND (t.responsible_user_id = member
                   OR EXISTS (SELECT 1 FROM team_members tm WHERE tm.team_id = t.id AND tm.user_id = member))
        )
$$;

-- Whether a member sees a version: one of a shared or published revision, one from before the revisions, or any to
-- an insider.
CREATE FUNCTION version_visible(revision text, team text, member_role text, member text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT revision IS NULL
        OR EXISTS (SELECT 1 FROM document_revisions r WHERE r.id = revision AND r.state <> 'wip')
        OR container_insider(team, member_role, member)
$$;

-- Whether a member sees a container at all: an insider always, anyone else once a revision has been shared.
CREATE FUNCTION container_visible(document text, team text, member_role text, member text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT container_insider(team, member_role, member)
        OR EXISTS (SELECT 1 FROM document_revisions r WHERE r.document_id = document AND r.state <> 'wip')
        OR EXISTS (SELECT 1 FROM document_versions v WHERE v.document_id = document AND v.revision_id IS NULL)
$$;

-- Whether a member sees a document's version by its index, for what is kept about a version elsewhere (conversions,
-- proposals, copies, drafts, clash checks): false when there is no such version.
CREATE FUNCTION index_visible(document text, idx integer, member_role text, member text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT EXISTS (
        SELECT 1 FROM document_versions v JOIN documents d ON d.document_id = v.document_id
        WHERE v.document_id = document AND v.version_index = idx
          AND version_visible(v.revision_id, d.team_id, member_role, member)
    )
$$;

-- The same for one side of a job's request ({"document_id": …, "version_index": …}), such as a clash check's.
CREATE FUNCTION side_visible(side jsonb, member_role text, member text) RETURNS boolean
LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT index_visible(side ->> 'document_id', (side ->> 'version_index')::integer, member_role, member)
$$;
