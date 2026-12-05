[Svenska](../../README.md) · **Dansk** · [Norsk bokmål](../nb/README.md) · [Norsk nynorsk](../nn/README.md) · [Suomi](../fi/README.md) · [Íslenska](../is/README.md) · [English](../en/README.md)

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-server

Dataregium er serveren, hvor et byggeprojekt samler sine modeller, dokumenter og
sager, så alle arbejder ud fra det samme grundlag og ser den samme historik. Du
arbejder i en app, for eksempel [Dataspatium](https://github.com/marwiss/Dataspatium)
i browseren; serveren har selv sider til login, upload og administration. Den
følger buildingSMARTs åbne **OpenCDE-API'er**, så enhver klient, der følger dem,
kan forbinde sig. Sikkerheden kommer først.

![Administrationens oversigt: brugere, projekter, klienter, sager og dokumenter, databasernes tilstand og de seneste hændelser](../images/admin-overview.png)

## Brug af en server

Du skal ikke installere noget: bed den, der driver serveren, om adressen og en
konto, og log ind fra Dataspatium eller en anden OpenCDE-app. Hvordan du arbejder
i appen, står i appen selv. Serveren bestemmer, hvem der må logge ind, og hvad
hver enkelt må gøre i hvert projekt.

## Prøv på din computer

Det tager omkring tyve minutter og kræver Docker Desktop eller Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # skriver .env med nye adgangskoder; eller kopier .env.example
docker compose up -d --build  # eller: podman compose up -d --build
docker compose exec api opencde seed
```

Serveren svarer på <http://127.0.0.1:8000>. `seed` opretter demobrugere og
udskriver deres adgangskoder én gang; log ind på `/signin` som `admin` og åbn
`/admin`. `/docs` viser hvert kald og lader dig prøve dem. Med Dataspatium følger
du [kom-godt-i-gang-guiden](quickstart.md).

## Idriftsættelse

Skal andre bruge serveren, skal den have en adresse med https og en computer, der
altid er tændt. `uv run opencde init --public-url https://cde.example.org` skriver
en produktions-`.env` med nye hemmeligheder, og `opencde doctor` kontrollerer den.
Produktion nægter at starte uden https og databaseadgangskoder, og intet er åbent,
før det er konfigureret. Vejledningerne i [deploy/](deploy/) dækker egen server
med Caddy, bag nginx, tunnel, Coolify og lignende, AWS, Azure og Google Cloud samt
sikkerhedskopiering. Imaget er `ghcr.io/marwiss/opencdeserver` (amd64 og arm64,
scannet og med SBOM), og hver indstilling forklares i
[.env.example](../../.env.example).

## Niveauer

En server tilbyder et af tre niveauer, som `OPENCDE_TIER` vælger; hvert niveau har
alt, hvad niveauet før det har.

| Niveau | Hvad det har |
|---|---|
| 1, Dokumenter (`documents`) | Foundation API og Documents API, informationscontainerne, webadministrationen og projektadministrationen for den projektansvarlige |
| 2, BIM og GIS (`bim-gis`), standard | Også BCF API 3.0 og 2.1, kontrolplaner, MCP-endpointet til AI, og med `OPENCDE_BIM_ENABLED` kontrol af hver IFC-upload, sammenligninger, kollisionstest, ændringssæt, der prøves og godkendes, og versioner i git pr. projekt |
| 3, Eksperimentel (`experimental`) | Også IFC-DB-modulet, som gør hver IFC-model til en tabsfri graf i Neo4j eller Memgraph, med forespørgsler, sammenfletning af bygninger og geometri som glTF |

Geodatamodulet (`geo` i `OPENCDE_MODULES`) leverer GeoPackage- og GeoJSON-filer
som OGC API – Features og Tiles, på niveau 1 og 2. Niveau 1 og 2 holder alt i
PostgreSQL.

## Bygningsmodeller og BIM

En bygningsmodel uploades som IFC. På niveau 2 kontrolleres hver upload mod
IFC-skemaet, buildingSMARTs regler og projektets IDS-krav, og serveren sammenligner
versioner, laver kollisionstest og viser rummene. Ændringer kommer som ændringssæt,
fra et menneske, fra Dataspatium eller fra en AI gennem MCP, og prøves, godkendes af
en projektansvarlig og flettes med det, der er kommet imellem; hver version af en
IFC-fil er et commit i projektets git-repo. Sager om modellen går gennem BCF, med
visninger, der udpeger bygningsdelene. På niveau 3 bliver modellen en tabsfri graf
til forespørgsler og geometri.

![En bygningsmodel i IFC i 3D i Dataspatium: et hus med tretten bygningsdele](../images/byggnadsmodell.png)

## Digitale planer

En digital detaljplan efter Lantmäteriets nationale specifikation Detaljplan 4.1
indlæses som to kortlag, planen og bestemmelserne, og prøves mod specifikationens
krav, både attributterne og geometrierne; en fejl, der ville stoppe leverancen til
den nationale geodataplatform, afviser kravet, og bestemmelsernes formulering
prøves mod Boverkets katalog over planbestemmelser, hvor installationen har hentet
det. En digital kommuneplan (översiktsplan) gemmes som et dokument og åbnes i
Dataspatium. Lag i GeoPackage og GeoJSON bliver til OGC API – Features og
vektorfliser, og et projekts kortlag kan samles i en informationsmodel.

![En digital detaljplan som plankort i Dataspatium, med anvendelsesbestemmelserne B, GATA og NATUR](../images/detaljplan.png)

![En digital oversigtsplan i Dataspatium, med arealanvendelse, udviklingsretning og klimarelaterede risici](../images/oversiktsplan.png)

## Informationscontainere

Hvert dokument er også en informationscontainer i ISO 19650's forstand: en
informationsidentitet efter projektets skabelon, revisioner, der går fra `wip` til
`shared` og `published`, og en journal over, hvem der gjorde hvad. Et teams
igangværende arbejde ses kun af teamet. Containere danner informationsmodeller,
bærer informationskrav fra projektet, organisationen og aktivet og kan søges i og
låses, mens nogen redigerer. Når projektet er færdigt, afsluttes det og
overdrages til driften. Intet i serveren kaldes i overensstemmelse med ISO 19650,
før dens tjekliste er bygget og afprøvet.

## OpenCDE-API'erne

| API | Hvad det bruges til |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Hvilke API'er serveren har, login med OAuth2 og PKCE, og hvem brugeren er |
| [BCF API 3.0 og 2.1](https://github.com/buildingSMART/BCF-API) | Sager om en model, med kommentarer og visninger |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | At vælge, hente og uploade dokumenter og deres versioner |

Serverens svar afprøves mod buildingSMARTs skemaer ved hvert push. Det, Dataregium
tilføjer, er udvidelser under egne navne, som en klient, der ikke kender dem, ikke
mærker; kapabilitetsdokumentet `/.well-known/dataregium` siger, hvilke der er slået
til. Når en klient og specifikationen er uenige, vinder specifikationen.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium
serveren. En app og en server på samme niveau fungerer sammen, og de to udgives
samme dag. Alt, hvad Dataspatium gør, går gennem OpenCDE-API'erne og de markerede
udvidelser, så der er intet, en anden klient ikke også kan bruge. De installeres
hver for sig, med forskellige licenser.

## Sikkerhed og personoplysninger

Adgangskoder, tokens og hemmeligheder gemmes kun som hashes, og tokens og
sessioner udløber og ryddes op af serveren. Serveren gemmer konti,
projektmedlemskaber, sager, filer og versioner med, hvem der lavede dem, og en
revisionslog; den, der driver serveren for andre, er dataansvarlig. En
administrator sletter en konto under `/admin/users`. Sårbarheder rapporteres efter
[SECURITY.md](../../SECURITY.md).

## Begrænsninger

- Det er en beta: intet er gennemgået eksternt endnu.
- BCF API 1.0 og eksport af BCFzip findes ikke på serveren.
- IFC-DB-modulet, og det, som kun grafen svarer på, hører til niveau 3.
- Geodatamodulet læser kun GeoPackage og GeoJSON, og lagene kan kun læses.
- Siderne findes på README's syv sprog; kommandolinjen og API'ernes fejlmeddelelser er på engelsk.

## Dokumentation

- [Kom godt i gang med Dataspatium](quickstart.md) og [idriftsættelse](deploy/).
- [Klientguiden](client-guide.md), for den, der bygger en klient, med
  [kørbare eksempler](../examples/) og Python-biblioteket i [client/](../../client/).
- [Arkitekturen](architecture.md), [ordlisten](glossary.md),
  [IFC-DB](ifc-db.md) og [MCP-endpointet](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) og de specifikationsversioner, serveren
  afprøves mod, i [spec/SOURCES.md](../../spec/SOURCES.md).

## Bidrag og licens

Rapportér fejl og ønsker som *Issues* på GitHub, med serverens version
(`/healthz`), klienten og `X-Request-ID` for kaldet, der fejlede. Vedhæft ingen
personoplysninger eller hemmeligheder. Se [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Koden følger IfcOpenShells konventioner. Serveren er licenseret under GNU Affero
General Public License v3.0 eller senere ([LICENSE](../../LICENSE)), og
klientbiblioteket i [client/](../../client/) under LGPL-3.0-or-later.
Specifikationsfilerne under [spec/](../../spec/) er © buildingSMART International.
