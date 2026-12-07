**Svenska** · [Dansk](docs/da/README.md) · [Norsk bokmål](docs/nb/README.md) · [Norsk nynorsk](docs/nn/README.md) · [Suomi](docs/fi/README.md) · [Íslenska](docs/is/README.md) · [English](docs/en/README.md)

<img src="opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-server

Dataregium är servern där ett byggprojekt samlar sina modeller, dokument och
ärenden, så att alla arbetar mot samma underlag och ser samma historik. Du
arbetar i en app, till exempel [Dataspatium](https://github.com/marwiss/Dataspatium)
i webbläsaren; servern har själv sidor för inloggning, uppladdning och
administration. Den följer buildingSMARTs öppna **OpenCDE-API:er**, så varje
klient som följer dem kan ansluta. Säkerheten går först.

![Administrationens översikt: användare, projekt, klienter, ärenden och dokument, databasens status och de senaste händelserna](docs/images/admin-overview.png)

## Använda en server

Du behöver inget installera: be den som driver servern om adressen och ett
konto, och logga in från Dataspatium eller en annan OpenCDE-app. Hur du arbetar i
appen står i appen själv. Servern bestämmer vem som får logga in och vad var och
en får göra i varje projekt.

## Prova på din dator

Det tar ungefär tjugo minuter och kräver Docker Desktop eller Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # skriver .env med nya lösenord; eller kopiera .env.example
docker compose up -d --build  # eller: podman compose up -d --build
docker compose exec api opencde seed
```

Servern svarar på <http://127.0.0.1:8000>. `seed` skapar demoanvändare och
skriver ut deras lösenord en gång; logga in på `/signin` som `admin` och öppna
`/admin`. `/docs` visar varje anrop och låter dig prova dem. Med Dataspatium
följer du [snabbstarten](docs/sv/quickstart.md).

## Driftsätta

Ska andra använda servern behöver den en adress med https och en dator som alltid
är på. `uv run opencde init --public-url https://cde.example.org` skriver en
produktions-`.env` med nya hemligheter, och `opencde doctor` kontrollerar den.
Produktion vägrar starta utan https och databaslösenord, och inget är öppet förrän
det konfigurerats. Guiderna i [docs/sv/deploy/](docs/sv/deploy/) täcker egen server med
Caddy, bakom nginx, tunnel, Coolify och liknande, AWS, Azure och Google Cloud,
samt säkerhetskopiering. Imagen är `ghcr.io/marwiss/opencdeserver` (amd64 och
arm64, skannad och med SBOM), och varje inställning förklaras i
[.env.example](.env.example).

## Nivåer

En server erbjuder en av tre nivåer, som `OPENCDE_TIER` väljer; varje nivå har
allt som nivån före den har.

| Nivå | Vad den har |
|---|---|
| 1, Dokument (`documents`) | Foundation API och Documents API, informationscontainrarna, webbadministrationen och projektadministrationen för den projektansvarige |
| 2, BIM och GIS (`bim-gis`), standard | Också BCF API 3.0 och 2.1, kontrollplaner, MCP-ändpunkten för AI, och med `OPENCDE_BIM_ENABLED` kontroll av varje IFC-uppladdning, jämförelser, krocktest, ändringsset som prövas och godkänns, och versioner i git per projekt |
| 3, Experimentell (`experimental`) | Också IFC-DB-modulen, som gör varje IFC-modell till en förlustfri graf i Neo4j eller Memgraph, med frågor, sammanfogning av byggnader och geometri som glTF |

Geodatamodulen (`geo` i `OPENCDE_MODULES`) ger GeoPackage- och GeoJSON-filer som
OGC API – Features och Tiles, i nivå 1 och 2. Nivå 1 och 2 håller allt i
PostgreSQL.

## Byggnadsmodeller och BIM

En byggnadsmodell laddas upp som IFC. I nivå 2 kontrolleras varje uppladdning mot
IFC-schemat, buildingSMARTs regler och projektets IDS-krav, och servern jämför
versioner, gör krocktest och visar rummen. Ändringar kommer som ändringsset, från
en människa, från Dataspatium eller från en AI genom MCP, och prövas, godkänns av
en projektansvarig och sammanfogas med det som kommit emellan; varje version av en
IFC-fil är en commit i projektets git-repo. Ärenden om modellen går genom BCF, med
vyer som pekar ut byggdelarna. I nivå 3 blir modellen en förlustfri graf för frågor
och geometri.

![En byggnadsmodell i IFC i 3D i Dataspatium: ett hus med tretton byggdelar](docs/images/byggnadsmodell.png)

## Digitala planer

En digital detaljplan enligt Lantmäteriets nationella specifikation Detaljplan 4.1
läses in som två kartlager, planen och bestämmelserna, och prövas mot
specifikationens krav, både attributen och geometrierna; ett fel som skulle stoppa
leveransen till den nationella geodataplattformen underkänner kravet, och
bestämmelsernas formulering prövas mot Boverkets planbestämmelsekatalog där
installationen har hämtat den. En digital översiktsplan lagras som ett dokument och
öppnas i Dataspatium. Lager i GeoPackage och GeoJSON blir OGC API – Features och
vektorplattor, och ett projekts kartlager kan samlas i en informationsmodell.

![En digital detaljplan som plankarta i Dataspatium, med användningsbestämmelserna B, GATA och NATUR](docs/images/detaljplan.png)

![En digital översiktsplan i Dataspatium, med mark- och vattenanvändning, utvecklingsinriktning och klimatrelaterade risker](docs/images/oversiktsplan.png)

## Informationscontainrar

Varje dokument är också en informationscontainer i ISO 19650:s mening: en
informationsidentitet efter projektets mall, revisioner som går från
`wip` till `shared` och `published`, och en journal över vem som gjorde vad. Ett
teams pågående arbete syns bara för teamet. Containrar bildar
informationsmodeller, bär informationskrav från projektet, organisationen och
förvaltningsobjektet, och kan sökas och låsas medan någon redigerar. När projektet
är klart avslutas det och lämnas över till förvaltningen. Inget i servern kallas
förenligt med ISO 19650 förrän dess checklista är byggd och provad.

## OpenCDE-API:erna

| API | Vad det är till för |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Vilka API:er servern har, inloggningen med OAuth2 och PKCE, och vem användaren är |
| [BCF API 3.0 och 2.1](https://github.com/buildingSMART/BCF-API) | Ärenden om en modell, med kommentarer och vyer |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Att välja, hämta och ladda upp dokument och deras versioner |

Serverns svar provas mot buildingSMARTs scheman vid varje push. Det Dataregium
lägger till är tillägg under egna namn, som en klient som inte känner dem inte
märker; kapabilitetsdokumentet `/.well-known/dataregium` säger vilka som är
påslagna. När en klient och specifikationen är oense vinner specifikationen.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) är appen, Dataregium
servern. En app och en server av samma nivå fungerar ihop, och de två släpps
samma dag. Allt Dataspatium gör går genom OpenCDE-API:erna och de markerade
tilläggen, så det finns inget en annan klient inte också kan använda. De
installeras var för sig, med olika licenser.

## Säkerhet och personuppgifter

Lösenord, token och hemligheter lagras bara som hashar, och token och sessioner
går ut och städas av servern. Det som servern måste kunna läsa igen, en forges
token och en tvåstegsnyckel, krypteras med serverns hemliga nyckel. Varje användare
kan slå på tvåstegsinloggning under `/account`: inloggningen frågar då också efter
en kod från en autentiseringsapp, och tio reservkoder ersätter en förlorad telefon.
En administratör når administrationen först när tvåstegsinloggningen är på. Servern lagrar konton, projektmedlemskap, ärenden,
filer och versioner med vem som gjorde dem, och en granskningslogg; den som driver
servern åt andra är personuppgiftsansvarig. En administratör tar bort ett konto
under `/admin/users`. Sårbarheter rapporteras enligt [SECURITY.md](SECURITY.md).

## Begränsningar

- Det är en beta: inget har granskats externt ännu.
- BCF API 1.0 och export av BCFzip finns inte på servern.
- IFC-DB-modulen, och det som bara grafen svarar på, hör till nivå 3.
- Geodatamodulen läser bara GeoPackage och GeoJSON, och lagren kan bara läsas.
- Webbsidorna finns på README:s sju språk; kommandoraden och API:ernas felmeddelanden är på engelska.

## Dokumentation

- [Snabbstart med Dataspatium](docs/sv/quickstart.md) och [driftsättning](docs/sv/deploy/).
- [Klientguiden](docs/sv/client-guide.md), för den som bygger en klient, med
  [körbara exempel](docs/examples/) och Python-biblioteket i [client/](client/).
- [Arkitekturen](docs/sv/architecture.md), [ordlistan](docs/sv/glossary.md),
  [IFC-DB](docs/sv/ifc-db.md) och [MCP-ändpunkten](docs/sv/mcp.md).
- [CHANGELOG.md](CHANGELOG.md) och de specifikationsversioner servern provas mot i
  [spec/SOURCES.md](spec/SOURCES.md).

## Bidra och licens

Rapportera fel och önskemål som *Issues* på GitHub, med serverns version
(`/healthz`), klienten och `X-Request-ID` för anropet som misslyckades. Bifoga
inga personuppgifter eller hemligheter. Se [CONTRIBUTING.md](CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Koden följer IfcOpenShells konventioner. Servern är licensierad under GNU Affero
General Public License v3.0 eller senare ([LICENSE](LICENSE)), och klientbiblioteket
i [client/](client/) under LGPL-3.0-or-later. Specifikationsfilerna under
[spec/](spec/) är © buildingSMART International.
