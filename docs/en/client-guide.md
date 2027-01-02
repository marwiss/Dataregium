# Building a client

How an application talks to this server (or any OpenCDE server). The Python
library in [client/](../../client/) does all of this; the examples in
[examples/](../examples/) show it in use.

## 1. Discover

`GET /foundation/versions` lists the APIs (`foundation 1.0`, `bcf 3.0`, `bcf 2.1`,
`documents 1.0`). `GET /foundation/1.0/auth` tells you where to sign in:

```json
{
  "oauth2_auth_url": "https://cde.example/foundation/oauth2/auth",
  "oauth2_token_url": "https://cde.example/foundation/oauth2/token",
  "oauth2_revocation_url": "https://cde.example/foundation/oauth2/revoke",
  "http_basic_supported": false,
  "supported_oauth2_flows": ["authorization_code_grant"],
  "oauth2_pkce_methods": ["S256"],
  "oauth2_pkce_required": true
}
```

A server can be set to offer only some of these (`DATAREGIUM_APIS`, within its
tier). Then the lists hold only what it offers, and an API it does not offer
answers 404. A server for BCF API 2.1 alone has no Foundation API: a client finds
it through `GET /bcf/versions` and signs in through `GET /bcf/2.1/auth`. A
document server, such as every server of tier 1, offers the Foundation API and
the Documents API, and no BCF.

### The capabilities document (extension)

Beyond the specifications, `GET /.well-known/dataregium` (no authentication,
CORS as for the API, cacheable for five minutes) says which extensions this
server has turned on and which limits apply, so that a client adapts instead
of probing:

```json
{
  "server": {"name": "Dataregium OpenCDE server", "version": "0.5.13", "public_url": "https://cde.example.org"},
  "tier": "experimental",
  "apis": {"foundation": "1.0", "bcf": "3.0", "documents": "1.0"},
  "scopes": ["profile", "bcf", "documents", "project", "admin"],
  "extensions": {
    "dynamic_client_registration": {"enabled": true, "public_clients": true, "initial_access_token": false, "approval": false, "unused_days": 30,
                                    "url": "/foundation/oauth2/reg"},
    "request_log": {"enabled": true, "retention_hours": 72, "url": "/admin/api/requests"},
    "admin_api": {"enabled": true, "version": 1, "url": "/admin/api", "scope": "admin"},
    "ifcgraph": {"enabled": true, "bolt": null, "workcopy": false, "graph_store": "neo4j"},
    "ifc_queries": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-queries", "names": ["entity", "element-classes", "elements", "storeys", "spaces", "areas", "materials", "property", "element-properties", "site", "changed-since"], "max_rows": 10000},
    "ifc_clash": {"enabled": true, "url": "/documents/1.0/projects/{project_id}/ifc-clash", "modes": ["intersection", "clearance"], "max_clashes": 10000},
    "project_administration": {"enabled": true, "url": "/manage/1.0/projects", "teams_url": "/manage/1.0/projects/{project_id}/teams", "scope": "project", "roles": ["viewer", "commenter", "performer", "contributor", "editor", "manager"], "for": "managers of a project"},
    "publication": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/publication", "roles": ["manager"], "formats": ["ifczip", "zip"]},
    "containers": {"enabled": true, "parts": ["list", "template", "update", "create", "versions", "transitions", "revisions", "journal", "information_models", "requirements", "organisations", "handover", "search", "lock", "type_libraries", "revision_signature", "requirement_ids", "decision", "element_status", "teams", "model_publication", "element_status_batch", "search_sha256", "trash"], "states": ["wip", "shared", "published"], "team_visibility": true, "list_url": "/documents/1.0/projects/{project_id}/containers", "container_url": "/documents/1.0/projects/{project_id}/containers/{document_id}", "template_url": "/documents/1.0/projects/{project_id}/container-template", "trash_url": "/documents/1.0/projects/{project_id}/trash", "teams_url": "/documents/1.0/projects/{project_id}/teams", "information_models_url": "/documents/1.0/projects/{project_id}/information-models", "information_model_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}", "model_publication_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}/publication", "requirements_url": "/documents/1.0/projects/{project_id}/information-requirements", "requirement_url": "/documents/1.0/projects/{project_id}/information-requirements/{requirement_id}", "container_requirements_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/requirements", "organisations_url": "/documents/1.0/organisations", "organisation_url": "/documents/1.0/organisations/{organisation_id}", "organisation_requirements_url": "/documents/1.0/organisations/{organisation_id}/information-requirements", "organisation_requirement_url": "/documents/1.0/organisations/{organisation_id}/information-requirements/{requirement_id}", "organisation_requirement_ids_url": "/documents/1.0/organisations/{organisation_id}/information-requirements/{requirement_id}/ids", "project_organisation_url": "/documents/1.0/projects/{project_id}/organisation", "handover_url": "/documents/1.0/projects/{project_id}/handover", "asset_information_url": "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/information", "lock_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/lock", "type_libraries_url": "/documents/1.0/projects/{project_id}/type-libraries", "organisation_type_libraries_url": "/documents/1.0/organisations/{organisation_id}/type-libraries", "asset_type_libraries_url": "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries", "my_type_libraries_url": "/documents/1.0/users/me/type-libraries", "revision_signature": true, "revision_signature_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/signature", "decision_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/decision", "element_status_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}/element-status", "element_status_batch_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}/element-status/batch", "signing_key_url": "/documents/1.0/signing-key", "jwks_url": "/documents/1.0/jwks", "presets": ["neutral", "sv-exempel"]},
    "open_files": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/open", "list_url": "/documents/1.0/projects/{project_id}/open-files", "about_url": "/open/{open_id}/about", "file_url": "/open/{open_id}/file", "latest": {"url": "/open/latest/{address_id}", "about_url": "/open/latest/{address_id}/about", "document_url": "/documents/1.0/documents/{document_id}/open-address", "library_url": "/documents/1.0/type-libraries/{library_id}/open-address", "library_open_url": "/documents/1.0/type-libraries/{library_id}/versions/{version_index}/open"}},
    "headless_uploads": {"enabled": true, "url": "/documents/1.0/upload-documents", "for": "confidential clients an administrator approved"},
    "ifc_history": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/ifc-history/{guid}"},
    "ifc_diff": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-diff/{other_index}", "max_entries": 10000},
    "ifc_geometry": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-geometry", "format": "model/gltf-binary", "lods": ["full", "box"]},
    "ifc_validation": {"enabled": true, "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-validation", "bsdd": false, "rooms": false},
    "ifc_precheck": {"enabled": true, "url": "/documents/1.0/projects/{project_id}/ifc-precheck"},
    "ifc_runs": {"enabled": true, "url": "/documents/1.0/projects/{project_id}/ifc-runs", "run_url": "/documents/1.0/projects/{project_id}/ifc-runs/{run_id}", "kinds": ["change", "check"]},
    "ifc_changes": {"enabled": true, "schema": "/documents/1.0/ifc-changes/schema", "snippet_type": "DataregiumIfcChangeSet", "max_changes": 10000, "max_copies": 500, "tried": true, "proposal_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal", "approve_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal/approve", "approval_by_another": true, "reject_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal/reject", "reject_reasons": ["wrong_solution", "incomplete", "conflicts", "out_of_scope", "other"], "max_reject_comment": 2000, "ifc_proposals_url": "/documents/1.0/documents/{document_id}/ifc-proposals"},
    "model_ops": {"enabled": true, "url": "/model-ops/1.0", "change_sets_url": "/model-ops/1.0/change-sets", "catalogue": "1.145.0", "ops_tools": ["create_wall", "…"], "max_open": 10, "max_steps": 200, "modes": ["propose"]},
    "ifc_merge": {"enabled": true, "url": "/documents/1.0/projects/{project_id}/ifc-merge", "report_url": "/documents/1.0/projects/{project_id}/ifc-merge/report", "prepare_url": "/documents/1.0/projects/{project_id}/ifc-merge/prepare", "choices": ["a", "b", "new"], "roles": ["manager"]},
    "graph_query": {"enabled": true, "url": "/admin/api/graph/query", "max_rows": 1000, "timeout_seconds": 10.0},
    "ai_policy": {"enabled": true, "url": "/documents/1.0/projects/{project_id}/ai-policy", "default": "local"},
    "kpl": {"enabled": true, "version": "1.0", "projects_url": "/kpl/1.0/projects", "properties_url": "/kpl/1.0/projects/{project_id}/topics/{topic_id}/properties", "templates": ["kontrollplan-pbl"], "roles": ["commenter", "performer"]},
    "mcp": {"enabled": true, "url": "/mcp", "protocol_versions": ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"], "scopes": ["mcp", "mcp:propose"], "default_ai_policy": "local", "ai_policy_url": "/documents/1.0/projects/{project_id}/ai-policy"}
  },
  "limits": {"max_upload_bytes": 1073741824, "max_image_bytes": 10485760, "access_token_ttl_seconds": 3600},
  "links": {"dataspatium": null}
}
```

`tier` is the server's tier: `documents` (tier 1, the Foundation and Documents
APIs), `bim-gis` (tier 2, BCF API 3.0 and 2.1 and the MCP endpoint too) or
`experimental` (tier 3, IFC-DB's graph too). A function can be off within the
tier but never on above it, so a client can leave out what lies above the
server's tier, and reads `apis` and `extensions` for what is on.

A `404` means a server without extensions (another OpenCDE server, or an
older Dataregium). Treat unknown keys as absent. `ifcgraph.bolt` is set only
when the operator has deliberately published the graph database
(`DATAREGIUM_GRAPH_PUBLIC_BOLT_URL`), and a server without a graph (tiers 1 and
2) says `"graph_store": null` and `"bolt": null` in `ifcgraph`; `graph_query`
is on only when the operator has set `DATAREGIUM_GRAPH_QUERY_ENABLED` and the
server's own data is in the graph (§7); `links.dataspatium`
carries the address of a Dataspatium installation when the operator has set
`DATAREGIUM_DATASPATIUM_URL`, an http(s) address (the server refuses to start with another scheme). Nothing in the
document is secret.

`mcp` is on only when the operator has set `DATAREGIUM_MCP_ENABLED`, and then gives
the MCP endpoint, where AI programs read the projects' models and propose change
sets that a person approves (ADR 0028), the revisions of the protocol it
answers, newest first, and the scopes of its tokens; `default_ai_policy` is the
AI policy of a project nobody has set, and `ai_policy_url` is where a member
reads a project's own (§7).
[mcp.md](mcp.md) describes the endpoint: its protocol, its tools and its limits.

`file_return` is enabled only on a local server that has turned on the return
page for an app opened as a file; `url` is the address to be sent back to (§2).

## 2. Sign in (OAuth2 authorization code with PKCE)

1. Ask the server's administrator to register your application: a **public**
   client for desktop, mobile and browser apps (no secret, PKCE), or a
   **confidential** client for a server application (secret shown once).
   Register the exact redirect URI; for native apps `http://127.0.0.1/…`
   (any port) is accepted.
2. Generate a `code_verifier` (43–128 URL-safe characters) and its
   `code_challenge = BASE64URL(SHA256(verifier))`, plus a random `state`.
3. Open `oauth2_auth_url?response_type=code&client_id=…&redirect_uri=…&scope=profile bcf documents&state=…&code_challenge=…&code_challenge_method=S256`
   in the user's browser. The user signs in and consents.
4. The browser is redirected to your `redirect_uri` with `code`, `state`
   and `iss`. Check `state`; check `iss` is the server.
5. `POST oauth2_token_url` with `grant_type=authorization_code`, `code`,
   `code_verifier`, `redirect_uri` and `client_id` (public) or HTTP Basic
   authentication (confidential). The answer is `201` with `access_token`,
   `refresh_token`, `expires_in`, `scope`.
6. Send `Authorization: Bearer <access_token>` on every API call. When it
   expires, `POST oauth2_token_url` with `grant_type=refresh_token`; the
   refresh token rotates, so store the new one. Reusing an old refresh token
   revokes the whole family: that is the server noticing a stolen token.
7. `POST oauth2_revocation_url` with the refresh token when the user signs out.

The server never supports the implicit or password grants.

### Registering a client dynamically

When the server runs with `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true`,
`GET /foundation/1.0/auth` carries `oauth2_dynamic_client_reg_url` and a client
can register itself (Foundation API 2.2.3, RFC 7591). A browser or native
application asks for a public client:

```http
POST /foundation/oauth2/reg
Content-Type: application/json

{"client_name": "My viewer",
 "redirect_uris": ["http://127.0.0.1:8093/oauth-callback.html"],
 "token_endpoint_auth_method": "none",
 "grant_types": ["authorization_code", "refresh_token"],
 "software_id": "my-viewer",
 "software_version": "1.4.0"}
```

The answer (201) carries `client_id`, `client_id_issued_at` and the registered
metadata. A confidential client (the default `token_endpoint_auth_method`,
`client_secret_basic`) also gets its `client_secret` once, with
`client_secret_expires_at: 0`. Redirect URIs follow the rules above, and only
the authorization code and refresh token grants exist. Send `software_id` and
`software_version` (RFC 7591 §2): the server stores them on the client and
shows them to administrators next to the registration, which is how an
operator tells installations and versions of your application apart.

A server can limit this further. With `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION_TOKEN` set, the request takes that value as `Authorization: Bearer …` (RFC 7591 §3) and answers 401 without it. With `DATAREGIUM_DYNAMIC_CLIENT_APPROVAL=true`, the new client can sign nobody in until an administrator approves it, and the sign-in page says so. The capabilities document tells which applies.

Register once per installation and store the `client_id`: a self-registered
client that issues no token for `DATAREGIUM_DYNAMIC_CLIENT_UNUSED_DAYS` (30 by
default) is deleted together with its tokens. When the token endpoint then
answers `invalid_client`, register again.

**Pop-ups.** The pages your application opens in a pop-up (the authorization
page, the Documents API selection and upload pages, and the sign-in they may
need) do not isolate themselves: they send
`Cross-Origin-Opener-Policy: unsafe-none`, so the window keeps its
`window.opener` across the visit to the server and your callback page can
`postMessage` the result back to the application. Only `/admin` and
`/account` answer with `same-origin`. Their `form-action` policy also names
the origin of your redirect URI (or callback URL), so the browser follows
the redirect that answers the form: Chromium checks `form-action` against
that redirect, not only against the form's own address.

**An app opened as a file (extension, on a local server alone).** A file has no
address to be sent back to. With `DATAREGIUM_FILE_RETURN_ENABLED=true` the
server's own page `<public_url>/return-to-file` takes the answer; register it as
the redirect URI and open the sign-in with `window.open`. The page asks the person
whether they started the sign-in from the file themselves, and sends nothing before
a yes. Then these messages go between the windows, all with the same `id`:

1. The page to the app: `{"type": "dataregium-file-hello", "id"}`.
2. The app makes a `MessageChannel` and answers `event.source`, with the server as
   the target: `{"type": "dataregium-file-here", "id"}` and `port2`. The page goes on
   only when the answer comes from the window that opened it and its origin is
   `null`, as a file's is; a web page never gets the answer. The app has ten seconds.
3. The page to the app through the port, once: `{"type": "dataspatium-oauth-callback", "url", "id"}`,
   where `url` is the whole address with `code`, `state` and `iss`, or `error`.
4. The app answers in the port `{"type": "dataspatium-oauth-ack", "id"}`, and the page closes.

The app checks that `event.origin` is the server, and `state` as always. Another
file has the origin `null` too, so the person's answer is the protection: turn the
page on only if you need it.

### Metadata and tokens for the MCP endpoint (extension)

`GET /.well-known/oauth-authorization-server` (RFC 8414; no authentication,
CORS, cacheable for five minutes) describes the same authorization server to
OAuth clients that do not know the Foundation API. `issuer` is the public URL,
the value of `iss` in every authorization response (RFC 9207,
`authorization_response_iss_parameter_supported: true`); beside it stand the
authorization, token and revocation endpoints, `registration_endpoint` while
self-registration is on, `code_challenge_methods_supported: ["S256"]`, the grant
types `authorization_code` and `refresh_token`, and `scopes_supported`, which
names `mcp` and `mcp:propose` only while the MCP endpoint is on, and
`app:control` and `app:serve` only while the [relay to the app](app-relay.md) is.

The MCP endpoint, through which AI tools propose and a person approves, is off
unless the operator sets `DATAREGIUM_MCP_ENABLED=true`. Its tokens are bound to
it:

- The client names the endpoint as `resource` (RFC 8707) in both the
  authorization request and the token request. For it the value is
  `<public_url>/mcp`, compared without a trailing slash and with the scheme
  and host in lower case; any other value, more than one, or a resource while
  the endpoint is off is `invalid_target`.
- The scope is `mcp` for the read tools, or `mcp mcp:propose` to propose
  change sets as well. Both are asked for explicitly and only with the
  resource: `mcp` without it is `invalid_target`, and the resource with
  another scope, or without `mcp`, is `invalid_scope`. The consent page says
  what they give and that nothing is approved or published through them.
- The code and the token family keep the resource, so a refresh need not name
  it, and one that names another is `invalid_target`. Every REST API refuses
  a bound token with `401 invalid_token`, and the MCP endpoint takes no other:
  an AI's token never reaches an approval or a publication.

While the endpoint is on, `GET /.well-known/oauth-protected-resource/mcp`
(RFC 9728; public and cacheable as well) says which resource it is and where
its tokens come from:

```json
{"resource": "https://cde.example.org/mcp",
 "authorization_servers": ["https://cde.example.org"],
 "scopes_supported": ["mcp", "mcp:propose"],
 "bearer_methods_supported": ["header"]}
```

A refusal from the endpoint points there: `401` with `WWW-Authenticate: Bearer resource_metadata="https://cde.example.org/.well-known/oauth-protected-resource/mcp", scope="mcp"`,
and `403` with `error="insufficient_scope"` and `scope="mcp mcp:propose"` when
a tool that proposes needs a consent the token lacks, which the client then
asks the user for.

## 3. BCF API

The server has the BCF API 3.0 and 2.1. The BCF API 1.0 and the export of BCFzip are not there.

- Everything under `/bcf/3.0/projects/{project_id}` is scoped to a project
  the user is a member of; projects the user cannot see answer `404`.
- `GET …/extensions` gives the allowed values (`topic_type`, `topic_status`,
  `topic_label`, `priority`, `stage`, `users`) and the user's default
  `project_actions`, `topic_actions`, `comment_actions`. Values outside the
  lists are refused with `400`.
- An administrator sets the lists on the project's page under `/admin`, where
  Praxi's six statuses of a Swedish review (Ny kommentar, Ska åtgärdas, Ny granskning, Har åtgärdats, Avvisad and
  Godkänd) are a ready set for `topic_status`.
- Add `?includeAuthorization=true` to a `GET` of projects, topics, comments
  or viewpoints to receive an `authorization` object per entity.
- Collections accept OData: `$filter` (e.g. `topic_status eq 'Open' and
  labels/any(l: l eq 'Safety')`), `$orderby`, `$top`, `$skip`.
- A list without `$top`, or with a larger one than 1000, holds at most 1000
  entries. When more match, the answer carries `X-Total-Count` with their number and
  `Link: <…>; rel="next"` with the address of the rest (an extension).
- `PUT` replaces the whole object: send every field you want to keep.
- Images in viewpoints are base64 PNG or JPEG; the server checks the bytes.
- Every `GET` carries an `ETag`; `If-None-Match` answers `304`.
- Errors are `{"message": "…"}` with the usual status codes (`400`, `401`,
  `403`, `404`, `409` for duplicate guids, `413` for oversized bodies).

### Control plans (extension)

A control plan per PBL 10 kap. 6 § lives in a BCF project: a topic is a control point, its status says how the check
went, and its comments are the verifikat. `/kpl/1.0` adds what BCF has no place for. It needs the server's own data in
PostgreSQL; `extensions.kpl.enabled` says whether it is on, and a BCF token reaches it as the topics do.

| Address | What it does |
|---|---|
| `GET /kpl/1.0/projects` | `{user, projects: [{project_id, name, role, template, links}], links}`: the caller's projects, its role in each and the template the project was made from |
| `GET …/projects/{p}/topics/{t}/properties` | `{properties}` with an `ETag`: `measured_value {value, unit}`, `certificate_number`, `plan_version`, `requirements` (egenskapskrav 1–11), `requirement_refs [{source, section, version}]`, `method`, `stage`, `basis`, `documentation` |
| `PUT …/properties` `{properties}` | replaces the whole set; needs `update` on the topic; `If-Match` with a stale ETag gives 412 |

A signed comment is neither changed nor deleted: `PUT` and `DELETE` on it answer 409, in BCF 3.0 and 2.1. Its
topic is not deleted either (409), and its viewpoint stays while the comment refers to it; a topic that no
longer applies gets the status `Utgår`.

A comment on a topic with the label `Kontrollplan` (in the template's `topic_label`) is signed by the server as it
arrives, through BCF 3.0 and 2.1 alike (F266 d). The server also adds
the signature as a JWS in a BCF document of the project, `<comment_guid>.jws`, referenced from the topic with the
description `Serverns signatur (JWS)`; whoever reaches the topic, its performer too, reaches the document. The JWS is
compact with the payload attached, its protected header exactly
`{"alg":"EdDSA","kid":…,"typ":"JOSE","cty":"application/json"}`, its payload RFC 8785 JSON with `v` 1, `kind`
`control_plan_verification`, `server`, `project_id`, `signed_at`, `topic_guid`, `comment_guid`, `author`,
`author_id`, `date`, `comment_sha256`, `viewpoint_guid`, `documents` (`{guid, sha256}` of the BCF documents the topic
referenced as the comment arrived, sorted by guid), `topic_status` and `labels`. Verify it with the key set of
`GET /documents/1.0/jwks`. The document downloads as `application/octet-stream`, as every BCF document does.

With the IFC-DB module, an IFC version of a container that holds a control plan is signed the same way (F268 a). The
plan's own topic is the project's topic whose guid is the IfcWorkPlan's GlobalId expanded to a UUID and which has the
label `Kontrollplan`; the server reads the version's IfcWorkPlan GlobalIds in a confined worker, only when the project
has a topic with the label, and adds a BCF document `<document_id>-v<version_index>.jws` referenced from that topic.
Its payload has `kind` `container_version`, `topic_guid`, `document_id`, `version_index`, `file_sha256`, `state` (the
revision's, or null) and `previous`, the SHA-256 of the JWS of the document's last signed version for that topic, or
null. A version uploaded before its plan's topic exists is not signed.

A `performer` reaches only the topics assigned to it and sets their status, and of the project's BCF documents only
those a document reference of such a topic names (`GET …/documents`, `GET …/documents/{guid}`); a `commenter` reads
the project and comments. An administrator makes a project from a template with `POST /admin/api/projects`
`{"name", "template": "kontrollplan-pbl"}`, which gives it the BCF lists of a control plan; a project's `manager`
adapts them afterwards. Publishing a version takes the committee's decision, optionally:
`POST …/publication` `{"decision_case": "BN 2026-123", "decision_date": "2026-11-30"}`, which the publication and
the version's metadata then carry.

### BCF API 2.1

The server also speaks BCF API 2.1, for clients that know nothing newer.
`GET /foundation/versions` lists both versions, the newest first, each with its
own `api_base_url`, and a client of 2.1 finds the same list at `GET /bcf/versions`.
Both versions work on the same data, so a topic made through one can be read and
changed through the other.

| | 2.1, under `/bcf/2.1` | 3.0, under `/bcf/3.0` |
|---|---|---|
| Versions, sign-in, the user | `/bcf/versions`, `/bcf/2.1/auth`, `/bcf/2.1/current-user` | The Foundation API |
| A file in a topic's header | `file_name` | `filename` |
| The users in the extensions | `user_id_type` | `users` |
| A topic's short id | None | `server_assigned_id` |
| A comment that answers another | `reply_to_comment_guid` | None |
| A camera's `aspect_ratio` | None; 3.0 reads it as 1.0 | Required |
| What a viewpoint must hold | Anything but two cameras | A camera or a snapshot, and a camera with anything else |
| A `guid` chosen by the client | Ignored | Accepted, `409` if it exists |
| `files_information`, deleting a viewpoint | None | Yes |
| Event types of their own | `reply_to_comment_updated`, `reply_to_comment_removed` | `stage_added`, `stage_updated`, `stage_removed` |
| Asking after a label in `$filter` | `contains(labels, 'x')` | `labels/any(l: l eq 'x')`; the other form works too |

2.1's OAuth2 example knows nothing of PKCE, so a client written from it cannot send
a `code_challenge`. An administrator can mark a confidential client that may leave
it out: *May sign in without PKCE* on the client's page, `pkce_optional` in the
administration API, or `dataregium client create --without-pkce`. Its secret then
protects its sign-ins, given with HTTP Basic at the token endpoint. A client that
registers itself at the `oauth2_dynamic_client_reg_url` in `GET /bcf/2.1/auth`, when
`DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true`, is marked the same way, while the
Foundation API's registration marks no client. A public client can never leave PKCE
out, and a marked client that sends a `code_challenge` is held to it. Use PKCE if you
can. A redirect URI at `http://localhost` needs `DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS=true`. While the MCP endpoint is on, a client may also register `http://localhost` (any port) for a sign-in to the endpoint alone.

## 4. Documents API

The flows involve the user's browser; see [flows/documents.md](flows/documents.md).
Your client needs a callback URL the browser can reach (a loopback listener
for desktop apps). The server never calls that URL itself.

With the BIM functions on (`DATAREGIUM_BIM_ENABLED` in tier 2, or the IFC-DB
module in tier 3), an IFC file uploaded as a version is
checked against the IFC schema and, where the server has them, buildingSMART's
ifc-gherkin-rules. Its metadata then carries `ifc_validation_status` and,
once checked, the other `ifc_validation_*` entries; `ifc_validation_report` is
the address of the report, an extension that answers to the same token. See
[ifc-db.md](ifc-db.md#checking-uploads-against-the-ifc-schema).

Every version of an IFC file in STEP carries `ifc_max_step_id` (`integer64`) in its
metadata once the server knows it: the highest STEP id the document's versions
have had, as it stands now, the same on every version. A client that adds
instances numbers them above it, so that no id comes back that a version deleted.
The server makes sure of it when a new version of an IFC file is uploaded: an id
the upload gives that its base (or the latest version) has not, at or below that
history, is moved above it in the whole file, outside quoted strings and
comments. So is an id both have when the two hold different instances: another
GlobalId, a GlobalId on one side only, or another class where neither has one,
as when a file restored to an older state is added to. An instance of the same
class without a GlobalId cannot be told from an edit and keeps its id. The version's
metadata names the moves in `ifc_renumbered` as
`old>new` (the first 1000, with `ifc_renumbered_count` when there are more), so
that the client fetches the version again. A file whose highest instance is below
the history is kept with the app's guard of it at the end of its data, a loose
`IfcDocumentReference` named `StepIdGuard`, the same guard as the base's when the
upload left that one out; the version's size and SHA-256 are those of the file
kept.

The same version's metadata carries `git_commit` when the server keeps a repository
per project (`git` in the capabilities, `DATAREGIUM_GIT_ENABLED`): every version of a
text file (`.ifc`, `.ids`, `.xml`, `.json`, `.geojson`, `.csv`, `.txt`, `.md`) is
then a commit on its project's `main`, at `documents/<document id>/model.ifc` and
so on, with the uploader as author. An upload's file entry may give `message`, at
most 2000 characters, for the commit; the server leaves out control characters but
line breaks. Other files, such as `.ifczip` or a PDF, have no commit. On a server
that had versions before it kept repositories, `dataregium git migrate` gives each
project without one its history from those versions, in the order they were made,
and `dataregium doctor` names how many projects still lack it.

When the capabilities say `"ifcmerge": true` in `git`, an upload of an IFC file
that names `base_version_index` when the document already has a newer version is
merged rather than refused: the server runs IFC Three-Way Merge on the base, the latest
version and the upload, keeping the latest version's STEP ids and moving the
upload's new ones up, and the result becomes the next version, with
`merged_with_version_index` in its metadata beside `base_version_index`. Its
commit is a merge of `main` and a side commit that holds the upload as it came,
on the base's commit. The client fetches the new version, which holds both sides;
the actors both sides made alike, such as the application of their owner
histories, stand once.

Two changes that go together can still leave values that do not follow the forms:
one side raised a wall, the other measured it. With `"stale_values": true` in `git`
the server reads each version it merged once more, in the background, beside the
version before it, and the metadata then has `ifc_stale_values`, how many base
quantities and room boundaries do not hold, 0 when all do, and
`ifc_stale_elements`, the GlobalIds of at most 50 of their elements.
`ifc_stale_untried_count` is how many elements had something that could not be
compared. When nothing could be said, `ifc_stale_untried` says why in place of the
number: `limits` when it took too much time or memory, `many` when the change
concerns too many elements, or another word of ifc-model-ops's `stale_values`. None
of them is there before the version is read, or for one the client merged. What did
not hold in the version before is not counted, and nothing in the file is changed.

What both sides changed differently, and a placement both moved, is `412
version_conflict` in the form of an approval's: `conflicts` as `#<step>.<attribute>`
(or `#<step>` for an instance deleted on one side or of another class),
`conflict_details` with the instance's class in `entity`, `base`, `theirs` and `ours`, and `merge` with the base and
the latest version; a file whose lines are not one instance each, of another
schema or re-exported with other STEP ids gets `conflicts: ["*"]`, as does a
complex instance (a rational B-spline, say) that both sides changed, since the
server never keeps a merge that could empty one. A change set
approved on an older base is merged the same way ([ifc-db.md](ifc-db.md)). An
upload that did not merge is kept a day as a commit of its own: the 412 gives it
as `conflict_commit` with `conflict_expires_at`, for the client to compare it
with the latest version before it uploads again; the history gives its commit's
whole `message`, with the uploader's own in it.

When several upload at the same moment, the server makes the version anew on the one that came first, up to five
times. If it loses every time, the `412 version_conflict` has `"retry": true` and no `conflicts`: nothing has collided,
and the same completion can be asked for again, without sending the file anew.

When the person settles the conflict in the client, the client uploads the result with `base_version_index` as the
version it merged with and `resolves_conflict_commit` as the 412's `conflict_commit` (when the capabilities say
`"resolves_conflicts": true` in `git`). The upload that did not merge then stays for good, as a parent of the new
version's commit (`side_commit`), and the version's metadata says `resolves_conflict`; what was chosen belongs in
`message`. Anyone who may add versions to the document may settle its conflicts. A commit that is no open conflict
of the document gets `400`: upload without the field. If the day passes while the file is on its way, the version is
kept without the conflict and without `resolves_conflict`. If the document has got a newer version meanwhile, the
server merges as above; a new conflict then holds the first, and its own `conflict_commit` is the one to settle.

A completion (`POST …/upload-sessions/{id}/files/{n}/complete`, or a new version sent as a STEP patch to
`POST …/upload-sessions/{id}/patches/{session_file_id}`, an extension described in [ifc-db.md](ifc-db.md)) that takes more than 15 seconds, as a large file or a
merge may, answers `200` at once and keeps the connection open with spaces, one a second, before the JSON; a JSON
parser skips them. A refusal then comes after the spaces as the error body, with the status already sent: the body's
`code` decides (`version_conflict` is the 412 above, `ifc_validation_failed` the 422 of a project that refuses uploads
with errors, `dangling_reference` the 422 of a file that refers to instances it lacks), and a body without
`version_index` is never a version.

With the repositories, `GET /documents/1.0/documents/{id}/history` lists the
commits that change the document's file, newest first, for a member of its
project: per commit `commit`, `parents`, `kind` (`version`, `upload` for an upload
as it came beside the merge it became, `proposal` for the trial of a change set
with its `proposal_url`, `conflict` for an upload that did not merge, with
`expires_at` until a version settles it), `version_index`, `base_version_index`, `merged_with_version_index`,
`author`, `date`, `subject` and the whole `message`; `$top` (at most 500) and `$skip` page through it. A change set's trial and the
version it became have the topic's title as `subject` (at most 72 characters), with the file and version and the
topic's description in the commit's message below it.
`GET …/versions/{index}/commit` gives a version's commit with its parents, author,
committer, whole message, and the upload as it came or the conflict it settled (`side_commit`) or the trial
it was approved from (`proposal_commit`).
`GET /documents/1.0/documents/{id}/commits/{commit}/file` gives the document's file
as it was at any commit the history lists. `GET /documents/1.0/documents/{id}/ifc-diff?a=&b=`
compares two sides of an IFC document, each a version's index or a commit of the
history, as the comparison of two versions does
([ifc-db.md](ifc-db.md#comparing-two-versions)). The capabilities give the
addresses as `git.history_url`, `git.commit_url`, `git.file_url` and `ifc_diff.sides_url`; a server
without the repositories answers `404`.

`POST /documents/1.0/documents/{id}/revert` goes back to an earlier version
(`extensions.revert`, ADR 0037), with or without the repositories. The body gives
`version_index`, the earlier version, `base_version_index`, the latest version the
client knows, and optionally `message` (at most 2000 characters) for the commit.
The answer is `201` with the new version, whose `version_number` is its own, as
an upload's, whose file is the earlier one as it was and whose metadata carries `reverted_from_version_index`. It is a revert, not a
reset: the versions after the earlier one stay. Nothing is merged with them. The
earlier version's STEP ids are kept, and where its highest id is below the
document's history the server writes the guard, so `ifc_max_step_id` never drops
and the next instances are numbered above it. `412 version_conflict` when a newer
version has come since `base_version_index`; a client that retries after a lost
answer then reads the latest version, and when its `reverted_from_version_index`
is the one it asked for, the revert is done. `422 validation_error` with `field`
`version_index` for the latest version itself, `404` for a version the caller
cannot see, and `403` for a caller who may not add the document's versions.

When the capabilities say `"enabled": true` in `git.remote`, a project's
`manager` can mirror its repository to a forge whose host is among `hosts`, such
as GitHub (ADR 0032), with a token of the `project` scope:
`PUT /manage/1.0/projects/{id}/remote` with `url`, the https address of an empty
repository without a sign-in, `token`, a fine-grained token for that repository
alone with read and write access to its contents, `expires_at`, when the token
expires (at most 366 days ahead, 365 when left out), `max_file_bytes`, the forge's
limit for a file (100 MiB as at GitHub), and `acknowledged: true`, that the
project's files, with the personal data they may hold, leave the server. The
token is kept sealed and never shown again; the connection goes when it expires.
The server pushes `main` and the proposals' branches one way after new versions,
each on what the forge held, and never over a change made at the forge. A commit
with a larger file is mirrored as a commit of its own without it, with the same
author, time and message and the trailers `Dataregium-Left-Out` and
`Dataregium-Mirror-Of`. An IFC model or another text file above 100 MB lies in the repository as a folder of its
name, in parts of at most 1 MiB, with `order.txt` and `join.py`, which puts the file together again
(`python join.py model.ifc`), so the mirror takes it whole. `GET` gives `url`, `status` (`waiting`, `pushed`,
`changed` when a branch was changed at the forge and left as it is, or `error`),
`error`, `pushed_at`, the branches `pushed` and the files `left_out`; `DELETE`
ends the mirror. A server without it answers `404`.

When `git.remote.github_app` is `true`, the server has a GitHub App
(`DATAREGIUM_GIT_GITHUB_APP_ID` and `DATAREGIUM_GIT_GITHUB_APP_KEY_FILE`), and an
administrator who also manages the project, signed in within the last ten
minutes with the `admin` scope, can connect it to a repository the app is
installed on instead:
`PUT /manage/1.0/projects/{id}/remote/github-app` with `url`, `expires_at`,
`max_file_bytes` and `acknowledged: true`, but no token. Each push then asks
GitHub for a token of the app's installation for that repository alone, which
is never kept and is given back once the push is done. Only an administrator
does this, since the app may write to every repository it is installed on;
`GET` shows `auth` as `github-app` or `token`. The key belongs only in the
process of the OpenCDE server: a process that serves the geodata module, which
reads users' files, refuses to start where it can read the key.

A version that holds an IFC model can also be asked named queries, such as its
storeys, the areas of its spaces or the value of a property: an extension that
answers to the same token, and that the capabilities document announces in
`ifc_queries`. See [ifc-db.md](ifc-db.md#named-queries).

Two IFC versions of a project can be compared for clashes the same way, an
extension announced as `ifc_clash`. See [ifc-db.md](ifc-db.md#clash-check).

A file can be checked before it is uploaded, an extension announced as
`ifc_precheck`, and a project may refuse files with errors. See
[ifc-db.md](ifc-db.md#refusing-files-with-errors-and-checking-a-file-first).

A change to a model is proposed as a BCF topic whose `bim_snippet` is a change
set, a form announced as `ifc_changes`. See [ifc-db.md](ifc-db.md#change-sets).

A client builds a change set step by step, tries it and proposes it under
`/model-ops/1.0`, announced as `model_ops`. See
[ifc-db.md](ifc-db.md#modelling-operations-over-rest-extension).

Two IFC versions are compared element by element with `ifc_diff`, by GlobalId
and path. See [ifc-db.md](ifc-db.md#comparing-two-versions).

The geometry of an IFC version comes as binary glTF with `ifc_geometry` (`lod=full` or `box`, `classes`, `storey`),
in tier 2 as well, and in tier 3 every product has its box in the graph. See [ifc-db.md](ifc-db.md#where-the-products-are-and-the-geometry).

A `manager` publishes a version with `publication`: `POST …/versions/{index}/publication` keeps the file as one
archive, `.ifczip` for an IFC file and `.zip` for another, and the version's metadata gets `published_at`,
`published_by` and `publication`. A version is published once, and not while it is being checked or after the check
found errors: the 409 says which in `reason`, `already_published`, `checking`, `issues` or `unknown` (the check could
not be made), and `issues` names the checks that found errors in `checks`, such as `schema` or `ids`. A version not
tried against the project's IDS documents as they are now is tried first: `checking` with `checks` `["ids"]` and
`Retry-After`, as when a container is shared or published and when an information model is. `GET …/publication` tells every member who published it and when, and `…/publication/download` gives
the archive.

A building of another model comes into a model of the project as its next version with `ifc_merge`, with a
report first and a choice for each object that differs. See [ifc-db.md](ifc-db.md#a-building-into-another-model).

### Information containers (extension)

A document is also an information container: `document_id` stays its identity, and the Documents API 1.0 and
`files_information` work as before. The container has, besides, an information identifier built from the fields and
code lists of the project's template, a description, a type, a classification and a path. The path is metadata and
says nothing about where anything is stored. This needs the server's own data in PostgreSQL.
`extensions.containers` says whether it is on, and `parts` which parts are built; treat a part that is not listed as
missing. Nothing in the server is called compliant with ISO 19650 until its checklist is built and tested.

```json
"containers": {
  "enabled": true,
  "parts": ["list", "template", "update", "create", "versions", "transitions", "revisions", "journal"],
  "states": ["wip", "shared", "published"],
  "team_visibility": true,
  "list_url": "/documents/1.0/projects/{project_id}/containers",
  "container_url": "/documents/1.0/projects/{project_id}/containers/{document_id}",
  "template_url": "/documents/1.0/projects/{project_id}/container-template",
  "teams_url": "/documents/1.0/projects/{project_id}/teams",
  "presets": ["neutral", "sv-exempel"]
}
```

| Address | What it does |
|---|---|
| `GET …/container-template` | The project's template, for every member, with an `ETag`: `identifier` (`delimiter` and `fields` in order, each with `name`, `title` and either `codes` as `[{code, title}]` or `digits` for a running number), `status_codes`, `revision_rule`, `classification` (`system` and `codes`, empty for any code of the system), `container_types`, `element_status_codes` (the statuses an element's status takes, `[{code, title}]`; `not_started`, `in_progress`, `installed`, `inspected` and `deviation` unless the template names its own) and the shipped `presets`. The neutral template until a manager sets one. `sv-exempel`'s status codes are S0 to S3 and A, and the Swedish stages' documents FU (förfrågningsunderlag), BL (bygglovshandling), BH (bygghandling) and RH (relationshandling) |
| `GET …/teams` | With `teams` in `parts` (F289 a): the project's teams for every member, `{items: [{team_id, name, mine}], total}` by name, `mine` when the caller is in the team or responsible for it, so that the one who makes a container or an information model names its team. Not the members, which a manager reads under `/manage/1.0/projects/{project_id}/teams` |
| `PUT …/container-template` | A manager's: `{"preset": "sv-exempel"}` or `{"template": {…}}`; `If-Match` with a stale ETag gives 412 |
| `GET …/containers` | The containers a member sees: `path` (itself and what is below), `container_type`, `classification`, `team_id`; with `search` in `parts` also `q` (1 to 200 characters of text in the title, description or information identifier, any case; text, not a pattern), `state`, `status` and `revision` (the code, such as `P01`) of the latest revision the caller sees, and `field=name:code`, repeated for each field of the identifier (400 with `field: "field"` otherwise); with `search_sha256` in `parts` also `sha256`, 64 hexadecimal characters, of the file in the latest version the caller sees, to tell whether a file is in the project already; all of them together. `$top` (at most 1000) and `$skip`, `X-Total-Count`, `Link: rel="next"`, and an `ETag` that answers `If-None-Match` with 304 |
| `GET …/containers/{document_id}` | One container, with an `ETag` |
| `PATCH …/containers/{document_id}` | An editor or a manager changes `fields`, `title`, `description`, `container_type`, `classification` or `path` (moving it); a manager also `team_id`. `If-Match` with the container's ETag is required: 428 without it, 412 when it is stale |
| `POST …/containers` | An editor or a manager creates a container with a `title` and the fields of a `PATCH`, and `file: {file_name, size_in_bytes}` and `message` for its first version. 201 with `Location` and `{container, upload}`: `upload` is the Documents API's instructions (`documents_to_upload` with the parts, `upload_completion` and `upload_cancellation`), for the user's own token and without the browser step. Without `file` the container is empty until a version is uploaded. The team is the uploader's one team; in a project with teams, one who is in several or in none names `team_id` (400 otherwise) |
| `POST …/containers/{document_id}/versions` | The instructions for the next version: `{file, base_version_index?, message?}` with `If-Match`; merging and 412 as in the Documents API. Answers with the container's `ETag` |
| `POST …/containers/{document_id}/transitions` | `{to, outcome?, reason?, status?}` with `If-Match`: `shared` from `wip` (an editor or a manager, when the revision has a version), `published` from `shared` (a manager), and `wip` after a shared or published revision, which opens a new one. `outcome: "rejected"` is kept in the journal and moves nothing. Answers with the container and its new `ETag`; 409 with `state` when the state does not allow the move |
| `GET …/containers/{document_id}/revisions` | The revisions, the oldest first: `revision_id`, `number`, `code`, `status`, `state`, when and by whom they were made and changed, and `version_indexes` |
| `GET …/containers/{document_id}/journal` | Who moved the container's revisions and when, the oldest first, for every member (outside the team only the moves out of `wip`): `at`, `username`, `action` (`created`, `opened`, `transition`, `rejected`, `migrated`, `closed`, `reopened`, `locked`, `unlocked`, `signed`, `decided`, `trashed`, `restored`, `made_open`, `withdrawn`), `from_state`, `to_state`, `revision_number`, `code`, `status`, `outcome`, `reason`, `version_index`, `commit` and `tag`; `$top` and `$skip` |
| `PUT …/containers/{document_id}/lock` | With `lock` in `parts`: the container's team or a manager, with an editor's role, takes the lock with `{minutes?, note?}` (240 minutes when left out, 1 to 1440; `note` at most 200 characters), and the holder renews it the same way. Answers with the container and its new `ETag`; 423 when someone else holds it |
| `DELETE …/containers/{document_id}/lock` | The holder releases the lock, or a manager releases anyone's; 403 for anyone else. Answers with the container and its new `ETag`, also when there was no lock |
| `POST …/containers/{document_id}/trash` | With `trash` in `parts`, and in the container's `actions` where the caller may now: a manager puts a document that ended up in the wrong place in the trash, under `If-Match`, with `{reason?}` (1,000 characters); 204. Nobody finds it in any API until it is taken back, and its versions, checksums and journal are kept. 409 with `reason` `published`, `decided`, `handed_over`, `open` (it is openly available; withdraw it first) or `in_use` (models are checked against it), 423 while someone else holds its lock |
| `GET …/projects/{project_id}/trash` | What is in the trash, for a manager: `document_id`, `title`, `information_id`, `file_name`, `versions`, `size_in_bytes`, `trashed_at`, `trashed_by` and `reason`, the latest first |
| `POST …/projects/{project_id}/trash/{document_id}/restore` | A manager takes the document back; answers with the container and its `ETag`. 409 with `field` `information_id` when another container has its identifier by now |
| `POST …/containers/{document_id}/revisions/{revision_id}/signature` | With `revision_signature` in `parts` (ADR 0039): a manager has a `shared` or `published` revision signed; no body. 201 with `{key_id, algorithm, signed, signature, signed_at}`; 409 for a revision in `wip` or one signed in its state already (a revision signed when shared is signed anew when published). `signed` is RFC 8785's canonical JSON of `{kind: "container_revision_status", v: 1, server, project_id, document_id, information_id, revision_id, revision_number, code, status, state, version_index, files: [{file_name, sha256}], user: {id, name}, key_id, signed_at}`, all from the server's record; the journal gets `signed` |
| `GET …/containers/{document_id}/revisions/{revision_id}/signature` | The revision's latest signature, for every member who sees the revision; 404 before it is signed. Verify Ed25519 over `signed` with the key of `key_id` from `GET /documents/1.0/signing-key`, and check `kind` first: a text without `kind` is a control plan's verifikat |
| `POST …/containers/{document_id}/revisions/{revision_id}/decision` | With `decision` in `parts` (F277 a): a manager records the authority's decision on the revision that was submitted, once, under `If-Match` with the container's ETag (428 without, 412 when stale): `{case_number, outcome, decided_on, authority, note?}`, `outcome` one of `granted`, `refused` and `supplement_requested`, `decided_on` a day (`YYYY-MM-DD`), `case_number` up to 100 characters, `authority` up to 200, `note` up to 4000. 201 with `Location` and the five fields, `decided_by`, `recorded_at` and `signature` (`{key_id, algorithm, signed, signature, signed_at}`); 409 `conflict` when the revision has a decision. The server signs it as a revision's status, with `kind` `container_revision_decision` and the revision's `information_id`, `revision_id`, `revision_number`, `code` and `status` beside the decision's fields; the journal gets `decided` with `outcome` |
| `GET …/containers/{document_id}/revisions/{revision_id}/decision` | The decision, for every member who sees the revision; 404 before one is recorded |
| `GET /documents/1.0/jwks` | The same keys as a JWK Set (RFC 7517, `application/jwk-set+json`), without a sign-in, each `{kty: "OKP", crv: "Ed25519", x, kid, use: "sig", alg: "EdDSA"}`; a retired key stays, since it verifies older signatures. It verifies the server's JWS signatures (F266 d): compact, with the payload attached and the protected header exactly `{"alg":"EdDSA","kid","typ":"JOSE","cty":"application/json"}`, the payload RFC 8785 JSON with `v` and `kind`. Announced as `jwks_url` |
| `GET …/type-libraries?container_id=` | With `type_libraries` in `parts`: the type libraries the caller reaches, the project's, its asset's and organisation's, the server's and the caller's own, and with `container_id` (a container the caller sees) also its team's and its file's, the file's first and the server's last. Each with `id`, `level` (`file`, `user`, `team`, `project`, `asset`, `organisation`, `server`), `name`, `version` (the latest the caller sees), `types` (how many, or null while unread or without the IFC-DB module), `updated_at`, `document_id`, `team_id`, `container_id`, `organisation_id`, `asset_id`, `file` (`file_name`, `size_in_bytes`, `sha256`) and `links` (`types`, and `file`: the Documents API's download for a container's library, `…/type-libraries/{library_id}/file` for an uploaded one) (ADR 0038) |
| `GET …/type-libraries/{library_id}/file` | The file of the latest version of an uploaded library the caller reaches, with its SHA-256 as the `ETag`, and 304 when `If-None-Match` names it; 404 for a container's library, which the Documents API gives |
| `GET …/type-libraries/{library_id}/types` | The library's types, each with `guid`, `name`, `ifc_class`, `predefined_type`, `description` and `preview` (`{gltf_url}`, or null for a type without a shape of its own, such as a wall type of layers alone), in the file's order: data, never instructions. 404 for a library not reached from `container_id` (or the project), and without the IFC-DB module |
| `GET …/type-libraries/{library_id}/types/{guid}/preview.glb?container_id=` | The type's shape as binary glTF 2.0 (`model/gltf-binary`): its Body RepresentationMaps in metres, Y up, a primitive per surface colour, and no text of the file; drawn in a process of its own, at most 500,000 triangles. `ETag` from the version's SHA-256 and the GlobalId, 304 when `If-None-Match` names it, `Cache-Control: private, max-age=86400`. 404 for a library not reached, a GlobalId that names no type of it, a type without a shape, and without the IFC-DB module |
| `POST …/type-libraries` | `{document_id, level, team_id?, container_id?}`: an IFC container becomes a library at `project` (a manager), `team` (with `team_id`; the team's responsible or a manager) or `file` (with `container_id`, another container; whoever may change it). 201; 409 when it is that library already; 400 for a container that is no IFC file or a level without its team or container; at most 200 per project |
| `DELETE …/type-libraries/{library_id}` | Removed by who keeps its level. The container stays, and so do the types models took from it. 204 |
| `GET`/`POST /documents/1.0/organisations/{organisation_id}/type-libraries?name=` | The organisation's uploaded libraries for its members, each with `id`, `level`, `name`, `organisation_id`, `version` and `versions` (`version`, `file_name`, `size_in_bytes`, `sha256`, `uploaded_at`, the newest first); a manager uploads a new one with the file as the body and its name in `Content-Disposition` (`.ifc` or `.ifczip`; 400 with `field: "file"` otherwise). The files of the projects linked to the organisation reach it. At most 200 per organisation and 5 GiB together; 413 past them |
| `POST …/organisations/{organisation_id}/type-libraries/{library_id}/versions` · `DELETE …/{library_id}` | The next version, the earlier ones kept (at most 100; 409 past them), or the library removed with its versions and their files; for the managers |
| `GET`/`POST /documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries?name=` · `POST …/{library_id}/versions` · `DELETE …/{library_id}` | The same for one of the organisation's assets, each with `asset_id` too: its members read, its managers keep them, and the files of the projects linked to the asset reach them, after the project's and before the organisation's. 404 for an asset that is not the organisation's. At most 100 per asset and 2 GiB together. Announced as `asset_type_libraries_url` |
| `GET`/`POST /documents/1.0/users/me/type-libraries?name=` · `POST …/{library_id}/versions` · `DELETE …/{library_id}` | The same for the caller's own libraries, which the caller's change sets reach in every project the caller is a member of, and nobody else's; at most 20 and 500 MiB together |

A container in the list:

```json
{
  "document_id": "3f0c…",
  "information_id": "PRJ-ARK-M-0001",
  "fields": {"project": "PRJ", "originator": "ARK", "type": "M", "number": "0001"},
  "title": "Architectural model",
  "description": "",
  "container_type": "model",
  "classification": null,
  "path": "/Models/Architecture",
  "team": {"team_id": "…", "name": "Architecture"},
  "latest_version": {"version_index": 4, "commit": "9b1e…",
                     "files": [{"file_name": "ark.ifc", "size_in_bytes": 1048576, "sha256": "…"}]},
  "revision": {"revision_id": "…", "number": 2, "code": "P01", "status": "S1", "state": "shared"},
  "actions": ["update", "upload", "revise", "lock"],
  "lock": null,
  "links": {"document_versions": "https://cde.example/documents/1.0/documents/3f0c…/versions"}
}
```

`actions` says what the caller may do with it. The fields are held to the template: a value outside a field's code
list, a running number of the wrong length, a type the template does not list, or a path with an empty segment, `.`
or `..` is 400 naming what is wrong, and an information identifier another container of the project has is 409. A
document uploaded through the Documents API has no identifier until its fields are set, and its path is `/`.

`revision` is the container's latest revision, and `actions` can be `update`, `upload`, `share`, `publish` and
`revise`. A revision in `wip` takes new versions. A version of a revision in `shared` or `published`, also through the
Documents API 1.0, opens a new revision in `wip`, so that what was shared never changes. The revision code follows the
template's revision rule: `P01`, `P02` … when a revision is shared and `C01`, `C02` … when it is published. The
publication (`…/versions/{n}/publication`) moves the revision to `published`, through `shared` when it was in `wip`.
When the server keeps a repository per project, a shared or published version's commit gets an annotated tag,
`containers/{document_id}/{code}-{state}`, which the journal names. Documents from before the revisions became one
revision in `shared`, or in `published` where a version was published.

With `team_visibility` a revision in `wip` is its container's team's (K9, K14). A container gets the team of the member
who makes it, when that member is in exactly one team; a container without a team is the whole project's. Its
versions in `wip` are seen only by the team (its members and its responsible) and the project's managers, everywhere
the server shows a version: the Documents API, the containers, the BCF `files_information`, the IFC routes, the
history, the geodata and the MCP tools. Anyone else in the project sees the container once a revision is shared, and
then only its shared and published versions; the journal shows them only the moves out of `wip`. Only the team and
the managers add versions to it, through either API, and only they approve a change set into it (403 otherwise); a
precheck is read only by its author and the managers. This holds for uploads through the Documents API 1.0 too: in a
project with teams, a new document is its uploader's team's work in progress until it is shared.

With `lock` in `parts`, a container carries `lock`: `null`, or `{held_by, since, until, note, mine}` while someone
holds it, and `actions` has `lock` for whoever may write and `unlock` for the holder and the managers. While someone
else holds it, every write to the container through this extension (`PATCH`, `…/versions`, `…/transitions`,
`…/requirements` and taking the lock), and a revert, an approval of a change proposal or a new version as a STEP
patch of the same document, is 423 `locked` with `field: "lock"`, `held_by` and `until`, before `If-Match`
is looked at, and the caller's `actions` holds no write; this holds for the managers too, who release the lock first.
The journal has `locked` (the note in `reason`) and `unlocked` (`outcome` `released` or `overridden`); renewing it is
not journalled. A lock binds nobody once `until` has passed. The Documents API 1.0 does not look at the lock.
Every document of a project is a container, also one without a team or a revision, so this is how any document is locked.

With `information_models` in `parts`, the containers make up information models (K16): a model is the project's,
with a name, a description and a responsible team, and any container can be in several models, whatever its files
(IFC models, GeoPackage and GeoJSON layers, drawings). Membership belongs to the container, not to its revision: it
changes without a new revision, and each change is in the model's journal. `information_models_url` and
`information_model_url` are the addresses:

| Route | What it does |
|---|---|
| `GET …/information-models` | The project's models by name, for every member: `model_id`, `name`, `description`, `team`, `member_count`, `created_at`, `created_by`, `updated_at`, `updated_by` and `actions` (`update`, `add`, `remove`, `delete`); `$top`, `$skip`, `X-Total-Count`, `Link`, ETag and 304 |
| `POST …/information-models` | `{name, description?, team_id?}` by an editor or a manager; the team as a container's. 201 with `Location`, the model and its `ETag`; 409 `conflict` with `field: "name"` when the project has a model of that name |
| `GET …/information-models/{model_id}` | The model with `members`: `document_id`, `information_id`, `title`, `container_type`, `path`, `revision`, `latest_version`, `added_at`, `added_by` |
| `PATCH …/information-models/{model_id}` | `{name?, description?, team_id?}` under `If-Match`; the team by a manager only |
| `PUT`/`DELETE …/information-models/{model_id}/members/{document_id}` | A container in or out, under `If-Match`; the answer is the model with its new `ETag`, and one already there keeps it |
| `DELETE …/information-models/{model_id}` | A manager deletes the model under `If-Match` (204); its containers stay |
| `POST …/information-models/{model_id}/publication` | With `model_publication` in `parts`: a manager publishes shared containers of the model together, all or none: `{containers: [{document_id, etag, status?}], reason?, dry_run?}`, 1 to 200, each with the ETag that was read. 200 with `published` (`document_id`, `revision` and the new `etag`) and `left_out`, the model's other containers with `state` and `code` (`not_named`, `not_shared` or `already_published`). 409 `conflict` with `field: "containers"` and `containers`, each with `document_id`, `code` (`changed`, `locked`, `not_shared` or `not_in_model`) and `message`, and then nothing is published. With `dry_run` the answer is the same but for `etag`, which is `null`, and nothing is written |
| `GET …/information-models/{model_id}/journal` | `at`, `username`, `action` (`created`, `changed`, `added`, `removed`) and `document_id`, the oldest first |
| `POST …/information-models/{model_id}/element-status` | With `element_status` in `parts` (F278 a): a performer or any role above records an element's status on site, `{global_id, status, at, client_id, note?}`: the element's IFC GlobalId (22 characters), a status of the template's `element_status_codes` (400 `validation_error` for another), when it came to have it (`at`, with an offset; stored in UTC), a UUID v4 the client makes and `note` up to 4000 characters. 201 with the entry; the same `client_id` from the same writer again answers 200 with the entry already recorded and adds nothing, so a client that lost the answer sends it again. Entries are only added: a later status is a new entry |
| `POST …/information-models/{model_id}/element-status/batch` | With `element_status_batch` in `parts`: `{items: [...]}`, 1 to 500 entries as above, in one call. 200 with `items`, one answer for each in the same order: `client_id` and `result`, `recorded` or `present` (the `client_id` was recorded already) with the `entry`, or `refused` with `field` and `message` for a status the template lacks, which stops none of the others. An entry of the wrong form is 400 for the whole call, and then nothing is recorded |
| `GET …/information-models/{model_id}/element-status` | `{items, next}` in the order recorded, for every member, each item `{global_id, status, at, recorded_at, by, team_id, team_name, note}`; `by` is the writer's user name and `team_id` the writer's team when the writer is in one alone. `?since=` with an earlier `next` gives what came after it, `?limit=` up to 1000 |

The model's team and the managers change it, and any editor when it has no team. A member sees in a model only the
containers it may see, in `members`, `member_count` and the journal alike, and the ETag is of what the caller sees.
A container's own answer (`GET …/containers/{document_id}`) names its models in `information_models`. A container that
is deleted leaves its models without a journal row; one the caller can no longer see only drops out of its view.

With `requirements` in `parts`, the containers carry information requirements (K15). A requirement is there only
where its owner is: the project's (`PIR`) or a team's as the appointed party (`EIR`); those of organisations and
assets (OIR, AIR) come later. Each has a check, which names the file types it is for: `ifc_schema` (the IFC schema
without issues), `step` (the file reads as STEP), `gherkin` (buildingSMART's rules without errors) and `ids` (no
failing specification of one of the project's IDS containers), all four for IFC (`.ifc`, `.ifczip`); a server with
the geodata module also has three for GeoPackage and GeoJSON (see below). `check_kinds` in the capabilities lists the
checks the server offers, each with its file types. A requirement
reaches the containers of its scope, as ISO 19650 has it: a PIR every container of the project, an EIR its team's,
either narrowed by `container_types` and `classifications` where it names them. `requirements_url`,
`requirement_url` and `container_requirements_url` are the addresses:

| Route | What it does |
|---|---|
| `GET …/information-requirements` | The project's requirements, PIR before EIR, by code, for every member: `requirement_id`, `level`, `team`, `code`, `title`, `description`, `check` (`kind`, `ids_document_id` for `ids`), `file_types`, `container_types`, `classifications`, `retired`, `retired_at`, `created_at`, `created_by`, `updated_at`, `updated_by` and `actions` (`update`, `retire`); `?retired=true` with the retired ones; `$top`, `$skip`, `X-Total-Count`, `Link`, ETag and 304 |
| `POST …/information-requirements` | `{level, team_id (EIR only), code, title, description?, check, container_types?, classifications?}` by a manager. 201 with `Location`, the requirement and its `ETag`; 409 `conflict` with `field: "code"` when the project has one with that code, retired ones included |
| `GET`/`PATCH …/information-requirements/{requirement_id}` | One; a manager changes it under `If-Match`, and revisions in `wip` follow it |
| `DELETE …/information-requirements/{requirement_id}` | A manager retires it under `If-Match` (204): revisions in `wip` no longer have it, frozen ones keep their copy |
| `GET …/containers/{document_id}/requirements[?revision=n]` | The requirements of the latest revision the caller sees, or of revision `n`: `{revision: {number, code, state}, frozen, frozen_at, requirements}`, each with `requirement_id`, `level`, `code`, `title`, `check`, `file_types`, `source` (`scope`, `added`), `applies`, `reason`, `status`, `detail`, `checked_at` and `version_index`. The `ETag` is the container's |
| `PUT …/containers/{document_id}/requirements/{requirement_id}` | `{applies, reason?}` under the container's `If-Match`, by the container's team or a manager while the revision is in `wip` (`requirements` in its `actions`); `reason` is required when `applies` is false, and outside `wip` the answer is 409 with `state`. The answer is as `GET`, with the container's new `ETag`; a choice that changes nothing keeps it |

`status` is judged on the latest check of the revision's latest version: `passed`, `failed` (with a short `detail`:
the number of schema issues or rule errors, or the failing specifications' names), `not_checked` (no version yet, a
check not finished or not made, no gherkin rules on the server, or no IDS check yet, or one against an older version of the IDS)
and `not_applicable` for a file type the check is not for. A requirement taken out stays in the list with `applies:
false` and its reason. Each choice is a row in the container's journal (`requirement_added`, `requirement_removed`,
with `requirement_id` and `reason`), and sets the revision's `changed_at`, so that the container's `ETag` changes.
When the revision is shared its set is frozen on it with each requirement as it was and its result then
(`frozen: true`); a new revision inherits the additions and the removals. Each container in the list and in its own
answer has `requirements_summary`: how many of its requirements that apply are `passed`, `failed`, `not_checked` and
`not_applicable`, and how many were `removed`, for the latest revision the caller sees. An IDS container the caller
may not see is not named, and its requirement is `not_checked` for that caller.

The geodata module's checks are judged on what it read of the file (`.gpkg`, `.geojson`), a few minutes after the
upload; until then they are `not_checked`:

| `check` | Passed when |
|---|---|
| `{"kind": "geodata_readable"}` | The module read the file; `failed` with its reason when it could not |
| `{"kind": "geodata_crs", "crs": "EPSG:3006"}` | Each layer's own coordinate system, the file's before the server's transform, is that one; `failed` lists the others, `name (EPSG:3010)`. `crs` may be given as `EPSG:3006`, `3006`, the OGC URN or the OGC URI, and is kept as `EPSG:3006` |
| `{"kind": "geodata_layers", "layers": [{"name": "plangrans", "fields": ["id"]}]}` | The file has each of the 1–50 layers with at least its 0–100 fields, names as written; `failed` lists what is missing, `layer plangrans; field id in egenskapsgrans` |
| `{"kind": "detaljplan_natspec", "version": "4.1"}` | A `.geojson` file that is a detailed plan of Lantmäteriet's national specification Detaljplan 4.1 (its `FeatureCollection` has `"feature:mediatyp": "application/vnd.lm.detaljplan.v4+json"`) breaks none of the requirements that stop a delivery to the national geodata platform; `failed` lists them, `stop: DP-0003 (<object identity>)`. Warnings alone pass, listed as `warning: DP-Krav-0013 (…)` (F249 a). A file that is no detailed plan fails |
| `{"kind": "oversiktsplan_natspec", "version": "1.0"}` | The same of a comprehensive plan of Lantmäteriet's national specification Översiktsplan 1.0 (`"feature:mediatyp": "application/vnd.lm.oversiktsplan.v2+json"`): `stop: OP-JSON-042 (<object identity>)` for what the exchange model or its schema demands, `warning: OP-055 (…)` for the rest. A file the module could not read fails with the reason |

`geodata_crs` and `geodata_layers` are `not_checked` with `the file could not be read` when the module could not read
it. The options are part of `check` in a requirement, in a container's entry and in a frozen entry; a `PATCH` with a
new `check` changes them. A check the server does not offer, or options that do not hold, answer 400 with
`field: "check"`.

A detailed plan's requirements, their ids (`DP-Krav-0002`, `DP-0002`, `BAS-006` …), levels (`stop` or `warning`),
words in Swedish and English and sources are in
[`dataregium/geo/natspec-detaljplan-4.1.json`](../../dataregium/geo/natspec-detaljplan-4.1.json); `checked: false` marks
those the server does not check, and `needs: "catalogue"` the one it checks only where the installation has fetched
Boverket's catalogue of plan provisions: `DP-Krav-0017`, a provision's reference and wording as the catalogue has them.
The operator fetches the current release from Boverket's API with `dataregium geo catalogue --accept-terms`, accepting
Boverket's terms for the installation, and runs it again for a newer one; the server never asks Boverket while it
checks a plan. The plan's
plans and provisions become the layers `detaljplan` and `planbestammelse` of the geodata module, and a finding names
an object by its identity, never by its text.

A comprehensive plan of the national specification Översiktsplan (`"feature:mediatyp":
"application/vnd.lm.oversiktsplan.v2+json"`) becomes the layers `oversiktsplan`, `beslut` and `innehall`: the plan and
its decisions without geometry, the contents with theirs. Contents in a second projection get a layer of their own,
`innehall_3006`. A catalogue value is given as its word. A geometry that is not the specification's makes
`geodata_readable` fail with the object's place in the file. `innehallsgrupp` is the catalogue's group of a
content's type. The requirements of `oversiktsplan_natspec` are in
[`dataregium/geo/natspec-oversiktsplan-1.0.json`](../../dataregium/geo/natspec-oversiktsplan-1.0.json), in the same form;
what they need of Boverket's ÖP catalogue, of earlier versions or of the municipality's other plans is not checked.

With `organisations` in `parts`, requirements also come from the organisation a project is for (OIR) and from its
asset (AIR). The server's administrator keeps the organisations and their assets, makes users `member` or `manager`
of them, and links a project to an organisation and, optionally, one of its assets (section 7). An organisation's
managers keep its OIR and its assets' AIR; these reach every container of the organisation's projects (OIR) or of the
asset's projects (AIR), narrowed by `container_types` and `classifications`, and behave as a PIR does: the team takes
one out with a reason in `wip`, sharing freezes them, and `requirements_summary` counts them. Their checks are those
of `check_kinds` but `ids`. An organisation's manager sees its requirements, never its
projects' content or results.

| Route | What it does |
|---|---|
| `GET /documents/1.0/organisations` | The caller's organisations by name: `organisation_id`, `name`, `description`, `role` (`member`, `manager`), `assets` (`asset_id`, `name`, `description`) and `actions` (`requirements` for a manager); `$top`, `$skip`, `X-Total-Count`, `Link`, ETag and 304 |
| `GET /documents/1.0/organisations/{organisation_id}` | One, for its members (404 otherwise) |
| `GET`/`POST …/organisations/{organisation_id}/information-requirements` | Its OIR and AIR, OIR first, by code, for its members, `?retired=true` with the retired; a manager makes one with `{level: "OIR"\|"AIR", asset_id (AIR only), code, title, description?, check: {kind}, container_types?, classifications?}`. 400 with `field: "asset_id"` for an AIR without one of the organisation's assets or an OIR with one, `field: "check"` for a `check.ids_document_id` (the organisation holds its own file, below); 409 with `field: "code"` |
| `GET`/`PATCH`/`DELETE …/information-requirements/{requirement_id}` | As a project's: an `ETag` on `GET`, changed and retired by a manager under `If-Match` |
| `PUT …/information-requirements/{requirement_id}/ids` | A manager puts the IDS file of an `ids` requirement, the body as it is (`application/xml`, the name in `Content-Disposition`, `filename*` for UTF-8, at most 10 MiB), under the requirement's `If-Match` (428, 412); 400 with `field: "body"` for a body that is no IDS, 413 when too large, 409 when retired. The answer is the requirement with its new `ETag`; the latest version of each IFC document of the projects it reaches is checked again, at most 500 |
| `GET …/information-requirements/{requirement_id}/ids` | The file, for the organisation's members; the `ETag` is its SHA-256, with 304; 404 before a file |
| `GET /documents/1.0/projects/{project_id}/organisation` | `{organisation, asset}`, each `null` or `{…_id, name}`, for every member of the project |

Every requirement entry, the project's list and a container's, carries `organisation` and `asset` (`null` for a PIR or
an EIR). A project's list has its organisation's OIR and its asset's AIR, OIR, AIR, PIR, EIR by code, with `actions:
[]`: they are changed in the organisation.

An OIR or AIR of the kind `ids` holds its own IDS file: its `check` is `{kind: "ids", ids_file: null | {name, sha256,
size, uploaded_at, url}}`, with `url` in the organisation's lists only, since a project's member need not be one of the
organisation's. A container's entry follows the latest check of its file: `passed` or `failed` with the failed
specifications, and `not_checked` while the file has not been checked against the requirement's file as it is now.
Changing the kind lets the file go.

With `handover` in `parts`, a manager closes a finished project and hands it over to operation (K17). The latest
revision of each container goes to the project's asset when it is published; a container whose latest revision is
still in `wip` or `shared` is kept as it stands and named in `not_handed_over`. With `model_id` only that information
model's containers are handed over. A project without an asset is archived alone. After the closing every member acts
as a viewer everywhere in the project (BCF, the containers, the control plans, the geodata, the modelling operations):
the `actions` lists are empty and every change answers 403, while reading is as it was. A performer no longer reaches
the project. Each container's journal gets `action: "closed"` with `outcome` `handed_over` or `archived`, and
`reopened` if a server administrator opens the project again; what was handed over stays handed over. Every container
answer and each project of `GET /kpl/1.0/projects` carry `handover_state`: `open`, `closed`, or `expired` once
`retain_until` has passed. The server never deletes an expired project by itself; the administrator does.

| Route | What it does |
|---|---|
| `GET …/projects/{project_id}/handover` | For every member, with an `ETag`: `state`, `closed_at`, `closed_by`, `retain_until`, `reason`, `asset_id`, `model_id`, `reopened_at` (all of the latest closing, `null` before the first; the project's asset now is in `project_organisation_url`), `handed_over` (`document_id`, `information_id`, `title`, `revision_number`, `code`), `not_handed_over` (`document_id`, `information_id`, `title`, `state`), each the containers the caller sees, and `actions` (`close` for a manager of an open project) |
| `POST …/projects/{project_id}/handover` | A manager closes the project with `{retain_until: "YYYY-MM-DD", reason?, model_id?}` and `If-Match`: 428 without it, 412 with `field: "If-Match"` when it is stale, 400 with `field: "retain_until"` for a date before today, more than 100 years on or not a date, and `field: "model_id"` for a model that is not the project's; 403 for anyone else. The answer is as `GET` |
| `GET /documents/1.0/organisations/{organisation_id}/assets/{asset_id}/information` | What the asset has been handed from every project closed on it, for the organisation's members (404 for anyone else): `project` (`project_id`, `name`, `closed_at`), `document_id`, `information_id`, `title`, `container_type`, `classification`, `revision_number`, `code`, `version_index`, `handed_over_at`, `file` (`file_name`, `size_in_bytes`, `sha256`) and `links.download`; `$top`, `$skip`, `X-Total-Count`, `Link` |
| `GET …/assets/{asset_id}/information/{document_id}/download` | The handed-over version's file, for the organisation's members |

### Open files (extension)

With `open_files` enabled in the capabilities document (`DATAREGIUM_OPEN_FILES_ENABLED`, off by default, ADR 0046), a project's manager can make one version of a document openly available, as a file anyone may fetch. The decision holds for that version only, never for a later one, and nothing else of the project is told.

| Call | What it does |
|---|---|
| `GET …/documents/{document_id}/versions/{version_index}/open` | For a manager: `open` (the open file or null), `licences` (SPDX id and address) and `people`, the names and contact details found in an IFC file, null for a file the server does not read |
| `PUT …/documents/{document_id}/versions/{version_index}/open` | `{licence, confirm: true, title?, people?}`, `licence` one of `CC-BY-4.0`, `CC-BY-SA-4.0` and `CC0-1.0`. 201 with the open file; 409 with `reason` `open` when it is open already, and `people` with the names when the file gives any and `people` is not true. The journal gets `made_open` |
| `DELETE …/documents/{document_id}/versions/{version_index}/open` | Withdraws it: the address answers 404 at once, and copies already fetched remain; 204. The journal gets `withdrawn` |
| `GET …/projects/{project_id}/open-files` | What the project has open, for a manager, the latest first |
| `GET /open/{open_id}/about` | Without signing in: `id`, `title`, `file_name`, `size_in_bytes`, `sha256`, `licence`, `licence_url`, `opened_at`, `url` (the page to share) and `file_url` |
| `GET /open/{open_id}/file` | Without signing in: the file, whole or the part `Range` asks for, with `Content-Length`, `Content-Disposition`, the SHA-256 as `ETag` and the licence in `Link` |

The two last answer `Access-Control-Allow-Origin: *`, so a web page on any origin, also one opened from a file, may read them; send no `Authorization`. An address takes 120 requests a minute from one client. Check the file against `sha256` when it has arrived.

The metadata of a version that is open has `open_url`, its page, and `open_licence`.

**A fixed address** (`open_files.latest`, ADR 0050) gives the version that was opened last, of an IDS or a type library. It is made before anything is open, so that it can be written in the file, for instance as the library's `Location`, and whoever has an older copy finds the new one.

| Call | What it does |
|---|---|
| `GET`, `HEAD /open/latest/{address_id}` | Without signing in: the file itself, with no redirect and the headers of `/open/{open_id}/file`. `If-None-Match` with the `ETag` gives 304. 404 while no version is open |
| `GET /open/latest/{address_id}/about` | As `/open/{open_id}/about`, of the version it gives now |
| `GET`, `PUT`, `DELETE …/documents/{document_id}/open-address` | The address of an IDS or of one of the project's type libraries: `id`, `url`, `about_url`, `every_version`, `made_at` and `open` (`version_index`, `title`, `licence`, `sha256`, `opened_at`, `url`, or null). Whoever sees the document reads it; a manager sends `PUT {every_version?, confirm?}`, again without changing the id, and 409 for another document |
| The same under `…/type-libraries/{library_id}/open-address` | That of an organisation's or an asset's uploaded library, for the organisation's managers |
| `GET`, `PUT`, `DELETE …/type-libraries/{library_id}/versions/{version_index}/open` | As for a document's version, for the organisation's managers |

Each new version is opened by itself, unless the publisher chooses `every_version` with `confirm: true`: then each one is public as soon as it is uploaded, a draft too, with the title and licence of the one opened last, from when a first has been opened, for as long as the document is an IDS or a type library; it can always be stopped with `{}` and the address removed. Tell whoever uploads: `every_version` says it beforehand, and `open_url` in the version's metadata, or `open` in an uploaded library's `versions`, afterwards. When the version opened last is withdrawn, the address gives the one before it that is still open. The server's own libraries are opened by an administrator on the administration's page. No tool of the MCP endpoint publishes anything.

### Geodata (extension)

When the server has the geodata module, the capabilities say so in
`extensions.geo`; without it the key is absent. The module reads each version of
a GeoPackage (`.gpkg`) or GeoJSON (`.geojson`) document a few minutes after it is uploaded, and serves
its layers as OGC API - Features - Part 1, read-only, with a token of the
`documents` scope, to the members of the project:

| Address | What it gives |
|---|---|
| `GET /geo/1.0/projects` | The signed-in user (`user`: `id`, `name`) and the projects they are a member of |
| `GET /geo/1.0/projects/{project_id}/` | The landing page, with the links to the API's definition, the conformance and the collections |
| `GET …/conformance` | Core, GeoJSON and OpenAPI 3.0 |
| `GET …/collections` | A collection for each layer of the latest version read of each GeoPackage document: `{document_id}.{layer}`; with `?model={model_id}` only those of an information model's member containers (`model_collections_url`), 404 for a model not in the project |
| `GET …/collections/{collection}/items` | Its objects as GeoJSON in CRS84: `limit` (1–10000, 1000), `bbox`, the next page through `rel="next"` |
| `GET …/collections/{collection}/items/{fid}` | One object |

Each version of a document that the module has read stays: `?version=` on a
collection, its items or an item reads that version (the Documents API's
`version_index`), and without it the latest is shown. A collection gives
`version_index`, `versions` (newest first), the links `predecessor-version`,
`successor-version` and `latest-version`, and `describedby` to the document's
version in the Documents API; an answer to `?version=` may be kept for an hour.
`fid_stable` says whether an object's `id` is the file's own key, which it keeps
from version to version while the tool that writes the file does, or a row
number. A query parameter the API does not define answers
400, and a project the caller is no member of 404.

`GET /geo/1.0/projects`, named in `extensions.geo.projects_url`, lets a client
find a project also on a server that has the geodata module but no OpenCDE
APIs, and so no Foundation API. Each project gives `project_id`, `name`, the
caller's `role`, `layers` (the number of collections), `last_import_at` (when the
module last finished reading a file, or `null`) and the links `self` to its
landing page and, where the module takes the files itself, `files`.

`…/collections/{collection}/queryables` gives the layer's fields as a JSON
Schema, and the items take `filter`, a Basic CQL2 condition in text
(`filter-lang=cql2-text`) on them: comparisons (`=`, `<>`, `<`, `<=`, `>`, `>=`)
with a string, a number, `TRUE` or `FALSE`, `IS [NOT] NULL`, `AND`, `OR`, `NOT`
and parentheses, as `dokumentavsnitt = 'natur' AND NOT (namn IS NULL)`. A name
that is no queryable, anything beyond Basic CQL2, or a filter over 4096
characters, 200 terms or 16 levels answers 400; the server turns the filter into
parameters alone, never into SQL text.

Each collection also has vector tiles, OGC API - Tiles in WebMercatorQuad, which
its link `http://www.opengis.net/def/rel/ogc/1.0/tilesets-vector` leads to:
`…/collections/{collection}/tiles/WebMercatorQuad` is the tileset's metadata,
with TileJSON's `minzoom`, `maxzoom`, `bounds` and `vector_layers`, and
`…/WebMercatorQuad/{tileMatrix}/{tileRow}/{tileCol}` a tile as MVT (levels 0–22,
an empty tile 204), its layer named as the collection's layer, `fid` as the id
and the properties as in the items. A tile holds at most 20,000 objects and says
`OGC-Tile-Thinned: true` when there were more. A tile of the latest version may
be kept by the browser and asked again by its ETag; the tiles have their own
rate limit, `DATAREGIUM_RATE_LIMIT_TILES` (3000 a minute and address).

A server without the OpenCDE module has no Documents API, and the geodata files
come in through the module's own way in; `extensions.geo.files.enabled` says
which. An editor or a manager of the project sends a file as the body of one
request, as `application/geopackage+sqlite3` or `application/geo+json`, which
its first bytes must be (415 otherwise), at most
`extensions.geo.files.max_size_in_bytes` (413):

| Address | What it does |
|---|---|
| `POST …/files?name=plankarta.gpkg` | A new file, its first version: 201 with `file_id`, `version_index`, `sha256`, `size_in_bytes`, `content_type`, `created_at`, `etag` and `state` `waiting`, the file at `Location` |
| `POST …/files/{file_id}/versions` | Its next version, of the same type |
| `GET …/files` | The files, each with its latest version |
| `GET …/files/{file_id}` | A file and its versions, newest first |
| `DELETE …/files/{file_id}` | The file, its versions and their layers: 204 |

A version's `state` is `waiting`, `running`, `done` or `failed` with `error`;
once read it gives its `bbox` in CRS84 and its `layers`, each with
`source_epsg`, `features` and its collection. `Content-Digest: sha-256=:…:`
(RFC 9530) or `?sha256=` makes a body with another digest 400, and an
`Idempotency-Key` gives the first 201 again for the same key and body within a
day, or 422 for another body. `DELETE` with `If-Match` (the file's `etag` or
the ETag of its `GET`) answers 412 when the file has changed. A collection's
`describedby` is then the file. Where the OpenCDE module is installed these
addresses answer 404, and the Documents API is the way in.

## 5. Correlating your log with the server's

Send an `X-Request-ID` header (1–128 characters of `A-Za-z0-9._-`) with every
request and the server echoes it in the response and binds it to its own log
lines; without one the server mints an id and returns it. The header is allowed
in CORS preflights and exposed to browser clients.

When the operator has turned on the request log (`DATAREGIUM_REQUEST_LOG_ENABLED`,
an extension outside the specifications), an administrator can see the server
side of every call at `/admin/requests`, and an administration client can read
the same entries as JSON:

```http
GET /admin/api/requests?client_id=<your client id>&since=2026-11-05T10:00:00Z&limit=200
Authorization: Bearer <token with the admin scope>
```

The token must carry the `admin` scope, which a client asks for explicitly
(`scope=profile bcf documents admin`), and the user must be an administrator.
Entries hold method, path, operation, status, timing, request id, byte counts
and the caller, never bodies or tokens. The JSON administration API is served
while `DATAREGIUM_ADMIN_API_ENABLED` is true (the default), independently of the
HTML administration; the capabilities document (§1) tells you whether it is on.

## 6. Errors

Every failure answers with the Foundation API 1.6 body, `{"message": "..."}`,
and never with stack traces or echoed input. As an extension, every error the
server shapes itself also carries a stable `code` that your application can
act on or translate, while `message` stays an English sentence for people:

```json
{"message": "This operation needs the 'admin' scope", "code": "insufficient_scope"}
```

A `400` also names the field that is wrong in `field` where the server can
tell: the body's or the query's field the first error is in, such as `title`,
`team_id` (a team the project lacks, or a container's or an information model's
team that cannot be told) or `ops` (a change set's step that is unknown or not
one the write tools make). Read `field` rather than the words of `message`,
which may change. `field` is a name, never what was sent, and a key the request
made up gets none:

```json
{"message": "the project has no such team", "code": "validation_error", "field": "team_id"}
```

The API document (`/openapi.json`) says `400` with this body for a request the
server cannot read, as the server answers, where FastAPI itself would say `422`.

| `code` | Status | When | What a client does |
|---|---|---|---|
| `validation_error` | 400 | The body or query failed validation, an OData expression could not be compiled, a value is not in the project's extensions, a `Content-Range` or upload instruction is wrong, a snapshot or bitmap is not PNG or JPEG; `message` names the field | Fix the request |
| `localhost_redirect` | 400 | A registration named `http://localhost` as a redirect URI, which this server does not allow | Register `http://127.0.0.1` instead, or tell the operator about `DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS` |
| `unauthenticated` | 401 | No bearer token | Sign in |
| `invalid_token` | 401 | The token is unknown, expired or revoked, or bound to the MCP endpoint (`WWW-Authenticate: Bearer error="invalid_token"`) | Refresh, then sign in again |
| `insufficient_scope` | 403 | The token lacks the scope the route needs, such as `admin` | Authorize again with that scope |
| `forbidden` | 403 | The user's role in the project does not allow the action (Foundation API 1.5), or the user is not an administrator on the administration API | Show the message |
| `own_proposal` | 403 | The caller proposed the change set, and in this project another person approves it (`approval_by_another`) | Say that someone else approves; hide the button when `may_approve` is false |
| `reauthentication_required` | 403 | A dangerous administration action and the sign-in is older than ten minutes | Authorize again, then repeat the call |
| `two_step_required` | 403 | An administration call by an administrator who has not turned two-step sign-in on, where the server asks it (`DATAREGIUM_TWO_STEP_FOR_ADMINS`, on by default except on the local engine) | Turn it on under `/account`, then repeat the call |
| `not_found` | 404 | No such resource, a resource outside the user's projects, or a feature that is off (registration, request log, administration API) | Show the message, refresh lists |
| `conflict` | 409 | A guid that already exists, or a duplicate link | Fetch again |
| `version_conflict` | 412 | The upload gave `base_version_index`, and the document already has a newer version, on a server that does not merge or with what both sides changed in `conflicts` and `conflict_details`; or a change set collides with what was changed since its base, in the same form, or cannot be merged on this server (`["*"]`) | Fetch the latest version, merge, and upload again |
| `ifc_validation_failed` | 422 | The project refuses files with validation errors, and the file has some; `report` in the body is the report's address | Show the report, let the user fix the file, and upload again |
| `dangling_reference` | 422 | An IFC file refers to instances it does not have, in every project (F287 a). `dangling` lists each reference (at most 1000, `dangling_count` when cut): `step_id`, `entity` and `guid` of the referring instance, `attribute` (the schema's name, such as `ObjectPlacement`), `missing` (the id it lacks), and `in_base` and `in_latest` (whether the base version and the latest have it). `origin` is `upload` for the file sent, which stays a day as a precheck at `report` where the IFC functions are on, or `merge` for the server's merge of it with the latest version | `upload`: show the list, let the user correct the file, and upload again; `merge`: fetch the latest version, merge locally and upload again |
| `base_changed` | 409 | A STEP patch's base version does not have the bytes `base.sha256` names | Send the whole file, or a patch on the latest version |
| `no_patch` | 409 | No STEP patch gives the one version of the other; `reason` says why | Fetch the whole file |
| `precondition_required` | 428 | The change needs `If-Match` with the `ETag` of the last `GET`; without a match it is 412 `version_conflict` | Read it again, and send its `ETag` |
| `invalid_patch` | 422 | A STEP patch is not in its form or does not fit its base; `field` names the place, such as `lines[17]` | Send the whole file |
| `patch_mismatch` | 422 | A STEP patch makes another file than the one `result_sha256` names | Send the whole file |
| `locked` | 423 | Someone else holds the container's lock; `field: "lock"`, `held_by` and `until` | Wait, or ask the holder or a manager to release it |
| `payload_too_large` | 413 | The request body is over the server's limit, or a BCF binary is over `max_image_bytes`/`max_upload_bytes` | Fix the request |
| `upload_too_large` | 413 | A chosen file or part is over the upload limit (`max_size_in_bytes` in the upload instructions) | Tell the user the limit |
| `rate_limited` | 429 | Too many requests from one address; `Retry-After` says when | Wait and retry |
| `internal_error` | 500 | An unexpected error; `message` is always "Internal server error" | Report with the `X-Request-ID` |
| `unavailable` | 503 | PostgreSQL or the graph database cannot be reached ("The database is not available right now"), or the graph is full | Retry later |

The list is closed: a code you do not know is treated like a missing one, and
you show `message`. Statuses the framework answers on its own (405, 415) carry
no code. The OAuth2 token endpoint keeps RFC 6749's own format
(`{"error": "invalid_grant", "error_description": "..."}`), as the
specification requires, so act on `error` there (`invalid_request`,
`invalid_client`, `invalid_grant`, `unauthorized_client`,
`unsupported_grant_type`, `invalid_scope`, `invalid_target`). The capabilities document (§1)
is served by every server that emits codes.

`GET /readyz` tells a client that waits whether the server's databases answer
again. A server without a graph (tiers 1 and 2) says `"graph": "none"` there: it
answers
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
and `503` with `{"status":"not_ready","graph":"none","store":"unavailable"}`
while PostgreSQL does not answer.

## 7. The administration API (extension)

An administration client (Dataspatium's Administration tab is the first)
reads what the pages under `/admin` show, as JSON under `/admin/api/`, with
a bearer token that holds the `admin` scope and belongs to an administrator.
The capabilities document says whether the API is on
(`extensions.admin_api`) and which version it has. Lists answer
`{"items": [...], "total": n}` and take `limit` (200 by default, at most
1000) plus `q` or `since` where noted; errors use the body of §6.

| Endpoint | Returns |
|---|---|
| `GET /admin/api/overview` | `version`, `uptime_s`, `dialect` (where the server's own data is: `postgres`, `neo4j` or `memgraph`), `graph_ok` (whether it answers), the counts `users`, `projects`, `clients`, `sessions`, `topics`, `documents`, `models`, and `request_log` (`enabled`, `rows`) |
| `GET /admin/api/users?q=&limit=` | users (`id`, `username`, `name`, `email`, `is_admin`, `disabled`, `must_change_password`, `created_at`, `last_sign_in_at`, `projects` as `[{project_id, role}]`); `q` searches user name, name and e-mail |
| `GET /admin/api/users/{id}` | one user; `projects` also carries the project `name` |
| `GET /admin/api/projects?q=` | projects with `members` (`user_id`, `username`, `role`), the counts `topics`, `documents`, `models`, and `ai_policy` and `approval_by_another` |
| `GET /admin/api/projects/{id}` | one project with its `extensions` as well |
| `GET /admin/api/clients` | clients (`client_id`, `name`, `description`, `url`, `public`, `dynamic`, `redirect_uris`, `disabled`, `created_at`, `expires_at`, `last_used_at`, `software_id`, `software_version`), never a secret |
| `GET /admin/api/clients/{id}` | one client |
| `GET /admin/api/sessions?user=&limit=` | one list of two kinds, `kind: "oauth2"` (a refresh-token family, `id` = family id) and `kind: "web"` (a browser session), each with `user_id`, `username`, `created_at`, `expires_at`, and `client_id`/`client_name`/`scope` or `ip` where they apply |
| `GET /admin/api/audit?type=&since=&limit=` | audit events with `at`, `type`, `actor` (user id), `client_id`, `ip`, `request_id` and parsed `details` |
| `GET /admin/api/requests?...` | the request log (§5) |
| `GET /admin/api/settings` | `public_url`, `environment`, `dynamic_client_registration`, `request_log`, `ifcgraph`, `cors_origins`, `dataspatium_url`, `graph_public_bolt_url`, the enabled `modules`, and every `DATAREGIUM_*` value of the Settings page under `raw`; secrets left out |
| `GET /admin/api/health` | `ok` and the `checks` (`name`, `ok`, `warning`, `detail`) of the Settings page |

Writes, with the same bodies the pages use (`PUT` and `PATCH` are accepted
alike; `name` is the full name, `full_name` works as well):

| Endpoint | Does |
|---|---|
| `POST /admin/api/users` `{username, password?, name?, email?, is_admin?, must_change_password?}` | creates a user; without `password` the answer carries `initial_password` once |
| `PUT /admin/api/users/{id}` `{name?, email?, disabled?, is_admin?}` | changes a user; disabling revokes the tokens; not for your own account |
| `DELETE /admin/api/users/{id}` | deletes a user with sessions and tokens (dangerous) |
| `POST /admin/api/users/{id}/reset-password` | sets a new password returned once, which the user must change (dangerous) |
| `POST /admin/api/projects` `{name, extensions?}` · `PUT /admin/api/projects/{id}` `{name?, extensions?, block_on_validation_errors?, ai_policy?, approval_by_another?}` | creates or changes a project |
| `DELETE /admin/api/projects/{id}` | deletes a project with everything in it (dangerous) |
| `GET /admin/api/projects/{id}/trash` · `DELETE …/trash/{document_id}` | the documents a manager has put in the trash, by name and size; removes one for good (dangerous): its versions, files, models and its part of the project's git history, so that later commits get new ids. The audit log keeps that it was there. 409 while the project has work under way. Backups and copies already taken still hold it |
| `PUT /admin/api/projects/{id}/members/{user_id}` `{role}` · `DELETE …/members/{user_id}` | sets or removes a member's role (viewer, commenter, performer, contributor, editor, manager) |
| `POST /admin/api/clients` `{name, redirect_uris, public?, description?, url?}` | registers a client; a confidential one gets `client_secret` once |
| `PUT /admin/api/clients/{id}` `{name?, description?, url?, redirect_uris?, disabled?}` | changes a client; disabling revokes its tokens |
| `POST /admin/api/clients/{id}/rotate-secret` | a new secret, returned once (dangerous) |
| `POST /admin/api/clients/{id}/revoke` · `DELETE /admin/api/clients/{id}` | revokes every token of the client · deletes the client with its tokens (dangerous) |
| `GET`/`POST /admin/api/organisations` `{name, description?}` · `GET`/`PATCH /admin/api/organisations/{id}` | organisations with their `members`, `teams`, `assets` and `projects` (with PostgreSQL); 409 with `field: "name"` for a name in use |
| `DELETE /admin/api/organisations/{id}` | deletes an organisation with its assets, members and teams; 409 while a project, a requirement or a type library names it (dangerous) |
| `PUT /admin/api/organisations/{id}/members/{user_id}` `{role: member\|manager}` · `DELETE …` · `PUT`/`DELETE …/teams/{team_id}` | sets or removes a member, or a team |
| `POST /admin/api/organisations/{id}/assets` `{name, description?}` · `PATCH /admin/api/assets/{id}` · `DELETE /admin/api/assets/{id}` | creates, changes or deletes an asset; deleting is 409 while a project, a requirement or a type library names it (dangerous) |
| `GET`/`POST /admin/api/type-libraries?name=` · `POST /admin/api/type-libraries/{id}/versions` · `DELETE /admin/api/type-libraries/{id}` | the server's type libraries, which every file of every project reaches, uploaded as the organisations' are (at most 200 and 10 GiB together); deleting removes the versions and their files (dangerous). The administration's page `/admin/cde/type-libraries` does the same from forms, the removal with the administrator's password |
| `GET`/`PUT /admin/api/projects/{id}/organisation` `{organisation_id, asset_id?}` | the project's organisation and asset; `null` for both unlinks it; 400 with `field` for an asset that is not the organisation's |
| `DELETE /admin/api/sessions/{id}` · `DELETE /admin/api/sessions?user=` | ends one session by the `id` of the listing · ends every session and token of a user |

Dangerous operations require a **fresh sign-in**: the token family's
`auth_time`, set when the user authenticated for the authorization code,
must be within the last ten minutes; a refresh never renews it. Otherwise
the answer is `403` with `code: reauthentication_required`, which a client
meets by running the authorization flow again (a pop-up sign-in) and
repeating the call. One-time values are returned exactly once and never
logged; every write leaves an audit event (`admin.*`) with the caller, the
client and the `X-Request-ID` of the call.

### Graph query (off by default)

When the operator sets `DATAREGIUM_GRAPH_QUERY_ENABLED=true` and the server's own
data is in the graph, not in PostgreSQL (ADR 0029), the capabilities
document announces `graph_query` with `url`, `max_rows` and
`timeout_seconds`, and administrators holding the `admin` scope may run
**reading** Cypher against the whole graph, the IFC graph included, without
the database port being published:

```http
POST /admin/api/graph/query
{"cypher": "MATCH (p:Project)<-[m:MEMBER_OF]-(u:User) RETURN p, m, u LIMIT 50", "params": {}}
```

```json
{"columns": ["p", "m", "u"],
 "rows": [[{"identity": "4:…:12", "labels": ["Project"], "properties": {"project_id": "…", "name": "Building permit"}},
           {"identity": "5:…:3", "type": "MEMBER_OF", "start": "4:…:7", "end": "4:…:12", "properties": {"role": "editor"}},
           {"identity": "4:…:7", "labels": ["User"], "properties": {"username": "editor"}}]],
 "truncated": false}
```

Rows carry JSON values: nodes as `{identity, labels, properties}`,
relationships as `{identity, type, start, end, properties}`, paths as
`{nodes, relationships, length}`, temporal values as ISO 8601 strings,
integers as numbers, points as `{srid, x, y, z}`, bytes as base64. The
statement runs in a read transaction; the server refuses writing clauses
and any procedure other than the schema procedures (`db.labels`,
`db.relationshipTypes`, `db.propertyKeys`, `db.schema.*`), refuses
statements and parameters that name a protected property (`password_hash`,
`secret_hash`, `token_hash`, `code_hash`), removes those properties from
every node, relationship and map in the answer and redacts any Argon2 hash
that reaches it another way. The answer stops after `max_rows` rows
(`truncated: true`) and the statement after `timeout_seconds`. A refused,
failed or stopped statement answers `400` with `code: validation_error` and
the reason, the database's own message included. Every call, refused or
not, leaves an audit event `admin.graph.query` with the first 500 characters
of the statement, never the parameters.

### Project administration by its managers (extension)

A `manager` of a project manages its members and their roles without being an
administrator. The token must carry the `project` scope, which a client asks
for explicitly; the role in each project decides, and a project the caller is
not a member of answers `404`. A member is added by exact user name, so that a
manager never lists the server's users, and is shown with user name, name and
role. A project keeps at least one manager (`409 conflict` otherwise). The name
changes through the BCF API's `PUT /bcf/3.0/projects/{project_id}`; deleting a
project stays with the administrators. Every write leaves an audit event
(`manage.*`). The capabilities document announces it as
`project_administration`.

| Call | What it does |
|---|---|
| `GET /manage/1.0/projects` | the projects the caller manages |
| `GET /manage/1.0/projects/{project_id}` | the project with `project_id`, `name`, `ai_policy` and `approval_by_another` |
| `PUT /manage/1.0/projects/{project_id}` | sets one or both of `{"ai_policy", "approval_by_another"}`: `local` or `cloud`; and whether another person than the proposer approves a change set |
| `GET /manage/1.0/projects/{project_id}/members` | the members with `user_id`, `username`, `name` and `role` |
| `POST /manage/1.0/projects/{project_id}/members` | adds `{"username", "role"}` (`201`), or sets the role of a member (`200`); `404` for no such user |
| `PUT /manage/1.0/projects/{project_id}/members/{user_id}` | sets `{"role"}`: `viewer`, `commenter`, `performer`, `contributor`, `editor` or `manager`; a `commenter` reads the project and comments, and a `performer`, who is no member, reaches only the BCF topics assigned to it, comments on them and sets their status (F228 a) |
| `DELETE /manage/1.0/projects/{project_id}/members/{user_id}` | removes the member |
| `GET /manage/1.0/projects/{project_id}/teams` | the teams with `team_id`, `name`, `responsible`, `members` and `ids_document_id` |
| `POST /manage/1.0/projects/{project_id}/teams` | makes a team of `{"name", "responsible", "members", "ids_document_id"}` (`201`); `400` when the responsible is not an `editor` or `manager` of the project, a member is not in it, or the document is no IDS of the project |
| `PUT /manage/1.0/projects/{project_id}/teams/{team_id}` | replaces the team |
| `DELETE /manage/1.0/projects/{project_id}/teams/{team_id}` | removes the team |

A team's part of the model is what the specifications of its IDS document
apply to. A change set that touches the part of one team is approved by that
team's responsible alone; one that touches the parts of several teams, or of
none, by a `manager`. The trial lists the teams in `teams`; see
[ifc-db.md](ifc-db.md#change-sets).

A project's `ai_policy` says where AI tools may take its data (ADR 0028):
`local`, the policy of a new project and of one nobody has set, lets AI tools
have the data only on the user's own computer, through the local engine or a
local model; `cloud` lets AI services in the cloud have it too. A manager sets
it here, an administrator on the project's page or with `ai_policy` in the
administration API, and every change leaves an audit event
(`manage.project.ai_policy`, `admin.project.ai_policy` or
`admin.project.update`). Every member reads it with
`GET /documents/1.0/projects/{project_id}/ai-policy`, which answers
`{"project_id", "ai_policy"}` to a token with the `documents` scope and `404`
for a project the caller is not a member of. A client uses no AI service in
the cloud for a `local` project. The answers the OpenCDE specifications define
do not carry the policy.

## 8. Testing against this server

[Dataspatium](https://github.com/marwiss/Dataspatium) is the browser client
developed together with this server; its OpenCDE source (sign-in, BCF tables,
Documents API, graph queries, request ids) is a worked example of everything
above, and its live test suites run against the development stack.

- `uv run dataregium seed` fills an empty database with demo users and
  projects (passwords are printed once), the sample model
  `three_walls_gtin.ifc` as a document and one topic with a viewpoint and a
  comment, all with fixed ids a test suite can rely on:

  | What | Id |
  |---|---|
  | Document (Documents API, version 1, project *Building permit*) | `6f5d3b2a-0000-4000-8000-000000000001` |
  | Topic (`ISSUE-0001`, type Inspection, status Open, label Reuse) | `6f5d3b2a-0000-4000-8000-000000000002` |
  | Viewpoint (perspective camera, component wall `1Xezbq735AdBO_4DerG66G`) | `6f5d3b2a-0000-4000-8000-000000000003` |
  | Comment (by `inspector`, referring to the viewpoint) | `6f5d3b2a-0000-4000-8000-000000000004` |

  The model's walls are `1Xezbq735AdBO_4DerG66G` (GTIN 3),
  `3eT96F_cnDsOufCEsotwtp` (GTIN 2) and `3k3LbXmTfDWODxdSuyCGYE` (GTIN 1),
  in property set `Reuse`; the same file is `tests/fixtures/three_walls_gtin.ifc`.
- `docker compose up -d` gives you a
  server on `http://127.0.0.1:8000` with PostgreSQL on `127.0.0.1:5442` and, in
  tier 3 (`COMPOSE_PROFILES=graph`), Neo4j Browser on `:7484`.
- Register a client for your app in the admin UI (`/admin` → Clients) or with
  `uv run dataregium client create "My app" --redirect-uri http://127.0.0.1/callback --public`.
- `opencde_client.testing` can complete the sign-in and the Documents API
  pages without a browser in automated tests.
