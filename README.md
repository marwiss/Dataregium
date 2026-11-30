**Svenska** · [Dansk](docs/da/README.md) · [Norsk bokmål](docs/nb/README.md) · [Norsk nynorsk](docs/nn/README.md) · [Suomi](docs/fi/README.md) · [Íslenska](docs/is/README.md) · [English](docs/en/README.md)

<img src="opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-server

*Dataregium hette Kontroll fram till den 8 november 2026.*

Dataregium är en server där ett byggprojekt samlar sina modeller, dokument och
ärenden, så att alla i projektet arbetar mot samma underlag och ser samma
historik. Du arbetar mot den genom en app, till exempel
[Dataspatium](https://github.com/marwiss/Dataspatium) i webbläsaren; servern
har själv bara sidor för inloggning, uppladdning och administration. Den som
driver servern bestämmer vem som får logga in och vad var och en får göra i
varje projekt.

Tekniskt är Dataregium en server för buildingSMARTs öppna **OpenCDE-API:er**
(Foundation API 1.0, BCF API 3.0 och 2.1 samt Documents API 1.0), byggd på
databasen PostgreSQL. I den tredje av serverns [tre nivåer](#vad-du-kan-göra)
blir varje uppladdad IFC-modell en förlustfri graf i Neo4j eller Memgraph genom
biblioteket [IFC-DB](https://github.com/marwiss/IFC-DB), med versioner,
kontroller och ändringsförslag. Servern skrevs om från grunden ur en
forskningsprototyp från 2023, med säkerhet som första krav, och varje klient som
följer specifikationerna kan ansluta.

![Administrationens översikt i en Dataregium-server: antal användare, projekt, klienter, ärenden och dokument, databasens status och de senaste revisionshändelserna](docs/images/admin-overview.png)

**Innehåll**

- [Ladda ned och kom igång](#ladda-ned-och-kom-igång)
- [Vad som krävs](#vad-som-krävs)
- [Ord att känna till](#ord-att-känna-till)
- [Vad du kan göra](#vad-du-kan-göra)
- [OpenCDE-API:erna och deras klienter](#opencde-apierna-och-deras-klienter)
- [Dataregium och Dataspatium](#dataregium-och-dataspatium)
- [Lär dig mer](#lär-dig-mer)
- [Begränsningar i korthet](#begränsningar-i-korthet)
- [Personuppgifter](#personuppgifter)
- [Nästa i serien](#nästa-i-serien)
- [Fel och förslag](#fel-och-förslag)
- [Utveckling](#utveckling)
- [Licens](#licens)

## Ladda ned och kom igång

Ska du bara använda Dataregium behöver du inte installera något: be den som
driver servern om adressen och ett konto, och logga in från Dataspatium eller en
annan OpenCDE-app. Vill du prova servern på din egen dator följer du
snabbstarten nedan. Den tar ungefär tjugo minuter och kräver Docker Desktop
eller Podman. Är du van vid containrar och Python står det korta sättet under
[För den tekniskt kunnige](#för-den-tekniskt-kunnige).

### Snabbstart (lokalt, Docker eller Podman)

En container är ett färdigpackat program som körs avskilt på datorn, och Docker
och Podman är program som startar containrar. Snabbstarten startar två: servern
och dess databas, PostgreSQL. Med modeller, i nivå 3, startar den också
grafdatabasen Neo4j.

1. **Ladda ned.** Hämta koden med git, eller som ZIP-fil under *Code > Download
   ZIP* på GitHub. Grenen `main` är serien, i beta, och taggen `v0.3.0` är dess
   senaste utgåva.

   ```sh
   git clone https://github.com/marwiss/Dataregium.git
   cd Dataregium
   ```

2. **Ställ in.** Kopiera `.env.example` till `.env`, filen med serverns
   inställningar, och sätt `OPENCDE_STORE_PASSWORD`, PostgreSQL:s lösenord, till
   ett eget långt slumpat värde. Ska du prova med Dataspatium och modeller, som
   hör till nivå 3, sätt också `OPENCDE_TIER=experimental`, `COMPOSE_PROFILES=graph`,
   `OPENCDE_GRAPH_PASSWORD` till ett lösenord på minst 16 tecken,
   `OPENCDE_IFC_DB_ENABLED=true`, `OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true` och
   `OPENCDE_REQUEST_LOG_ENABLED=true`; [snabbstarten med
   Dataspatium](docs/sv/quickstart.md) förklarar varför. `uv run opencde init`
   skriver i stället en sådan `.env` med nya lösenord: svara nej på att andra
   ska använda servern och ja på det som snabbstarten med Dataspatium använder.
   Varje inställning förklaras i [.env.example](.env.example).
3. **Starta.** Samma compose-filer fungerar med Docker och med Podman; välj den du har:

   <details open>
   <summary><b>Docker</b></summary>

   ```sh
   docker compose up -d --build
   ```

   startar servern på <http://127.0.0.1:8000> och PostgreSQL, och i nivå 3 också Neo4j; första gången tar några minuter. `docker compose logs -f api` visar serverloggen.

   </details>

   <details>
   <summary><b>Podman</b></summary>

   ```sh
   podman compose up -d --build
   ```

   gör samma sak med Podman 5 (rootless, utan daemon); `podman compose logs -f api` visar serverloggen. Se [docs/sv/deploy/local.md](docs/sv/deploy/local.md) för Podmans särdrag.

   </details>

   <details>
   <summary><b>Utan container</b></summary>

   ```sh
   uv sync --extra postgres --extra ifc-db   # installerar Python 3.13 och alla beroenden, med IFC-DB
   uv run opencde doctor                     # kontrollerar konfiguration och databas
   uv run opencde serve                      # http://127.0.0.1:8000
   ```

   kör servern från utcheckningen med [uv](https://docs.astral.sh/uv/); den behöver PostgreSQL, till exempel stackens på `127.0.0.1:5442`, som `.env.example` anger, och i nivå 3 också en grafdatabas, till exempel stackens på `127.0.0.1:7697`: ta bort `#` före `OPENCDE_GRAPH_URI` i `.env`.

   </details>

4. **Se dig omkring.** <http://127.0.0.1:8000/docs> visar varje anrop servern
   tar emot och låter dig prova dem, och <http://127.0.0.1:8000/readyz> säger om
   servern och dess databaser är redo (`"graph":"none"` när den inte använder
   någon graf). PostgreSQL svarar på `127.0.0.1:5442`, och i nivå 3 är
   <http://127.0.0.1:7484> Neo4j Browser, där du ser grafen (Bolt på
   `127.0.0.1:7697`). Utvecklingsöverlagringen undviker standardportarna, som
   ofta upptas av en annan PostgreSQL eller Neo4j på samma dator.
5. **Lägg in demodata och logga in.**

   <details open>
   <summary><b>Docker</b></summary>

   ```sh
   docker compose exec api opencde seed
   ```

   </details>

   <details>
   <summary><b>Podman</b></summary>

   ```sh
   podman compose exec api opencde seed
   ```

   </details>

   <details>
   <summary><b>Utan container</b></summary>

   ```sh
   uv run opencde seed
   ```

   </details>

   Kommandot skapar demoanvändare, projekt, klienter och ett ärende, och med
   IFC-DB påslagen också en exempelmodell som graf. Lösenorden skrivs ut en
   gång. Logga in på <http://127.0.0.1:8000/signin> som `admin` och öppna `/admin`.
6. **Anslut en klient.** Registrera din app under *Klienter* (eller låt den
   registrera sig själv när `OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true`) och
   peka den mot `http://127.0.0.1:8000`; [Dataspatium](#dataregium-och-dataspatium)
   och Python-biblioteket i [client/](client/) är färdiga klienter.
   Ska du logga in från Dataspatium, följ [snabbstarten](docs/sv/quickstart.md): den
   tar upp alla inställningar som krävs och vad du gör om något går fel.

### Driftsättning

Ska andra använda servern behöver den ligga på en dator som alltid är på och
nås från internet, med en egen adress och https. Tabellen visar sätten att
göra det; den som inte själv driver servrar lämnar det åt någon som gör det.
Varje sätt är en compose-fil plus en överlagring:

| Scenario | Guide |
|---|---|
| Lokalt test på din dator | [docs/sv/deploy/local.md](docs/sv/deploy/local.md) |
| Publik https-adress för klienttester utan egen server (tunnel) | [docs/sv/deploy/tunnel.md](docs/sv/deploy/tunnel.md) |
| Produktion på egen server med Caddy (automatisk TLS) och nattliga säkerhetskopior | [docs/sv/deploy/vps-caddy.md](docs/sv/deploy/vps-caddy.md) |
| Bredvid det som redan körs på en server, bakom dess nginx | [docs/sv/deploy/proxied.md](docs/sv/deploy/proxied.md) |
| Coolify, Dokploy, Portainer | [docs/sv/deploy/paas.md](docs/sv/deploy/paas.md) |
| Den egna regionen hos AWS, Azure eller Google Cloud: en maskin, uppsatt av en cloud-init-fil | [docs/sv/deploy/cloud.md](docs/sv/deploy/cloud.md) |
| Containertjänst plus hanterad PostgreSQL och, i nivå 3, hanterad Neo4j AuraDB eller Memgraph Cloud | [docs/sv/deploy/cloud-aura.md](docs/sv/deploy/cloud-aura.md) |
| Säkerhetskopiering och återställning av PostgreSQL och grafen (flyttbar mellan Neo4j och Memgraph) | [docs/sv/deploy/backup.md](docs/sv/deploy/backup.md) |

`uv run opencde init --public-url https://cde.example.org` skriver en
produktions-`.env` med nya hemligheter, PostgreSQL:s lösenord bland dem, för
nivå 2 (`bim-gis`) om inte `--tier` säger `documents` eller `experimental`;
`opencde doctor` kontrollerar resultatet. En installation från tidigare, med
serverns egna data i grafen, flyttas till PostgreSQL med en säkerhetskopia och
en återställning
([docs/sv/deploy/backup.md](docs/sv/deploy/backup.md#från-grafen-till-postgresql)).

### Konfiguration

Allt läses från miljövariabler med prefixet `OPENCDE_`, från `.env` eller
från Docker-hemligheter i `/run/secrets/opencde_<namn>`. Den kommenterade
listan finns i [.env.example](.env.example). Servern håller sina egna data i
PostgreSQL (`OPENCDE_STORE_URL`, utan lösenordet, som är
`OPENCDE_STORE_PASSWORD`), och i nivå 3 IFC-DB:s modeller i en graf, Neo4j eller
Memgraph (`OPENCDE_GRAPH_URI`), som där också håller serverns egna data när
`OPENCDE_STORE_URL` inte är satt. Standardvärdena är säkra: produktion vägrar
starta utan en publik `https`-adress och lösenordet till varje databas den
använder, och inget är öppet förrän det har konfigurerats.

### För den tekniskt kunnige

- **Image**: `ghcr.io/marwiss/opencdeserver` för amd64 och arm64, skannad med
  Trivy och med SBOM. Taggarna är `0.3.0`, `0.3` och `latest`, och med
  buildingSMARTs ifc-gherkin-rules `0.3.0-gherkin`, `0.3-gherkin` och
  `latest-gherkin`; `OPENCDE_IMAGE_TAG` väljer i compose-filerna.
  `docker/Dockerfile` installerar extrapaketen `postgres` och `ifc-db`, och
  `--build-arg OPENCDE_EXTRAS="--extra postgres"` bygger en slankare image utan
  IfcOpenShell.
- **Compose**: `docker/compose.yaml` startar servern och PostgreSQL, och grafen i
  nivå 3 med `COMPOSE_PROFILES=graph`, plus överlagringar för utveckling,
  produktion med Caddy, bakom en befintlig proxy, tunnel och lokal motor, och för
  nivå 3 Memgraph, extern grafdatabas, Bolt med TLS, arbetskopia och liten server.
  `COMPOSE_FILE` i `.env` väljer dem, så kommandona är utan `-f`.
  `OPENCDE_STACK_STORE_URL` anger en annan PostgreSQL, till exempel en hanterad,
  och satt men tom behåller den serverns egna data i grafen, i nivå 3.
- **Utan container**: Python 3.11 eller senare med uv (provad på 3.11, 3.13 och
  3.14), `uv sync --extra postgres --extra ifc-db`, PostgreSQL på
  `OPENCDE_STORE_URL`, och i nivå 3 Neo4j 5.26 eller Memgraph 3.14 på
  `OPENCDE_GRAPH_URI`.
- **De viktigaste inställningarna**: `OPENCDE_TIER` väljer nivån (`documents`,
  `bim-gis`, som är standard, eller `experimental`); `OPENCDE_APIS` väljer API:erna
  inom den (alla tre som standard, `["documents"]` i nivå 1);
  `OPENCDE_STORE_URL`, som nivå 1 och 2 kräver, anger den PostgreSQL som håller
  serverns egna data; `OPENCDE_BIM_ENABLED=true` slår på BIM-funktionerna på filerna,
  i nivå 2, och `OPENCDE_IFC_DB_ENABLED=true` grafen, i nivå 3, med
  det som bara grafen svarar på; `OPENCDE_ENVIRONMENT` är
  `development`, `production` eller `local` (den lokala motorn, `opencde init --local`).
- **Ändpunkter**: `/.well-known/dataregium` (version, nivå och påslagna tillägg),
  `/foundation/versions`, `/openapi.json` och `/docs`, `/healthz` och `/readyz`,
  `/admin/api` (administration) och `/manage/1.0` (projektadministration).
  Tilläggen för modellerna ligger under `/documents/1.0/` (versionernas `ifc-queries`,
  `ifc-diff`, `ifc-changes` och `ifc-geometry`, projektens `ifc-precheck` och
  `ifc-clash`) och under ett BCF 3.0-ärende (`snippet` och `ifc-proposal/approve`).
- **Kommandoraden**: `opencde serve`, `init`, `doctor`, `seed`, `backup`,
  `restore`, `revoke`, `cleanup` och grupperna `user`, `project`, `client` och
  `ifcgraph`; `uv run opencde --help`.
- **Att bygga en klient**: [klientguiden](docs/sv/client-guide.md) har flödena,
  kapabilitetsdokumentet, felkoderna och tilläggen, och [docs/examples/](docs/examples/)
  körbara exempel.

## Vad som krävs

Den som bara använder Dataregium genom en app behöver en webbläsare och ett
konto. För att köra servern själv:

- Windows, macOS eller Linux med Docker (Desktop på Windows/macOS, Engine på
  Linux) eller Podman 5, eller Python 3.11 eller senare med
  [uv](https://docs.astral.sh/uv/) och en egen PostgreSQL 17-databas, och i nivå 3
  också en Neo4j 5.26- eller Memgraph 3.14-databas.
- I nivå 3 ungefär 1 GB minne för grafens container (`NEO4J_HEAP` och
  `NEO4J_PAGECACHE` i `.env`), och mer för stora modeller med IFC-DB.
- Lokalt: port 8000 för servern, 5442 för PostgreSQL och, i nivå 3, 7484/7697 för
  grafen, alla bundna till `127.0.0.1`. I produktion: portarna 80 och 443 nåbara
  från internet och ett DNS-namn för servern.
- Klienter behöver en `https`-adress i produktion; lokalt accepteras
  `http://127.0.0.1` som redirect-URI, och `http://localhost` med `OPENCDE_ALLOW_LOCALHOST_REDIRECTS=true` (eller, medan MCP-ändpunkten är på, för en inloggning mot den ensam).

## Ord att känna till

Orden README använder, i vardagligt språk; hela ordlistan finns i
[docs/sv/glossary.md](docs/sv/glossary.md).

- **BIM**: att bygga och förvalta med en digital modell av byggnaden, där varje
  vägg, dörr och rum är ett objekt med egenskaper och inte bara linjer på en ritning.
- **CAD**: program för ritningar och modeller; en BIM-modell görs i ett CAD-program.
- **IFC**: det öppna filformatet för BIM-modeller, som de stora programmen kan läsa och skriva.
- **BCF och ärenden**: ett öppet format för frågor och anmärkningar om en modell,
  med kommentarer och en vy (viewpoint) som visar var i modellen det gäller.
- **IDS**: ett krav på vad en modell ska innehålla, till exempel att varje dörr har
  en brandklass; servern kontrollerar modellerna mot projektets krav.
- **OpenCDE**: buildingSMARTs öppna regler för hur appar och servrar i ett
  byggprojekt talar med varandra. CDE betyder gemensam datamiljö.
- **API**: det sätt en app talar med servern på, med bestämda frågor och svar.
- **Server och klient**: servern lagrar och delar projektets underlag; klienten är
  appen du arbetar i, till exempel Dataspatium.
- **Databas och graf**: databasen är där servern sparar sina konton, projekt,
  dokument och ärenden; Dataregiums är PostgreSQL. En grafdatabas sparar saker och
  sambanden mellan dem, som en vägg som sitter på en våning, och kan därför svara
  på frågor om hur delarna hänger ihop; i nivå 3 sparas modellerna i en sådan,
  Neo4j eller Memgraph.
- **Nivå**: hur mycket en server erbjuder: Dokument, BIM och GIS eller
  Experimentell, var och en med allt som nivån före den har.
- **Container**: ett färdigpackat program som körs avskilt på datorn; Docker och
  Podman startar dem.
- **OAuth2**: det säkra sättet att logga in från en app utan att appen får ditt lösenord.
- **Version och ändringsset**: varje gång en modell sparas på servern blir det en
  ny version. Ett ändringsset är ett förslag till ändringar som en ansvarig
  godkänner innan det blir nästa version.

## Vad du kan göra

Dataspatium och Dataregium med samma nivå fungerar ihop.

En server erbjuder en av tre nivåer, som `OPENCDE_TIER` väljer, och var och en har
allt som nivån före den har: **Dokument** (`documents`) Foundation API och
Documents API, **BIM och GIS** (`bim-gis`) också BCF API 3.0 och 2.1 och
MCP-ändpunkten, och **Experimentell** (`experimental`) också IFC-DB:s graf i Neo4j
eller Memgraph. I nivå 2 körs BIM-funktionerna på versionernas IFC-filer med
`OPENCDE_BIM_ENABLED`: kontrollerna, jämförelserna, krocktesten, rummen och
prövningarna av ändringsset nedan. IFC-DB-modulen (`OPENCDE_IFC_DB_ENABLED`) hör
till nivå 3 och ger dem också, med det som bara grafen svarar på: frågorna,
sammanfogningarna och geometrin. En funktion kan vara avstängd inom sin nivå men
aldrig påslagen över den: servern vägrar starta när `OPENCDE_APIS`,
`OPENCDE_MCP_ENABLED`, `OPENCDE_BIM_ENABLED` eller `OPENCDE_IFC_DB_ENABLED` begär
mer än nivån erbjuder, och namnger inställningen, och det som kräver IFC-DB, som
arbetskopian, förblir avstängt utan den. Nivå 1 och 2 håller
serverns egna data enbart i PostgreSQL. Är nivån inte satt är den BIM och GIS,
som `opencde init` skriver, så en server med IFC-DB eller med sina egna data i en
graf sätter `OPENCDE_TIER=experimental`. Kapabilitetsdokumentet anger nivån som `tier`, och
`opencde doctor` och administrationens översikt visar den.

Nivåerna hör till OpenCDE-servern. Den är en av modulerna som `OPENCDE_MODULES`
installerar bredvid en kärna som alltid finns: användarna, projekten,
inloggningen, administrationen och databasen. OpenCDE-servern (`cde`) installeras
om inte inställningen utelämnar den. Geodatamodulen (`geo`) installeras bara när
inställningen namnger den. En process betjänar kärnan och varje installerad modul
om inte `opencde serve --role` ger den en del, så att modulerna kan köras i egna
processer mot samma PostgreSQL.

### Nivå 1, Dokument

- **Dokument på ett ställe** (Documents API 1.0): välja, ladda upp och hämta
  dokument och deras versioner genom serverns sidor, från en app som Dataspatium.
- **Inloggning och appar** (Foundation API 1.0): ett konto per person, inloggning
  med OAuth2 och PKCE, och appar som en administratör registrerar eller som
  registrerar sig själva när operatören tillåter det (se [klientguiden](docs/sv/client-guide.md)).
- **Administration** i webbläsaren (`/admin`) och på kommandoraden: användare
  och projektroller, projekt, klienter, sessioner, revisionsloggen och
  hälsokontrollerna; varje användare har `/account` för sitt lösenord och sina appar.
- **Hjälp för den som bygger en app**, markerad som tillägg: ett
  kapabilitetsdokument (`/.well-known/dataregium`), en stabil felkod i varje
  felsvar och en begärandelogg.
- **Ett klientbibliotek** i Python ([client/](client/)) med körbara exempel, och
  en publicerad image för varje driftsättning.
- **Projektansvariga administrerar sitt projekt**: en `manager` lägger till och
  tar bort medlemmar, byter deras roller och byter namn på projektet, utan att
  vara serveradministratör.
- **En egen molnregion**: färdiga recept för en egen maskin hos AWS, Azure eller
  Google Cloud eller bredvid en befintlig nginx.

### Också i nivå 2, BIM och GIS

- **Ärenden om modellen** (BCF API 3.0 och 2.1): frågor och anmärkningar med
  kommentarer, bilder och vyer som pekar ut byggdelar, med filter och
  händelselogg, validerade mot buildingSMARTs scheman.
- **Kontroll av varje uppladdning** mot IFC-schemat, buildingSMARTs regler och
  projektets IDS-krav; ett projekt kan avvisa filer med fel, och en fil kan
  förhandskontrolleras utan att sparas.
- **Jämförelser**: vad som ändrats sedan en version, jämförelse mellan två
  versioner (också på en sida på servern) och krocktest vars krockar kan bli
  ärenden.
- **Ändringar som förslag**: varje ny version anger sin bas, och ett ändringsset
  i ett BCF-ärende prövas och godkänns av en `manager` till nästa version,
  sammanfogat av ifcmerge med det som kom emellan; en verklig krock visar basens,
  den senaste versionens och förslagets värde.
- **Publicering**: en `manager` publicerar en version vars kontroll inte hittade några
  fel, och servern sparar den som en hel `.ifczip` som alla i projektet kan ladda ned.
- **Versioner i git** (`OPENCDE_GIT_ENABLED`): varje version av en textfil, som en
  IFC-fil i STEP, är en commit i ett repo per projekt. Ett dokument har en historik,
  och två valfria av dess commits kan jämföras. ifcmerge sammanfogar en uppladdning
  på en äldre bas med versionerna sedan dess, och ett förslag blir en gren. Ett
  STEP-id som en version raderat ges aldrig igen.
- **En spegel på en forge**: ett projekts `manager` kan spegla dess repo åt ett håll
  till GitHub eller en annan forge som administratören tillåter, antingen med en
  token som projektet har eller genom serverns GitHub-app.
- **AI genom IfcMCP**: IfcOpenShells IfcMCP-verktyg bakom MCP-ändpunkten läser en
  version och ändrar en arbetskopia. Kopian blir ett förslag som en hel fil, som en
  människa godkänner.

### Också i nivå 3, Experimentell

- **Modellen som graf** (IFC-DB-modulen, påslagen med
  `OPENCDE_IFC_DB_ENABLED`): en uppladdad IFC-modell blir en graf i Neo4j eller
  Memgraph, kopplad till byggdelarna i ärendenas vyer (se
  [IFC-DB](docs/sv/ifc-db.md)).
- **En förlustfri modell**: grafen kommer ur biblioteket IFC-DB och håller allt i
  filen, så att den kan skrivas tillbaka som den kom.
- **Frågor**: namngivna frågor för medlemmar, som grafen svarar på.
- **En byggnad in i en annan modell**: byggnaden ur en modell kommer in i ett annat
  projekts modell som dess nästa version, med en rapport först om vad som följer med
  och ett val för varje objekt som båda har i olika form; en `manager` gör det.
- **Geometrin som glTF**: varje version som binär glTF med delade mesher och en
  nod per byggdel, och en låda per byggdel i grafen för frågor om vad som är nära.
- **En lokal motor**: Dataregium på den egna datorn bakom Dataspatium, med en
  arbetskopia i minnet för stora modeller.

### Geodatamodulen

- **Kartor ur GeoPackage och GeoJSON** (`geo` i `OPENCDE_MODULES`, i nivå 1 och 2,
  med PostGIS i serverns PostgreSQL): varje version av ett GeoPackage- eller
  GeoJSON-dokument läses in i sina lager, och äldre versioner går att läsa kvar.
  Varje lager kan bara läsas, med en token för Documents-omfånget, och ges i två former:
  - som OGC API – Features (Part 1, med filter i Basic CQL2 ur Part 3);
  - som vektorplattor (OGC API – Tiles, MVT i WebMercatorQuad).
- **Med eller utan OpenCDE-servern**: bredvid den är filerna versioner av projektets
  dokument. Utan den tar modulen själv emot filerna, under
  `/geo/1.0/projects/{id}/files`, och sparar dem som projektets dokument.
- **En inspärrad läsare**: varje fil läses i en arbetsprocess som Landlock spärrar in
  till den enda filen, utan nätverk.

<img src="docs/images/upload.png" alt="Uppladdningssidan, där användaren ger filen titel och version" width="340">

## OpenCDE-API:erna och deras klienter

OpenCDE är buildingSMART Internationals familj av öppna webb-API:er för en gemensam
datamiljö, den plats där ett projekt delar sina modeller, dokument och ärenden. En
klient och en server som följer samma specifikationer kan arbeta tillsammans, vem som
än har byggt dem. Dataregium implementerar alla tre:

| API | Vad det är till för | Specifikation |
|---|---|---|
| Foundation API 1.0 | Säger vilka API:er en server erbjuder, hur man loggar in och vem användaren är | [foundation-API](https://github.com/buildingSMART/foundation-API) |
| BCF API 3.0 och 2.1 | Ärenden om en modell, med kommentarer och viewpoints med kamera, komponenter och bilder | [BCF-API](https://github.com/buildingSMART/BCF-API) |
| Documents API 1.0 | Att välja, hämta och ladda upp dokument och deras versioner, via sidor på servern | [documents-API](https://github.com/buildingSMART/documents-API) |

**Dataspatium är en klient, inte den enda.** Varje klient som följer de här
specifikationerna ska kunna ansluta: inget på servern är beroende av Dataspatium, och
tilläggen utanför specifikationerna är valfria, så en klient som inte känner till dem
märker dem inte. En klient behöver tre saker:

- en registrering på servern, gjord av en administratör under *Klienter* eller av klienten
  själv när `OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true`;
- OAuth2 authorization code med PKCE `S256`, som servern kräver av varje klient utom en konfidentiell som en administratör har märkt;
- BCF API 3.0, eller 2.1 för en klient som bara kan den versionen. `GET /foundation/versions` listar båda, och
  [klientguiden](docs/sv/client-guide.md) säger vad som skiljer dem åt.

Så långt är det visat: serverns svar provas mot buildingSMARTs scheman vid varje push,
och Dataspatium och Python-biblioteket i [client/](client/) körs mot servern. Oberoende
klienter som Bonsai och ifc-lite har en färdig checklista som ännu inte är körd. Om du provar en klient, berätta
hur det gick under [Fel och förslag](#fel-och-förslag). När en klient och en specifikation inte
stämmer överens avgör specifikationen. [docs/sv/client-guide.md](docs/sv/client-guide.md) är till för den som bygger
en klient.

## Dataregium och Dataspatium

Dataspatium är appen du arbetar i, och Dataregium är servern där projektets
gemensamma underlag ligger. [Dataspatium](https://github.com/marwiss/Dataspatium)
körs helt i webbläsaren, och de två är utvecklade för att fungera tillsammans.
Samma nivå, inte samma utgåvenummer, betyder att de fungerar ihop: Dataspatium
0.3.0 fungerar med Dataregium 0.3.0 i samma nivå ([snabbstart](docs/sv/quickstart.md)).

Dataspatium lägger till en Dataregium-server som källa: appen upptäcker
API:erna genom `/foundation/versions`, loggar in med OAuth2 authorization
code och PKCE och registrerar sig själv som publik klient när dynamisk
registrering är påslagen, listar projektets modeller och dokument, läser och
skriver BCF-ärenden med kommentarer och viewpoints tagna ur sin 3D-vy och laddar
upp datamängder, filer och arbetsytepaket genom Documents API. I nivå 2 och 3
publicerar appen versioner med basversion och förhandskontroll, skickar
ändringsset som servern prövar, låter den projektansvarige godkänna dem och
avgöra krockar och jämför versioner i 3D, och i nivå 3 ställer den namngivna
frågor till grafen; en administratör kan också fråga grafen med Cypher genom
serverns läsande ändpunkt medan serverns egna data ligger i grafen. Appen
skickar `X-Request-ID` på varje anrop, så att begärandeloggen här och loggen i
appen visar samma samtal, läser serverns kapabilitetsdokument för att se vilka
tillägg som är påslagna och reagerar på de felkoder servern lägger i sina
felkroppar.

Så här hänger de ihop:

```mermaid
flowchart LR
    subgraph app ["Dataspatium, i webbläsaren"]
        source["Källa och inloggning"]
        issues["Ärenden i 3D-vyn"]
        files["Modeller och dokument"]
        queries["Frågor mot IFC-grafen"]
        log["Loggen i appen"]
        admin["Kortet Administration"]
    end
    subgraph server ["Dataregium, servern"]
        foundation["Foundation API, OAuth2"]
        bcf["BCF API"]
        documents["Documents API"]
        ifcgraph[("IFC-graf")]
        requests["Begärandelogg"]
        adminapi["Administrations-API"]
    end
    source <--> foundation
    issues <--> bcf
    files <--> documents
    queries --> ifcgraph
    log <-- "X-Request-ID" --> requests
    admin --> adminapi
```

Bortsett från de markerade tilläggen går allt Dataspatium gör mot servern
genom de tre OpenCDE-API:erna, så appen använder inget som en annan klient
inte kan använda, se [OpenCDE-API:erna och deras klienter](#opencde-apierna-och-deras-klienter). De två produkterna
installeras var för sig: det här repot buntar inte Dataspatium (licenserna
skiljer sig, AGPL här och PolyForm Strict där), och Dataspatiums README
beskriver hur appen hämtas och används.

### En serie, i beta från 0.1.0

Dataregium ges ut i en enda serie från grenen `main`, i beta från 0.1.0, och
samma dag som Dataspatium. De tre nivåerna är samma utgåva och samma image, och
`OPENCDE_TIER` väljer nivån. Det här har 0.3.0 i varje nivå:

| Nivå | Vad 0.3.0 har |
|---|---|
| 1, Dokument (`documents`) | En dokumentserver: Foundation API och Documents API, webbadministrationen, projektadministrationen för den projektansvarige, begärandeloggen och recepten för molnet och nginx |
| 2, BIM och GIS (`bim-gis`), standard | Också BCF API 3.0 och 2.1 på samma data, MCP-ändpunkten och, med `OPENCDE_BIM_ENABLED`, kontrollen av varje uppladdning, jämförelserna, krocktestet och rummen, versioner med ändringsförslag som prövas, godkänns och sammanfogas, och publiceringen av en version; med `OPENCDE_GIT_ENABLED` versioner i git per projekt, sammanfogade av ifcmerge, eller av IFC Three-Way Merge med `OPENCDE_MERGE_ENGINE=ifc3way`, och speglade åt ett håll till en forge; IfcOpenShells IfcMCP-verktyg bakom MCP-ändpunkten; och IFC-arbetarna inspärrade med Landlock där Linux har det |
| 3, Experimentell (`experimental`) | Också IFC-DB-modulen, som gör en förlustfri graf i Neo4j eller Memgraph av varje uppladdad IFC-fil, de namngivna frågorna, en byggnad ur en modell in i en annan, geometrin som glTF och den lokala motorn med en arbetskopia i minnet |

Bredvid nivåerna ger geodatamodulen GeoPackage- och GeoJSON-filer som OGC API –
Features och Tiles, i nivå 1 och 2, med eller utan OpenCDE-servern.

Serierna 1, 2 och 3 är indragna: utgåvorna 1.0.0, 2.0.0 och 3.0.0, deras
taggar och images och grenarna `release-1`, `release-2` och `release-3` är
borttagna, och guiderna pekar på den senaste utgåvan.

## Lär dig mer

- [docs/sv/quickstart.md](docs/sv/quickstart.md): Dataregium och Dataspatium tillsammans på
  tjugo minuter, från tom dator till ett ärende skapat i 3D-vyn.
- [docs/sv/client-guide.md](docs/sv/client-guide.md) och [docs/examples/](docs/examples/):
  hur man bygger en klient, kapabilitetsdokumentet, felkoderna, tilläggen för
  modellerna och körbara exempel med Python-biblioteket i [client/](client/).
- [docs/sv/architecture.md](docs/sv/architecture.md): hur delarna hänger ihop, vad som händer med ett anrop och var allt finns i koden.
- [docs/sv/glossary.md](docs/sv/glossary.md): orden som dokumentationen använder.
- [docs/sv/flows/](docs/sv/flows/): sekvensdiagram för OAuth2-, Documents API- och BCF-viewpoint-flödena.
- [docs/sv/graph-schema.md](docs/sv/graph-schema.md): grafmodellen.
- [docs/sv/ifc-db.md](docs/sv/ifc-db.md): IFC-DB-modulen, kontrollerna, versionerna, ändringsseten, geometrin och exempel på Cypher-frågor.
- [docs/sv/mcp.md](docs/sv/mcp.md): MCP-ändpunkten, genom vilken AI-program läser projektens modeller: att slå på den, dess token, protokollet, verktygen, AI-policyn och gränserna.
- Arkitekturbeslut som ligger fast: serverns egna data i PostgreSQL och modellerna
  i en grafdatabas, opaka token i stället för JWT, portabel Cypher för Neo4j och
  Memgraph, webbgränssnitt utan ramverk, säkerhetskopia på applikationsnivå, BCF
  API 2.1 bredvid 3.0, en förlustfri IFC-graf som läser och skriver STEP själv och
  valideras när den skrivs, buildingSMARTs regler i en egen miljö, IFC-DB som
  bibliotek, kontroll mot projektets IDS, namngivna frågor för medlemmar, krocktest
  på servern med IfcClash, versioner som noder med ändringar och en bas, en lokal
  motor som bara svarar på den egna datorn och en arbetskopia i minnet bredvid
  arkivet.
- [spec/SOURCES.md](spec/SOURCES.md): de exakta specifikationsversioner
  som servern testas mot.

Dokumentationen finns på den här README-filens sju språk, varje språk under
`docs/<språk>/`; engelskan under `docs/en/` är källan. CONTRIBUTING är på engelska.

### Vidare läsning

- [BCF API](https://github.com/buildingSMART/BCF-API), [Foundation API](https://github.com/buildingSMART/foundation-API) och [Documents API](https://github.com/buildingSMART/documents-API):
  specifikationerna som servern följer.
- [IFC](https://github.com/buildingSMART/IFC4.x-development): filformatet för byggnadsmodeller, och [IDS](https://github.com/buildingSMART/IDS): kravspecifikationer som modeller kontrolleras mot.
- [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700): dagens bästa praxis för säkerhet i OAuth 2.0, och
  [OAuth 2.1](https://datatracker.ietf.org/doc/draft-ietf-oauth-v2-1/), utkastet som samlar den.
- [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636) (PKCE), [RFC 8252](https://www.rfc-editor.org/rfc/rfc8252) (appar i datorn eller telefonen) och
  [RFC 7591](https://www.rfc-editor.org/rfc/rfc7591) (registrering av klienter).
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/): checklistan för säkerhetsarbetet.

## Begränsningar i korthet

- BIM-funktionerna på filerna körs i nivå 2 med `OPENCDE_BIM_ENABLED=true`, och
  det som bara grafen svarar på kräver IFC-DB-modulen, som är avstängd tills
  `OPENCDE_IFC_DB_ENABLED=true` och hör till nivå 3
  (`OPENCDE_TIER=experimental`). buildingSMARTs regler körs bara med imagen
  `-gherkin`; utan den kontrolleras schemat och IDS.
- Servern implementerar BCF API 3.0 och 2.1, inte 1.0, vars resurser ser annorlunda ut.
- Export av ett projekt som BCFzip överlåts åt klienterna; servern lagrar
  ärenden, kommentarer och viewpoints så som API:t definierar dem.
- Gemenskapsutgåvorna av Neo4j och Memgraph saknar läsbegränsade
  databasanvändare, så en exponerad Bolt-port ger full åtkomst åt den som
  har lösenordet. Porten förblir stängd om inte administratören avsiktligt
  publicerar den; administrations-API:ts läsande graffråga
  (`OPENCDE_GRAPH_QUERY_ENABLED`) ger Cypher utan porten och förblir avstängd
  när PostgreSQL håller serverns egna data.
- IFC-DB-importen, kontrollerna och prövningen av ändringsset körs i separata
  processer med minnes- och tidsgränser (`OPENCDE_IFC_DB_*`); mycket stora
  modeller avvisas i stället för att lämnas halvimporterade, eller hanteras av
  den lokala motorn.
- Webbsidorna är till för inloggning, administration, uppladdning och val av
  dokument och för en versions kontroll och jämförelse; slutanvändare arbetar i
  en klient som Dataspatium eller Bonsai.
- Sidorna finns på den här README-filens sju språk (byt längst ned på varje
  sida); kommandoraden och API:ernas felmeddelanden är på engelska.
- Geodatamodulen läser GeoPackage och GeoJSON och inga andra format, och lagren kan
  bara läsas. Dess filter är Basic CQL2, utan rumsliga funktioner. I produktion
  behöver dess läsare Landlock (Linux 5.13 och senare), om inte
  `OPENCDE_GEO_ALLOW_UNCONFINED=true`.
- Ingen extern granskning ännu. OAuch- och testssl-körningarna är
  operatörens steg före en produktionsdriftsättning.

## Personuppgifter

Den som driver Dataregium åt andra är personuppgiftsansvarig för det här. Servern
lagrar användarkonton (användarnamn, namn, valfri e-post, lösenordshash),
projektmedlemskap, ärenden och kommentarer med författarnas namn, uppladdade
filer med uppladdare, IFC-grafen med filens ägarhistorik, versionerna med
författare och godkännare, ändringsförslagen med vem som föreslog dem och, där en
AI gjorde det, vilken AI-modell och vilket verktygsanrop, och en granskningslogg
över vem som gjorde vad och från vilken adress. Lösenord, token och hemligheter
lagras bara som hashar. Token, sessioner, uppladdningssessioner och oanvända
självregistrerade klienter går ut och städas av servern; granskningsloggen
gallras av operatören. En administratör tar bort ett konto under `/admin/users`,
och dess sessioner och token följer med; namnet står kvar på de ärenden och
versioner personen skrev tills de tas bort. Granskningsloggen exporteras som CSV,
BCF- och dokumentdata genom API:erna och hela databasen med `opencde backup`. Vad
Dataspatium sparar i webbläsaren står i appens egen dokumentation.

## Nästa i serien

0.3.0 är seriens senaste utgåva, i beta, och det den har i dag
står under [Vad du kan göra](#vad-du-kan-göra). De officiella OpenCDE-API:erna
förblir som buildingSMART definierar dem; det serien lägger till är tillägg till
dem, under egna namn och med en egen OpenAPI. Det här avsnittet säger vad som är
beslutat, för den, människa eller AI-agent, som för en del av det vidare.
Arbetssätten står i [CONTRIBUTING.md](CONTRIBUTING.md) och IFC-grafen i
[docs/sv/ifc-db.md](docs/sv/ifc-db.md).

### Beslutat

- **Redigering av modeller i Native IFC** i nivå 3. Create är uppladdningen, Read de
  namngivna frågorna, Update och Delete ett ändringsset (sätta, lägga till, ta
  bort och kopiera instanser) som prövas och godkänns, och Export att skriva STEP
  tillbaka. Datan håller sig till IFC, ifc-gherkin-rules och projektets IDS, vid
  import och efter varje ändring.
- **Versioner i git i nivå 2.** Varje version av en textfil, som en IFC-fil i STEP,
  blir en commit i ett git-repo per projekt på servern, och Bruno Postles
  [ifcmerge](https://github.com/brunopostle/ifcmerge) gör all sammanfogning: en
  uppladdning mot en äldre bas sammanfogas, och ett förslag blir en gren. Repot kan
  speglas åt ett håll till GitHub och andra forgar som serverns administratör
  namngett, och ett raderat STEP-id kommer aldrig tillbaka.
- **AI i nivå 2 genom IfcMCP** bakom MCP-ändpunkten: läsande verktyg på en version och
  en begränsad redigering på en arbetskopia som blir ett förslag som hel fil, som en
  människa godkänner; bilderna ritar Dataspatium.
- **BIM-snippets som en fungerande demonstration.** En föreslagen ändring färdas
  som `bim_snippet` i ett BCF 3.0-ärende, med ett publicerat schema bakom dess
  `reference_schema`, så att ändringen, diskussionen och beslutet finns på ett
  ställe. buildingSMARTs outgivna utvecklingsgrenar har strukit dem; Dataregium
  bygger dem för att visa hur de skulle kunna fungera. En snippet pekar ut det den
  ändrar med GlobalId och en sökväg av IFC:s attributnamn därifrån, med STEP-id bara
  där inget GlobalId når; GlobalId och sökväg nådde 98 till 100 procent av
  instanserna i 28 provfiler.
- **Vem som får ändra vad.** `editor` föreslår, `manager` godkänner, och en AI
  föreslår bara; varje ändring bär vem som föreslog den, och vilken AI-modell och
  vilket verktygsanrop, där en AI gjorde det. Ett team i projektet, vars IDS-dokument
  pekar ut dess del av modellen som ISO 19650:s ansvariga team gör, låter sin
  ansvarige godkänna ändringarna av den delen; en ändring över flera teams delar går
  till en `manager`.
- **Krocktest på båda ställena**: på servern med IfcOpenShells IfcClash och i
  Dataspatium med dess egen kärna i JavaScript.
- **Härnäst**: buildingSMARTs fynd kopplade till byggdelar, och proprietära format
  genom källprogrammens IFC-export.

## Fel och förslag

Rapportera fel och önskemål som *Issues* här på GitHub. Ange vilken
serverversion du kör (`version` i `/.well-known/dataregium` eller `/healthz`),
vilken klient du använde och `X-Request-ID` för ett misslyckat anrop;
begärandeloggen och klientens logg delar det. Bifoga inga personuppgifter och
inga hemligheter. Hur ändringar tas emot står i
[CONTRIBUTING.md](CONTRIBUTING.md). För en säkerhetssårbarhet, följ
[SECURITY.md](SECURITY.md) i stället för att öppna ett ärende.

## Utveckling

```sh
uv run pytest                    # enhets-, konformans- och säkerhetstester
uv run pytest -m integration     # startar Neo4j/Memgraph med testcontainers (kräver Docker)
uv run pytest -m e2e             # klientbiblioteket mot en körande server (kräver Docker)
uv run pytest -m ui              # Playwright + axe-core (uv sync --group ui; playwright install chromium)
uv run ruff format . && uv run ruff check .
uv run ty check opencde client/opencde_client
```

Kod och kommentarer är på engelska, och stilen följer IfcOpenShells
konventioner (ruff, 120 kolumner), så att det förblir möjligt att bidra med
servern till IfcOpenShell.
README finns på engelska, svenska, danska, norska (bokmål och nynorsk),
finska och isländska (`docs/<språk>/README.md`, samma upplägg som
Dataspatium); dokumentationen och webbgränssnittet finns på samma språk,
med engelska alltid som ett val, och gemensamma termer följer Dataspatiums
ordlista. Varje push kör lint, typkontroll, testsviterna på tre
Python-versioner, webbläsartester med axe-core och statiska
säkerhetskontroller; nattliga jobb kör OWASP ZAP, Schemathesis och Trivy. Se
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licens

Servern är licensierad under GNU Affero General Public License v3.0 eller
senare ([LICENSE](LICENSE)): den är servermjukvara, och AGPL:s
nätverksklausul håller förbättringar av driftsatta instanser öppna.
Klientbiblioteket i [client/](client/) är LGPL-3.0-or-later.
Specifikationsfilerna under [spec/](spec/) är © buildingSMART
International och vidaredistribueras oförändrade för testning. Se
[SECURITY.md](SECURITY.md) för hur en sårbarhet rapporteras och vad
projektet gör för att förbli säkert.
