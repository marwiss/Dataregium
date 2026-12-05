[Svenska](../../README.md) · [Dansk](../da/README.md) · **Norsk bokmål** · [Norsk nynorsk](../nn/README.md) · [Suomi](../fi/README.md) · [Íslenska](../is/README.md) · [English](../en/README.md)

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-server

Dataregium er serveren der et byggeprosjekt samler modellene, dokumentene og
sakene sine, slik at alle arbeider mot det samme grunnlaget og ser den samme
historikken. Du arbeider i en app, for eksempel
[Dataspatium](https://github.com/marwiss/Dataspatium) i nettleseren; serveren har
selv sider for innlogging, opplasting og administrasjon. Den følger buildingSMARTs
åpne **OpenCDE-API-er**, så enhver klient som følger dem, kan koble seg til.
Sikkerheten kommer først.

![Administrasjonens oversikt: brukere, prosjekter, klienter, saker og dokumenter, databasenes tilstand og de siste hendelsene](../images/admin-overview.png)

## Bruke en server

Du trenger ikke installere noe: be den som drifter serveren om adressen og en
konto, og logg inn fra Dataspatium eller en annen OpenCDE-app. Hvordan du arbeider
i appen, står i appen selv. Serveren bestemmer hvem som får logge inn, og hva hver
enkelt får gjøre i hvert prosjekt.

## Prøv på datamaskinen din

Det tar omtrent tjue minutter og krever Docker Desktop eller Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # skriver .env med nye passord; eller kopier .env.example
docker compose up -d --build  # eller: podman compose up -d --build
docker compose exec api opencde seed
```

Serveren svarer på <http://127.0.0.1:8000>. `seed` lager demobrukere og skriver ut
passordene deres én gang; logg inn på `/signin` som `admin` og åpne `/admin`.
`/docs` viser hvert kall og lar deg prøve dem. Med Dataspatium følger du
[hurtigstarten](quickstart.md).

## Driftsette

Skal andre bruke serveren, trenger den en adresse med https og en datamaskin som
alltid er på. `uv run opencde init --public-url https://cde.example.org` skriver en
produksjons-`.env` med nye hemmeligheter, og `opencde doctor` kontrollerer den.
Produksjon nekter å starte uten https og databasepassord, og ingenting er åpent før
det er konfigurert. Veiledningene i [deploy/](deploy/) dekker egen server med
Caddy, bak nginx, tunnel, Coolify og lignende, AWS, Azure og Google Cloud, og
sikkerhetskopiering. Imaget er `ghcr.io/marwiss/opencdeserver` (amd64 og arm64,
skannet og med SBOM), og hver innstilling forklares i
[.env.example](../../.env.example).

## Nivåer

En server tilbyr ett av tre nivåer, som `OPENCDE_TIER` velger; hvert nivå har alt
nivået før det har.

| Nivå | Hva det har |
|---|---|
| 1, Dokumenter (`documents`) | Foundation API og Documents API, informasjonscontainerne, nettadministrasjonen og prosjektadministrasjonen for den prosjektansvarlige |
| 2, BIM og GIS (`bim-gis`), standard | Også BCF API 3.0 og 2.1, kontrollplaner, MCP-endepunktet for KI, og med `OPENCDE_BIM_ENABLED` kontroll av hver IFC-opplasting, sammenligninger, kollisjonstest, endringssett som prøves og godkjennes, og versjoner i git per prosjekt |
| 3, Eksperimentell (`experimental`) | Også IFC-DB-modulen, som gjør hver IFC-modell til en tapsfri graf i Neo4j eller Memgraph, med spørringer, sammenslåing av bygninger og geometri som glTF |

Geodatamodulen (`geo` i `OPENCDE_MODULES`) leverer GeoPackage- og GeoJSON-filer
som OGC API – Features og Tiles, på nivå 1 og 2. Nivå 1 og 2 holder alt i
PostgreSQL.

## Bygningsmodeller og BIM

En bygningsmodell lastes opp som IFC. På nivå 2 kontrolleres hver opplasting mot
IFC-skjemaet, buildingSMARTs regler og prosjektets IDS-krav, og serveren
sammenligner versjoner, kjører kollisjonstest og viser rommene. Endringer kommer som
endringssett, fra et menneske, fra Dataspatium eller fra en KI gjennom MCP, og
prøves, godkjennes av en prosjektansvarlig og flettes med det som har kommet i
mellomtiden; hver versjon av en IFC-fil er en commit i prosjektets git-repo. Saker om
modellen går gjennom BCF, med visninger som peker ut bygningsdelene. På nivå 3 blir
modellen en tapsfri graf for spørringer og geometri.

![En bygningsmodell i IFC i 3D i Dataspatium: et hus med tretten bygningsdeler](../images/byggnadsmodell.png)

## Digitale planer

En digital detaljplan etter Lantmäteriets nasjonale spesifikasjon Detaljplan 4.1
leses inn som to kartlag, planen og bestemmelsene, og prøves mot spesifikasjonens
krav, både attributtene og geometriene; en feil som ville stoppe leveransen til den
nasjonale geodataplattformen, underkjenner kravet, og bestemmelsenes formulering
prøves mot Boverkets katalog over planbestemmelser der installasjonen har hentet
den. En digital oversiktsplan (översiktsplan) lagres som et dokument og åpnes i
Dataspatium. Lag i GeoPackage og GeoJSON blir OGC API – Features og vektorfliser, og
et prosjekts kartlag kan samles i en informasjonsmodell.

![En digital detaljplan som plankart i Dataspatium, med arealformålene B, GATA og NATUR](../images/detaljplan.png)

![En digital oversiktsplan i Dataspatium, med areal- og vannbruk, utviklingsretning og klimarelaterte risikoer](../images/oversiktsplan.png)

## Informasjonscontainere

Hvert dokument er også en informasjonscontainer i ISO 19650s forstand: en
informasjonsidentitet etter prosjektets mal, revisjoner som går fra `wip` til
`shared` og `published`, og en journal over hvem som gjorde hva. Et teams pågående
arbeid ses bare av teamet. Containere danner informasjonsmodeller, bærer
informasjonskrav fra prosjektet, organisasjonen og forvaltningsobjektet, og kan
søkes i og låses mens noen redigerer. Når prosjektet er ferdig, avsluttes det og
overleveres til forvaltningen. Ingenting i serveren kalles i samsvar med ISO 19650
før sjekklisten er bygget og prøvd.

## OpenCDE-API-ene

| API | Hva det er til |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Hvilke API-er serveren har, innlogging med OAuth2 og PKCE, og hvem brukeren er |
| [BCF API 3.0 og 2.1](https://github.com/buildingSMART/BCF-API) | Saker om en modell, med kommentarer og visninger |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Å velge, hente og laste opp dokumenter og versjonene deres |

Serverens svar prøves mot buildingSMARTs skjemaer ved hver push. Det Dataregium
legger til, er utvidelser under egne navn, som en klient som ikke kjenner dem,
ikke merker; kapabilitetsdokumentet `/.well-known/dataregium` sier hvilke som er
slått på. Når en klient og spesifikasjonen er uenige, vinner spesifikasjonen.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium
serveren. En app og en server på samme nivå fungerer sammen, og de to slippes
samme dag. Alt Dataspatium gjør, går gjennom OpenCDE-API-ene og de merkede
utvidelsene, så det finnes ingenting en annen klient ikke også kan bruke. De
installeres hver for seg, med ulike lisenser.

## Sikkerhet og personopplysninger

Passord, tokener og hemmeligheter lagres bare som hasher, og tokener og økter går
ut og ryddes av serveren. Serveren lagrer kontoer, prosjektmedlemskap, saker, filer
og versjoner med hvem som laget dem, og en revisjonslogg; den som drifter serveren
for andre, er behandlingsansvarlig. En administrator sletter en konto under
`/admin/users`. Sårbarheter rapporteres etter [SECURITY.md](../../SECURITY.md).

## Begrensninger

- Det er en beta: ingenting er gjennomgått eksternt ennå.
- BCF API 1.0 og eksport av BCFzip finnes ikke på serveren.
- IFC-DB-modulen, og det bare grafen svarer på, hører til nivå 3.
- Geodatamodulen leser bare GeoPackage og GeoJSON, og lagene kan bare leses.
- Sidene finnes på README-ens sju språk; kommandolinjen og API-enes feilmeldinger er på engelsk.

## Dokumentasjon

- [Hurtigstart med Dataspatium](quickstart.md) og [driftsetting](deploy/).
- [Klientguiden](client-guide.md), for den som bygger en klient, med
  [kjørbare eksempler](../examples/) og Python-biblioteket i [client/](../../client/).
- [Arkitekturen](architecture.md), [ordlisten](glossary.md),
  [IFC-DB](ifc-db.md) og [MCP-endepunktet](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) og spesifikasjonsversjonene serveren prøves
  mot, i [spec/SOURCES.md](../../spec/SOURCES.md).

## Bidrag og lisens

Rapporter feil og ønsker som *Issues* på GitHub, med serverens versjon
(`/healthz`), klienten og `X-Request-ID` for kallet som feilet. Legg ikke ved
personopplysninger eller hemmeligheter. Se [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Koden følger IfcOpenShells konvensjoner. Serveren er lisensiert under GNU Affero
General Public License v3.0 eller senere ([LICENSE](../../LICENSE)), og
klientbiblioteket i [client/](../../client/) under LGPL-3.0-or-later.
Spesifikasjonsfilene under [spec/](../../spec/) er © buildingSMART International.
