[Svenska](../../README.md) · [Dansk](../da/README.md) · [Norsk bokmål](../nb/README.md) · **Norsk nynorsk** · [Suomi](../fi/README.md) · [Íslenska](../is/README.md) · [English](../en/README.md)

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-tenar

Dataregium er tenaren der eit byggjeprosjekt samlar modellane, dokumenta og sakene
sine, slik at alle arbeider mot det same grunnlaget og ser den same historikken. Du
arbeider i ein app, til dømes [Dataspatium](https://github.com/marwiss/Dataspatium)
i nettlesaren; tenaren har sjølv sider for innlogging, opplasting og
administrasjon. Han følgjer buildingSMARTs opne **OpenCDE-API-ar**, så kvar klient
som følgjer dei, kan kople seg til. Tryggleiken kjem først.

![Oversynet i administrasjonen: brukarar, prosjekt, klientar, saker og dokument, tilstanden til databasane og dei siste hendingane](../images/admin-overview.png)

## Bruke ein tenar

Du treng ikkje installere noko: be den som driftar tenaren om adressa og ein konto,
og logg inn frå Dataspatium eller ein annan OpenCDE-app. Korleis du arbeider i
appen, står i appen sjølv. Tenaren avgjer kven som får logge inn, og kva kvar
einskild får gjere i kvart prosjekt.

## Prøv på datamaskina di

Det tek om lag tjue minutt og krev Docker Desktop eller Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # skriv .env med nye passord; eller kopier .env.example
docker compose up -d --build  # eller: podman compose up -d --build
docker compose exec api opencde seed
```

Tenaren svarar på <http://127.0.0.1:8000>. `seed` lagar demobrukarar og skriv ut
passorda deira éin gong; logg inn på `/signin` som `admin` og opne `/admin`.
`/docs` viser kvart kall og lèt deg prøve dei. Med Dataspatium følgjer du
[snøggstarten](quickstart.md).

## Driftsetje

Skal andre bruke tenaren, treng han ei adresse med https og ei datamaskin som
alltid er på. `uv run opencde init --public-url https://cde.example.org` skriv ein
produksjons-`.env` med nye løyndomar, og `opencde doctor` kontrollerer han.
Produksjon nektar å starte utan https og databasepassord, og ingenting er ope før
det er konfigurert. Rettleiingane i [deploy/](deploy/) dekkjer eigen tenar med
Caddy, bak nginx, tunnel, Coolify og liknande, AWS, Azure og Google Cloud, og
tryggingskopiering. Imaget er `ghcr.io/marwiss/opencdeserver` (amd64 og arm64,
skanna og med SBOM), og kvar innstilling er forklart i
[.env.example](../../.env.example).

## Nivå

Ein tenar tilbyr eitt av tre nivå, som `OPENCDE_TIER` vel; kvart nivå har alt
nivået før det har.

| Nivå | Kva det har |
|---|---|
| 1, Dokument (`documents`) | Foundation API og Documents API, informasjonscontainerane, nettadministrasjonen og prosjektadministrasjonen for den prosjektansvarlege |
| 2, BIM og GIS (`bim-gis`), standard | Òg BCF API 3.0 og 2.1, kontrollplanar, MCP-endepunktet for KI, og med `OPENCDE_BIM_ENABLED` kontroll av kvar IFC-opplasting, samanlikningar, kollisjonstest, endringssett som vert prøvde og godkjende, og versjonar i git per prosjekt |
| 3, Eksperimentell (`experimental`) | Òg IFC-DB-modulen, som gjer kvar IFC-modell til ein tapsfri graf i Neo4j eller Memgraph, med spørjingar, samanslåing av bygningar og geometri som glTF |

Geodatamodulen (`geo` i `OPENCDE_MODULES`) leverer GeoPackage- og GeoJSON-filer
som OGC API – Features og Tiles, på nivå 1 og 2. Nivå 1 og 2 held alt i
PostgreSQL.

## Bygningsmodellar og BIM

Ein bygningsmodell vert lasta opp som IFC. På nivå 2 vert kvar opplasting
kontrollert mot IFC-skjemaet, reglane til buildingSMART og IDS-krava til prosjektet,
og tenaren samanliknar versjonar, køyrer kollisjonstest og viser romma. Endringar
kjem som endringssett, frå eit menneske, frå Dataspatium eller frå ein KI gjennom
MCP, og vert prøvde, godkjende av ein prosjektansvarleg og fletta med det som har
kome i mellomtida; kvar versjon av ei IFC-fil er ein commit i git-repoet til
prosjektet. Saker om modellen går gjennom BCF, med visingar som peikar ut
bygningsdelane. På nivå 3 vert modellen ein tapsfri graf for spørjingar og geometri.

![Ein bygningsmodell i IFC i 3D i Dataspatium: eit hus med tretten bygningsdelar](../images/byggnadsmodell.png)

## Digitale planar

Ein digital detaljplan etter den nasjonale spesifikasjonen Detaljplan 4.1 frå
Lantmäteriet vert lesen inn som to kartlag, planen og føresegnene, og prøvd mot
krava i spesifikasjonen, både attributta og geometriane; ein feil som ville stoppe
leveransen til den nasjonale geodataplattforma, underkjenner kravet, og
formuleringa av føresegnene vert prøvd mot katalogen over planføresegner frå
Boverket der installasjonen har henta han. Ein digital oversiktsplan (översiktsplan)
vert lagra som eit dokument og opna i Dataspatium. Lag i GeoPackage og GeoJSON vert
OGC API – Features og vektorfliser, og kartlaga til eit prosjekt kan samlast i ein
informasjonsmodell.

![Ein digital detaljplan som plankart i Dataspatium, med arealføremåla B, GATA og NATUR](../images/detaljplan.png)

![Ein digital oversiktsplan i Dataspatium, med areal- og vassbruk, utviklingsretning og klimarelaterte risikoar](../images/oversiktsplan.png)

## Informasjonscontainerar

Kvart dokument er òg ein informasjonscontainer i ISO 19650 si meining: ein
informasjonsidentitet etter malen til prosjektet, revisjonar som går frå `wip` til
`shared` og `published`, og ein journal over kven som gjorde kva. Det pågåande
arbeidet til eit team vert berre sett av teamet. Containerar dannar
informasjonsmodellar, ber informasjonskrav frå prosjektet, organisasjonen og
forvaltingsobjektet, og kan søkjast i og låsast medan nokon redigerer. Når
prosjektet er ferdig, vert det avslutta og overlevert til forvaltinga. Ingenting i
tenaren vert kalla i samsvar med ISO 19650 før sjekklista er bygd og prøvd.

## OpenCDE-API-a

| API | Kva det er til |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Kva API-ar tenaren har, innlogging med OAuth2 og PKCE, og kven brukaren er |
| [BCF API 3.0 og 2.1](https://github.com/buildingSMART/BCF-API) | Saker om ein modell, med kommentarar og visingar |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Å velje, hente og laste opp dokument og versjonane deira |

Svara frå tenaren vert prøvde mot skjemaa til buildingSMART ved kvar push. Det
Dataregium legg til, er utvidingar under eigne namn, som ein klient som ikkje
kjenner dei, ikkje merkar; kapabilitetsdokumentet `/.well-known/dataregium` seier
kva som er slått på. Når ein klient og spesifikasjonen er usamde, vinn
spesifikasjonen.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium
tenaren. Ein app og ein tenar på same nivå fungerer saman, og dei to vert sleppte
same dag. Alt Dataspatium gjer, går gjennom OpenCDE-API-a og dei merkte
utvidingane, så det finst ingenting ein annan klient ikkje òg kan bruke. Dei vert
installerte kvar for seg, med ulike lisensar.

## Tryggleik og personopplysingar

Passord, token og løyndomar vert berre lagra som hashar, og token og økter går ut
og vert rydda av tenaren. Tenaren lagrar kontoar, prosjektmedlemskap, saker, filer
og versjonar med kven som laga dei, og ein revisjonslogg; den som driftar tenaren
for andre, er behandlingsansvarleg. Ein administrator slettar ein konto under
`/admin/users`. Sårbarheiter vert rapporterte etter [SECURITY.md](../../SECURITY.md).

## Avgrensingar

- Det er ein beta: ingenting er gjennomgått eksternt enno.
- BCF API 1.0 og eksport av BCFzip finst ikkje på tenaren.
- IFC-DB-modulen, og det berre grafen svarar på, høyrer til nivå 3.
- Geodatamodulen les berre GeoPackage og GeoJSON, og laga kan berre lesast.
- Sidene finst på dei sju språka til README; kommandolinja og feilmeldingane til API-a er på engelsk.

## Dokumentasjon

- [Snøggstart med Dataspatium](quickstart.md) og [driftsetjing](deploy/).
- [Klientrettleiinga](client-guide.md), for den som byggjer ein klient, med
  [køyrbare døme](../examples/) og Python-biblioteket i [client/](../../client/).
- [Arkitekturen](architecture.md), [ordlista](glossary.md),
  [IFC-DB](ifc-db.md) og [MCP-endepunktet](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) og spesifikasjonsversjonane tenaren vert prøvd
  mot, i [spec/SOURCES.md](../../spec/SOURCES.md).

## Bidrag og lisens

Rapporter feil og ønske som *Issues* på GitHub, med versjonen til tenaren
(`/healthz`), klienten og `X-Request-ID` for kallet som feila. Legg ikkje ved
personopplysingar eller løyndomar. Sjå [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Koden følgjer konvensjonane til IfcOpenShell. Tenaren er lisensiert under GNU
Affero General Public License v3.0 eller seinare ([LICENSE](../../LICENSE)), og
klientbiblioteket i [client/](../../client/) under LGPL-3.0-or-later.
Spesifikasjonsfilene under [spec/](../../spec/) er © buildingSMART International.
