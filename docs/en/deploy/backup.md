# Backup and restore

**Keep `.env` too, apart from the backups.** `DATAREGIUM_SECRET_KEY` is in no
backup, and it is what opens each user's two-step sign-in and the forges'
tokens: restored with another key, everyone needs a recovery code to sign in.

`dataregium backup DIR` writes a folder `DIR/dataregium-backup-<UTC time>/` with

| File | Content |
|---|---|
| `nodes.jsonl.gz` | every node: labels and properties, one JSON object per line |
| `relationships.jsonl.gz` | every relationship, with start and end node named by their unique keys |
| `store.jsonl.gz` | with PostgreSQL: every row of the server's own data, one JSON object per line |
| `storage.tar.gz` | the storage directory: documents, snapshots, bitmaps, snippets |
| `git/<project id>.bundle` | with `DATAREGIUM_GIT_ENABLED`: each project's repository, every ref |
| `manifest.json` | format, time, server version, dialect, counts, SHA-256 of each file |

Nodes are identified by the unique keys of the schema (`id`, `guid`,
`project_id`, …), never by database-internal ids, so a backup taken from Neo4j
restores into Memgraph and vice versa (ADR 0006). The database keeps running
during the backup; a backup taken while uploads are in progress may miss the
parts of those uploads, which the clients simply redo. A precheck, its file
and its report, is gone after a day and is never in a backup.

With the server's own data in PostgreSQL (`DATAREGIUM_STORE_URL`), as
`dataregium init` and the Compose files set it up, its rows are in
`store.jsonl.gz`, each line `{"table": ..., "row": {...}}`, table after table
in the order of their foreign keys and all from one snapshot of the database.
`nodes.jsonl.gz` and `relationships.jsonl.gz` then hold IFC-DB's models alone,
and nothing on a server without a graph (tiers 1 and 2). `manifest.json` names
`postgres` in `store_dialect`, the number of rows in `rows`, the database's
last migration in `store_migration`, and `none` in `dialect` when there is no
graph. A server that keeps a repository per project (`DATAREGIUM_GIT_ENABLED`)
writes each as a bundle after the rows, so that it holds every commit they
name, with its SHA-256 among the others and their number in `repos`; the
restore verifies each and makes the project's repository from it, and refuses
a backup with repositories unless `DATAREGIUM_GIT_ENABLED` is set. With
`DATAREGIUM_GIT_FILES_KEPT_DAYS` the cleaner's round takes the file of an old
version out of the storage once its repository holds the same bytes and it has
not been read for that many days (never the latest version of a document or a
published one), and reads it back out of git when it is wanted: the backup
then holds such a version in its project's bundle alone, so a restore needs
the repositories. The archive of a published version that nobody has signed
goes in the same way, when making it again gives the same bytes, and is made
again when it is downloaded.

With the server's own data in a graph of its own (`DATAREGIUM_STORE_GRAPH_URI`,
[ifc-db.md](../ifc-db.md)), one backup holds both graphs in the same files,
IFC-DB's nodes from the IFC graph and the rest from the store, and
`manifest.json` names the store's dialect in `store_dialect`. A restore puts
each node where its label belongs, whichever graphs the backup came from, so a
backup of one database restores into two and the other way round; it refuses
unless both are empty or `--force` is given, and leaves out a relationship
between the two kinds, which only a database from before ADR 0027 can hold.

## Restore

```sh
dataregium restore DIR/dataregium-backup-20261105T031700Z           # into an empty database
dataregium restore DIR/dataregium-backup-20261105T031700Z --force   # replace the current contents
```

`restore` verifies the checksums, refuses a non-empty database unless `--force`,
makes the files and repositories ready beside the storage, puts the data back
and then moves the files in. With PostgreSQL a restore that is refused or fails
leaves the server as it was, `--force` too. The files and repositories
that were there are kept in `replaced-<UTC time>` in `DATAREGIUM_DATA_DIR`, which
you remove when you no longer need them; the disk must hold both meanwhile. Sessions and tokens are restored too; run
`dataregium revoke --all` afterwards if the backup is old or came from another
server.

Into PostgreSQL, `restore` empties the server's tables, or makes them
anew for a backup from another migration, puts the rows back and runs the later migrations over them, all in
one transaction. So a backup from an older release goes into a newer one's
database too; one from a newer release is refused. The tables of the geodata module,
which no backup holds, are emptied. A graph's backup restores into PostgreSQL too: the
server's own nodes and relationships become rows, and IFC-DB's nodes go to the
graph. What has no place in the tables is refused, all of it in one message,
and no row goes in. A backup that holds IFC-DB's models needs a server with a
graph (tier 3), and a backup of PostgreSQL does not restore into a graph.

## Encrypted backups

With `DATAREGIUM_BACKUP_AGE_RECIPIENTS`, one or more [age](https://age-encryption.org)
public keys separated by commas, `dataregium backup` writes each backup as one
file, `dataregium-backup-<UTC time>.tar.age`, encrypted to those keys, and removes
the folder it wrote first. The server holds the public keys only: it can write
a backup but not read one, so neither a copy of the volume nor a stolen server
gives the backups away. Make a key pair away from the server and keep the
private key there (two keys in two places, if one may be lost):

```sh
age-keygen -o backup-key.txt          # the private key: never on the server
age-keygen -y backup-key.txt          # the public key, age1…, for the setting
```

To restore, give the private key; the file is unpacked into a working folder
(`--work-dir`, else the system's temporary folder) that is removed afterwards:

```sh
dataregium restore DIR/dataregium-backup-20261105T031700Z.tar.age --identity backup-key.txt
```

The image carries `age`. Without the setting the backups are plain folders, as
before; encrypt the volume then.

## In Docker Compose

`docker/compose.prod.yaml` runs a `backup` service that calls `dataregium backup /backups`
once a day and keeps the newest 14 folders, or encrypted files, in the `backups` volume. It waits for
PostgreSQL and backs it up with the stored files and, in tier 3, the graph's
models. Copy that volume somewhere else (another host, object storage); a backup
on the same disk as the data is only half a backup. The administration's first page and
`dataregium doctor` say when the last whole backup was made, and warn when it is more than two days old
(`DATAREGIUM_BACKUP_DIR`, which that file sets):

```sh
docker run --rm -v dataregium_backups:/backups -v "$PWD":/out alpine \
  tar czf /out/dataregium-backups.tgz -C /backups .
```

An installation that kept the old project name has the volume as `kontroll_backups`.

To restore on a fresh host, put the old `.env` in place, start the stack, copy a
backup folder to the data volume, the one place in the container that can be
written, and restore it:

```sh
docker compose cp dataregium-backup-<UTC time> api:/data/
docker compose exec api dataregium restore /data/dataregium-backup-<UTC time> --force
docker compose restart api
```

## From the graph to PostgreSQL

An installation from before PostgreSQL keeps the server's own data in the
graph. It moves to PostgreSQL with a backup and a restore. A backup written by
this release carries every node of the server's own data: those with a unique key,
and teams, the publication of a version, the components of viewpoints, the
trials, clash checks, merges and request log entries by the ids the server gave
them. A backup written by an earlier release leaves the latter out and says how
many nodes it left (`WARN … nodes without a key were not exported`). So update
the checkout and get this release's image first (`build api` instead of `pull api`
for a checkout that builds its own), and, with the old `.env` and the old stack's
graph still running, write the backup to the data volume, which the new stack
keeps, with this release's `dataregium backup` in a one-off container. It needs
`DATAREGIUM_TIER=experimental` for that command, since this release keeps the
server's own data in a graph in tier 3 alone. The image's entrypoint is
`dataregium`, so the command is given without it, and the container runs as the
user 10001, who must be able to write the folder (`/data` is theirs). Name the
release in `DATAREGIUM_IMAGE_TAG`, as the old `.env` may hold the old one:

```sh
DATAREGIUM_IMAGE_TAG=<release> docker compose pull api
DATAREGIUM_IMAGE_TAG=<release> docker compose run --rm --no-deps -e DATAREGIUM_TIER=experimental api backup /data/migration
```

Then remove `DATAREGIUM_STORE_GRAPH_URI` from `.env` if it is
set, and add `DATAREGIUM_STORE_PASSWORD` (a long random value) and `DATAREGIUM_TIER`
to `.env`, and `COMPOSE_PROFILES=graph` to keep IFC-DB's models in tier 3
(`DATAREGIUM_TIER=experimental`); or move the old `.env` aside, write a new one
with `dataregium init` (`--tier experimental` to keep IFC-DB's models) and carry
the secrets over, such as `DATAREGIUM_SECRET_KEY` and `DATAREGIUM_GRAPH_PASSWORD`.
Start the new stack and restore the backup:

```sh
docker compose up -d
docker compose exec api dataregium restore /data/migration/dataregium-backup-<UTC time>
```

Add `--force` if it says the database is not empty. A backup of a graph
restores into PostgreSQL as rows, and a backup of PostgreSQL does not restore
into a graph.

## Test your restore

A backup you have never restored is a hope, not a backup. The integration test
`tests/integration/test_backup.py` restores a backup into an empty database on
both Neo4j and Memgraph, and `tests/integration/test_postgres_cli.py` restores
backups of PostgreSQL and of a graph into PostgreSQL; do the same once on a
staging instance after setting up production.
