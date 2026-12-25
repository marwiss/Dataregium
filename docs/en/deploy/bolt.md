# Publishing the database port (Bolt) in production

By default nothing but Caddy listens on a production host: the graph database
sits on the private compose network and only the server talks to it. The graph
is tier 3 (`DATAREGIUM_TIER=experimental`, `DATAREGIUM_IFC_DB_ENABLED=true` and
`COMPOSE_PROFILES=graph` in `.env`, as `dataregium init --tier experimental` writes
them) and holds IFC-DB's models, with PostgreSQL beside it for the server's own
data; a server of tier 1 or 2 has none. Some clients want to query the IFC graph
directly with Cypher over Bolt, as Dataspatium's graph view does against the
development stack. This page is how an administrator publishes the port on
purpose, what it costs, and how to close it again. The alternative that keeps
the database private is the server's read-only graph query for administrators,
`POST /admin/api/graph/query` behind `DATAREGIUM_GRAPH_QUERY_ENABLED`
([client-guide.md §7](../client-guide.md)), but it reads the graph that holds
the server's own data, so it stays off when PostgreSQL holds that data (ADR
0029); publish the port only when a client needs Bolt itself.

## What an open port means

- **Full access.** The community editions of Neo4j and Memgraph have no
  read-only database users: whoever holds the database user and password can
  read and write everything in the graph. That is IFC-DB's models and, where
  the graph holds the server's own data (`DATAREGIUM_STACK_STORE_URL` set but
  empty), users, tokens and audit records too. Give the password only to
  people you would make administrators.
- **Encrypted, always.** The overlay turns on TLS for Bolt (`bolt+s://`) and
  the server refuses to announce a plain `bolt://` address in production.
  Browser clients such as Dataspatium need a certificate the browser trusts,
  so self-signed certificates do not work for them.
- **Announced to clients.** `DATAREGIUM_GRAPH_PUBLIC_BOLT_URL` is published in
  the capabilities document (`/.well-known/dataregium`,
  `extensions.ifcgraph.bolt`), where Dataspatium reads it, and shown on the
  administration's Settings page. Leave it empty while the port is closed. A
  server without a graph (tiers 1 and 2) has `null` there, and in
  `graph_store` beside it.

## 1. A certificate for the Bolt port

Bolt needs a certificate for the host name clients will use, in PEM format:
`certs/bolt/public.crt` (the certificate, with its chain) and
`certs/bolt/private.key`. The container reads them as user `7474`, so they
must be world-readable (`chmod 644`), which is why they live in a directory
of their own.

With the production overlay, Caddy already holds a Let's Encrypt certificate
for `DATAREGIUM_DOMAIN`. Copy it out (the paths are Caddy's layout):

```sh
D=cde.example.org
mkdir -p certs/bolt
docker compose cp \
  "proxy:/data/caddy/certificates/acme-v02.api.letsencrypt.org-directory/$D/$D.crt" certs/bolt/public.crt
docker compose cp \
  "proxy:/data/caddy/certificates/acme-v02.api.letsencrypt.org-directory/$D/$D.key" certs/bolt/private.key
chmod 644 certs/bolt/public.crt certs/bolt/private.key
```

Let's Encrypt certificates last 90 days and Caddy renews them after about
60. Repeat the copy (a cron job or systemd timer once a month) and restart
the `graph` service; Neo4j reads the files at start.

## 2. Announce the address and start

In `.env`:

```sh
DATAREGIUM_GRAPH_PUBLIC_BOLT_URL=bolt+s://cde.example.org:7687
# DATAREGIUM_BOLT_PORT=7687          # the host port, if 7687 is taken
```

Then start with the overlay added to `COMPOSE_FILE` in `.env`, beside
`COMPOSE_PROFILES=graph`:

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.bolt.yaml
docker compose up -d
```

Open the firewall for the port only to the addresses that need it (an office
range, a VPN), never to the world. Check the result:

```sh
curl -s https://cde.example.org/.well-known/dataregium | grep -o '"bolt":"[^"]*"'
```

Dataspatium's graph view, Neo4j Browser (`bolt+s://cde.example.org:7687`)
and the official drivers connect with the database user and password.

## 3. Close it again

Remove `docker/compose.bolt.yaml` from `COMPOSE_FILE`, clear
`DATAREGIUM_GRAPH_PUBLIC_BOLT_URL` in `.env`, and run `up -d` again. The port
disappears from the host and `bolt` goes back to `null` in the capabilities
document. Rotate the database password afterwards if it was shared more
widely than intended.

## Memgraph

With `docker/compose.memgraph.yaml` the same overlay publishes the port, but the TLS
settings above are Neo4j's. Add Memgraph's flags to its `command` instead
(`--bolt-cert-file=/certs/bolt/public.crt --bolt-key-file=/certs/bolt/private.key`)
and mount the same directory; Memgraph then speaks Bolt over TLS on the same
port.
