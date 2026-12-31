# Production on your own server (Docker Compose + Caddy)

One Linux host (2 vCPU, 4 GB RAM is plenty to start), Docker with the compose
plugin, a DNS name pointing at it, ports 80 and 443 open. Caddy obtains and
renews the TLS certificate; the API, PostgreSQL and the backup job run on a
private network.

## 1. Prepare

```sh
git clone https://github.com/marwiss/Dataregium.git /opt/dataregium
cd /opt/dataregium
uv run dataregium init --public-url https://cde.example.org
```

Without `--public-url`, `dataregium init` asks for the values and then prints the commands that come next, for the administrator and the first client too.

`init` writes `.env` with `DATAREGIUM_ENVIRONMENT=production`,
`DATAREGIUM_TIER=bim-gis`, a secret key, the address of PostgreSQL in the stack
(`DATAREGIUM_STORE_URL=postgresql://dataregium@store:5432/dataregium`), a random password
for it (`DATAREGIUM_STORE_PASSWORD`, which Compose requires) and `DATAREGIUM_DOMAIN`.
Add `DATAREGIUM_ACME_EMAIL=you@example.org` so Let's Encrypt can reach you about
certificates. Keep `.env` private (it is git-ignored); it is the only file with
secrets. Production refuses to start without PostgreSQL's password, and without
the graph's (`DATAREGIUM_GRAPH_PASSWORD`) only when it uses a graph.

The tier is what the server offers. Tier 1, Documents (`--tier documents`),
offers the Foundation and Documents APIs; tier 2, BIM + GIS (`bim-gis`, which
`init` writes unless told otherwise), adds BCF API 3.0 and 2.1, the MCP
endpoint and the BIM functions on the IFC files, which `init` turns on with
`DATAREGIUM_BIM_ENABLED=true`. Both keep the server's own data in PostgreSQL and
use no graph.
Tier 3, Experimental (`--tier experimental`, or a yes to the guide's question
about IFC models in a graph), adds IFC-DB's graph: `init` then also writes the
graph's settings, `DATAREGIUM_IFC_DB_ENABLED=true` and `COMPOSE_PROFILES=graph`,
which starts Neo4j beside PostgreSQL. A function can be off within the tier,
never on above it: the server refuses to start, and names the setting, when the
APIs, the MCP endpoint or IFC-DB ask for more than the tier offers.
`dataregium doctor` and the administration's overview show the tier.

Without uv on the server: copy `.env.example` to `.env` and fill in the values
by hand (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"` for
the secret key and for PostgreSQL's password).

## 2. Start

```sh
docker compose pull
docker compose up -d
docker compose exec api dataregium doctor
docker compose exec api dataregium user create admin --admin
```

The last command prints the administrator's password once. Sign in at
`https://cde.example.org/signin`, open `/admin`, create projects, users and the
OAuth2 clients your applications need.

The API waits for PostgreSQL, the service `store`, as it starts; the graph
starts only in tier 3. Without a graph, `/readyz` answers
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
and 503 with `{"status":"not_ready","graph":"none","store":"unavailable"}` while
PostgreSQL does not answer.

## 3. Operate

| Task | Command |
|---|---|
| Update to a new release | the five commands [below](#updating) |
| Pin a version | `DATAREGIUM_IMAGE_TAG=0.5.10` in `.env` (tags follow the GitHub releases) |
| Offer only some APIs | `DATAREGIUM_APIS=["bcf-2.1"]` in `.env` for a server for BCF API 2.1 alone, `["documents"]` for a document server; all three by default, and the Documents API alone in tier 1 |
| Logs | `docker compose logs -f api` (JSON lines) |
| Health | `https://cde.example.org/readyz`; the admin UI's Settings page |
| Backups | nightly into the `backups` volume by the `backup` service: PostgreSQL, the stored files and, in tier 3, the graph's models; see [backup.md](backup.md) |
| Revoke access in an incident | `docker compose ... exec api dataregium revoke --all` (or `--user`, `--client`) |

### Updating

```sh
docker compose exec backup dataregium backup /backups          # the way back
git fetch --depth 1 origin tag v<version> && git checkout v<version>
docker compose pull
docker compose run --rm --no-deps api upgrade-check
docker compose up -d
```

The checkout names the version of the image. If `.env` has `DATAREGIUM_IMAGE_TAG`, change it there too, before `pull`.

Each release's GitHub page carries `release.json`: the tag, the commit, the
images' digests as read back from GHCR after they were published, the migrations
before and after, the settings added, removed or given another default, the
routes added and removed, and whether the release before can read the database
afterwards. Its notes end with a paragraph on going back.

`upgrade-check` runs in the new image and changes nothing: the doctor's checks for what the
service serves, the migrations the release will apply, whether going back then
needs the backup, and whether the service writes the stored files or only reads
them. It exits 1 when the upgrade is not safe, as when the database was used by
a newer release. `docker compose up -d` then runs the new release's migrations
in the service `migrate` while the server before still answers, and only then
replaces `api`, which starts without migrating
(`DATAREGIUM_MIGRATE_AT_START=false`, and it refuses a database that lacks a
migration). Without migrations no release before refuses the database; with
them, going back is the version before, checked out and pulled again, and the
backup taken before the upgrade, restored in it before the server starts:

```sh
docker compose stop api proxy backup
git checkout v<version before> && docker compose pull
docker compose run --rm --no-deps -v dataregium_backups:/backups api restore /backups/dataregium-backup-<UTC time> --force
docker compose up -d
```

An installation from before PostgreSQL keeps the server's own data in the
graph. It moves to PostgreSQL with a backup and a restore, see
[From the graph to PostgreSQL](backup.md#from-the-graph-to-postgresql).

### From before 0.3.0

Until 0.3.0 the command, the settings, the database and its user were called
`opencde`. The old names do not work any more: a server that is given a setting
called `OPENCDE_…` does not start. An installation keeps its data when the
database and the settings are renamed before the new release starts:

```bash
docker compose exec backup opencde backup /backups
docker compose stop api proxy backup
docker compose exec store psql -U opencde -d postgres -c 'CREATE ROLE mover SUPERUSER LOGIN'
docker compose exec store psql -U mover -d postgres \
  -c 'ALTER DATABASE opencde RENAME TO dataregium' -c 'ALTER ROLE opencde RENAME TO dataregium'
docker compose exec store psql -U dataregium -d postgres -c 'DROP ROLE mover'
cp .env .env.before
sed -i 's/^\(#* *\)OPENCDE_/\1DATAREGIUM_/; s/opencde@store:5432\/opencde/dataregium@store:5432\/dataregium/' .env
```

Then take the new release's compose files and run `docker compose up -d`. A
secret file is renamed in the same way, from `opencde_…` to `dataregium_…`, and
older backups in the backup volume are deleted by hand. With compose files of your
own the database can keep its name: the server uses the one in
`DATAREGIUM_STORE_URL`, and only the settings and the command are renamed. Everyone signs in again
once. A local installation from a start file starts anew in an empty folder:
download the models first.

## 4. Hardening checklist

- Neither PostgreSQL nor the graph is published; only Caddy listens on the
  host. Publishing the graph's Bolt port in tier 3 for graph clients is a
  deliberate step with its own overlay and TLS, see [bolt.md](bolt.md); an open
  port gives full database access to whoever has the password.
- The API container is read-only, non-root, without capabilities; storage is a
  named volume.
- `DATAREGIUM_TRUSTED_PROXIES` covers the compose network so the client address in
  the audit log is the real one; leave it unless you change the network.
- The administration can be kept to internal addresses. Add this to the site block in `Caddyfile` and adapt the addresses; `/admin/api` goes with it, so Dataspatium's administration works only from those addresses:

  ```caddyfile
  @admin_outside {
  	path /admin /admin/*
  	not remote_ip 10.0.0.0/8 192.168.0.0/16
  }
  respond @admin_outside 404
  ```

- The API allows 600 requests a minute per address. Everyone behind one address shares them, so raise the limit for a large office, for example `DATAREGIUM_RATE_LIMIT_API=3000/minute`. The same goes for the 10 sign-in attempts a minute, `DATAREGIUM_RATE_LIMIT_SIGN_IN=60/minute`; the wait per user name stops guessing anyway.
- Keep `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=false` unless you need self-service
  client registration (Foundation API 2.2.3); register clients in `/admin`.
- Rotate the secret key and database password per your policy, restart, and re-sign in. To rotate the secret key
  without breaking the forms already open and the forges' tokens of mirrored projects, move the old key to
  `DATAREGIUM_SECRET_KEY_PREVIOUS` and set a new `DATAREGIUM_SECRET_KEY`; each forge token is sealed again with the new key
  at its next push. Remove `DATAREGIUM_SECRET_KEY_PREVIOUS` once the mirrors have pushed.
- Everyone turns on two-step sign-in under `/account` before the pages and the OAuth2 page let them in
  (`DATAREGIUM_TWO_STEP_FOR_ALL`, on by default), and administrators before the administration does
  (`DATAREGIUM_TWO_STEP_FOR_ADMINS`, on by default); keep the recovery codes somewhere safe. For one who
  has lost both the app and the codes, an administrator resets it on the user's page, or `dataregium user reset-two-step
  <name>` on the server itself. A test account that a
  program signs in with a password alone needs `DATAREGIUM_TWO_STEP_FOR_ALL=false` for as long as it is used.
- Run `testssl.sh https://cde.example.org` and check
  <https://observatory.mozilla.org> after the first start.
- Firewall: allow 22 (from your addresses), 80 and 443 only.

## A small server

In tier 3 with Memgraph as the graph, on a machine with 4 GB of memory, add
`docker/compose.small.yaml` after `docker/compose.memgraph.yaml`. It caps
Memgraph and limits the graph and api containers, so that a model too large for
the machine fails alone instead of taking the machine's memory. Choose Memgraph
when you set the server up: it does not read Neo4j's data.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.memgraph.yaml:docker/compose.small.yaml
# .env: COMPOSE_PROFILES=graph
docker compose up -d
```

| Limit | For 4 GB | In `.env` |
|---|---|---|
| Memgraph's cap: the graph and its queries | 1536 MiB | `DATAREGIUM_MEMGRAPH_MEMORY_MIB` |
| The graph container | 2048 MiB | `DATAREGIUM_GRAPH_CONTAINER_MIB` |
| The api container: the server and its IFC worker | 1024 MiB | `DATAREGIUM_API_CONTAINER_MIB` |
| Left to the system, PostgreSQL, Caddy and the backup | about 1 GB | |

To choose them for another machine:

- Leave about 1 GB to the system and share the rest between the containers,
  about two parts to the graph and one to the api.
- Keep the graph container 512 MiB above Memgraph's cap: Memgraph uses some
  memory it does not count, and the container counts the cache of its files.
- Memgraph held the measured models in 2 to 12 times the size of their files,
  for every version it keeps.
- The server uses about 150 MiB at rest and 350 MiB while it imports a model
  of 40,000 entities. The IFC worker needs 10 to 20 times the size of a large
  file, so 1024 MiB takes IFC files up to about 40 MB.
- Keep `DATAREGIUM_IFC_DB_MEMORY_MB` (4096 by default) at least 512 above the api
  container's limit. It limits the worker's address space, which runs about
  0.5 GiB above the memory the worker uses, and a worker stopped there can hang
  until its time limit. At the container's limit the kernel stops the worker,
  the largest process in it, and the import fails.
- Leave out `docker/compose.workcopy.yaml`: the working copy is a second
  Memgraph, without a cap.

What Memgraph does at its cap is in
[local.md](local.md#memgraph-instead-of-neo4j). The overlay is for Memgraph:
with Neo4j, `NEO4J_HEAP` and `NEO4J_PAGECACHE` bound the database (512m and
256m by default, about 1 GB for the container), which fits 4 GB as it is.

## The core and the OpenCDE server apart

In tiers 1 and 2 the core (sign-in, the account, the administration, the
capabilities) and the OpenCDE server's APIs can run as two services of the same
image, against the same PostgreSQL and files: add `docker/compose.roles.yaml`
after `docker/compose.prod.yaml`. Caddy sends the APIs' paths to the `cde`
service and everything else to `api`, on the one address, so a token or a
session from the one holds in the other. Each can then be restarted or given
memory of its own; at rest each takes about 140 MiB. Each service's
`DATAREGIUM_ROLES` names what it serves, so `docker compose exec cde dataregium doctor`
checks only that.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.roles.yaml
docker compose up -d
```

## The geodata module

The geodata module is off until `DATAREGIUM_MODULES` names it. To turn it on, in
any tier with the server's own data in PostgreSQL, add `docker/compose.geo.yaml` after `docker/compose.prod.yaml`,
and before `docker/compose.roles.yaml` if that is there too, and set
`DATAREGIUM_MODULES=["cde","geo"]` in `.env`. The overlay gives PostgreSQL the
PostGIS image of the same major version, and runs the module in the service
`geo`, which reads the stored files without writing them; Caddy sends `/geo/`
to it. Its first start makes PostGIS and the schema `geo`, which holds the
module's tables apart from the server's. It then reads each version of a
GeoPackage (`.gpkg`) or GeoJSON (`.geojson`) document into its layers, a few in each round of its
cleaner, in a worker with a time and memory limit (`DATAREGIUM_GEO_IMPORT_*`); a
file it cannot read is marked failed and not read again. The worker is shut in
with Landlock (Linux 5.13 and later) to the one file it reads, and in production
a system without Landlock leaves the files unread until
`DATAREGIUM_GEO_ALLOW_UNCONFINED=true`:
`docker compose exec geo dataregium doctor` checks the module's process alone
(the overlay sets its `DATAREGIUM_ROLES`), its confinement included, and only
reads the files, which the service has read-only. A server without the OpenCDE module adds
`docker/compose.geo-only.yaml` after `docker/compose.geo.yaml` and sets
`DATAREGIUM_MODULES=["geo"]`: the core runs alone in `api`, and `geo` stores the
files that come in through `/geo/1.0/projects/{id}/files`
(`DATAREGIUM_GEO_MAX_FILE_BYTES`, 1 GiB). To leave the module, run
`docker compose exec api dataregium geo drop --with-postgis`, then take the
overlay and `geo` out again; the files the layers were read from stay.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.geo.yaml
# .env: DATAREGIUM_MODULES=["cde","geo"]
docker compose up -d
```
