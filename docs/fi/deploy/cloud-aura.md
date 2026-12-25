# Hallinnoitu tietokanta ja konttipalvelu (ilman omaa palvelinta)

Aja API konttipalvelussa (Fly.io, Render, Railway, Azure Container Apps,
Google Cloud Run) ja graafi hallinnoidussa Neo4j:ssä (AuraDB) tai Memgraph
Cloud -instanssissa.

## Tietokanta

- **Neo4j AuraDB Free** sopii demoihin: noin 200 000 solmua, keskeytetään 72
  tunnin käyttämättömyyden jälkeen ja poistetaan 30 päivän keskeytyksen
  jälkeen. AuraDB Professional kaikkeen, jonka on pysyttävä pystyssä.
- Luo instanssi ja merkitse muistiin URI `neo4j+s://xxxx.databases.neo4j.io`,
  käyttäjä ja salasana.
- **Memgraph Cloud** toimii samalla tavalla `bolt+s://`-osoitteella ja
  asetuksella `DATAREGIUM_GRAPH_DIALECT=memgraph`.

## API-kontti

Ota käyttöön `ghcr.io/marwiss/dataregium:<version>` näillä muuttujilla:

```
DATAREGIUM_ENVIRONMENT=production
DATAREGIUM_PUBLIC_URL=https://<palvelun https-osoite>
DATAREGIUM_SECRET_KEY=<48 satunnaista merkkiä>
DATAREGIUM_GRAPH_DIALECT=neo4j
DATAREGIUM_GRAPH_URI=neo4j+s://xxxx.databases.neo4j.io
DATAREGIUM_GRAPH_USER=neo4j
DATAREGIUM_GRAPH_PASSWORD=<Aurasta>
DATAREGIUM_DATA_DIR=/data
DATAREGIUM_TRUSTED_PROXIES=["0.0.0.0/0"]
```

- Liitä pysyvä taltio polkuun `/data`: ladatut asiakirjat ja kuvat ovat
  siellä. Ilman taltiota ne katoavat seuraavassa käyttöönotossa.
- `DATAREGIUM_TRUSTED_PROXIES` on laaja, koska alustan kuormantasaajien osoitteet
  eivät ole kiinteitä; alusta takaa, että vain sen välityspalvelin pääsee
  konttiin.
- Kontti kuuntelee porttia 8000 ja vastaa osoitteissa `/healthz` (elossaolo)
  ja `/readyz` (valmius, tarkistaa tietokannan).
- Luo ensimmäinen järjestelmänvalvoja alustan komentotulkista:
  `dataregium user create admin --admin`.

## Varmuuskopiot

`docker/compose.prod.yaml`-tiedoston `backup`-apukontti ei päde tässä. Ajasta
`dataregium backup /data/backups` (cron-työ tai alustan ajastettu tehtävä) ja
kopioi kansio objektitallennukseen; Auralla on lisäksi omat
tilannevedoksensa.

## Oma palvelin ja tietokanta muualla

Jos ajat muun pinon itse, kuten [omalla palvelimella](vps-caddy.md), ja vain tietokanta on
muualla, kerro tiedostossa `.env`, missä se on, ja jätä tietokantakontti pois:

```
DATAREGIUM_STACK_GRAPH_URI=neo4j+s://xxxx.databases.neo4j.io
DATAREGIUM_GRAPH_USER=neo4j
DATAREGIUM_GRAPH_PASSWORD=<Aurasta>
```

```bash
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.external-db.yaml
docker compose up -d
```

API ja varmuuskopiointi käyttävät silloin tätä tietokantaa. Memgraphille aseta myös
`DATAREGIUM_GRAPH_DIALECT=memgraph`.
