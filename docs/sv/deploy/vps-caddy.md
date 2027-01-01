# Produktion på egen server (Docker Compose + Caddy)

En Linux-värd (2 vCPU och 4 GB RAM räcker gott i början), Docker med
compose-tillägget, ett DNS-namn som pekar på den, portarna 80 och 443 öppna.
Caddy hämtar och förnyar TLS-certifikatet; API:t, PostgreSQL och
säkerhetskopieringsjobbet körs på ett privat nät.

## 1. Förbered

```sh
git clone https://github.com/marwiss/Dataregium.git /opt/dataregium
cd /opt/dataregium
uv run dataregium init --public-url https://cde.example.org
```

Utan `--public-url` frågar `dataregium init` efter värdena och skriver sedan ut kommandona som kommer härnäst, även för administratören och den första klienten.

`init` skriver `.env` med `DATAREGIUM_ENVIRONMENT=production`,
`DATAREGIUM_TIER=bim-gis`, en hemlig nyckel, adressen till PostgreSQL i stacken
(`DATAREGIUM_STORE_URL=postgresql://dataregium@store:5432/dataregium`), ett slumpat
lösenord till den (`DATAREGIUM_STORE_PASSWORD`, som Compose kräver) och
`DATAREGIUM_DOMAIN`. Lägg till `DATAREGIUM_ACME_EMAIL=du@example.org` så att Let's
Encrypt kan nå dig om certifikaten. Håll `.env` privat (den är git-ignorerad);
det är den enda filen med hemligheter. Produktion vägrar starta utan
PostgreSQL:s lösenord, och utan grafens (`DATAREGIUM_GRAPH_PASSWORD`) bara när den
använder en graf.

Nivån är det servern erbjuder. Nivå 1, Dokument (`--tier documents`), erbjuder
Foundation API och Documents API; nivå 2, BIM och GIS (`bim-gis`, som `init`
skriver om inget annat sägs), lägger till BCF API 3.0 och 2.1, MCP-ändpunkten
och BIM-funktionerna på IFC-filerna, som `init` slår på med
`DATAREGIUM_BIM_ENABLED=true`. Båda håller serverns egna data i PostgreSQL och
använder ingen graf. Nivå 3, Experimentell (`--tier experimental`, eller ett ja på guidens
fråga om IFC-modeller i en graf), lägger till IFC-DB:s graf: `init` skriver då
också grafens inställningar, `DATAREGIUM_IFC_DB_ENABLED=true` och
`COMPOSE_PROFILES=graph`, som startar Neo4j bredvid PostgreSQL. En funktion kan
vara avslagen inom nivån, aldrig påslagen över den: servern vägrar starta, och
namnger inställningen, när API:erna, MCP-ändpunkten eller IFC-DB begär mer än
nivån erbjuder. `dataregium doctor` och administrationens översikt visar
nivån.

Utan uv på servern: kopiera `.env.example` till `.env` och fyll i värdena för
hand (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"` för den
hemliga nyckeln och för PostgreSQL:s lösenord).

## 2. Starta

```sh
docker compose pull
docker compose up -d
docker compose exec api dataregium doctor
docker compose exec api dataregium user create admin --admin
```

Det sista kommandot skriver ut administratörens lösenord en gång. Logga in på
`https://cde.example.org/signin`, öppna `/admin` och skapa de projekt,
användare och OAuth2-klienter som dina program behöver.

API:t väntar på PostgreSQL, tjänsten `store`, när det startar; grafen startar
bara i nivå 3. Utan graf svarar `/readyz`
`{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`,
och 503 med `{"status":"not_ready","graph":"none","store":"unavailable"}` medan
PostgreSQL inte svarar.

## 3. Drift

| Uppgift | Kommando |
|---|---|
| Uppdatera till en ny utgåva | de fem kommandona [nedan](#uppdatera) |
| Lås en version | `DATAREGIUM_IMAGE_TAG=0.5.13` i `.env` (taggarna följer GitHub-releaserna) |
| Erbjud bara några API:er | `DATAREGIUM_APIS=["bcf-2.1"]` i `.env` för en server för bara BCF API 2.1, `["documents"]` för en dokumentserver; alla tre som standard, och bara Documents API i nivå 1 |
| Loggar | `docker compose logs -f api` (JSON-rader) |
| Hälsa | `https://cde.example.org/readyz`; sidan Inställningar i administrationen |
| Säkerhetskopior | nattligen till volymen `backups` av tjänsten `backup`: PostgreSQL, de lagrade filerna och, i nivå 3, grafens modeller; se [backup.md](backup.md) |
| Återkalla åtkomst vid en incident | `docker compose ... exec api dataregium revoke --all` (eller `--user`, `--client`) |

### Uppdatera

```sh
docker compose exec backup dataregium backup /backups          # vägen tillbaka
git fetch --depth 1 origin tag v<version> && git checkout v<version>
docker compose pull
docker compose run --rm --no-deps api upgrade-check
docker compose up -d
```

Utcheckningen anger avbildens version. Om `.env` har `DATAREGIUM_IMAGE_TAG` ändrar du den också, före `pull`.

Varje utgåvas sida på GitHub har `release.json`: taggen, commiten, avbildernas
digest som de lästes tillbaka från GHCR efter publiceringen, migreringarna före
och efter, inställningarna som lagts till, tagits bort eller fått ett annat
standardvärde, vägarna som lagts till och tagits bort, och om utgåvan före kan
läsa databasen efteråt. Noterna slutar med ett stycke om att gå tillbaka.

`upgrade-check` kör i den nya avbilden och ändrar ingenting: doctors kontroller för det tjänsten
betjänar, migreringarna utgåvan kommer att köra, om en återgång då kräver
säkerhetskopian, och om tjänsten skriver de lagrade filerna eller bara läser
dem. Den avslutar med 1 när uppgraderingen inte är säker, som när databasen har
använts av en nyare utgåva. `docker compose up -d` kör sedan den nya utgåvans
migreringar i tjänsten `migrate` medan servern före fortfarande svarar, och byter
först därefter ut `api`, som startar utan att migrera
(`DATAREGIUM_MIGRATE_AT_START=false`, och den vägrar en databas som saknar en
migrering). Utan migreringar vägrar ingen tidigare utgåva databasen; med dem är
återgången versionen före, utcheckad och hämtad på nytt, och säkerhetskopian
från före uppgraderingen, återställd i den innan servern startar:

```sh
docker compose stop api proxy backup
git checkout v<versionen före> && docker compose pull
docker compose run --rm --no-deps -v dataregium_backups:/backups api restore /backups/dataregium-backup-<UTC-tid> --force
docker compose up -d
```

En installation från före PostgreSQL har serverns egna data i grafen. Den
flyttar till PostgreSQL med en säkerhetskopia och en återställning, se
[Från grafen till PostgreSQL](backup.md#från-grafen-till-postgresql).

### Från före 0.3.0

Fram till 0.3.0 hette kommandot, inställningarna, databasen och dess användare
`opencde`. De gamla namnen fungerar inte längre: en server som får en
inställning som heter `OPENCDE_…` startar inte. En installation behåller sina
data om databasen och inställningarna byter namn innan den nya utgåvan startar:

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

Ta sedan den nya utgåvans compose-filer och kör `docker compose up -d`. En
hemlighetsfil byter namn på samma sätt, från `opencde_…` till `dataregium_…`,
och äldre säkerhetskopior i volymen raderas för hand. Med egna
compose-filer kan databasen behålla sitt namn: servern använder det som står i
`DATAREGIUM_STORE_URL`, och bara inställningarna och kommandot byter namn. Alla loggar in på nytt en
gång. En lokal installation med startfil börjar om i en tom mapp: ladda ner
modellerna först.

## 4. Checklista för härdning

- Varken PostgreSQL eller grafen publiceras; bara Caddy lyssnar på värden. Att
  publicera grafens Bolt-port i nivå 3 för grafklienter är ett medvetet steg
  med egen överlagring och TLS, se [bolt.md](bolt.md); en öppen port ger full
  databasåtkomst till den som har lösenordet.
- API-containern är skrivskyddad, körs utan root och utan capabilities;
  lagringen är en namngiven volym.
- `DATAREGIUM_TRUSTED_PROXIES` täcker compose-nätet så att klientadressen i
  revisionsloggen är den riktiga; låt den vara om du inte ändrar nätet.
- Administrationen kan hållas till interna adresser. Lägg till det här i webbplatsblocket i `Caddyfile` och anpassa adresserna; `/admin/api` följer med, så Dataspatiums administration fungerar bara från de adresserna:

  ```caddyfile
  @admin_outside {
  	path /admin /admin/*
  	not remote_ip 10.0.0.0/8 192.168.0.0/16
  }
  respond @admin_outside 404
  ```

- API:et tillåter 600 anrop i minuten per adress. Alla bakom samma adress delar på dem, så höj gränsen för ett stort kontor, till exempel `DATAREGIUM_RATE_LIMIT_API=3000/minute`. Detsamma gäller de 10 inloggningsförsöken i minuten, `DATAREGIUM_RATE_LIMIT_SIGN_IN=60/minute`; väntetiden per användarnamn stoppar gissningar ändå.
- Behåll `DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=false` om du inte behöver
  självbetjänad klientregistrering (Foundation API 2.2.3); registrera klienter
  i `/admin`.
- Rotera den hemliga nyckeln och databaslösenordet enligt din policy, starta om och logga in igen. För att rotera den
  hemliga nyckeln utan att bryta formulär som redan är öppna och speglade projekts token till forgen flyttar du den gamla
  nyckeln till `DATAREGIUM_SECRET_KEY_PREVIOUS` och sätter en ny `DATAREGIUM_SECRET_KEY`; varje token till en forge förseglas
  med den nya nyckeln vid sin nästa push. Ta bort `DATAREGIUM_SECRET_KEY_PREVIOUS` när speglarna har pushat.
- Alla slår på tvåstegsinloggning under `/account` innan sidorna och OAuth2-sidan släpper in dem
  (`DATAREGIUM_TWO_STEP_FOR_ALL`, på som standard), och administratörerna innan administrationen gör det
  (`DATAREGIUM_TWO_STEP_FOR_ADMINS`, på som standard); förvara reservkoderna säkert. För den som
  har tappat både appen och koderna nollställer en administratör den på användarens sida, eller `dataregium user
  reset-two-step <namn>` på själva servern. Ett testkonto som ett program loggar
  in med enbart lösenord kräver `DATAREGIUM_TWO_STEP_FOR_ALL=false` så länge det används.
- Kör `testssl.sh https://cde.example.org` och kontrollera
  <https://observatory.mozilla.org> efter första starten.
- Brandvägg: tillåt bara 22 (från dina adresser), 80 och 443.

## En liten server

I nivå 3 med Memgraph som graf, på en maskin med 4 GB minne, lägger du till
`docker/compose.small.yaml` efter `docker/compose.memgraph.yaml`. Den sätter
ett tak för Memgraph och en gräns för graf- och api-containrarna, så att en
modell som är för stor för maskinen misslyckas ensam i stället för att ta
maskinens minne. Välj Memgraph när du sätter upp servern: Memgraph läser inte
Neo4j:s data.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.memgraph.yaml:docker/compose.small.yaml
# .env: COMPOSE_PROFILES=graph
docker compose up -d
```

| Gräns | För 4 GB | I `.env` |
|---|---|---|
| Memgraphs tak: grafen och dess frågor | 1536 MiB | `DATAREGIUM_MEMGRAPH_MEMORY_MIB` |
| Grafcontainern | 2048 MiB | `DATAREGIUM_GRAPH_CONTAINER_MIB` |
| Api-containern: servern och dess IFC-arbetsprocess | 1024 MiB | `DATAREGIUM_API_CONTAINER_MIB` |
| Kvar åt systemet, PostgreSQL, Caddy och säkerhetskopieringen | ungefär 1 GB | |

Så väljer du dem för en annan maskin:

- Lämna ungefär 1 GB åt systemet och dela resten mellan containrarna, ungefär
  två delar åt grafen och en åt api:t.
- Håll grafcontainern 512 MiB över Memgraphs tak: Memgraph använder en del
  minne som den inte räknar, och containern räknar cachen för dess filer.
- Memgraph höll de uppmätta modellerna på 2 till 12 gånger storleken på deras
  filer, för varje version den behåller.
- Servern använder ungefär 150 MiB i vila och 350 MiB medan den importerar en
  modell med 40 000 entiteter. IFC-arbetsprocessen behöver 10 till 20 gånger
  storleken på en stor fil, så 1024 MiB räcker till IFC-filer upp till ungefär
  40 MB.
- Håll `DATAREGIUM_IFC_DB_MEMORY_MB` (4096 som standard) minst 512 över
  api-containerns gräns. Den begränsar arbetsprocessens adressrymd, som ligger
  ungefär 0,5 GiB över det minne arbetsprocessen använder, och en arbetsprocess
  som stoppas där kan hänga tills dess tidsgräns har gått ut. Vid containerns
  gräns stoppar kärnan arbetsprocessen, den största processen i containern, och
  importen misslyckas.
- Utelämna `docker/compose.workcopy.yaml`: arbetskopian är en andra Memgraph,
  utan tak.

Vad Memgraph gör vid sitt tak står i
[local.md](local.md#memgraph-i-stället-för-neo4j). Överlagringen är till för
Memgraph: med Neo4j begränsar `NEO4J_HEAP` och `NEO4J_PAGECACHE` databasen
(512m och 256m som standard, ungefär 1 GB för containern), vilket ryms i 4 GB
som det är.

## Kärnan och OpenCDE-servern var för sig

I nivå 1 och 2 kan kärnan (inloggningen, kontot, administrationen,
kapabiliteterna) och OpenCDE-serverns API:er köras som två tjänster av samma
avbild, mot samma PostgreSQL och samma filer: lägg till
`docker/compose.roles.yaml` efter `docker/compose.prod.yaml`. Caddy skickar
API:ernas sökvägar till tjänsten `cde` och allt annat till `api`, på samma
adress, så att en token eller en session från den ena gäller i den andra. Var
och en kan då startas om eller få eget minne; i vila tar var och en ungefär 140
MiB. Varje tjänsts `DATAREGIUM_ROLES` anger vad den betjänar, så
`docker compose exec cde dataregium doctor` kontrollerar bara det.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.roles.yaml
docker compose up -d
```

## Geodatamodulen

Geodatamodulen är av tills `DATAREGIUM_MODULES` namnger den. För att slå på den, i
vilken nivå som helst med serverns egna data i PostgreSQL, lägg till `docker/compose.geo.yaml` efter
`docker/compose.prod.yaml`, och före `docker/compose.roles.yaml` om den också
finns, och sätt `DATAREGIUM_MODULES=["cde","geo"]` i `.env`. Överlagringen ger
PostgreSQL PostGIS-avbilden av samma huvudversion och kör modulen i tjänsten
`geo`, som läser de lagrade filerna utan att skriva dem; Caddy skickar `/geo/`
dit. Vid första starten gör den PostGIS och schemat `geo`, som håller modulens
tabeller skilda från serverns. Sedan läser den in varje version av ett
GeoPackage- (`.gpkg`) eller GeoJSON-dokument (`.geojson`) till sina lager, några i varje runda, i en
arbetsprocess med tids- och minnesgräns (`DATAREGIUM_GEO_IMPORT_*`); en fil den inte
kan läsa markeras som misslyckad och läses inte igen. Arbetsprocessen spärras in
med Landlock (Linux 5.13 och senare) till den enda fil den läser, och i
produktion lämnar ett system utan Landlock filerna olästa tills
`DATAREGIUM_GEO_ALLOW_UNCONFINED=true`:
`docker compose exec geo dataregium doctor` kontrollerar modulens process ensam
(överlägget sätter dess `DATAREGIUM_ROLES`), inspärrningen också, och läser bara
filerna, som tjänsten har skrivskyddade. En server utan OpenCDE-modulen lägger till
`docker/compose.geo-only.yaml` efter `docker/compose.geo.yaml` och sätter
`DATAREGIUM_MODULES=["geo"]`: kärnan kör ensam i `api`, och `geo` sparar filerna
som kommer in genom `/geo/1.0/projects/{id}/files` (`DATAREGIUM_GEO_MAX_FILE_BYTES`,
1 GiB). För att lämna modulen kör du
`docker compose exec api dataregium geo drop --with-postgis` och tar sedan bort
överlagringen och `geo` igen; filerna som lagren lästes ur finns kvar.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml:docker/compose.geo.yaml
# .env: DATAREGIUM_MODULES=["cde","geo"]
docker compose up -d
```
