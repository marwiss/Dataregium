# Tuotanto omalla palvelimella (Docker Compose + Caddy)

Yksi Linux-isäntä (2 vCPU ja 4 Gt RAM riittää hyvin alkuun), Docker
compose-liitännäisellä, siihen osoittava DNS-nimi, portit 80 ja 443 auki.
Caddy hankkii ja uusii TLS-varmenteen; API, tietokanta ja
varmuuskopiointityö toimivat yksityisessä verkossa.

## 1. Valmistele

```sh
git clone https://github.com/marwiss/Dataregium.git /opt/dataregium
cd /opt/dataregium
uv run dataregium init --public-url https://cde.example.org
```

Ilman asetusta `--public-url` `dataregium init` kysyy arvot ja tulostaa sitten seuraavat komennot, myös ylläpitäjälle ja ensimmäiselle asiakkaalle.

`init` kirjoittaa `.env`-tiedoston, jossa on `DATAREGIUM_ENVIRONMENT=production`,
salainen avain, tietokannan salasana ja `DATAREGIUM_DOMAIN`. Lisää
`DATAREGIUM_ACME_EMAIL=you@example.org`, jotta Let's Encrypt voi tavoittaa
sinut varmenteista. Pidä `.env` yksityisenä (git ohittaa sen); se on ainoa
tiedosto, jossa on salaisuuksia.

Ilman uv:tä palvelimella: kopioi `.env.example` nimelle `.env` ja täytä arvot
käsin (salaiselle avaimelle
`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`).

## 2. Käynnistä

```sh
docker compose pull
docker compose up -d
docker compose exec api dataregium doctor
docker compose exec api dataregium user create admin --admin
```

Viimeinen komento tulostaa järjestelmänvalvojan salasanan kerran. Kirjaudu
osoitteessa `https://cde.example.org/signin`, avaa `/admin` ja luo projektit,
käyttäjät ja OAuth2-asiakkaat, joita sovelluksesi tarvitsevat.

## 3. Käyttö

| Tehtävä | Komento |
|---|---|
| Päivitä uusimpaan imageen | `docker compose pull && docker compose up -d` |
| Kiinnitä versio | `DATAREGIUM_IMAGE_TAG=0.5.13` `.env`-tiedostossa (tagit seuraavat GitHub-julkaisuja) |
| Tarjoa vain osa rajapinnoista | `DATAREGIUM_APIS=["bcf-2.1"]` tiedostossa `.env` palvelimelle, joka tarjoaa vain BCF API 2.1:n, `["documents"]` dokumenttipalvelimelle; oletuksena kaikki kolme |
| Lokit | `docker compose logs -f api` (JSON-rivejä) |
| Kuntotarkistus | `https://cde.example.org/readyz`; hallinnan Asetukset-sivu |
| Varmuuskopiot | joka yö `backups`-taltioon `backup`-palvelun toimesta; katso [backup.md](backup.md) |
| Peru käyttöoikeudet tietoturvapoikkeamassa | `docker compose ... exec api dataregium revoke --all` (tai `--user`, `--client`) |

## 4. Kovennuksen tarkistuslista

- Tietokantaa ei julkaista; vain Caddy kuuntelee isännässä. Bolt-portin
  julkaiseminen graafiasiakkaille on tietoinen askel, jolla on oma kerroksensa
  ja TLS, katso [bolt.md](bolt.md); avoin portti antaa täydet
  tietokantaoikeudet salasanan haltijalle.
- API-kontti on vain luku -tilassa, ei aja roottina eikä
  capability-oikeuksilla; tallennustila on nimetty taltio.
- `DATAREGIUM_TRUSTED_PROXIES` kattaa compose-verkon, jotta tapahtumalokin
  asiakasosoite on oikea; jätä se ennalleen, ellet muuta verkkoa.
- Hallinnan voi rajata sisäisiin osoitteisiin. Lisää tämä `Caddyfile`-tiedoston sivustolohkoon ja mukauta osoitteet; `/admin/api` kuuluu mukaan, joten Dataspatiumin hallinta toimii vain niistä osoitteista:

  ```caddyfile
  @admin_outside {
  	path /admin /admin/*
  	not remote_ip 10.0.0.0/8 192.168.0.0/16
  }
  respond @admin_outside 404
  ```

- API sallii 600 pyyntöä minuutissa osoitetta kohden. Kaikki saman osoitteen takana jakavat ne, joten nosta rajaa suurelle toimistolle, esimerkiksi `DATAREGIUM_RATE_LIMIT_API=3000/minute`. Sama koskee 10 kirjautumisyritystä minuutissa, `DATAREGIUM_RATE_LIMIT_SIGN_IN=60/minute`; käyttäjänimikohtainen odotus pysäyttää arvailun joka tapauksessa.
- Pidä `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=false`, ellet tarvitse
  itsepalveluna tapahtuvaa asiakasrekisteröintiä (Foundation API 2.2.3);
  rekisteröi asiakkaat `/admin`-sivulla.
- Kierrätä salainen avain ja tietokannan salasana käytäntösi mukaan, käynnistä uudelleen ja kirjaudu taas.
- Aja `testssl.sh https://cde.example.org` ja tarkista
  <https://observatory.mozilla.org> ensimmäisen käynnistyksen jälkeen.
- Palomuuri: salli vain 22 (omista osoitteistasi), 80 ja 443.

## Pieni palvelin

Kun käytät Memgraphia koneella, jossa on 4 Gt muistia, lisää
`docker/compose.small.yaml` tiedoston `docker/compose.memgraph.yaml` jälkeen.
Se asettaa Memgraphille katon sekä graafi- ja api-konteille rajan, jotta
koneelle liian suuri malli epäonnistuu yksinään eikä vie koneen muistia.
Valitse Memgraph, kun otat palvelimen käyttöön: Memgraph ei lue Neo4j:n
tietoja.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.memgraph.yaml:docker/compose.small.yaml
docker compose up -d
```

| Raja | 4 Gt:lle | `.env`-tiedostossa |
|---|---|---|
| Memgraphin katto: graafi ja sen kyselyt | 1536 MiB | `DATAREGIUM_MEMGRAPH_MEMORY_MIB` |
| Graafikontti | 2048 MiB | `DATAREGIUM_GRAPH_CONTAINER_MIB` |
| Api-kontti: palvelin ja sen IFC-työprosessi | 1024 MiB | `DATAREGIUM_API_CONTAINER_MIB` |
| Järjestelmälle, Caddylle ja varmuuskopioinnille jäävä osa | noin 1 Gt | |

Näin valitset ne toiselle koneelle:

- Jätä noin 1 Gt järjestelmälle ja jaa loput konttien kesken, noin kaksi osaa
  graafille ja yksi api:lle.
- Pidä graafikontti 512 MiB Memgraphin katon yläpuolella: Memgraph käyttää
  jonkin verran muistia, jota se ei laske, ja kontti laskee mukaan tiedostojen
  välimuistin.
- Mitatut mallit veivät Memgraphissa 2–12 kertaa tiedostonsa koon verran
  muistia, jokainen säilytetty versio erikseen.
- Palvelin käyttää levossa noin 150 MiB ja 350 MiB tuodessaan mallia, jossa on
  40 000 entiteettiä. IFC-työprosessi tarvitsee 10–20 kertaa suuren tiedoston
  koon verran, joten 1024 MiB riittää noin 40 Mt:n IFC-tiedostoihin asti.
- Pidä `DATAREGIUM_IFC_DB_MEMORY_MB` (oletuksena 4096) vähintään 512 api-kontin
  rajan yläpuolella. Se rajoittaa työprosessin osoiteavaruutta, joka on noin
  0,5 GiB suurempi kuin työprosessin käyttämä muisti, ja siihen pysähtyvä
  työprosessi voi jumiutua, kunnes sen aikaraja täyttyy. Kontin rajalla ydin
  pysäyttää työprosessin, kontin suurimman prosessin, ja tuonti epäonnistuu.
- Jätä `docker/compose.workcopy.yaml` pois: työkopio on toinen Memgraph, ilman
  kattoa.

Mitä Memgraph tekee katon kohdalla, kerrotaan sivulla
[local.md](local.md#memgraph-neo4jn-sijaan). Kerros on Memgraphia varten:
Neo4j:ssä tietokantaa rajoittavat `NEO4J_HEAP` ja `NEO4J_PAGECACHE` (oletuksena
512m ja 256m, kontille noin 1 Gt), mikä mahtuu sellaisenaan 4 Gt:hen.
