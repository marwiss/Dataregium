# Lokalt test (Windows, macOS, Linux)

Allt körs i Docker på din dator; ingenting går att nå utifrån.

## Krav

- Docker Desktop (Windows, macOS) eller Docker Engine med compose-tillägget (Linux)
- eller Podman 5 med `podman compose`: samma filer fungerar, se [Podman](#podman) nedan
- [uv](https://docs.astral.sh/uv/) för kommandoradsverktygen

## Steg

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run dataregium init --dev                                 # skriver .env med nya hemligheter
docker compose up -d --build
docker compose exec api dataregium seed
```

`dataregium init --dev` skriver nivå 2, BIM och GIS (`DATAREGIUM_TIER=bim-gis`):
PostgreSQL håller serverns egna data, och ingen graf startar. `--tier experimental`
skriver nivå 3, Experimentell, med IFC-DB påslagen och Neo4j bredvid PostgreSQL
(`COMPOSE_PROFILES=graph`), och `--tier documents` nivå 1, Dokument.

`dataregium seed` skapar demonstrationsanvändare (en administratör och en
användare för var och en av rollerna manager, editor, contributor och
viewer), två projekt och en publik OAuth2-klient, och skriver ut lösenorden
en gång.

| Vad | Var |
|---|---|
| API-dokumentation | <http://127.0.0.1:8000/docs> |
| Administration | <http://127.0.0.1:8000/admin> (logga in som administratören) |
| Beredskap | <http://127.0.0.1:8000/readyz> |
| PostgreSQL | `postgresql://dataregium@127.0.0.1:5442/dataregium`, med `DATAREGIUM_STORE_PASSWORD` |
| Neo4j Browser, i nivå 3 | <http://127.0.0.1:7484> (Bolt `127.0.0.1:7697`) |
| Serverlogg | `docker compose logs -f api` |

Utan graf, som i nivå 1 och 2, svarar `/readyz`
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
och 503 `{"status":"not_ready","graph":"none","store":"unavailable"}` medan
PostgreSQL inte svarar. I nivå 3 är `"graph"` `"ok"` när grafen också svarar.

Utvecklingsöverlagringen publicerar PostgreSQL på 5442 och, i nivå 3, Neo4j på
7484/7697 i stället för standardportarna 5432 och 7474/7687, som en annan
PostgreSQL eller Neo4j på samma dator ofta upptar.
Ändra portarna med `DATAREGIUM_DEV_*` i `.env`. Två utcheckningar på samma dator
delar Compose-projektnamnet `dataregium` (`docker/compose.yaml` sätter det); ge den
andra `COMPOSE_PROJECT_NAME=dataregium-2` och andra portar i sin `.env`.

En installation som gjordes när projektet ännu hette Kontroll har sitt data i
volymer som heter `kontroll_…`. Den behåller dem med
`COMPOSE_PROJECT_NAME=kontroll` i `.env`, som går före namnet i `docker/compose.yaml`;
utan det startar nästa `up` ett nytt projekt med tomma volymer.

En installation från förut, med serverns egna data i grafen, flyttar till
PostgreSQL med en säkerhetskopia och en återställning, som
[Från grafen till PostgreSQL](backup.md#från-grafen-till-postgresql) beskriver.

## Utan Docker för servern

Kör databaserna i Docker (eller grafen i Neo4j Desktop / Memgraph Lab) och
servern från utcheckningen:

```sh
uv sync
uv run dataregium doctor
uv run dataregium serve --reload
```

Servern behöver PostgreSQL, och i nivå 3 grafen också; en server i nivå 3 utan
`DATAREGIUM_STORE_URL` håller sina egna data i grafen, som före PostgreSQL, och
behöver bara grafen. `.env` som `dataregium init --dev` skriver pekar på
`postgresql://dataregium@127.0.0.1:5442/dataregium` och, i nivå 3, på
`bolt://127.0.0.1:7697`: utvecklingsöverlagringens portar.

## Memgraph i stället för Neo4j

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.memgraph.yaml:docker/compose.dev.yaml
docker compose up -d --build
```

Memgraph hör som Neo4j till nivå 3: den startar med `COMPOSE_PROFILES=graph` i
`.env`, som `dataregium init --dev --tier experimental` skriver.
Sätt `DATAREGIUM_GRAPH_DIALECT=memgraph` och `DATAREGIUM_GRAPH_USER=memgraph` i
`.env` när servern körs utanför Docker. Memgraph Lab (`memgraph/lab`) kan
pekas mot `127.0.0.1:7697`.

Memgraph håller grafen i minnet. `DATAREGIUM_MEMGRAPH_MEMORY_MIB` i `.env` sätter
ett tak (Memgraphs `--memory-limit`; `0`, standardvärdet, lämnar det åt
Memgraph: 90 % av maskinens minne, eller allt med swap). Vid taket nekar
Memgraph det som behöver mer: servern svarar 503 `unavailable`, en import som
inte får plats misslyckas utan att lämna en del av modellen kvar, och från 95 %
av taket svarar `/readyz` 503 med `"graph": "full"`.

## Test med Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) är webbläsarklienten
som utvecklas tillsammans med den här servern. Servera en utcheckning av den
över http (`python -m http.server 8080` i dess mapp), öppna
`http://127.0.0.1:8080/`, registrera appen som en publik klient och lägg till
servern som OpenCDE-källa i Dataspatium (*Inhämta*) med
`http://127.0.0.1:8000` och det klient-id:t:

```sh
uv run dataregium client create "Dataspatium" --public --redirect-uri http://127.0.0.1:8080/oauth-callback.html
```

Med `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true` i `.env` registrerar appen sig
själv i stället. CORS tillåter alla ursprung som standard, så ingen mer
inställning behövs; `DATAREGIUM_REQUEST_LOG_ENABLED=true` låter `/admin/requests`
visa serversidan av appens anrop.
[Snabbstarten](../quickstart.md) har alla steg, i nivå 3, och en
felsökningstabell.

## Den lokala motorn från en fil

Varje [utgåva](https://github.com/marwiss/Dataregium/releases) har startfiler som varken behöver git, uv
eller den här utcheckningen. De kör den [lokala motorn](#den-lokala-motorn) i nivå 2, bara för den egna datorn:

| Din dator | Utan containrar | Med Docker eller Podman |
|---|---|---|
| Windows 10 eller 11, x64 eller ARM | `dataregium.cmd` | `dataregium-containers.cmd` |
| Mac med Apple-processor | `dataregium.sh` | `dataregium-containers.sh` |
| Mac med Intel-processor | nej: några delar finns inte färdigbyggda | `dataregium-containers.sh` |
| Linux, x64 eller ARM, med glibc 2.31 eller senare | `dataregium.sh` | `dataregium-containers.sh` |

På Windows laddar du ner filen och dubbelklickar på den. Windows kan varna för att filen inte är signerad. På Mac och
Linux laddar du ner den och kör den i en terminal:

```sh
sh ~/Downloads/dataregium.sh
```

Den första starten hämtar det som behövs, skapar en administratör som heter `admin` och ett första projekt, "Mitt
projekt", som `admin` ansvarar för (i Docker eller Podman "My project"), visar lösenordet en gång och öppnar <http://127.0.0.1:8000> i webbläsaren, inloggad, som går vidare till Dataspatium med servern som källa. Ctrl+C stoppar motorn; i
Docker eller Podman gör `dataregium-containers.cmd stop` eller `sh dataregium-containers.sh stop` det.

- **Inloggningen.** Startfilen loggar in webbläsaren, och ett program som Dataspatium kopplas med ett tryck på
  *Godkänn*. Det görs med en sida i din hemmapp som bara ditt konto kan läsa, som gäller en gång och tas bort efter en
  minut. Om sidan inte öppnas loggar du in med användarnamnet och lösenordet; `dataregium user set-password admin` ger ett
  nytt. `DATAREGIUM_LOCAL_SIGN_IN` i mappens `.env` väljer ett annat sätt: `password` frågar alltid efter lösenordet, och
  `none` frågar inte efter något. Med `none` når alla program och konton på datorn alla dina projekt och
  administrationen. Ett konto med tvåstegsinloggning påslagen tillfrågas alltid. I Docker eller Podman loggar
  startfilen inte in webbläsaren, så logga in en gång med lösenordet.
- **Det som öppnas.** Dataspatium, där du ansluter servern första gången; om webbläsaren frågar om sidan får nå din egen
  dator väljer du *Tillåt*. Serverns egna sidor finns kvar på <http://127.0.0.1:8000>, och `DATAREGIUM_LOCAL_OPENS=server` i
  mappens `.env` öppnar dem i stället. Safari får alltid serverns egna sidor, eftersom den inte låter en sida på https nå
  en server på datorn; använd Dataspatium i en annan webbläsare där. I Docker eller Podman öppnas serverns egna sidor.
- **Var den ligger.** Allt ligger i en mapp: `%LOCALAPPDATA%\Dataregium` på Windows,
  `~/Library/Application Support/Dataregium` på Mac och `~/.local/share/dataregium` på Linux. `DATAREGIUM_HOME`
  anger en annan. I Docker eller Podman ligger data i volymerna i projektet `dataregium-local`.
- **En ny utgåva.** Kör dess startfil. Data ligger kvar, och den förra utgåvan tas bort.
- **Säkerhetskopia.** Stoppa motorn och kopiera mappen.
- **Ta bort den.** Stoppa motorn och radera mappen. I Docker eller Podman kör du först `docker compose down -v` i
  dess mapp `containers`.
- **Det som hämtas** kommer från GitHub och PyPI, och varje del jämförs med den SHA-256 som utgåvan känner till: uv,
  Python-paketen och PostgreSQL. uv hämtar Python.
- **Skydd.** På Windows och Mac körs programmen som läser modeller utan den inneslutning (Landlock) och den
  minnesgräns de har på Linux. Öppna där bara modeller från personer du litar på, eller använd Docker eller Podman.

`dataregium local` är kommandot bakom filerna utan containrar; `--folder` anger dess mapp.

## Den lokala motorn

Dataregium kan köras på den egna datorn som motorn bakom Dataspatium för
modeller större än vad en webbläsarflik rymmer (ADR 0023). `dataregium init --local`
skriver en `.env` för det, i nivå 3: PostgreSQL för serverns egna data,
grafen bredvid för modellerna, och IFC-DB och MCP-ändpunkten påslagna.
Med `--tier bim-gis` blir det nivå 2: bara PostgreSQL, ingen Neo4j, och
BIM-funktionerna arbetar på filerna.
`DATAREGIUM_ENVIRONMENT=local` får servern att hålla sig till det: den publika
adressen måste vara loopback, databasernas lösenord och hemlig nyckel krävs,
CORS-ursprungen måste namnges (`*` avvisas), ingen databasadress får annonseras
(`DATAREGIUM_GRAPH_PUBLIC_BOLT_URL`), och `dataregium serve` vägrar andra gränssnitt än
loopback, utom containerns egna i motorns container (se nedan). En begäran vars
`Host` inte är `127.0.0.1`, `localhost` eller `::1`
besvaras med `421` före allt annat, så att en sida på internet inte når motorn
genom ett eget namn som pekar på loopback. En publik sida som frågar i sin
preflight (`Access-Control-Request-Private-Network: true`) tillåts när dess
ursprung är namngivet. OAuth2 med PKCE krävs lokalt som överallt. Ursprungen
filen skriver är `null` (Dataspatium öppnad från en fil), `http://127.0.0.1:8080`
(en lokal http-server), `https://marwiss.github.io` och
`https://client.opencdeserver.org`; ta bort `null` när appen körs från ett
http-ursprung.

Motorn körs i sin container eller direkt på datorn, med sina databaser i Compose
i båda fallen. I sin container:

```sh
uv run dataregium init --local   # .env: DATAREGIUM_ENVIRONMENT=local, random passwords, the origins Dataspatium comes from
docker compose up -d --build  # the API on http://127.0.0.1:8000 only; the databases are never published
```

`--build` bygger imagen ur den här utcheckningen.

I sin container lyssnar motorn på containerns egna gränssnitt, eftersom
containerns loopback inte är datorns; `compose.local.yaml` publicerar porten
bara på datorns loopback och säger det med `DATAREGIUM_LOCAL_IN_CONTAINER=true`.
`dataregium serve` vägrar den inställningen i en process som inte körs i en
container, och `dataregium doctor` visar var motorn lyssnar. Publicera aldrig
motorns port på alla gränssnitt, som `docker run -p 8000:8000` gör: då når
nätet en motor som är gjord för en person, och kontrollen av `Host` stoppar en
webbläsare som en sida har lurat, inte ett program i nätet som skriver sitt eget
`Host`.

Direkt på datorn, utan container för motorn:

```sh
uv sync --extra postgres --extra ifc-db
uv run dataregium init --local --no-container   # COMPOSE_FILE names compose.local-databases.yaml
docker compose up -d                         # PostgreSQL and Neo4j only, on 127.0.0.1:5442 and 127.0.0.1:7697
uv run dataregium serve                         # the engine on http://127.0.0.1:8000, the loopback only
```

Med `--tier bim-gis` kör Compose bara PostgreSQL.

`compose.local-databases.yaml` publicerar databaserna bara på datorns loopback
och startar ingen API-container; program på samma dator når databaserna, med
lösenorden i `.env`. Båda sättens `.env` anger databaserna på loopback, och inne i
Compose ersätts de av stackens egna adresser. Motorn på datorn har sina filer i
utcheckningens `data/` (`DATAREGIUM_DATA_DIR`), motorn i sin container i sin
volym, så håll dig till ett sätt för en installation.

## Podman

Compose-filerna fungerar med Podman lika väl som med Docker: imagerna har
fullständiga namn, datat ligger i namngivna volymer, bindmonteringarna bär etiketten
`z` för SELinux, och utvecklingsöverlagringen binder portar över 1024 på 127.0.0.1.
Kör dem med `podman compose` (Podman 5) eller med kommandot `docker compose` mot
Podmans socket (`DOCKER_HOST=unix:///run/user/1000/podman/podman.sock`). Rotlös
Podman kan inte binda portarna 80 och 443 åt produktionsöverlagringen: sätt
`sysctl net.ipv4.ip_unprivileged_port_start=80` eller kör den stacken som root.
Podman är kostnadsfritt (Apache-2.0); testerna körs med Docker, och Podman ingår
inte i CI.

## Börja om från början

```sh
docker compose down -v   # tar bort volymerna: databaser och filer
```

En server som körs direkt på datorn har i stället sina filer i utcheckningens
`data/`; ta bort den mappen också.
