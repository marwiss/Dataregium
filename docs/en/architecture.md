# Architecture

Dataregium is one web server in front of PostgreSQL and, in tier 3, a graph
database. This page shows how the parts fit together, what happens to a request
and where each thing lives in the code. Read it if you want to run the server
with confidence, change it or build on it. The words are explained in the
[glossary](glossary.md).

## The parts

```mermaid
flowchart LR
    apps["Clients: Dataspatium, BIM tools, scripts"] -- "HTTPS: Foundation, BCF, Documents" --> api
    people["Browser: sign-in, upload, administration"] -- "HTTPS: pages" --> api
    subgraph dataregium ["Dataregium"]
        api["Web server"]
        worker["Conversion worker"]
        api -- "starts" --> worker
    end
    api -- "SQL" --> postgres[("PostgreSQL")]
    api -- "Bolt, tier 3" --> database[("Graph database")]
    api -- "files" --> files[("File storage")]
    worker -- "reads a model" --> files
```

| Part | What it does | Code |
|---|---|---|
| Foundation API | Says which APIs the server offers, how to sign in and who you are | `dataregium/foundation/` |
| Sign-in | OAuth2 with PKCE, tokens, clients, the sign-in pages and the wait after failed attempts | `dataregium/auth/`, `dataregium/web/` |
| BCF API | Topics, comments, viewpoints, events, related topics and project documents | `dataregium/bcf/` |
| Documents API | Upload and selection through pages in the browser, versions and metadata | `dataregium/documents/` |
| Accounts | Users, projects, memberships and roles | `dataregium/accounts/` |
| Storage | The server's own data by area: accounts, OAuth2, BCF, Documents, jobs and the logbook (the audit log, the request log and the sign-in waits), each a repository behind a protocol, with its SQL for PostgreSQL and its Cypher for a graph; apart from the IFC graph, which IFC-DB keeps | `dataregium/store/` |
| Administration | Pages and an API for administrators, health checks and the request log | `dataregium/admin/`, `dataregium/requestlog.py` |
| IFC-DB | Turns uploaded models into nodes and links viewpoint components to them | `dataregium/ifcgraph/` |
| MCP endpoint | Tools through which AI programs read the projects' models and propose, while a person approves | `dataregium/mcp/` |
| PostgreSQL layer | The pool, the tables and their migrations, and what expires | `dataregium/postgres/` |
| Graph layer | The driver, the two database dialects, the schema and what expires | `dataregium/graph/` |
| Pages | Templates, styles, scripts and the language catalogues | `dataregium/ui/` |

## The core and the modules

The core is the users, the projects and their members, the sign-in, the
administration and the logs, and it is always there. Beside it are modules,
named in `DATAREGIUM_MODULES`: `cde`, the OpenCDE server with the official APIs
and the extensions beside them (`dataregium/cde/`), and `geo`, the geodata server
(`dataregium/geo/`), which is off until it is named and keeps its tables in a
schema of its own, `geo`, with PostGIS in the server's PostgreSQL. A module gives the core
its routes and its part of the process's life through `dataregium/modules.py`, and
neither the core nor another module imports a module's code; a unit test
keeps that boundary.

A process serves the core and every installed module unless
`dataregium serve --role` or `DATAREGIUM_ROLES` names some, as `--role core` or
`--role cde`. With the server's own data in PostgreSQL the roles can run in
processes of their own against the same database: a token or a session cookie
that one process issued is checked in the database by the others, as long as
they share `DATAREGIUM_SECRET_KEY`. A server whose own data is in a graph runs
every role in one process. Each process writes its roles, its version and the
time in the table `server_processes` at every round of the cleaner and removes
its row when it stops; the administration's overview lists them, and a row of a
process that stopped without removing it expires after three rounds (at least
three minutes).

## The way of a request

1. uvicorn takes the request. It believes `X-Forwarded-For` only from the
   proxies in `DATAREGIUM_TRUSTED_PROXIES`, so the client's address is the real one.
2. The middleware in `dataregium/main.py` gives the request an id, logs it without
   bodies or tokens, limits its size, answers CORS and conditional requests, adds
   the security headers and applies the rate limit. Every answer asks robots, those
   that gather text for AI too, to keep the server out, and so does `/robots.txt`,
   which lets those that show a shared link, and the search engines, read the start
   page alone, where the search engines see that it is not to be shown;
   what protects the content is the sign-in.
3. The route's dependencies find out who is asking: a bearer token for the APIs
   (`dataregium/auth/dependencies.py`), a session cookie for the pages
   (`dataregium/web/dependencies.py`).
4. A repository asks PostgreSQL or the graph, with parameters only. Every query
   for project data starts at the user and goes through the membership
   (`memberships` in PostgreSQL, `MEMBER_OF` in the graph), so what a user is
   not a member of does not exist for them and answers 404.
5. The answer follows the schemas in `spec/`, and every error has the same form
   (`dataregium/errors.py`).

## Tiers

`DATAREGIUM_TIER` says what the server offers, and each tier holds the ones below
it.

| Tier | `DATAREGIUM_TIER` | What it adds |
|---|---|---|
| 1, Documents | `documents` | The Foundation and Documents APIs |
| 2, BIM + GIS | `bim-gis` | BCF API 3.0 and 2.1, the MCP endpoint, and the BIM functions on the IFC files (`DATAREGIUM_BIM_ENABLED`): the checks, the diff, the clash check, the rooms and the change sets' trial |
| 3, Experimental | `experimental` | IFC-DB's graph (`DATAREGIUM_IFC_DB_ENABLED`, Neo4j or Memgraph), which brings the BIM functions too and adds the named queries, the geometry and the merge, and the server's own data in a graph |

A function can be off within the tier but never on above it: the server refuses
to start, and names the setting, when the APIs, the MCP endpoint, the BIM
functions or IFC-DB ask for more than the tier offers. In tier 1 `DATAREGIUM_APIS`
is `["documents"]` unless it is set. Tiers 1 and 2 keep the server's own data in
PostgreSQL alone, so they need `DATAREGIUM_STORE_URL`. Without `DATAREGIUM_TIER` the
tier is bim-gis, as `dataregium init` writes, so a server with IFC-DB or with its own
data in a graph, as before the tiers, sets `DATAREGIUM_TIER=experimental`; it refuses
to start until then, and says so.
`GET /.well-known/dataregium` names the tier in `tier`, and `dataregium doctor` and
the administration's overview show it.

## Where the data lives

| What | Where | Read more |
|---|---|---|
| Users, projects, topics, comments, viewpoints, document metadata, clients and the audit log | PostgreSQL, or the graph database in tier 3 without `DATAREGIUM_STORE_URL` | `dataregium/postgres/migrations/`, [Graph schema](graph-schema.md) |
| Tokens, codes and client secrets, as SHA-256 hashes; passwords, as Argon2id hashes | The same place | `tests/security/` |
| Uploaded files and viewpoint images, under names the server chooses | File storage in `DATAREGIUM_DATA_DIR` | [Documents API flows](flows/documents.md) |
| Models as nodes and relationships | The graph database, tier 3 | [IFC-DB](ifc-db.md) |
| The server's own settings and secrets | `.env` or `/run/secrets` | [Local test](deploy/local.md) |

An installation from before, with the server's own data in the graph, moves to
PostgreSQL with a backup and a restore: see
[From the graph to PostgreSQL](deploy/backup.md#from-the-graph-to-postgresql).

## Work outside requests

- Every minute (`DATAREGIUM_CLEANUP_INTERVAL_SECONDS`) the server deletes what has
  expired, such as codes, tokens, sessions and unfinished uploads, and takes up
  conversions a stopped server left behind.
- IFC conversions run one at a time in a process of their own, with limits on
  time and memory, so a broken model cannot take the server down.
- When the request log is on (`DATAREGIUM_REQUEST_LOG_ENABLED`), a writer stores the
  requests where the server's own data is, one at a time in the background, and
  the server deletes them every minute once their `expires_at` has passed.

## Safe by default

- Nothing is open until someone opens it: self-registration of clients, the IFC
  graph, the request log and graph queries are off by default.
- In production the server refuses to start without https and a database password.
- The pages have no inline scripts or styles, every form has a signed token, and
  every page works without JavaScript.

Every measure here has a test behind it in `tests/security/`.

## The databases

PostgreSQL holds the server's own data, in the tables that
`dataregium/postgres/migrations/` defines (ADR 0029). The graph runs on Neo4j or
Memgraph with the same Cypher. Only the schema statements differ, and they live
in `dataregium/graph/dialect.py` together with the list of functions the code must
not use.

At start the server waits for each database it uses, which in tiers 1 and 2 is
PostgreSQL alone. `GET /readyz` is ready when they answer. Without a graph it
answers
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
and 503 with `{"status":"not_ready","graph":"none","store":"unavailable"}` while
PostgreSQL does not answer. A request that cannot reach PostgreSQL or the graph
answers 503 with the code `unavailable`.

## How it is tested

| Folder | What it proves | When it runs |
|---|---|---|
| `tests/unit` | Functions and documents, without a database | Every push |
| `tests/conformance` | Routes and answers against the schemas in `spec/` | Every push |
| `tests/security` | Headers, tokens, limits, and that every operation asks for a token | Every push |
| `tests/integration` | Everything against a real database in Docker | Every push on PostgreSQL; on Neo4j and Memgraph when the graph's code changes |
| `tests/ui` | The pages in a real browser, with an accessibility check | Every push |
| `tests/e2e` | The client library against a running server, generated requests, and a restart of the whole stack | Every push; the long runs every night |

## Read on

- [Quick start](quickstart.md): the server and Dataspatium on your own machine.
- [Client guide](client-guide.md): how to build a client.
- [MCP endpoint](mcp.md): what AI programs reach, and how.
- [Flows](flows/oauth2.md): sign-in, [documents](flows/documents.md) and
  [BCF viewpoints](flows/bcf-viewpoint.md) as sequence diagrams.
