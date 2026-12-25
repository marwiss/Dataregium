# Administrert database og containertjeneste (uten egen server)

Kjør API-et på en containertjeneste (Fly.io, Render, Railway, Azure Container
Apps, Google Cloud Run) og grafen på en administrert Neo4j (AuraDB) eller en
Memgraph Cloud-instans.

## Database

- **Neo4j AuraDB Free** passer for demonstrasjoner: omtrent 200 000 noder,
  settes på pause etter 72 timer uten aktivitet og slettes etter 30 dagers
  pause. AuraDB Professional for alt som må holdes oppe.
- Opprett instansen og noter URI-en `neo4j+s://xxxx.databases.neo4j.io`,
  brukeren og passordet.
- **Memgraph Cloud** fungerer på samme måte med `bolt+s://` og
  `DATAREGIUM_GRAPH_DIALECT=memgraph`.

## API-container

Distribuer `ghcr.io/marwiss/dataregium:<version>` med disse variablene:

```
DATAREGIUM_ENVIRONMENT=production
DATAREGIUM_PUBLIC_URL=https://<tjenestens https-adresse>
DATAREGIUM_SECRET_KEY=<48 tilfeldige tegn>
DATAREGIUM_GRAPH_DIALECT=neo4j
DATAREGIUM_GRAPH_URI=neo4j+s://xxxx.databases.neo4j.io
DATAREGIUM_GRAPH_USER=neo4j
DATAREGIUM_GRAPH_PASSWORD=<fra Aura>
DATAREGIUM_DATA_DIR=/data
DATAREGIUM_TRUSTED_PROXIES=["0.0.0.0/0"]
```

- Monter et vedvarende volum på `/data`: opplastede dokumenter og bilder ligger
  der. Uten et volum forsvinner de ved neste distribusjon.
- `DATAREGIUM_TRUSTED_PROXIES` er bred fordi plattformens lastbalansereradresser
  ikke er faste; plattformen garanterer at bare dens proxy når containeren.
- Containeren lytter på 8000 og svarer på `/healthz` (liveness) og `/readyz`
  (readiness, sjekker databasen).
- Opprett den første administratoren fra plattformens skall:
  `dataregium user create admin --admin`.

## Sikkerhetskopier

Sidevognen `backup` i `docker/compose.prod.yaml` gjelder ikke her. Planlegg
`dataregium backup /data/backups` (en cron-jobb eller en planlagt oppgave på
plattformen) og kopier mappen til objektlagring; Aura har også sine egne
snapshots.

## Egen server med databasen et annet sted

Hvis du selv kjører resten av stakken, som på [en egen server](vps-caddy.md), og bare databasen
et annet sted, oppgi hvor den er i `.env`, og la databasecontaineren stå utenfor:

```
DATAREGIUM_STACK_GRAPH_URI=neo4j+s://xxxx.databases.neo4j.io
DATAREGIUM_GRAPH_USER=neo4j
DATAREGIUM_GRAPH_PASSWORD=<fra Aura>
```

```bash
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.external-db.yaml
docker compose up -d
```

API-et og sikkerhetskopieringen bruker da den databasen. For Memgraph, sett også
`DATAREGIUM_GRAPH_DIALECT=memgraph`.
