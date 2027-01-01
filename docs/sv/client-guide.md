# Bygga en klient

Hur en applikation talar med den här servern (eller vilken OpenCDE-server som
helst). Python-biblioteket i [client/](../../client/) gör allt detta; exemplen
i [examples/](../examples/) visar det i bruk.

## 1. Upptäck

`GET /foundation/versions` listar API:erna (`foundation 1.0`, `bcf 3.0`, `bcf 2.1`,
`documents 1.0`). `GET /foundation/1.0/auth` talar om var man loggar in:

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

En server kan ställas in så att den bara erbjuder några av dem (`DATAREGIUM_APIS`,
inom sin nivå). Då innehåller listorna bara det den erbjuder, och ett API som den
inte erbjuder svarar 404. En server för bara BCF API 2.1 har inget Foundation API:
en klient hittar den genom `GET /bcf/versions` och loggar in genom
`GET /bcf/2.1/auth`. En dokumentserver, som varje server i nivå 1, erbjuder
Foundation API och Documents API men ingen BCF.

### Kapabilitetsdokumentet (tillägg)

Utöver specifikationerna säger `GET /.well-known/dataregium` (ingen
autentisering, CORS som för API:t, cachebart i fem minuter) vilka tillägg den
här servern har slagit på och vilka gränser som gäller, så att en klient
anpassar sig i stället för att prova sig fram:

```json
{
  "server": {"name": "Dataregium OpenCDE server", "version": "0.5.11", "public_url": "https://cde.example.org"},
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
    "model_ops": {"enabled": true, "url": "/model-ops/1.0", "change_sets_url": "/model-ops/1.0/change-sets", "catalogue": "1.144.0", "ops_tools": ["create_wall", "…"], "max_open": 10, "max_steps": 200, "modes": ["propose"]},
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

`tier` är serverns nivå: `documents` (nivå 1, Foundation API och Documents API),
`bim-gis` (nivå 2, även BCF API 3.0 och 2.1 och MCP-ändpunkten) eller
`experimental` (nivå 3, även IFC-DB:s graf). En funktion kan vara avstängd inom
nivån men aldrig påslagen ovanför den, så en klient kan utelämna det som ligger
ovanför serverns nivå, och läser `apis` och `extensions` för det som är på.

Ett `404` betyder en server utan tillägg (en annan OpenCDE-server, eller en
äldre Dataregium). Behandla okända nycklar som om de saknades. `ifcgraph.bolt`
är satt bara när operatören avsiktligt har publicerat grafdatabasen
(`DATAREGIUM_GRAPH_PUBLIC_BOLT_URL`), och en server utan graf (nivå 1 och 2) anger
`"graph_store": null` och `"bolt": null` i `ifcgraph`; `graph_query` är på bara
när operatören har satt `DATAREGIUM_GRAPH_QUERY_ENABLED` och serverns egna data
finns i grafen (§7); `links.dataspatium` bär
adressen till en Dataspatium-installation när operatören har satt
`DATAREGIUM_DATASPATIUM_URL`, en http(s)-adress (servern vägrar starta med ett annat schema). Ingenting i dokumentet
är hemligt.

`mcp` är på bara när operatören har satt `DATAREGIUM_MCP_ENABLED` och ger då
MCP-ändpunkten, där AI-program läser projektens modeller och föreslår
ändringsset som en person godkänner (ADR 0028), de revisioner av protokollet som
den svarar på, nyast först, och scopen för dess token; `default_ai_policy` är
AI-policyn för ett projekt som ingen har ställt in, och `ai_policy_url` är där
en medlem läser ett projekts egen (§7).
[mcp.md](mcp.md) beskriver ändpunkten: protokollet, verktygen och gränserna.

`file_return` är på bara på en lokal server som har slagit på återvändssidan för
en app öppnad som en fil; `url` är adressen att skicka webbläsaren tillbaka till (§2).

## 2. Logga in (OAuth2 authorization code med PKCE)

1. Be serverns administratör registrera din applikation: en **publik** klient
   för skrivbords-, mobil- och webbläsarappar (ingen hemlighet, PKCE), eller
   en **konfidentiell** klient för en serverapplikation (hemligheten visas en
   gång). Registrera den exakta redirect-URI:n; för inbyggda appar accepteras
   `http://127.0.0.1/…` (valfri port).
2. Generera en `code_verifier` (43–128 URL-säkra tecken) och dess
   `code_challenge = BASE64URL(SHA256(verifier))`, samt ett slumpmässigt
   `state`.
3. Öppna `oauth2_auth_url?response_type=code&client_id=…&redirect_uri=…&scope=profile bcf documents&state=…&code_challenge=…&code_challenge_method=S256`
   i användarens webbläsare. Användaren loggar in och ger sitt samtycke.
4. Webbläsaren omdirigeras till din `redirect_uri` med `code`, `state` och
   `iss`. Kontrollera `state`; kontrollera att `iss` är servern.
5. `POST oauth2_token_url` med `grant_type=authorization_code`, `code`,
   `code_verifier`, `redirect_uri` och `client_id` (publik) eller HTTP
   Basic-autentisering (konfidentiell). Svaret är `201` med `access_token`,
   `refresh_token`, `expires_in`, `scope`.
6. Skicka `Authorization: Bearer <access_token>` med varje API-anrop. När den
   går ut, `POST oauth2_token_url` med `grant_type=refresh_token`;
   refresh-tokenen roterar, så spara den nya. Att återanvända en gammal
   refresh-token återkallar hela familjen: det är servern som upptäcker en
   stulen token.
7. `POST oauth2_revocation_url` med refresh-tokenen när användaren loggar ut.

Servern stöder aldrig implicit- eller password-grant.

### Registrera en klient dynamiskt

När servern körs med `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true` bär
`GET /foundation/1.0/auth` `oauth2_dynamic_client_reg_url` och en klient kan
registrera sig själv (Foundation API 2.2.3, RFC 7591). En webbläsar- eller
inbyggd applikation begär en publik klient:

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

Svaret (201) bär `client_id`, `client_id_issued_at` och de registrerade
metadata. En konfidentiell klient (standardvärdet för
`token_endpoint_auth_method`, `client_secret_basic`) får också sin
`client_secret` en gång, med `client_secret_expires_at: 0`. Redirect-URI:er
följer reglerna ovan, och bara authorization code- och refresh token-granten
finns. Skicka `software_id` och `software_version` (RFC 7591 §2): servern
lagrar dem på klienten och visar dem för administratörer bredvid
registreringen, vilket är så en operatör skiljer installationer och versioner
av din applikation åt.

En server kan begränsa det här ytterligare. Med `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION_TOKEN` satt tar anropet det värdet som `Authorization: Bearer …` (RFC 7591 §3) och svarar 401 utan det. Med `DATAREGIUM_DYNAMIC_CLIENT_APPROVAL=true` kan den nya klienten inte logga in någon förrän en administratör godkänner den, och inloggningssidan säger det. Kapabilitetsdokumentet talar om vad som gäller.

Registrera en gång per installation och spara `client_id`: en självregistrerad
klient som inte utfärdar någon token på `DATAREGIUM_DYNAMIC_CLIENT_UNUSED_DAYS`
(30 som standard) tas bort tillsammans med sina tokens. När token-endpointen
sedan svarar `invalid_client`, registrera igen.

**Popup-fönster.** Sidorna din applikation öppnar i ett popup-fönster
(auktoriseringssidan, Documents API:ts urvals- och uppladdningssidor och den
inloggning de kan behöva) isolerar sig inte: de skickar
`Cross-Origin-Opener-Policy: unsafe-none`, så fönstret behåller sin
`window.opener` under besöket på servern och din callback-sida kan skicka
resultatet tillbaka till applikationen med `postMessage`. Bara `/admin` och
`/account` svarar med `same-origin`. Deras `form-action`-policy namnger också
origin för din redirect-URI (eller callback-URL), så att webbläsaren följer
omdirigeringen som svarar på formuläret: Chromium kontrollerar `form-action`
mot den omdirigeringen, inte bara mot formulärets egen adress.

**En app öppnad som en fil (tillägg, bara på en lokal server).** En fil har ingen
adress att skickas tillbaka till. Med `DATAREGIUM_FILE_RETURN_ENABLED=true` tar
serverns egen sida `<public_url>/return-to-file` emot svaret; registrera den som
redirect-URI och öppna inloggningen med `window.open`. Sidan frågar personen om
de själva startade inloggningen från filen och skickar inget före ett ja. Sedan
går de här meddelandena, alla med samma `id`:

1. Sidan till appen: `{"type": "dataregium-file-hello", "id"}`.
2. Appen gör en `MessageChannel` och svarar `event.source`, med servern som mål:
   `{"type": "dataregium-file-here", "id"}` och `port2`. Sidan går vidare bara när
   svaret kommer från fönstret som öppnade den och dess origin är `null`, som en
   fils är; en webbsida får aldrig svaret. Appen har tio sekunder på sig.
3. Sidan till appen genom porten, en gång: `{"type": "dataspatium-oauth-callback", "url", "id"}`,
   där `url` är hela adressen med `code`, `state` och `iss`, eller `error`.
4. Appen svarar i porten `{"type": "dataspatium-oauth-ack", "id"}`, och sidan stänger sig.

Appen kontrollerar att `event.origin` är servern, och `state` som vanligt. En annan
fil har också origin `null`, så personens svar är skyddet: slå på sidan bara om du
behöver den.

### Metadata och tokens för MCP-ändpunkten (tillägg)

`GET /.well-known/oauth-authorization-server` (RFC 8414; ingen autentisering,
CORS, cachebart i fem minuter) beskriver samma auktoriseringsserver för
OAuth-klienter som inte känner Foundation API. `issuer` är den publika adressen,
värdet av `iss` i varje auktoriseringssvar (RFC 9207,
`authorization_response_iss_parameter_supported: true`); bredvid står
ändpunkterna för auktorisering, token och återkallelse, `registration_endpoint`
när självregistreringen är på, `code_challenge_methods_supported: ["S256"]`,
granttyperna `authorization_code` och `refresh_token` och `scopes_supported`,
som nämner `mcp` och `mcp:propose` bara medan MCP-ändpunkten är på, och
`app:control` och `app:serve` bara medan [reläet till appen](app-relay.md) är det.

MCP-ändpunkten, där AI-verktyg föreslår och en människa godkänner, är avstängd
tills operatören sätter `DATAREGIUM_MCP_ENABLED=true`. Dess tokens är bundna till
den:

- Klienten anger ändpunkten som `resource` (RFC 8707) både i
  auktoriseringsbegäran och i tokenbegäran. För den är värdet
  `<public_url>/mcp`, jämfört utan avslutande snedstreck och med schema och
  värd i gemener; varje annat värde, fler än ett, eller en resurs medan
  ändpunkten är avstängd ger `invalid_target`.
- Scopet är `mcp` för läsverktygen, eller `mcp mcp:propose` för att också
  föreslå ändringsset. Båda begärs uttryckligen och bara tillsammans med
  resursen: `mcp` utan den ger `invalid_target`, och resursen med ett annat
  scope, eller utan `mcp`, ger `invalid_scope`. Samtyckessidan säger vad de
  ger och att inget godkänns eller publiceras genom dem.
- Koden och tokenfamiljen behåller resursen, så en förnyelse behöver inte ange
  den, och en som anger en annan ger `invalid_target`. Varje REST-API vägrar
  en bunden token med `401 invalid_token`, och MCP-ändpunkten tar ingen annan:
  en AI:s token når aldrig ett godkännande eller en publicering.

Medan ändpunkten är på säger `GET /.well-known/oauth-protected-resource/mcp`
(RFC 9728; också publikt och cachebart) vilken resurs den är och var dess
tokens kommer ifrån:

```json
{"resource": "https://cde.example.org/mcp",
 "authorization_servers": ["https://cde.example.org"],
 "scopes_supported": ["mcp", "mcp:propose"],
 "bearer_methods_supported": ["header"]}
```

Ett avslag från ändpunkten pekar dit: `401` med `WWW-Authenticate: Bearer resource_metadata="https://cde.example.org/.well-known/oauth-protected-resource/mcp", scope="mcp"`,
och `403` med `error="insufficient_scope"` och `scope="mcp mcp:propose"` när
ett verktyg som föreslår behöver ett samtycke som tokenen saknar, som klienten
då ber användaren om.

## 3. BCF API

Servern har BCF API 3.0 och 2.1. BCF API 1.0 och export av BCFzip finns inte.

- Allt under `/bcf/3.0/projects/{project_id}` är avgränsat till ett projekt
  användaren är medlem i; projekt användaren inte kan se svarar `404`.
- `GET …/extensions` ger de tillåtna värdena (`topic_type`, `topic_status`,
  `topic_label`, `priority`, `stage`, `users`) och användarens standardvärden
  för `project_actions`, `topic_actions`, `comment_actions`. Värden utanför
  listorna avvisas med `400`.
- En administratör sätter listorna på projektets sida under `/admin`, där
  Praxis sex statusar för en svensk granskning (Ny kommentar, Ska åtgärdas, Ny granskning, Har åtgärdats, Avvisad och
  Godkänd) finns som en färdig uppsättning för `topic_status`.
- Lägg till `?includeAuthorization=true` på en `GET` av projekt, ärenden,
  kommentarer eller viewpoints för att få ett `authorization`-objekt per
  entitet.
- Samlingar accepterar OData: `$filter` (t.ex. `topic_status eq 'Open' and
  labels/any(l: l eq 'Safety')`), `$orderby`, `$top`, `$skip`.
- En lista utan `$top`, eller med ett större än 1000, har högst 1000 poster. När
  fler matchar har svaret `X-Total-Count` med deras antal och `Link: <…>; rel="next"`
  med adressen till resten (ett tillägg).
- `PUT` ersätter hela objektet: skicka varje fält du vill behålla.
- Bilder i viewpoints är base64-kodad PNG eller JPEG; servern kontrollerar
  bytena.
- Varje `GET` bär en `ETag`; `If-None-Match` svarar `304`.
- Fel är `{"message": "…"}` med de vanliga statuskoderna (`400`, `401`,
  `403`, `404`, `409` för dubblerade guid, `413` för för stora kroppar).

### Kontrollplaner (tillägg)

En kontrollplan enligt PBL 10 kap. 6 § ligger i ett BCF-projekt: ett ärende är en kontrollpunkt, dess status säger hur
kontrollen gick och dess kommentarer är verifikaten. `/kpl/1.0` lägger till det som BCF saknar plats för. Det kräver
serverns egna data i PostgreSQL; `extensions.kpl.enabled` säger om det är på, och en BCF-token når det som den når
ärendena.

| Adress | Vad den gör |
|---|---|
| `GET /kpl/1.0/projects` | `{user, projects: [{project_id, name, role, template, links}], links}`: anroparens projekt, dess roll i vart och ett och mallen projektet skapades från |
| `GET …/projects/{p}/topics/{t}/properties` | `{properties}` med en `ETag`: `measured_value {value, unit}`, `certificate_number`, `plan_version`, `requirements` (egenskapskrav 1–11), `requirement_refs [{source, section, version}]`, `method`, `stage`, `basis`, `documentation` |
| `PUT …/properties` `{properties}` | ersätter hela uppsättningen; kräver `update` på ärendet; `If-Match` med en inaktuell ETag ger 412 |

En signerad kommentar
ändras inte och tas inte bort: `PUT` och `DELETE` på den svarar 409, i BCF 3.0 och 2.1. Dess ärende tas inte
heller bort (409), och dess vypunkt står kvar så länge kommentaren hänvisar till den; ett ärende som inte
längre gäller får statusen `Utgår`.

En kommentar på ett ärende med etiketten `Kontrollplan` (i mallens `topic_label`) signeras av servern när den kommer
in, genom BCF 3.0 och 2.1 likadant (F266 d). Servern lägger också
signaturen som en JWS i ett BCF-dokument i projektet, `<comment_guid>.jws`, med en referens från ärendet med
beskrivningen `Serverns signatur (JWS)`; den som når ärendet, också dess utförare, når dokumentet. JWS:en är kompakt
med payloaden bifogad, dess skyddade header exakt `{"alg":"EdDSA","kid":…,"typ":"JOSE","cty":"application/json"}`,
dess payload RFC 8785-JSON med `v` 1, `kind` `control_plan_verification`, `server`, `project_id`, `signed_at`,
`topic_guid`, `comment_guid`, `author`, `author_id`, `date`, `comment_sha256`, `viewpoint_guid`, `documents`
(`{guid, sha256}` för de BCF-dokument ärendet refererade när kommentaren kom in, sorterade på guid), `topic_status`
och `labels`. Verifiera den med nycklarna i `GET /documents/1.0/jwks`. Dokumentet laddas ned som
`application/octet-stream`, som varje BCF-dokument.

Med IFC-DB-modulen signeras en IFC-version av en container som innehåller en kontrollplan på samma sätt (F268 a).
Planens eget ärende är det ärende i projektet vars guid är IfcWorkPlan:s GlobalId utvidgat till UUID och som har
etiketten `Kontrollplan`; servern läser versionens IfcWorkPlan-GlobalId i en avgränsad arbetare, bara när projektet har
ett ärende med etiketten, och lägger ett BCF-dokument `<document_id>-v<version_index>.jws` med referens från det
ärendet. Dess payload har `kind` `container_version`, `topic_guid`, `document_id`, `version_index`, `file_sha256`,
`state` (revisionens, eller null) och `previous`, SHA-256 av JWS:en för dokumentets senast signerade version för det
ärendet, eller null. En version som laddas upp innan planens ärende finns signeras inte.

En `performer` når bara de ärenden som tilldelats den och sätter deras status, och av projektets BCF-dokument bara
dem som en dokumentreferens från ett sådant ärende anger (`GET …/documents`, `GET …/documents/{guid}`); en `commenter`
läser projektet och kommenterar. En administratör skapar ett projekt från en mall med `POST /admin/api/projects`
`{"name", "template": "kontrollplan-pbl"}`, som ger det en kontrollplans BCF-listor; projektets `manager` anpassar dem
sedan. Att publicera en version tar valfritt nämndens beslut:
`POST …/publication` `{"decision_case": "BN 2026-123", "decision_date": "2026-11-30"}`, som publiceringen och
versionens metadata sedan bär.

### BCF API 2.1

Servern kan också BCF API 2.1, för klienter som inte känner till något nyare.
`GET /foundation/versions` listar båda versionerna, den nyaste först, var och en med
sin `api_base_url`, och en klient för 2.1 hittar samma lista på `GET /bcf/versions`.
Båda versionerna arbetar på samma data, så ett ärende som skapats genom den ena kan
läsas och ändras genom den andra.

| | 2.1, under `/bcf/2.1` | 3.0, under `/bcf/3.0` |
|---|---|---|
| Versioner, inloggning, användaren | `/bcf/versions`, `/bcf/2.1/auth`, `/bcf/2.1/current-user` | Foundation API |
| En fil i ett ärendes huvud | `file_name` | `filename` |
| Användarna i extensions | `user_id_type` | `users` |
| Ett ärendes korta id | Inget | `server_assigned_id` |
| En kommentar som svarar på en annan | `reply_to_comment_guid` | Inget |
| En kameras `aspect_ratio` | Inget; 3.0 läser den som 1.0 | Krävs |
| Vad en viewpoint måste innehålla | Vad som helst utom två kameror | En kamera eller en bild, och en kamera tillsammans med allt annat |
| Ett `guid` som klienten väljer | Ignoreras | Godtas, `409` om det finns |
| `files_information`, att radera en viewpoint | Inget | Ja |
| Egna händelsetyper | `reply_to_comment_updated`, `reply_to_comment_removed` | `stage_added`, `stage_updated`, `stage_removed` |
| Att fråga efter en etikett i `$filter` | `contains(labels, 'x')` | `labels/any(l: l eq 'x')`; den andra formen fungerar också |

OAuth2-exemplet i 2.1 känner inte till PKCE, så en klient som skrivits efter det kan
inte skicka någon `code_challenge`. En administratör kan märka en konfidentiell klient
som får utelämna det: *Får logga in utan PKCE* på klientens sida, `pkce_optional` i
administrations-API:t eller `dataregium client create --without-pkce`. Då är det dess
hemlighet som skyddar inloggningarna, angiven med HTTP Basic på token-adressen. En
klient som registrerar sig själv på `oauth2_dynamic_client_reg_url` i `GET /bcf/2.1/auth`,
när `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true`, märks på samma sätt, medan
registreringen i Foundation API inte märker någon klient. En publik klient kan aldrig
utelämna PKCE, och en märkt klient som skickar en `code_challenge` hålls till den.
Använd PKCE om du kan. En redirect-URI på `http://localhost` kräver
`DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS=true`. Medan MCP-ändpunkten är på får en klient också registrera `http://localhost` (valfri port) för en inloggning mot ändpunkten ensam.

## 4. Documents API

Flödena involverar användarens webbläsare; se [flows/documents.md](flows/documents.md).
Din klient behöver en callback-URL som webbläsaren kan nå (en
loopback-lyssnare för skrivbordsappar). Servern anropar aldrig den URL:en
själv.

När BIM-funktionerna är på (`DATAREGIUM_BIM_ENABLED` i nivå 2, eller IFC-DB-modulen
i nivå 3) kontrolleras en IFC-fil som laddas upp som
version mot IFC-schemat och, där servern har dem, buildingSMARTs
ifc-gherkin-rules. Dess metadata har då `ifc_validation_status` och, när den är
kontrollerad, de andra `ifc_validation_*`-posterna; `ifc_validation_report` är
adressen till rapporten, ett tillägg som svarar på samma token. Se
[ifc-db.md](ifc-db.md#kontroll-av-uppladdningar-mot-ifc-schemat).

Varje version av en IFC-fil i STEP har `ifc_max_step_id` (`integer64`) i sin
metadata när servern känner det: det högsta STEP-id som dokumentets versioner har
haft, som det står nu, detsamma på varje version. En klient som lägger till
instanser numrerar dem över det, så att inget id kommer tillbaka som en version har
raderat. Servern ser till det när en ny version av en IFC-fil laddas upp: ett id
som uppladdningen ger och som dess bas (eller den senaste versionen) inte har, och
som ligger vid eller under den historiken, flyttas över den i hela filen, utanför
citerade strängar och kommentarer. Det gör också ett id som båda har när de har
olika instanser där: ett annat GlobalId, ett GlobalId på bara ena sidan eller en
annan klass där ingen har ett, som när en fil som återställts till ett äldre läge
har fått tillägg. En instans av samma klass utan GlobalId går inte att skilja
från en ändring och behåller sitt id. Versionens metadata anger flyttarna i
`ifc_renumbered` som `gammalt>nytt` (de 1000 första, med `ifc_renumbered_count` när
de är fler), så att klienten hämtar versionen igen. En fil vars högsta instans
ligger under historiken sparas med appens vakt för den sist i sina data, en lös
`IfcDocumentReference` med namnet `StepIdGuard`, samma vakt som basens när
uppladdningen lämnade den utanför; versionens storlek och SHA-256 är den sparade
filens.

Samma versions metadata har `git_commit` när servern har ett repo per projekt
(`git` i kapabiliteterna, `DATAREGIUM_GIT_ENABLED`): varje version av en textfil
(`.ifc`, `.ids`, `.xml`, `.json`, `.geojson`, `.csv`, `.txt`, `.md`) är då en
commit på projektets `main`, i `documents/<dokumentets id>/model.ifc` och så
vidare, med den som laddade upp som författare. En uppladdnings filpost kan ge
`message`, högst 2000 tecken, till commiten; servern lämnar utanför styrtecken
utom radbrytningar. Andra filer, som `.ifczip` eller en PDF, har ingen commit.
På en server som hade versioner innan den fick repon ger `dataregium git migrate`
varje projekt utan repo sin historik ur de versionerna, i den ordning de gjordes,
och `dataregium doctor` säger hur många projekt som fortfarande saknar den.

När kapabiliteterna säger `"ifcmerge": true` i `git` sammanfogas en uppladdning av
en IFC-fil som anger `base_version_index` när dokumentet redan har en nyare
version, i stället för att avvisas: servern kör IFC Three-Way Merge på basen, den senaste
versionen och uppladdningen, behåller den senaste versionens STEP-id och flyttar
uppladdningens nya uppåt, och resultatet blir nästa version, med
`merged_with_version_index` i metadatan bredvid `base_version_index`. Dess commit
är en sammanfogning av `main` och en sidocommit som rymmer uppladdningen som den
kom, på basens commit. Klienten hämtar den nya versionen, som har båda sidorna;
de aktörer båda sidor skapat lika, som programmet i deras ägarhistorier, står en
gång.

Två ändringar som går ihop kan ändå lämna värden som inte följer formerna: den ena
sidan höjde en vägg, den andra mätte den. Med `"stale_values": true` i `git` läser
servern varje version den sammanfogat en gång till, i bakgrunden, bredvid versionen
före, och metadatan får då `ifc_stale_values`, hur många basmängder och
rumsgränser som inte stämmer, 0 när alla gör det, och `ifc_stale_elements`,
GlobalId för högst 50 av deras element. `ifc_stale_untried_count` är hur många
element som hade något som inte gick att jämföra. När inget kunde sägas säger
`ifc_stale_untried` varför i stället för antalet: `limits` när det tog för mycket
tid eller minne, `many` när ändringen rör för många element, eller ett annat ord ur
ifc-model-ops `stale_values`. Ingen av dem finns innan versionen är läst, eller för
en som klienten sammanfogat. Det som inte stämde redan i versionen före räknas
inte, och inget i filen ändras.

Det båda sidor ändrat olika, och en placering båda flyttat, ger `412
version_conflict` i ett godkännandes form: `conflicts` som `#<step>.<attribut>`
(eller `#<step>` för en instans som tagits bort på ena sidan eller fått en annan
klass), `conflict_details` med instansens klass i `entity`, `base`, `theirs` och `ours`, och `merge` med basen
och den senaste versionen; en fil vars rader inte är en instans var, av ett annat
schema eller omexporterad med andra STEP-id får `conflicts: ["*"]`, liksom en
komplex instans (till exempel en rationell B-spline) som båda sidor ändrat,
eftersom servern aldrig behåller en sammanfogning som kan tömma en sådan. Ett
ändringsset som godkänns på en äldre bas sammanfogas på samma sätt
([ifc-db.md](ifc-db.md)). En uppladdning som inte gick ihop sparas ett dygn som
en egen commit: 412 ger den som `conflict_commit` med `conflict_expires_at`, så
att klienten kan jämföra den med den senaste versionen innan den laddar upp igen;
historiken ger commitens hela `message`, med uppladdarens eget i.

När flera laddar upp i samma ögonblick gör servern om versionen på den som hann före, upp till fem gånger. Hinner någon
före varje gång har `412 version_conflict` `"retry": true` och inga `conflicts`: inget har krockat, och samma slutförande
kan begäras igen, utan att filen skickas på nytt.

När personen avgör krocken i klienten laddar klienten upp resultatet med `base_version_index` som versionen den slog
ihop med och `resolves_conflict_commit` som `conflict_commit` ur 412 (när kapabiliteterna säger
`"resolves_conflicts": true` i `git`). Uppladdningen som inte gick ihop finns då kvar för gott, som förälder till den
nya versionens commit (`side_commit`), och versionens metadata säger `resolves_conflict`; vad som valdes skrivs i
`message`. Den som får lägga till versioner i dokumentet får avgöra dess krockar. En commit som inte är en öppen krock
i dokumentet ger `400`: ladda upp utan fältet. Går dygnet ut medan filen är på väg sparas versionen utan krocken och
utan `resolves_conflict`. Har dokumentet fått en nyare version under tiden slår servern ihop som ovan; en ny krock
bygger då på den första, och det är dess egen `conflict_commit` som ska avgöras.

En slutförd uppladdning (`POST …/upload-sessions/{id}/files/{n}/complete`, eller en ny version skickad som STEP-patch
till `POST …/upload-sessions/{id}/patches/{session_file_id}`, ett tillägg som beskrivs i [ifc-db.md](ifc-db.md)) som tar mer än 15 sekunder, som en stor fil
eller en sammanfogning kan, svarar `200` direkt och håller förbindelsen öppen med mellanslag, ett i sekunden, före
JSON-svaret; en JSON-läsare hoppar över dem. En vägran kommer då efter mellanslagen som felkroppen, med statusen redan
skickad: kroppens `code` avgör (`version_conflict` är 412 ovan, `ifc_validation_failed` 422 i ett projekt som vägrar
uppladdningar med fel, `dangling_reference` 422 för en fil som refererar till poster den saknar), och en kropp utan
`version_index` är aldrig en version.

Med repona listar `GET /documents/1.0/documents/{id}/history` de commits som
ändrar dokumentets fil, nyast först, för en medlem i projektet: per commit
`commit`, `parents`, `kind` (`version`, `upload` för en uppladdning som den kom
bredvid sammanfogningen den blev, `proposal` för prövningen av ett ändringsset med
dess `proposal_url`, `conflict` för en uppladdning som inte gick ihop, med
`expires_at` tills en version avgör den), `version_index`, `base_version_index`, `merged_with_version_index`,
`author`, `date`, `subject` och hela `message`; `$top` (högst 500) och `$skip` bläddrar. Ett ändringssets prov och versionen
det blev har ärendets titel som `subject` (högst 72 tecken), med filen och versionen och ärendets beskrivning i
commitens meddelande under den.
`GET …/versions/{index}/commit` ger en versions commit med föräldrar, författare,
committer, hela meddelandet, och uppladdningen som den kom eller krocken den avgjorde (`side_commit`), eller
prövningen den godkändes från (`proposal_commit`).
`GET /documents/1.0/documents/{id}/commits/{commit}/file` ger dokumentets fil som
den var vid en commit som historiken listar.
`GET /documents/1.0/documents/{id}/ifc-diff?a=&b=` jämför två sidor av ett
IFC-dokument, var och en ett versionsindex eller en commit ur historiken, som
jämförelsen av två versioner gör ([ifc-db.md](ifc-db.md#jämföra-två-versioner)).
Kapabiliteterna ger adresserna som `git.history_url`, `git.commit_url`, `git.file_url` och
`ifc_diff.sides_url`; en server utan repona svarar `404`.

`POST /documents/1.0/documents/{id}/revert` går tillbaka till en äldre version
(`extensions.revert`, ADR 0037), med eller utan repona. Kroppen anger
`version_index`, den äldre versionen, `base_version_index`, den senaste version
klienten känner, och valfritt `message` (högst 2000 tecken) för commiten. Svaret
är `201` med den nya versionen, vars `version_number` är dess eget, som en
uppladdnings, vars fil är den äldres som den var och vars metadata har `reverted_from_version_index`. Det är en återgång, inte en
återställning: versionerna efter den äldre ligger kvar. Ingenting sammanfogas med
dem. Den äldre versionens STEP-id behålls, och där dess högsta id ligger under
dokumentets historik skriver servern skyddet, så att `ifc_max_step_id` aldrig sjunker
och nästa instanser numreras över det. `412 version_conflict` när en nyare version
har kommit sedan `base_version_index`; en klient som försöker igen efter ett
förlorat svar läser då den senaste versionen, och när dess
`reverted_from_version_index` är den den bad om är återgången gjord. `422
validation_error` med `field` `version_index` för den senaste versionen själv, `404`
för en version anroparen inte ser och `403` för den som inte får lägga till
dokumentets versioner.

När kapabiliteterna säger `"enabled": true` i `git.remote` kan ett projekts
`manager` spegla dess repo till en forge vars värd finns bland `hosts`, som
GitHub (ADR 0032), med en token med scopet `project`:
`PUT /manage/1.0/projects/{id}/remote` med `url`, https-adressen till ett tomt
repo utan inloggning, `token`, en finkornig token för bara det repot med läs- och
skrivrätt till innehållet, `expires_at`, när token går ut (högst 366 dagar
framåt, 365 om den utelämnas), `max_file_bytes`, forgens gräns för en fil (100
MiB som hos GitHub), och `acknowledged: true`, att projektets filer, med de
personuppgifter de kan bära, lämnar servern. Token sparas förseglad och visas
aldrig igen; kopplingen upphör när den går ut. Servern pushar `main` och
förslagens grenar åt ett håll efter nya versioner, var och en på det forgen höll,
och aldrig över en ändring som gjorts hos forgen. En commit med en större fil
speglas som en egen commit utan den, med samma författare, tid och meddelande och
trailers `Dataregium-Left-Out` och `Dataregium-Mirror-Of`. En IFC-modell eller annan textfil över 100 MB
ligger i repot som en mapp med filens namn, i delar om högst 1 MiB, med `order.txt` och `join.py`, som sätter
ihop filen igen (`python join.py modell.ifc`), så speglingen tar med den hel. `GET` ger `url`,
`status` (`waiting`, `pushed`, `changed` när en gren ändrats hos forgen och
lämnats som den är, eller `error`), `error`, `pushed_at`, grenarna `pushed` och
filerna `left_out`; `DELETE` avslutar speglingen. En server utan den svarar
`404`.

När `git.remote.github_app` är `true` har servern en GitHub App
(`DATAREGIUM_GIT_GITHUB_APP_ID` och `DATAREGIUM_GIT_GITHUB_APP_KEY_FILE`), och en
administratör som också förvaltar projektet, inloggad de senaste tio minuterna
med scopet `admin`, kan i stället koppla det till ett repo där appen är
installerad:
`PUT /manage/1.0/projects/{id}/remote/github-app` med `url`, `expires_at`,
`max_file_bytes` och `acknowledged: true`, men ingen token. Varje push ber då
GitHub om en token för appens installation för bara det repot, som aldrig
sparas och lämnas tillbaka när pushen är klar. Bara en administratör gör det,
eftersom appen kan skriva i varje repo den är installerad på; `GET` visar `auth`
som `github-app` eller `token`. Nyckeln hör bara hemma i OpenCDE-serverns
process: en process som kör geodatamodulen, som läser användarnas filer, vägrar
starta där den kan läsa nyckeln.

En version som rymmer en IFC-modell kan också få namngivna frågor, som dess
våningar, rummens area eller en egenskaps värde. Det är ett tillägg som svarar
på samma token och som kapabilitetsdokumentet annonserar i `ifc_queries`. Se
[ifc-db.md](ifc-db.md#namngivna-frågor).

Två IFC-versioner i ett projekt kan jämföras med avseende på krockar på samma
sätt, ett tillägg som annonseras som `ifc_clash`. Se [ifc-db.md](ifc-db.md#krocktest).

En fil kan kontrolleras innan den laddas upp, ett tillägg som annonseras som
`ifc_precheck`, och ett projekt kan avvisa filer med fel. Se
[ifc-db.md](ifc-db.md#avvisa-filer-med-fel-och-kontrollera-en-fil-i-förväg).

En ändring av en modell föreslås som ett BCF-ärende vars `bim_snippet` är ett
ändringsset, en form som annonseras som `ifc_changes`. Se
[ifc-db.md](ifc-db.md#ändringsset).

En klient bygger ett ändringsset steg för steg, provkör det och föreslår det under
`/model-ops/1.0`, som annonseras som `model_ops`. Se
[ifc-db.md](ifc-db.md#modelleringsoperationer-över-rest-tillägg).

Två IFC-versioner jämförs element för element med `ifc_diff`, efter GlobalId
och sökväg. Se [ifc-db.md](ifc-db.md#jämföra-två-versioner).

Geometrin i en IFC-version kommer som binär glTF med `ifc_geometry` (`lod=full` eller `box`, `classes`, `storey`),
även i nivå 2, och i nivå 3 har varje byggdel sin låda i grafen. Se [ifc-db.md](ifc-db.md#var-byggdelarna-är-och-geometrin).

En `manager` publicerar en version med `publication`: `POST …/versions/{index}/publication` sparar filen som ett
arkiv, `.ifczip` för en IFC-fil och `.zip` för en annan fil, och versionens metadata får `published_at`,
`published_by` och `publication`. En version publiceras en gång, och inte medan den kontrolleras eller när
kontrollen har hittat fel: 409 säger vilket i `reason`, `already_published`, `checking`, `issues` eller `unknown`
(kontrollen gick inte att göra), och `issues` namnger kontrollerna som hittade fel i `checks`, som `schema` eller
`ids`. En version som inte är prövad mot projektets IDS-dokument som de är nu prövas först: `checking` med `checks`
`["ids"]` och `Retry-After`, liksom när en container delas eller publiceras och när en informationsmodell gör det. `GET …/publication` visar varje medlem vem som publicerade den och när, och
`…/publication/download` ger arkivet.

En byggnad ur en annan modell kommer in i en modell i projektet som dess nästa version med `ifc_merge`, med
en rapport först och ett val för varje objekt som skiljer sig. Se [ifc-db.md](ifc-db.md#en-byggnad-in-i-en-annan-modell).

### Informationscontainrar (tillägg)

Ett dokument är också en informationscontainer. `document_id` är fortfarande dess identitet, och Documents API 1.0
och `files_information` fungerar som förut. Containern har dessutom en informationsidentifierare byggd ur fälten och
kodlistorna i projektets mall, en beskrivning, en typ, en klassificering och en sökväg. Sökvägen är metadata och säger
inget om var något lagras. Det kräver serverns egna data i PostgreSQL. `extensions.containers` säger om det är på, och
`parts` vilka delar som är byggda; behandla en del som inte står där som om den saknades. Inget i servern kallas
förenligt med ISO 19650 förrän dess kontrollista är byggd och prövad.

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

| Adress | Vad den gör |
|---|---|
| `GET …/container-template` | Projektets mall, för varje medlem, med en `ETag`: `identifier` (`delimiter` och `fields` i ordning, var och en med `name`, `title` och antingen `codes` som `[{code, title}]` eller `digits` för ett löpnummer), `status_codes`, `revision_rule`, `classification` (`system` och `codes`, tom för varje kod i systemet), `container_types`, `element_status_codes` (de statusar ett element kan få, `[{code, title}]`; `not_started`, `in_progress`, `installed`, `inspected` och `deviation` om mallen inte anger egna) och de medföljande `presets`. Den neutrala mallen tills en manager sätter en. `sv-exempel` har statuskoderna S0 till S3 och A, och de svenska skedenas handlingar FU (förfrågningsunderlag), BL (bygglovshandling), BH (bygghandling) och RH (relationshandling) |
| `GET …/teams` | Med `teams` i `parts` (F289 a): projektets team för varje medlem, `{items: [{team_id, name, mine}], total}` efter namn, `mine` när den som frågar är med i teamet eller ansvarig för det, så att den som skapar en container eller en informationsmodell anger dess team. Inte medlemmarna, som en manager läser under `/manage/1.0/projects/{project_id}/teams` |
| `PUT …/container-template` | En managers: `{"preset": "sv-exempel"}` eller `{"template": {…}}`; `If-Match` med en inaktuell ETag ger 412 |
| `GET …/containers` | Containrarna en medlem ser: `path` (den själv och det som ligger under), `container_type`, `classification`, `team_id`; med `search` i `parts` också `q` (1 till 200 tecken text i titeln, beskrivningen eller informationsidentiteten, oavsett skiftläge; text, inte ett mönster), `state`, `status` och `revision` (koden, som `P01`) för den senaste revision anroparen ser, och `field=namn:kod`, upprepad för varje fält i identiteten (annars 400 med `field: "field"`); med `search_sha256` i `parts` också `sha256`, 64 hexadecimala tecken, för filen i den senaste version anroparen ser, för att se om en fil redan finns i projektet; alla tillsammans. `$top` (högst 1000) och `$skip`, `X-Total-Count`, `Link: rel="next"`, och en `ETag` som svarar `If-None-Match` med 304 |
| `GET …/containers/{document_id}` | En container, med en `ETag` |
| `PATCH …/containers/{document_id}` | En editor eller manager ändrar `fields`, `title`, `description`, `container_type`, `classification` eller `path` (flyttar den); en manager också `team_id`. `If-Match` med containerns ETag krävs: 428 utan, 412 när den är inaktuell |
| `POST …/containers` | En editor eller manager skapar en container med `title` och samma fält som i `PATCH`, och `file: {file_name, size_in_bytes}` och `message` för den första versionen. 201 med `Location` och `{container, upload}`: `upload` är Documents API:s instruktioner (`documents_to_upload` med delarna, `upload_completion` och `upload_cancellation`), för användarens egen token och utan webbläsarsteget. Utan `file` är containern tom tills en version laddas upp. Teamet är uppladdarens enda team; är hen med i flera eller i inget, i ett projekt med team, anges `team_id` (400 annars) |
| `POST …/containers/{document_id}/versions` | Instruktionerna för nästa version: `{file, base_version_index?, message?}` med `If-Match`; sammanfogningen och 412 som i Documents API. Svarar med containerns `ETag` |
| `POST …/containers/{document_id}/transitions` | `{to, outcome?, reason?, status?}` med `If-Match`: `shared` från `wip` (en editor eller manager, när revisionen har en version), `published` från `shared` (en manager), och `wip` efter en delad eller publicerad revision, vilket öppnar en ny. `outcome: "rejected"` antecknas i journalen och flyttar inget. Svarar med containern och dess nya `ETag`; 409 med `state` när tillståndet inte tillåter flytten |
| `GET …/containers/{document_id}/revisions` | Revisionerna, äldst först: `revision_id`, `number`, `code`, `status`, `state`, när och av vem de skapades och ändrades, och `version_indexes` |
| `GET …/containers/{document_id}/journal` | Vem som flyttade containerns revisioner och när, äldst först, för varje medlem (utanför teamet bara flyttarna ut ur `wip`): `at`, `username`, `action` (`created`, `opened`, `transition`, `rejected`, `migrated`, `closed`, `reopened`, `locked`, `unlocked`, `signed`, `decided`, `trashed`, `restored`, `made_open`, `withdrawn`), `from_state`, `to_state`, `revision_number`, `code`, `status`, `outcome`, `reason`, `version_index`, `commit` och `tag`; `$top` och `$skip` |
| `PUT …/containers/{document_id}/lock` | Med `lock` i `parts`: containerns team eller en projektansvarig, med en redaktörs roll, tar låset med `{minutes?, note?}` (240 minuter om det utelämnas, 1 till 1440; `note` högst 200 tecken), och innehavaren förnyar det på samma sätt. Svarar med containern och dess nya `ETag`; 423 när någon annan har det |
| `DELETE …/containers/{document_id}/lock` | Innehavaren släpper låset, eller en projektansvarig släpper vems som helst; 403 för andra. Svarar med containern och dess nya `ETag`, också när det inte fanns något lås |
| `POST …/containers/{document_id}/trash` | Med `trash` i `parts`, och i containerns `actions` när anroparen får det nu: en projektansvarig lägger ett dokument som hamnat fel i papperskorgen, under `If-Match`, med `{reason?}` (1 000 tecken); 204. Ingen hittar det i något API förrän det tas tillbaka, och versionerna, kontrollsummorna och journalen är kvar. 409 med `reason` `published`, `decided`, `handed_over`, `open` (det är öppet tillgängligt; avsluta det först) eller `in_use` (modeller kontrolleras mot det), 423 medan någon annan har låset |
| `GET …/projects/{project_id}/trash` | Det som ligger i papperskorgen, för en projektansvarig: `document_id`, `title`, `information_id`, `file_name`, `versions`, `size_in_bytes`, `trashed_at`, `trashed_by` och `reason`, det senaste först |
| `POST …/projects/{project_id}/trash/{document_id}/restore` | En projektansvarig tar tillbaka dokumentet; svarar med containern och dess `ETag`. 409 med `field` `information_id` när en annan container har fått dess identitet |
| `POST …/containers/{document_id}/revisions/{revision_id}/signature` | Med `revision_signature` i `parts` (ADR 0039): en projektansvarig låter servern signera en revision som är `shared` eller `published`; ingen kropp. 201 med `{key_id, algorithm, signed, signature, signed_at}`; 409 för en revision i `wip` eller en som redan är signerad i sitt tillstånd (en revision som signerades som delad signeras på nytt när den publiceras). `signed` är RFC 8785:s kanoniska JSON av `{kind: "container_revision_status", v: 1, server, project_id, document_id, information_id, revision_id, revision_number, code, status, state, version_index, files: [{file_name, sha256}], user: {id, name}, key_id, signed_at}`, allt ur serverns egna uppgifter; journalen får `signed` |
| `GET …/containers/{document_id}/revisions/{revision_id}/signature` | Revisionens senaste signatur, för varje medlem som ser revisionen; 404 innan den är signerad. Verifiera Ed25519 över `signed` med nyckeln för `key_id` ur `GET /documents/1.0/signing-key`, och pröva `kind` först: en text utan `kind` är ett verifikat ur en kontrollplan |
| `POST …/containers/{document_id}/revisions/{revision_id}/decision` | Med `decision` i `parts` (F277 a): en projektansvarig för in myndighetens beslut om den revision som lämnades in, en gång, under `If-Match` med containerns ETag (428 utan, 412 när den är inaktuell): `{case_number, outcome, decided_on, authority, note?}`, där `outcome` är `granted`, `refused` eller `supplement_requested`, `decided_on` en dag (`YYYY-MM-DD`), `case_number` högst 100 tecken, `authority` högst 200 och `note` högst 4000. 201 med `Location` och de fem fälten, `decided_by`, `recorded_at` och `signature` (`{key_id, algorithm, signed, signature, signed_at}`); 409 `conflict` när revisionen redan har ett beslut. Servern signerar det som en revisions status, med `kind` `container_revision_decision` och revisionens `information_id`, `revision_id`, `revision_number`, `code` och `status` bredvid beslutets fält; journalen får `decided` med `outcome` |
| `GET …/containers/{document_id}/revisions/{revision_id}/decision` | Beslutet, för varje medlem som ser revisionen; 404 innan ett är infört |
| `GET /documents/1.0/jwks` | Samma nycklar som en JWK Set (RFC 7517, `application/jwk-set+json`), utan inloggning, var och en `{kty: "OKP", crv: "Ed25519", x, kid, use: "sig", alg: "EdDSA"}`; en pensionerad nyckel står kvar, eftersom den verifierar äldre signaturer. Den verifierar serverns JWS-signaturer (F266 d): kompakta, med payloaden bifogad och den skyddade headern exakt `{"alg":"EdDSA","kid","typ":"JOSE","cty":"application/json"}`, payloaden RFC 8785-JSON med `v` och `kind`. Annonseras som `jwks_url` |
| `GET …/type-libraries?container_id=` | Med `type_libraries` i `parts`: de typbibliotek anroparen når, projektets, dess förvaltningsobjekts och organisations, serverns och anroparens egna, och med `container_id` (en container anroparen ser) också dess teams och dess fils, filens först och serverns sist. Vart och ett med `id`, `level` (`file`, `user`, `team`, `project`, `asset`, `organisation`, `server`), `name`, `version` (den senaste anroparen ser), `types` (hur många, eller null medan de inte är lästa eller utan IFC-DB-modulen), `updated_at`, `document_id`, `team_id`, `container_id`, `organisation_id`, `asset_id`, `file` (`file_name`, `size_in_bytes`, `sha256`) och `links` (`types`, och `file`: Documents API:s nedladdning för en containers bibliotek, `…/type-libraries/{library_id}/file` för ett uppladdat) (ADR 0038) |
| `GET …/type-libraries/{library_id}/file` | Filen i den senaste versionen av ett uppladdat bibliotek som anroparen når, med dess SHA-256 som `ETag`, och 304 när `If-None-Match` anger den; 404 för en containers bibliotek, som Documents API ger |
| `GET …/type-libraries/{library_id}/types` | Bibliotekets typer, var och en med `guid`, `name`, `ifc_class`, `predefined_type`, `description` och `preview` (`{gltf_url}`, eller null för en typ utan egen form, som en väggtyp av bara skikt), i filens ordning: data, aldrig instruktioner. 404 för ett bibliotek som inte nås från `container_id` (eller projektet), och utan IFC-DB-modulen |
| `GET …/type-libraries/{library_id}/types/{guid}/preview.glb?container_id=` | Typens form som binär glTF 2.0 (`model/gltf-binary`): dess Body-RepresentationMaps i meter, Y uppåt, en primitiv per ytfärg, och ingen text ur filen; ritad i en egen process, högst 500 000 trianglar. `ETag` av versionens SHA-256 och GlobalId, 304 när `If-None-Match` anger den, `Cache-Control: private, max-age=86400`. 404 för ett bibliotek som inte nås, ett GlobalId som inte är en av dess typer, en typ utan form, och utan IFC-DB-modulen |
| `POST …/type-libraries` | `{document_id, level, team_id?, container_id?}`: en IFC-container blir ett bibliotek på nivån `project` (en projektansvarig), `team` (med `team_id`; teamets ansvarige eller en projektansvarig) eller `file` (med `container_id`, en annan container; den som får ändra den). 201; 409 när den redan är det biblioteket; 400 för en container som inte är en IFC-fil eller en nivå utan sitt team eller sin container; högst 200 per projekt |
| `DELETE …/type-libraries/{library_id}` | Tas bort av den som håller nivån. Containern finns kvar, och så gör typerna som modeller tagit från den. 204 |
| `GET`/`POST /documents/1.0/organisations/{organisation_id}/type-libraries?name=` | Organisationens uppladdade bibliotek för dess medlemmar, vart och ett med `id`, `level`, `name`, `organisation_id`, `version` och `versions` (`version`, `file_name`, `size_in_bytes`, `sha256`, `uploaded_at`, den nyaste först); en manager laddar upp ett nytt med filen som kropp och dess namn i `Content-Disposition` (`.ifc` eller `.ifczip`; annars 400 med `field: "file"`). Filerna i projekten som är kopplade till organisationen når det. Högst 200 per organisation och 5 GiB tillsammans; 413 utöver det |
| `POST …/organisations/{organisation_id}/type-libraries/{library_id}/versions` · `DELETE …/{library_id}` | Nästa version, där de tidigare finns kvar (högst 100; 409 utöver det), eller biblioteket borttaget med sina versioner och deras filer; för managers |
| `GET`/`POST /documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries?name=` · `POST …/{library_id}/versions` · `DELETE …/{library_id}` | Detsamma för ett av organisationens förvaltningsobjekt, vart och ett också med `asset_id`: dess medlemmar läser, dess managers håller dem, och filerna i projekten som är kopplade till förvaltningsobjektet når dem, efter projektets och före organisationens. 404 för ett förvaltningsobjekt som inte är organisationens. Högst 100 per förvaltningsobjekt och 2 GiB tillsammans. Annonseras som `asset_type_libraries_url` |
| `GET`/`POST /documents/1.0/users/me/type-libraries?name=` · `POST …/{library_id}/versions` · `DELETE …/{library_id}` | Detsamma för anroparens egna bibliotek, som anroparens ändringsset når i varje projekt anroparen är medlem i, och ingen annans; högst 20 och 500 MiB tillsammans |

En container i listan:

```json
{
  "document_id": "3f0c…",
  "information_id": "PRJ-A-M-0001",
  "fields": {"projekt": "PRJ", "upphov": "A", "typ": "M", "nummer": "0001"},
  "title": "Arkitektmodell",
  "description": "",
  "container_type": "model",
  "classification": null,
  "path": "/Modeller/Arkitekt",
  "team": {"team_id": "…", "name": "Arkitekt"},
  "latest_version": {"version_index": 4, "commit": "9b1e…",
                     "files": [{"file_name": "ark.ifc", "size_in_bytes": 1048576, "sha256": "…"}]},
  "revision": {"revision_id": "…", "number": 2, "code": "P01", "status": "S1", "state": "shared"},
  "actions": ["update", "upload", "revise", "lock"],
  "lock": null,
  "links": {"document_versions": "https://cde.example/documents/1.0/documents/3f0c…/versions"}
}
```

`actions` säger vad anroparen får göra med den. Fälten prövas mot mallen: ett värde utanför ett fälts kodlista, ett
löpnummer av fel längd, en typ som mallen inte har, eller en sökväg med ett tomt led, `.` eller `..` ger 400 som
säger vad som är fel, och en informationsidentifierare som en annan container i projektet har ger 409. Ett dokument
som laddats upp genom Documents API har ingen identifierare förrän dess fält är satta, och dess sökväg är `/`.

`revision` är containerns senaste revision, och `actions` kan vara `update`, `upload`, `share`, `publish` och
`revise`. En revision i `wip` tar emot nya versioner. En version till en revision i `shared` eller `published`, också
genom Documents API 1.0, öppnar en ny revision i `wip`, så att det som delats aldrig ändras. Revisionskoden följer
mallens revisionsregel: `P01`, `P02` … när en revision delas och `C01`, `C02` … när den publiceras. Publiceringen
(`…/versions/{n}/publication`) för revisionen till `published`, genom `shared` om den stod i `wip`. När servern håller
ett repo per projekt får en delad eller publicerad versions commit en annoterad tagg,
`containers/{document_id}/{code}-{state}`, som journalen nämner. Dokument från före revisionerna blev en revision i
`shared`, eller i `published` om någon version var publicerad.

Med `team_visibility` är en revision i `wip` containerns teams (K9, K14). En container får teamet hos den medlem som
skapar den, när medlemmen är med i precis ett team; en container utan team är hela projektets. Dess versioner i `wip`
ses bara av teamet (dess medlemmar och dess ansvarige) och projektets managers, överallt där servern visar en version:
Documents API, containrarna, BCF:s `files_information`, IFC-rutterna, historiken, geodatan och MCP-verktygen. Övriga i
projektet ser containern när en revision har delats, och då bara dess delade och publicerade versioner; journalen visar
dem bara flyttarna ut ur `wip`. Bara teamet och managers lägger till versioner, genom båda API:erna, och bara de
godkänner en ändringsmängd in i den (annars 403); en förhandskontroll läses bara av den som gjorde den och av managers.
Det gäller också uppladdningar genom Documents API 1.0: i ett projekt med team är ett nytt dokument uppladdarens teams
pågående arbete tills det delas.

Med `lock` i `parts` bär en container `lock`: `null`, eller `{held_by, since, until, note, mine}` medan någon har det,
och `actions` har `lock` för den som får skriva och `unlock` för innehavaren och de projektansvariga. Medan någon annan
har låset är varje skrivning till containern genom det här tillägget (`PATCH`, `…/versions`, `…/transitions`,
`…/requirements` och att ta låset), och en återställning, ett godkännande av ett ändringsförslag eller en ny version
som STEP-patch av samma dokument, 423 `locked` med `field: "lock"`, `held_by` och `until`, innan `If-Match` prövas,
och anroparens `actions` har ingen skrivning; det gäller också de projektansvariga, som släpper låset först. Journalen
har `locked` (anteckningen i `reason`) och `unlocked` (`outcome` `released` eller `overridden`); en förnyelse
journalförs inte. Ett lås binder ingen när `until` har passerats. Documents API 1.0 tittar inte på låset.
Varje dokument i ett projekt är en container, också ett utan team eller revision, så ett vanligt dokument låses på samma sätt.

Med `information_models` i `parts` bygger containrarna informationsmodeller (K16): en modell är projektets, med namn,
beskrivning och ansvarigt team, och en container kan ingå i flera modeller, vilka filer den än har (IFC-modeller,
GeoPackage- och GeoJSON-lager, ritningar). Medlemskapet hör till containern, inte till dess revision: det ändras utan
ny revision, och varje ändring står i modellens journal. `information_models_url` och `information_model_url` är
adresserna:

| Rutt | Vad den gör |
|---|---|
| `GET …/information-models` | Projektets modeller efter namn, för varje medlem: `model_id`, `name`, `description`, `team`, `member_count`, `created_at`, `created_by`, `updated_at`, `updated_by` och `actions` (`update`, `add`, `remove`, `delete`); `$top`, `$skip`, `X-Total-Count`, `Link`, ETag och 304 |
| `POST …/information-models` | `{name, description?, team_id?}` av en editor eller manager; teamet som för en container. 201 med `Location`, modellen och dess `ETag`; 409 `conflict` med `field: "name"` när projektet har en modell med namnet |
| `GET …/information-models/{model_id}` | Modellen med `members`: `document_id`, `information_id`, `title`, `container_type`, `path`, `revision`, `latest_version`, `added_at`, `added_by` |
| `PATCH …/information-models/{model_id}` | `{name?, description?, team_id?}` under `If-Match`; teamet bara av en manager |
| `PUT`/`DELETE …/information-models/{model_id}/members/{document_id}` | En container in eller ut, under `If-Match`; svaret är modellen med dess nya `ETag`, och en som redan är med behåller den |
| `DELETE …/information-models/{model_id}` | En manager tar bort modellen under `If-Match` (204); containrarna står kvar |
| `POST …/information-models/{model_id}/publication` | Med `model_publication` i `parts`: en manager publicerar modellens delade containrar tillsammans, alla eller ingen: `{containers: [{document_id, etag, status?}], reason?, dry_run?}`, 1 till 200, var och en med den ETag som lästes. 200 med `published` (`document_id`, `revision` och den nya `etag`) och `left_out`, modellens övriga containrar med `state` och `code` (`not_named`, `not_shared` eller `already_published`). 409 `conflict` med `field: "containers"` och `containers`, var och en med `document_id`, `code` (`changed`, `locked`, `not_shared` eller `not_in_model`) och `message`, och då publiceras inget. Med `dry_run` är svaret detsamma utom `etag`, som är `null`, och inget skrivs |
| `GET …/information-models/{model_id}/journal` | `at`, `username`, `action` (`created`, `changed`, `added`, `removed`) och `document_id`, äldst först |
| `POST …/information-models/{model_id}/element-status` | Med `element_status` i `parts` (F278 a): en utförare eller varje roll över för in ett elements status på bygget, `{global_id, status, at, client_id, note?}`: elementets IFC-GlobalId (22 tecken), en status ur mallens `element_status_codes` (400 `validation_error` för en annan), när det fick den (`at`, med tidszon; lagras i UTC), ett UUID v4 som klienten gör och `note` högst 4000 tecken. 201 med posten; samma `client_id` från samma skribent igen svarar 200 med den post som redan är införd och lägger inte till något, så en klient som tappat svaret skickar det igen. Poster läggs bara till: en senare status är en ny post |
| `POST …/information-models/{model_id}/element-status/batch` | Med `element_status_batch` i `parts`: `{items: [...]}`, 1 till 500 poster som ovan, i ett anrop. 200 med `items`, ett svar för var och en i samma ordning: `client_id` och `result`, `recorded` eller `present` (samma `client_id` var redan införd) med posten i `entry`, eller `refused` med `field` och `message` för en status som mallen saknar, vilket inte stoppar de andra. En post i fel form ger 400 för hela anropet, och då förs inget in |
| `GET …/information-models/{model_id}/element-status` | `{items, next}` i den ordning de fördes in, för varje medlem, varje post `{global_id, status, at, recorded_at, by, team_id, team_name, note}`; `by` är skribentens användarnamn och `team_id` skribentens team när skribenten är med i ett enda. `?since=` med ett tidigare `next` ger det som kom efter, `?limit=` högst 1000 |

Modellens team och managers ändrar den, och varje editor när den saknar team. En medlem ser i en modell bara de
containrar den får se, i `members`, `member_count` och journalen, och ETag:en gäller det anroparen ser. En containers
eget svar (`GET …/containers/{document_id}`) nämner dess modeller i `information_models`. En container som tas bort
lämnar sina modeller utan journalrad; en som anroparen inte längre får se faller bara ur dess vy.

Med `requirements` i `parts` bär containrarna informationskrav (K15). Ett krav finns bara där dess ägare finns:
projektets (`PIR`) eller ett teams som utsedd part (`EIR`); organisationernas och förvaltningsobjektens (OIR, AIR)
kommer senare. Varje krav har en prövning, som säger vilka filtyper den gäller: `ifc_schema` (IFC-schemat utan
avvikelser), `step` (filen läses som STEP), `gherkin` (buildingSMART:s regler utan fel) och `ids` (ingen underkänd
specifikation i en av projektets IDS-containrar), alla fyra för IFC (`.ifc`, `.ifczip`); en server med
geodatamodulen har också tre för GeoPackage och GeoJSON (se nedan). `check_kinds` i capabilities listar de prövningar
servern erbjuder, var och en med sina filtyper. Ett krav når containrarna i
sin omfattning, som i ISO 19650: ett PIR projektets alla containrar, ett EIR teamets, båda avgränsade med
`container_types` och `classifications` där de anges. `requirements_url`, `requirement_url` och
`container_requirements_url` är adresserna:

| Rutt | Vad den gör |
|---|---|
| `GET …/information-requirements` | Projektets krav, PIR före EIR, efter kod, för varje medlem: `requirement_id`, `level`, `team`, `code`, `title`, `description`, `check` (`kind`, `ids_document_id` för `ids`), `file_types`, `container_types`, `classifications`, `retired`, `retired_at`, `created_at`, `created_by`, `updated_at`, `updated_by` och `actions` (`update`, `retire`); `?retired=true` med de avvecklade; `$top`, `$skip`, `X-Total-Count`, `Link`, ETag och 304 |
| `POST …/information-requirements` | `{level, team_id (bara EIR), code, title, description?, check, container_types?, classifications?}` av en manager. 201 med `Location`, kravet och dess `ETag`; 409 `conflict` med `field: "code"` när projektet har ett med koden, avvecklade medräknade |
| `GET`/`PATCH …/information-requirements/{requirement_id}` | Ett krav; en manager ändrar det under `If-Match`, och revisioner i `wip` följer med |
| `DELETE …/information-requirements/{requirement_id}` | En manager avvecklar kravet under `If-Match` (204): revisioner i `wip` har det inte längre, frysta behåller sin kopia |
| `GET …/containers/{document_id}/requirements[?revision=n]` | Kraven på den senaste revision anroparen ser, eller på revision `n`: `{revision: {number, code, state}, frozen, frozen_at, requirements}`, vart och ett med `requirement_id`, `level`, `code`, `title`, `check`, `file_types`, `source` (`scope`, `added`), `applies`, `reason`, `status`, `detail`, `checked_at` och `version_index`. `ETag` är containerns |
| `PUT …/containers/{document_id}/requirements/{requirement_id}` | `{applies, reason?}` under containerns `If-Match`, av containerns team eller en manager medan revisionen är i `wip` (`requirements` i dess `actions`); `reason` krävs när `applies` är false, och utanför `wip` blir svaret 409 med `state`. Svaret är som för `GET`, med containerns nya `ETag`; ett val som inte ändrar något behåller den |

`status` bedöms på den senaste kontrollen av revisionens senaste version: `passed`, `failed` (med en kort `detail`:
antalet schemaavvikelser eller regelfel, eller namnen på de underkända specifikationerna), `not_checked` (ingen
version ännu, en kontroll som inte är klar eller inte gjordes, inga gherkin-regler på servern, ingen IDS-kontroll ännu,
eller en mot en äldre version av IDS:en) och `not_applicable` för en filtyp som prövningen inte gäller. Ett krav som tagits
bort står kvar i listan med `applies: false` och sitt skäl. Varje val är en rad i containerns journal
(`requirement_added`, `requirement_removed`, med `requirement_id` och `reason`) och sätter revisionens `changed_at`,
så att containerns `ETag` ändras. När revisionen delas fryses dess uppsättning på den, varje krav som det var och med
sitt resultat då (`frozen: true`); en ny revision ärver tilläggen och borttagningarna. Varje container i listan och i
sitt eget svar har `requirements_summary`: hur många av dess gällande krav som är `passed`, `failed`, `not_checked`
och `not_applicable`, och hur många som är `removed`, för den senaste revision anroparen ser. En IDS-container som
anroparen inte får se nämns inte, och dess krav är `not_checked` för den anroparen.

Geodatamodulens prövningar bedöms på det den läste in ur filen (`.gpkg`, `.geojson`), några minuter efter
uppladdningen; dessförinnan är de `not_checked`:

| `check` | Godkänd när |
|---|---|
| `{"kind": "geodata_readable"}` | Modulen kunde läsa filen; `failed` med skälet när den inte kunde |
| `{"kind": "geodata_crs", "crs": "EPSG:3006"}` | Varje lagers eget referenssystem, filens före serverns omräkning, är det angivna; `failed` listar de andra, `namn (EPSG:3010)`. `crs` kan anges som `EPSG:3006`, `3006`, OGC:s URN eller OGC:s URI och sparas som `EPSG:3006` |
| `{"kind": "geodata_layers", "layers": [{"name": "plangrans", "fields": ["id"]}]}` | Filen har vart och ett av de 1–50 lagren med minst sina 0–100 fält, namnen som de skrivs; `failed` listar det som saknas, `layer plangrans; field id in egenskapsgrans` |
| `{"kind": "detaljplan_natspec", "version": "4.1"}` | En `.geojson`-fil som är en detaljplan enligt Lantmäteriets nationella specifikation Detaljplan 4.1 (dess `FeatureCollection` har `"feature:mediatyp": "application/vnd.lm.detaljplan.v4+json"`) bryter inte mot något av de krav som stoppar en leverans till Nationella geodataplattformen; `failed` listar dem, `stop: DP-0003 (<objektidentitet>)`. Bara varningar godkänns och listas som `warning: DP-Krav-0013 (…)` (F249 a). En fil som inte är en detaljplan underkänns |
| `{"kind": "oversiktsplan_natspec", "version": "1.0"}` | Detsamma för en översiktsplan enligt Lantmäteriets nationella specifikation Översiktsplan 1.0 (`"feature:mediatyp": "application/vnd.lm.oversiktsplan.v2+json"`): `stop: OP-JSON-042 (<objektidentitet>)` för det som utbytesmodellen eller dess schema kräver, `warning: OP-055 (…)` för resten. En fil som modulen inte kunde läsa underkänns med skälet |

`geodata_crs` och `geodata_layers` är `not_checked` med `the file could not be read` när modulen inte kunde läsa
filen. Alternativen ingår i `check` i ett krav, i en containers rad och i en fryst rad; en `PATCH` med en ny `check`
ändrar dem. En prövning som servern inte erbjuder, eller alternativ som inte håller, ger 400 med `field: "check"`.

En detaljplans krav, deras id (`DP-Krav-0002`, `DP-0002`, `BAS-006` …), nivåer (`stop` eller `warning`), ord på
svenska och engelska och källor står i
[`dataregium/geo/natspec-detaljplan-4.1.json`](../../dataregium/geo/natspec-detaljplan-4.1.json); `checked: false` märker
de som servern inte prövar, och `needs: "catalogue"` den som den prövar bara där installationen har hämtat Boverkets
planbestämmelsekatalog: `DP-Krav-0017`, en bestämmelses referens och formulering som katalogen har dem. Operatören
hämtar den gällande utgåvan från Boverkets API med `dataregium geo catalogue --accept-terms`, och godtar då Boverkets
villkor för installationen, och kör det igen för en nyare; servern frågar aldrig Boverket när den prövar en plan.
Planens planer och
bestämmelser blir geodatamodulens lager `detaljplan` och `planbestammelse`, och ett fynd nämner ett objekt med dess
identitet, aldrig med dess text.

En översiktsplan enligt den nationella specifikationen Översiktsplan (`"feature:mediatyp":
"application/vnd.lm.oversiktsplan.v2+json"`) blir lagren `oversiktsplan`, `beslut` och `innehall`: planen och dess
beslut utan geometri, innehållet med sin. Innehåll i en andra projektion får ett eget lager, `innehall_3006`. Ett
katalogvärde anges som sitt ord. En geometri som inte följer specifikationen gör att `geodata_readable` underkänns med
objektets plats i filen. `innehallsgrupp` är katalogens grupp för innehållets typ. Kraven i
`oversiktsplan_natspec` står i
[`dataregium/geo/natspec-oversiktsplan-1.0.json`](../../dataregium/geo/natspec-oversiktsplan-1.0.json), i samma form; det
som kräver Boverkets ÖP-katalog, tidigare versioner eller kommunens andra planer prövas inte.

Med `organisations` i `parts` kommer kraven också från organisationen som projektet görs för (OIR) och från dess
förvaltningsobjekt (AIR). Serverns administratör håller organisationerna och deras förvaltningsobjekt, gör användare
till `member` eller `manager` i dem och kopplar ett projekt till en organisation och, om det finns, ett av dess
förvaltningsobjekt (avsnitt 7). En organisations managers håller dess OIR och förvaltningsobjektens AIR; de når varje
container i organisationens projekt (OIR) eller i förvaltningsobjektets projekt (AIR), avgränsade med
`container_types` och `classifications`, och fungerar som ett PIR: teamet tar bort ett med skäl i `wip`, delning
fryser dem och `requirements_summary` räknar dem. Deras prövningar är de i `check_kinds` utom `ids`. En organisations manager ser dess krav, aldrig projektens innehåll eller resultat.

| Rutt | Vad den gör |
|---|---|
| `GET /documents/1.0/organisations` | Anroparens organisationer efter namn: `organisation_id`, `name`, `description`, `role` (`member`, `manager`), `assets` (`asset_id`, `name`, `description`) och `actions` (`requirements` för en manager); `$top`, `$skip`, `X-Total-Count`, `Link`, ETag och 304 |
| `GET /documents/1.0/organisations/{organisation_id}` | En, för dess medlemmar (annars 404) |
| `GET`/`POST …/organisations/{organisation_id}/information-requirements` | Dess OIR och AIR, OIR först, efter kod, för dess medlemmar, `?retired=true` med de avvecklade; en manager skapar ett med `{level: "OIR"\|"AIR", asset_id (bara AIR), code, title, description?, check: {kind}, container_types?, classifications?}`. 400 med `field: "asset_id"` för ett AIR utan ett av organisationens förvaltningsobjekt eller ett OIR med ett, `field: "check"` för ett `check.ids_document_id` (organisationen håller sin egen fil, nedan); 409 med `field: "code"` |
| `GET`/`PATCH`/`DELETE …/information-requirements/{requirement_id}` | Som för ett projekts krav: en `ETag` på `GET`, ändras och avvecklas av en manager under `If-Match` |
| `PUT …/information-requirements/{requirement_id}/ids` | En manager lägger IDS-filen för ett krav av slaget `ids`, kroppen som den är (`application/xml`, namnet i `Content-Disposition`, `filename*` för UTF-8, högst 10 MiB), under kravets `If-Match` (428, 412); 400 med `field: "body"` för en kropp som inte är en IDS, 413 när den är för stor, 409 när kravet är avvecklat. Svaret är kravet med sin nya `ETag`; den senaste versionen av varje IFC-dokument i de projekt kravet når kontrolleras om, högst 500 |
| `GET …/information-requirements/{requirement_id}/ids` | Filen, för organisationens medlemmar; `ETag` är dess SHA-256, med 304; 404 innan det finns en fil |
| `GET /documents/1.0/projects/{project_id}/organisation` | `{organisation, asset}`, vart och ett `null` eller `{…_id, name}`, för varje medlem i projektet |

Varje kravrad, i projektets lista och i en containers, har `organisation` och `asset` (`null` för ett PIR eller ett
EIR). Ett projekts lista har organisationens OIR och förvaltningsobjektets AIR, i ordningen OIR, AIR, PIR, EIR efter
kod, med `actions: []`: de ändras i organisationen.

Ett OIR eller AIR av slaget `ids` håller sin egen IDS-fil: dess `check` är `{kind: "ids", ids_file: null | {name,
sha256, size, uploaded_at, url}}`, med `url` bara i organisationens listor, eftersom en medlem i projektet inte behöver
vara medlem i organisationen. En containers rad följer den senaste kontrollen av dess fil: `passed` eller `failed` med
de specifikationer som inte uppfylldes, och `not_checked` så länge filen inte kontrollerats mot kravets fil som den är
nu. När slaget ändras släpps filen.

Med `handover` i `parts` avslutar en projektansvarig ett färdigt projekt och lämnar över det till förvaltningen (K17).
Den senaste revisionen av varje container lämnas till projektets förvaltningsobjekt om den är publicerad; en container
vars senaste revision fortfarande är i `wip` eller `shared` sparas som den står och räknas upp i `not_handed_over`.
Med `model_id` lämnas bara den informationsmodellens containrar över. Ett projekt utan förvaltningsobjekt arkiveras
bara. Efter avslutet är varje medlem läsare överallt i projektet (BCF, containrarna, kontrollplanerna, geodatan och
modellverktygen): listorna `actions` är tomma och varje ändring svarar 403, medan läsningen är som förut. En utförare
når inte längre projektet. Varje containers journal får `action: "closed"` med `outcome` `handed_over` eller
`archived`, och `reopened` om en serveradministratör öppnar projektet igen; det som lämnats över står kvar. Varje svar
om en container och varje projekt i `GET /kpl/1.0/projects` har `handover_state`: `open`, `closed`, eller `expired`
när `retain_until` har passerat. Servern raderar aldrig själv ett projekt vars lagringstid gått ut; administratören
gör det.

| Rutt | Vad den gör |
|---|---|
| `GET …/projects/{project_id}/handover` | För varje medlem, med `ETag`: `state`, `closed_at`, `closed_by`, `retain_until`, `reason`, `asset_id`, `model_id`, `reopened_at` (alla från det senaste avslutet, `null` före det första; projektets förvaltningsobjekt nu finns i `project_organisation_url`), `handed_over` (`document_id`, `information_id`, `title`, `revision_number`, `code`), `not_handed_over` (`document_id`, `information_id`, `title`, `state`), båda de containrar anroparen ser, och `actions` (`close` för en projektansvarig i ett öppet projekt) |
| `POST …/projects/{project_id}/handover` | En projektansvarig avslutar projektet med `{retain_until: "YYYY-MM-DD", reason?, model_id?}` och `If-Match`: 428 utan, 412 med `field: "If-Match"` när den är inaktuell, 400 med `field: "retain_until"` för ett datum före i dag, mer än 100 år fram eller inget datum, och `field: "model_id"` för en modell som inte är projektets; 403 för andra. Svaret är som `GET` |
| `GET /documents/1.0/organisations/{organisation_id}/assets/{asset_id}/information` | Det som förvaltningsobjektet fått från varje projekt som avslutats på det, för organisationens medlemmar (404 för andra): `project` (`project_id`, `name`, `closed_at`), `document_id`, `information_id`, `title`, `container_type`, `classification`, `revision_number`, `code`, `version_index`, `handed_over_at`, `file` (`file_name`, `size_in_bytes`, `sha256`) och `links.download`; `$top`, `$skip`, `X-Total-Count`, `Link` |
| `GET …/assets/{asset_id}/information/{document_id}/download` | Den överlämnade versionens fil, för organisationens medlemmar |

### Öppna filer (tillägg)

Med `open_files` påslaget i kapabilitetsdokumentet (`DATAREGIUM_OPEN_FILES_ENABLED`, avstängt från början, ADR 0046) kan en projektansvarig göra en version av ett dokument öppet tillgänglig, som en fil vem som helst får hämta. Beslutet gäller bara den versionen, aldrig en senare, och inget annat om projektet visas.

| Anrop | Vad det gör |
|---|---|
| `GET …/documents/{document_id}/versions/{version_index}/open` | För en projektansvarig: `open` (den öppna filen eller null), `licences` (SPDX-id och adress) och `people`, namnen och kontaktuppgifterna som hittats i en IFC-fil, null för en fil som servern inte läser |
| `PUT …/documents/{document_id}/versions/{version_index}/open` | `{licence, confirm: true, title?, people?}`, `licence` någon av `CC-BY-4.0`, `CC-BY-SA-4.0` och `CC0-1.0`. 201 med den öppna filen; 409 med `reason` `open` när den redan är öppen, och `people` med namnen när filen har några och `people` inte är true. Journalen får `made_open` |
| `DELETE …/documents/{document_id}/versions/{version_index}/open` | Avslutar det: adressen svarar 404 direkt, och kopior som redan hämtats finns kvar; 204. Journalen får `withdrawn` |
| `GET …/projects/{project_id}/open-files` | Det projektet har öppet, för en projektansvarig, det senaste först |
| `GET /open/{open_id}/about` | Utan inloggning: `id`, `title`, `file_name`, `size_in_bytes`, `sha256`, `licence`, `licence_url`, `opened_at`, `url` (sidan att dela) och `file_url` |
| `GET /open/{open_id}/file` | Utan inloggning: filen, hel eller den del `Range` ber om, med `Content-Length`, `Content-Disposition`, SHA-256 som `ETag` och licensen i `Link` |

De två sista svarar `Access-Control-Allow-Origin: *`, så att en webbsida på vilket ursprung som helst, även en som öppnats från en fil, kan läsa dem; skicka ingen `Authorization`. En adress tar 120 anrop i minuten från en klient. Jämför filen med `sha256` när den har kommit fram.

Metadatan för en version som är öppen har `open_url`, dess sida, och `open_licence`.

**En fast adress** (`open_files.latest`, ADR 0050) ger den version som öppnades senast, av en IDS eller ett typbibliotek. Den görs innan något är öppet, så att den kan skrivas i filen, till exempel som bibliotekets `Location`, och den som har en äldre kopia hittar den nya.

| Anrop | Vad det gör |
|---|---|
| `GET`, `HEAD /open/latest/{address_id}` | Utan inloggning: själva filen, utan omdirigering och med samma huvuden som `/open/{open_id}/file`. `If-None-Match` med `ETag` ger 304. 404 så länge ingen version är öppen |
| `GET /open/latest/{address_id}/about` | Som `/open/{open_id}/about`, för den version adressen ger nu |
| `GET`, `PUT`, `DELETE …/documents/{document_id}/open-address` | Adressen för en IDS eller ett av projektets typbibliotek: `id`, `url`, `about_url`, `every_version`, `made_at` och `open` (`version_index`, `title`, `licence`, `sha256`, `opened_at`, `url`, eller null). Den som ser dokumentet läser den; en projektansvarig skickar `PUT {every_version?, confirm?}`, en gång till utan att id:t ändras, och 409 för ett annat dokument |
| Samma under `…/type-libraries/{library_id}/open-address` | Adressen för en organisations eller en tillgångs uppladdade bibliotek, för organisationens ansvariga |
| `GET`, `PUT`, `DELETE …/type-libraries/{library_id}/versions/{version_index}/open` | Som för ett dokuments version, för organisationens ansvariga |

Varje ny version öppnas för sig, om inte utgivaren väljer `every_version` med `confirm: true`: då är var och en offentlig så fort den laddats upp, även ett utkast, med samma titel och licens som den senast öppnade, från det att en första har öppnats och så länge dokumentet är en IDS eller ett typbibliotek; det går alltid att stoppa med `{}`, och adressen går alltid att ta bort. Säg det till den som laddar upp: `every_version` säger det i förväg, och `open_url` i versionens metadata, eller `open` i ett uppladdat biblioteks `versions`, efteråt. När den senast öppnade versionen avslutas ger adressen den närmast före som fortfarande är öppen. Serverns egna bibliotek öppnar en administratör på administrationens sida. Inget verktyg i MCP-ändpunkten publicerar något.

### Geodata (tillägg)

När servern har geodatamodulen säger kapabiliteterna det i `extensions.geo`;
utan den saknas nyckeln. Modulen läser in varje version av ett
GeoPackage- (`.gpkg`) eller GeoJSON-dokument (`.geojson`) några minuter efter uppladdningen, och visar dess
lager som OGC API - Features - Part 1, bara för läsning, med en token med scope
`documents`, för projektets medlemmar:

| Adress | Vad den ger |
|---|---|
| `GET /geo/1.0/projects` | Den inloggade användaren (`user`: `id`, `name`) och de projekt användaren är medlem i |
| `GET /geo/1.0/projects/{project_id}/` | Landningssidan, med länkarna till API:ets definition, konformansen och samlingarna |
| `GET …/conformance` | Core, GeoJSON och OpenAPI 3.0 |
| `GET …/collections` | En samling för varje lager i den senast inlästa versionen av varje GeoPackage-dokument: `{document_id}.{lager}`; med `?model={model_id}` bara de som hör till en informationsmodells containrar (`model_collections_url`), 404 för en modell som inte finns i projektet |
| `GET …/collections/{collection}/items` | Dess objekt som GeoJSON i CRS84: `limit` (1–10000, 1000), `bbox`, nästa sida genom `rel="next"` |
| `GET …/collections/{collection}/items/{fid}` | Ett objekt |

Varje version av ett dokument som modulen har läst in finns kvar: `?version=` på
en samling, dess objekt eller ett objekt läser den versionen (Documents API:s
`version_index`), och utan den visas den senaste. En samling ger
`version_index`, `versions` (nyast först), länkarna `predecessor-version`,
`successor-version` och `latest-version`, och `describedby` till dokumentets
version i Documents API; ett svar på `?version=` får sparas en timme.
`fid_stable` säger om ett objekts `id` är filens egen nyckel, som det behåller
från version till version så länge verktyget som skriver filen gör det, eller
ett radnummer. En frågeparameter som API:et inte definierar ger
400, och ett projekt som anroparen inte är medlem i 404.

`GET /geo/1.0/projects`, som `extensions.geo.projects_url` anger, låter en klient
hitta ett projekt också på en server som har geodatamodulen men inga
OpenCDE-API:er och därmed ingen Foundation API. Varje projekt ger `project_id`,
`name`, anroparens `role`, `layers` (antalet samlingar), `last_import_at` (när
modulen senast läste färdigt en fil, eller `null`) och länkarna `self` till
landningssidan och, där modulen själv tar emot filerna, `files`.

`…/collections/{collection}/queryables` ger lagrets fält som JSON Schema, och
objekten tar `filter`, ett villkor i Basic CQL2 som text
(`filter-lang=cql2-text`) på dem: jämförelser (`=`, `<>`, `<`, `<=`, `>`, `>=`)
med en sträng, ett tal, `TRUE` eller `FALSE`, `IS [NOT] NULL`, `AND`, `OR`, `NOT`
och parenteser, som `dokumentavsnitt = 'natur' AND NOT (namn IS NULL)`. Ett namn
som inte är en queryable, något utöver Basic CQL2, eller ett filter över 4096
tecken, 200 termer eller 16 nivåer ger 400; servern gör om filtret till bara
parametrar, aldrig till SQL-text.

Varje samling har också vektorplattor, OGC API - Tiles i WebMercatorQuad, som
dess länk `http://www.opengis.net/def/rel/ogc/1.0/tilesets-vector` leder till:
`…/collections/{collection}/tiles/WebMercatorQuad` är plattsetets metadata, med
TileJSON:s `minzoom`, `maxzoom`, `bounds` och `vector_layers`, och
`…/WebMercatorQuad/{tileMatrix}/{tileRow}/{tileCol}` en platta som MVT (nivå
0–22, en tom platta 204), med lagret namngivet som samlingens lager, `fid` som id
och egenskaperna som i objekten. En platta har högst 20 000 objekt och säger
`OGC-Tile-Thinned: true` när de var fler. En platta av den senaste versionen får
sparas av webbläsaren och frågas om med sin ETag; plattorna har en egen gräns,
`DATAREGIUM_RATE_LIMIT_TILES` (3000 per minut och adress).

En server utan OpenCDE-modulen har inget Documents API, och geodatafilerna
kommer in genom modulens egen väg; `extensions.geo.files.enabled` säger vilket.
En editor eller förvaltare i projektet skickar en fil som kroppen i ett enda
anrop, som `application/geopackage+sqlite3` eller `application/geo+json`, vilket
dess första byte måste vara (annars 415), högst
`extensions.geo.files.max_size_in_bytes` (413):

| Adress | Vad den gör |
|---|---|
| `POST …/files?name=plankarta.gpkg` | En ny fil, dess första version: 201 med `file_id`, `version_index`, `sha256`, `size_in_bytes`, `content_type`, `created_at`, `etag` och `state` `waiting`, filen i `Location` |
| `POST …/files/{file_id}/versions` | Dess nästa version, av samma typ |
| `GET …/files` | Filerna, var och en med sin senaste version |
| `GET …/files/{file_id}` | En fil och dess versioner, nyast först |
| `DELETE …/files/{file_id}` | Filen, dess versioner och deras lager: 204 |

En versions `state` är `waiting`, `running`, `done` eller `failed` med `error`;
när den är inläst ger den sin `bbox` i CRS84 och sina `layers`, vart och ett med
`source_epsg`, `features` och sin samling. `Content-Digest: sha-256=:…:`
(RFC 9530) eller `?sha256=` gör en kropp med en annan kontrollsumma till 400, och
en `Idempotency-Key` ger samma 201 igen för samma nyckel och kropp inom ett dygn,
eller 422 för en annan kropp. `DELETE` med `If-Match` (filens `etag` eller
ETag:en för dess `GET`) svarar 412 när filen har ändrats. En samlings
`describedby` är då filen. Där OpenCDE-modulen är installerad svarar adresserna
404, och Documents API är vägen in.

## 5. Korrelera din logg med serverns

Skicka ett `X-Request-ID`-huvud (1–128 tecken ur `A-Za-z0-9._-`) med varje
begäran, så ekar servern det i svaret och binder det till sina egna
loggrader; utan ett sådant myntar servern ett id och returnerar det. Huvudet
är tillåtet i CORS-preflights och exponerat för webbläsarklienter.

När operatören har slagit på begärandeloggen (`DATAREGIUM_REQUEST_LOG_ENABLED`,
ett tillägg utanför specifikationerna) kan en administratör se serversidan av
varje anrop på `/admin/requests`, och en administrationsklient kan läsa samma
poster som JSON:

```http
GET /admin/api/requests?client_id=<your client id>&since=2026-11-05T10:00:00Z&limit=200
Authorization: Bearer <token with the admin scope>
```

Tokenen måste bära scopet `admin`, som en klient begär uttryckligen
(`scope=profile bcf documents admin`), och användaren måste vara
administratör. Posterna innehåller metod, sökväg, operation, status, tid,
request-id, bytestorlekar och anroparen, aldrig kroppar eller tokens.
JSON-administrations-API:t serveras så länge `DATAREGIUM_ADMIN_API_ENABLED` är
sant (standard), oberoende av HTML-administrationen; kapabilitetsdokumentet
(§1) talar om ifall det är på.

## 6. Fel

Varje misslyckande svarar med Foundation API 1.6:s kropp,
`{"message": "..."}`, och aldrig med stackspår eller ekad indata. Som ett
tillägg bär varje fel som servern själv formar också en stabil `code` som din
applikation kan agera på eller översätta, medan `message` förblir en engelsk
mening för människor:

```json
{"message": "This operation needs the 'admin' scope", "code": "insufficient_scope"}
```

Ett `400` anger också det fält som är fel i `field` där servern kan avgöra det:
det fält i kroppen eller frågan som det första felet gäller, som `title`,
`team_id` (ett team som projektet saknar, eller en containers eller
informationsmodells team som inte kan avgöras) eller `ops` (ett steg i ett
ändringsset som är okänt eller inte ett som skrivverktygen gör). Läs `field` i
stället för orden i `message`, som kan ändras. `field` är ett namn, aldrig det
som skickades, och en nyckel som begäran hittat på får inget:

```json
{"message": "the project has no such team", "code": "validation_error", "field": "team_id"}
```

API-dokumentet (`/openapi.json`) anger `400` med den här kroppen för en begäran som
servern inte kan läsa, som servern svarar, där FastAPI själv skulle ange `422`.

| `code` | Status | När | Vad en klient gör |
|---|---|---|---|
| `validation_error` | 400 | Kroppen eller frågan klarade inte valideringen, ett OData-uttryck kunde inte kompileras, ett värde finns inte i projektets extensions, ett `Content-Range` eller en uppladdningsinstruktion är fel, en snapshot eller bitmap är inte PNG eller JPEG; `message` namnger fältet | Rätta begäran |
| `localhost_redirect` | 400 | En registrering angav `http://localhost` som redirect-URI, vilket den här servern inte tillåter | Registrera `http://127.0.0.1` i stället, eller berätta för operatören om `DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS` |
| `unauthenticated` | 401 | Ingen bearer-token | Logga in |
| `invalid_token` | 401 | Tokenen är okänd, utgången eller återkallad, eller bunden till MCP-ändpunkten (`WWW-Authenticate: Bearer error="invalid_token"`) | Förnya, logga sedan in igen |
| `insufficient_scope` | 403 | Tokenen saknar det scope som rutten kräver, till exempel `admin` | Auktorisera igen med det scopet |
| `forbidden` | 403 | Användarens roll i projektet tillåter inte handlingen (Foundation API 1.5), eller användaren är inte administratör på administrations-API:t | Visa meddelandet |
| `own_proposal` | 403 | Den som anropar har själv föreslagit ändringssetet, och i projektet godkänner en annan person (`approval_by_another`) | Säg att någon annan godkänner; dölj knappen när `may_approve` är falskt |
| `reauthentication_required` | 403 | En farlig administrationshandling och inloggningen är äldre än tio minuter | Auktorisera igen, upprepa sedan anropet |
| `two_step_required` | 403 | Ett administrationsanrop av en administratör som inte slagit på tvåstegsinloggning, där servern kräver det (`DATAREGIUM_TWO_STEP_FOR_ADMINS`, på som standard utom på den lokala motorn) | Slå på den under `/account`, upprepa sedan anropet |
| `not_found` | 404 | Ingen sådan resurs, en resurs utanför användarens projekt, eller en funktion som är avstängd (registrering, begärandelogg, administrations-API) | Visa meddelandet, läs om listorna |
| `conflict` | 409 | Ett guid som redan finns, eller en dubblerad länk | Hämta igen |
| `version_conflict` | 412 | Uppladdningen angav `base_version_index`, och dokumentet har redan en nyare version, på en server som inte sammanfogar eller med det båda sidor ändrat i `conflicts` och `conflict_details`; eller ett ändringsset krockar med det som ändrats sedan dess bas, i samma form, eller kan inte sammanfogas på den här servern (`["*"]`) | Hämta den senaste versionen, sammanfoga och ladda upp igen |
| `ifc_validation_failed` | 422 | Projektet avvisar filer med valideringsfel, och filen har sådana; `report` i kroppen är rapportens adress | Visa rapporten, låt användaren rätta filen och ladda upp igen |
| `dangling_reference` | 422 | En IFC-fil refererar till poster den inte har, i alla projekt (F287 a). `dangling` listar varje referens (högst 1000, `dangling_count` när listan kapats): den refererande postens `step_id`, `entity` och `guid`, `attribute` (schemats namn, som `ObjectPlacement`), `missing` (id:t den saknar) samt `in_base` och `in_latest` (om basversionen och den senaste har posten). `origin` är `upload` för den skickade filen, som finns kvar ett dygn som förhandskontroll på `report` där IFC-funktionerna är på, eller `merge` för serverns sammanfogning av den med den senaste versionen | `upload`: visa listan, låt användaren rätta filen och ladda upp igen; `merge`: hämta den senaste versionen, sammanfoga lokalt och ladda upp igen |
| `base_changed` | 409 | En STEP-patchs basversion har inte de byte som `base.sha256` anger | Skicka hela filen, eller en patch på den senaste versionen |
| `no_patch` | 409 | Ingen STEP-patch ger den ena versionen av den andra; `reason` säger varför | Hämta hela filen |
| `precondition_required` | 428 | Ändringen kräver `If-Match` med `ETag` från den senaste hämtningen; stämmer den inte blir det 412 `version_conflict` | Hämta igen och skicka dess `ETag` |
| `invalid_patch` | 422 | En STEP-patch har inte sin form eller passar inte sin bas; `field` anger stället, till exempel `lines[17]` | Skicka hela filen |
| `patch_mismatch` | 422 | En STEP-patch gör en annan fil än den `result_sha256` anger | Skicka hela filen |
| `locked` | 423 | Någon annan har containerns lås; `field: "lock"`, `held_by` och `until` | Vänta, eller be innehavaren eller en projektansvarig släppa det |
| `payload_too_large` | 413 | Begärans kropp överstiger serverns gräns, eller en BCF-binär överstiger `max_image_bytes`/`max_upload_bytes` | Rätta begäran |
| `upload_too_large` | 413 | En vald fil eller del överstiger uppladdningsgränsen (`max_size_in_bytes` i uppladdningsinstruktionerna) | Berätta gränsen för användaren |
| `rate_limited` | 429 | För många begäranden från en adress; `Retry-After` säger när | Vänta och försök igen |
| `internal_error` | 500 | Ett oväntat fel; `message` är alltid "Internal server error" | Rapportera med `X-Request-ID` |
| `unavailable` | 503 | PostgreSQL eller grafdatabasen kan inte nås ("The database is not available right now"), eller grafen är full | Försök igen senare |

Listan är sluten: en kod du inte känner till behandlas som en saknad, och du
visar `message`. Statusar som ramverket svarar med på egen hand (405, 415)
bär ingen kod. OAuth2:s token-endpoint behåller RFC 6749:s eget format
(`{"error": "invalid_grant", "error_description": "..."}`), som
specifikationen kräver, så agera på `error` där (`invalid_request`,
`invalid_client`, `invalid_grant`, `unauthorized_client`,
`unsupported_grant_type`, `invalid_scope`, `invalid_target`). Kapabilitetsdokumentet (§1)
serveras av varje server som skickar koder.

`GET /readyz` talar om för en klient som väntar om serverns databaser svarar
igen. En server utan graf (nivå 1 och 2) anger där `"graph": "none"`: den svarar
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
och `503` med `{"status":"not_ready","graph":"none","store":"unavailable"}`
medan PostgreSQL inte svarar.

## 7. Administrations-API:t (tillägg)

En administrationsklient (Dataspatiums flik Administration är den första)
läser det som sidorna under `/admin` visar, som JSON under `/admin/api/`, med
en bearer-token som bär scopet `admin` och tillhör en administratör.
Kapabilitetsdokumentet säger om API:t är på (`extensions.admin_api`) och
vilken version det har. Listor svarar `{"items": [...], "total": n}` och tar
`limit` (200 som standard, högst 1000) samt `q` eller `since` där det anges;
fel använder kroppen i §6.

| Endpoint | Returnerar |
|---|---|
| `GET /admin/api/overview` | `version`, `uptime_s`, `dialect` (var serverns egna data finns: `postgres`, `neo4j` eller `memgraph`), `graph_ok` (om den svarar), antalen `users`, `projects`, `clients`, `sessions`, `topics`, `documents`, `models`, och `request_log` (`enabled`, `rows`) |
| `GET /admin/api/users?q=&limit=` | användare (`id`, `username`, `name`, `email`, `is_admin`, `disabled`, `must_change_password`, `created_at`, `last_sign_in_at`, `projects` som `[{project_id, role}]`); `q` söker i användarnamn, namn och e-post |
| `GET /admin/api/users/{id}` | en användare; `projects` bär också projektets `name` |
| `GET /admin/api/projects?q=` | projekt med `members` (`user_id`, `username`, `role`), antalen `topics`, `documents`, `models`, `ai_policy` och `approval_by_another` |
| `GET /admin/api/projects/{id}` | ett projekt, även med dess `extensions` |
| `GET /admin/api/clients` | klienter (`client_id`, `name`, `description`, `url`, `public`, `dynamic`, `redirect_uris`, `disabled`, `created_at`, `expires_at`, `last_used_at`, `software_id`, `software_version`), aldrig någon hemlighet |
| `GET /admin/api/clients/{id}` | en klient |
| `GET /admin/api/sessions?user=&limit=` | en lista av två slag, `kind: "oauth2"` (en refresh-token-familj, `id` = familje-id) och `kind: "web"` (en webbläsarsession), var och en med `user_id`, `username`, `created_at`, `expires_at`, och `client_id`/`client_name`/`scope` eller `ip` där de är tillämpliga |
| `GET /admin/api/audit?type=&since=&limit=` | revisionshändelser med `at`, `type`, `actor` (användar-id), `client_id`, `ip`, `request_id` och tolkade `details` |
| `GET /admin/api/requests?...` | begärandeloggen (§5) |
| `GET /admin/api/settings` | `public_url`, `environment`, `dynamic_client_registration`, `request_log`, `ifcgraph`, `cors_origins`, `dataspatium_url`, `graph_public_bolt_url`, de påslagna `modules`, och varje `DATAREGIUM_*`-värde från inställningssidan under `raw`; hemligheter utelämnade |
| `GET /admin/api/health` | `ok` och inställningssidans `checks` (`name`, `ok`, `warning`, `detail`) |

Skrivningar, med samma kroppar som sidorna använder (`PUT` och `PATCH`
accepteras lika; `name` är det fullständiga namnet, `full_name` fungerar
också):

| Endpoint | Gör |
|---|---|
| `POST /admin/api/users` `{username, password?, name?, email?, is_admin?, must_change_password?}` | skapar en användare; utan `password` bär svaret `initial_password` en gång |
| `PUT /admin/api/users/{id}` `{name?, email?, disabled?, is_admin?}` | ändrar en användare; inaktivering återkallar tokens; inte för ditt eget konto |
| `DELETE /admin/api/users/{id}` | tar bort en användare med sessioner och tokens (farlig) |
| `POST /admin/api/users/{id}/reset-password` | sätter ett nytt lösenord som returneras en gång och som användaren måste byta (farlig) |
| `POST /admin/api/projects` `{name, extensions?}` · `PUT /admin/api/projects/{id}` `{name?, extensions?, block_on_validation_errors?, ai_policy?, approval_by_another?}` | skapar eller ändrar ett projekt |
| `DELETE /admin/api/projects/{id}` | tar bort ett projekt med allt i det (farlig) |
| `GET /admin/api/projects/{id}/trash` · `DELETE …/trash/{document_id}` | dokumenten en projektansvarig har lagt i papperskorgen, med namn och storlek; tar bort ett för gott (farlig): dess versioner, filer, modeller och del av projektets git-historik, så att senare commits får nya id:n. Granskningsloggen har kvar att det har funnits. 409 medan projektet har arbete på gång. Säkerhetskopior och redan tagna kopior har det kvar |
| `PUT /admin/api/projects/{id}/members/{user_id}` `{role}` · `DELETE …/members/{user_id}` | sätter eller tar bort en medlems roll (viewer, commenter, performer, contributor, editor, manager) |
| `POST /admin/api/clients` `{name, redirect_uris, public?, description?, url?}` | registrerar en klient; en konfidentiell får `client_secret` en gång |
| `PUT /admin/api/clients/{id}` `{name?, description?, url?, redirect_uris?, disabled?}` | ändrar en klient; inaktivering återkallar dess tokens |
| `POST /admin/api/clients/{id}/rotate-secret` | en ny hemlighet, returnerad en gång (farlig) |
| `POST /admin/api/clients/{id}/revoke` · `DELETE /admin/api/clients/{id}` | återkallar varje token för klienten · tar bort klienten med dess tokens (farlig) |
| `GET`/`POST /admin/api/organisations` `{name, description?}` · `GET`/`PATCH /admin/api/organisations/{id}` | organisationer med `members`, `teams`, `assets` och `projects` (med PostgreSQL); 409 med `field: "name"` för ett upptaget namn |
| `DELETE /admin/api/organisations/{id}` | tar bort en organisation med dess förvaltningsobjekt, medlemmar och team; 409 medan ett projekt, ett krav eller ett typbibliotek nämner den (farlig) |
| `PUT /admin/api/organisations/{id}/members/{user_id}` `{role: member\|manager}` · `DELETE …` · `PUT`/`DELETE …/teams/{team_id}` | sätter eller tar bort en medlem, eller ett team |
| `POST /admin/api/organisations/{id}/assets` `{name, description?}` · `PATCH /admin/api/assets/{id}` · `DELETE /admin/api/assets/{id}` | skapar, ändrar eller tar bort ett förvaltningsobjekt; borttagning är 409 medan ett projekt, ett krav eller ett typbibliotek nämner det (farlig) |
| `GET`/`POST /admin/api/type-libraries?name=` · `POST /admin/api/type-libraries/{id}/versions` · `DELETE /admin/api/type-libraries/{id}` | serverns typbibliotek, som varje fil i varje projekt når, uppladdade som organisationernas (högst 200 och 10 GiB tillsammans); borttagning tar bort versionerna och deras filer (farlig). Administrationens sida `/admin/cde/type-libraries` gör detsamma med formulär, borttagningen med administratörens lösenord |
| `GET`/`PUT /admin/api/projects/{id}/organisation` `{organisation_id, asset_id?}` | projektets organisation och förvaltningsobjekt; `null` för båda kopplar loss det; 400 med `field` för ett förvaltningsobjekt som inte är organisationens |
| `DELETE /admin/api/sessions/{id}` · `DELETE /admin/api/sessions?user=` | avslutar en session via listans `id` · avslutar varje session och token för en användare |

Farliga operationer kräver en **färsk inloggning**: tokenfamiljens
`auth_time`, satt när användaren autentiserade sig för auktoriseringskoden,
måste ligga inom de senaste tio minuterna; en refresh förnyar den aldrig.
Annars är svaret `403` med `code: reauthentication_required`, som en klient
möter genom att köra auktoriseringsflödet igen (en popup-inloggning) och
upprepa anropet. Engångsvärden returneras exakt en gång och loggas aldrig;
varje skrivning lämnar en revisionshändelse (`admin.*`) med anroparen,
klienten och anropets `X-Request-ID`.

### Graffråga (avstängd som standard)

När operatören sätter `DATAREGIUM_GRAPH_QUERY_ENABLED=true` och serverns egna data
finns i grafen, inte i PostgreSQL (ADR 0029), tillkännager
kapabilitetsdokumentet `graph_query` med `url`, `max_rows` och
`timeout_seconds`, och administratörer med scopet `admin` får köra
**läsande** Cypher mot hela grafen, IFC-grafen inräknad, utan att
databasporten publiceras:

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

Raderna bär JSON-värden: noder som `{identity, labels, properties}`,
relationer som `{identity, type, start, end, properties}`, vägar som
`{nodes, relationships, length}`, temporala värden som ISO 8601-strängar,
heltal som tal, punkter som `{srid, x, y, z}`, bytes som base64. Satsen körs
i en lästransaktion; servern avvisar skrivande satsdelar och varje procedur
utom schemaprocedurerna (`db.labels`, `db.relationshipTypes`,
`db.propertyKeys`, `db.schema.*`), avvisar satser och parametrar som namnger
en skyddad egenskap (`password_hash`, `secret_hash`, `token_hash`,
`code_hash`), tar bort dessa egenskaper från varje nod, relation och map i
svaret och maskerar varje Argon2-hash som når det på annan väg. Svaret
stoppar efter `max_rows` rader (`truncated: true`) och satsen efter
`timeout_seconds`. En avvisad, misslyckad eller stoppad sats svarar `400` med
`code: validation_error` och orsaken, databasens eget meddelande inräknat.
Varje anrop, avvisat eller inte, lämnar en revisionshändelse
`admin.graph.query` med satsens första 500 tecken, aldrig parametrarna.

### Projektadministration av projektansvariga (tillägg)

En `manager` i ett projekt hanterar dess medlemmar och deras roller utan att
vara administratör. Token måste bära scopet `project`, som en klient ber om
uttryckligen; rollen i varje projekt avgör, och ett projekt anroparen inte är
medlem i svarar `404`. En medlem läggs till med exakt användarnamn, så att en
projektansvarig aldrig listar serverns användare, och visas med användarnamn,
namn och roll. Ett projekt behåller minst en `manager` (annars `409 conflict`).
Namnet ändras genom BCF API:ts `PUT /bcf/3.0/projects/{project_id}`; att ta bort
ett projekt är administratörernas sak. Varje skrivning lämnar en
revisionshändelse (`manage.*`). Kapabilitetsdokumentet annonserar det som
`project_administration`.

| Call | What it does |
|---|---|
| `GET /manage/1.0/projects` | projekten anroparen är projektansvarig för |
| `GET /manage/1.0/projects/{project_id}` | projektet med `project_id`, `name`, `ai_policy` och `approval_by_another` |
| `PUT /manage/1.0/projects/{project_id}` | sätter ett eller båda av `{"ai_policy", "approval_by_another"}`: `local` eller `cloud`; och om en annan person än den som föreslog ett ändringsset godkänner det |
| `GET /manage/1.0/projects/{project_id}/members` | medlemmarna med `user_id`, `username`, `name` och `role` |
| `POST /manage/1.0/projects/{project_id}/members` | lägger till `{"username", "role"}` (`201`), eller sätter en medlems roll (`200`); `404` när användaren inte finns |
| `PUT /manage/1.0/projects/{project_id}/members/{user_id}` | sätter `{"role"}`: `viewer`, `commenter`, `performer`, `contributor`, `editor` eller `manager`; en `commenter` läser projektet och kommenterar, och en `performer`, som inte är medlem, når bara de BCF-ärenden den tilldelats, kommenterar dem och sätter deras status (F228 a) |
| `DELETE /manage/1.0/projects/{project_id}/members/{user_id}` | tar bort medlemmen |
| `GET /manage/1.0/projects/{project_id}/teams` | teamen med `team_id`, `name`, `responsible`, `members` och `ids_document_id` |
| `POST /manage/1.0/projects/{project_id}/teams` | gör ett team av `{"name", "responsible", "members", "ids_document_id"}` (`201`); `400` när den ansvarige inte är `editor` eller `manager` i projektet, en medlem inte finns i det, eller dokumentet inte är en IDS i projektet |
| `PUT /manage/1.0/projects/{project_id}/teams/{team_id}` | ersätter teamet |
| `DELETE /manage/1.0/projects/{project_id}/teams/{team_id}` | tar bort teamet |

Ett teams del av modellen är det som specifikationerna i dess IDS-dokument
gäller för. Ett ändringsset som rör ett enda teams del godkänns av teamets
ansvarige ensam; ett som rör flera teams delar, eller ingens, av en `manager`.
Prövningen listar teamen i `teams`; se [ifc-db.md](ifc-db.md#ändringsset).

Ett projekts `ai_policy` säger vart AI-verktyg får föra dess data (ADR 0028):
`local`, policyn för ett nytt projekt och för ett som ingen har ställt in,
låter AI-verktyg få data bara på användarens egen dator, genom den lokala
motorn eller en lokal modell; `cloud` låter även AI-tjänster i molnet få dem.
En `manager` ställer in den här, en administratör på projektets sida eller med
`ai_policy` i administrations-API:t, och varje ändring lämnar en
revisionshändelse (`manage.project.ai_policy`, `admin.project.ai_policy` eller
`admin.project.update`). Varje medlem läser den med
`GET /documents/1.0/projects/{project_id}/ai-policy`, som svarar
`{"project_id", "ai_policy"}` till en token med scopet `documents` och `404`
för ett projekt anroparen inte är medlem i. En klient använder ingen AI-tjänst
i molnet för ett `local`-projekt. Svaren som OpenCDE:s specifikationer
definierar bär inte policyn.

## 8. Testa mot den här servern

[Dataspatium](https://github.com/marwiss/Dataspatium) är webbläsarklienten
som utvecklas tillsammans med den här servern; dess OpenCDE-källa
(inloggning, BCF-tabeller, Documents API, graffrågor, request-id:n) är ett
utarbetat exempel på allt ovan, och dess live-testsviter körs mot
utvecklingsstacken.

- `uv run dataregium seed` fyller en tom databas med demoanvändare och projekt
  (lösenorden skrivs ut en gång), exempelmodellen `three_walls_gtin.ifc` som
  ett dokument och ett ärende med en viewpoint och en kommentar, allt med
  fasta id:n som en testsvit kan lita på:

  | Vad | Id |
  |---|---|
  | Dokument (Documents API, version 1, projektet *Building permit*) | `6f5d3b2a-0000-4000-8000-000000000001` |
  | Ärende (`ISSUE-0001`, typ Inspection, status Open, etikett Reuse) | `6f5d3b2a-0000-4000-8000-000000000002` |
  | Viewpoint (perspektivkamera, komponent vägg `1Xezbq735AdBO_4DerG66G`) | `6f5d3b2a-0000-4000-8000-000000000003` |
  | Kommentar (av `inspector`, som hänvisar till viewpointen) | `6f5d3b2a-0000-4000-8000-000000000004` |

  Modellens väggar är `1Xezbq735AdBO_4DerG66G` (GTIN 3),
  `3eT96F_cnDsOufCEsotwtp` (GTIN 2) och `3k3LbXmTfDWODxdSuyCGYE` (GTIN 1),
  i egenskapssetet `Reuse`; samma fil är `tests/fixtures/three_walls_gtin.ifc`.
- `docker compose up -d` ger dig en
  server på `http://127.0.0.1:8000` med PostgreSQL på `127.0.0.1:5442` och, i
  nivå 3 (`COMPOSE_PROFILES=graph`), Neo4j Browser på `:7484`.
- Registrera en klient för din app i admin-gränssnittet (`/admin` → Klienter)
  eller med
  `uv run dataregium client create "My app" --redirect-uri http://127.0.0.1/callback --public`.
- `opencde_client.testing` kan slutföra inloggningen och Documents
  API-sidorna utan webbläsare i automatiska tester.
