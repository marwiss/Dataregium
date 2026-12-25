<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-nb-dark.svg">
    <img src="../images/banner-nb-light.svg" width="100%" alt="Dataregium. Ett felles grunnlag fra plan til forvaltning. Server for OpenCDE og geodata, hos deg eller på nettet.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=utgivelse&color=2b6cb0" alt="Siste utgivelse"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Testenes tilstand"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/lisens-AGPL%203.0-4b5563" alt="Lisens: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Last ned</b></a> ·
  <a href="#kom-i-gang"><b>Kom i gang</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <a href="../fo/README.md">Føroyskt</a> · <a href="../is/README.md">Íslenska</a> · <a href="../kl/README.md">Kalaallisut</a> · <b>Norsk bokmål</b> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Flere repoer om IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataregium-dark.svg"><img src="../images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataspatium-dark.svg"><img src="../images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-3way-merge-dark.svg"><img src="../images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-db-dark.svg"><img src="../images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-examples-dark.svg"><img src="../images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-model-ops-dark.svg"><img src="../images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-schema-viewer-dark.svg"><img src="../images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

**Samle modeller, geodata, dokumenter og saker på ett sted, fra detaljplan og prosjektering til bygging og forvaltning.** Alle arbeider
mot det samme grunnlaget, og du velger hvor serveren står: på din egen datamaskin, hos dere eller i skyen.

![Et prosjekt på serveren: ti IFC-modeller med versjon, dato og hvem som lastet dem opp](../images/readme-sv-project.png)

## Hva du kan gjøre

| | |
|---|---|
| **Modeller og dokumenter** | Samle IFC-modeller, planer og dokumenter per prosjekt. Hver versjon blir liggende, med hvem som laget den og når. |
| **Kontroll** | Hver IFC-fil kontrolleres mot IFC-standarden når den lastes opp, og mot prosjektets IDS-krav når den publiseres. Sammenlign to versjoner bygningsdel for bygningsdel. |
| **Saker og endringer** | Følg saker i BCF med visninger som peker ut bygningsdelene. En endring av en modell prøves og godkjennes før den blir en ny versjon. |
| **Geodata og planer** | Med geodatamodulen blir kartlag i GeoPackage og GeoJSON åpne karttjenester (OGC API – Features og Tiles). Svenske digitale detaljplaner prøves mot den nasjonale spesifikasjonen. |
| **Hele livsløpet** | Når prosjektet er ferdig, overleveres det publiserte grunnlaget til forvaltningen av bygningen eller anlegget. Byggherrens krav følger med fra starten. |

| Sammenlign versjoner | Modellene i Dataspatium |
|---|---|
| ![To versjoner av husets modell sammenlignet: endrede vegger med verdien før og etter](../images/readme-sv-compare.png) | ![Prosjektets ti modeller sammen i 3D i Dataspatium: huset, veien, broen og terrenget](../images/readme-sv-model.png) |

## Kom i gang

Startfilen krever verken Docker eller git og fungerer på Windows, Linux og Mac med Apple-prosessor. Serveren nås da bare fra din egen
datamaskin.

1. **Last ned** startfilen fra den [siste utgivelsen](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` for Windows, `dataregium.sh` for
   Linux og Mac.
2. **Start** den: dobbeltklikk i Windows, eller skriv `sh ~/Downloads/dataregium.sh` i en terminal. Windows kan advare om at filen ikke
   er signert.
3. **Skriv ned** passordet som vises, til senere bruk. På siden som åpnes, er du allerede logget inn som `admin`.
4. **Åpne Dataspatium** fra siden, og hent og lagre prosjektets modeller, dokumenter og saker der.

Ctrl+C stopper serveren. En ny utgivelse starter du på samme måte, og prosjektene blir liggende.

## Arbeid sammen

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium serveren. Appen klarer seg uten server; serveren trengs når flere skal dele et
prosjekt, eller når en modell er for tung for nettleseren. Andre apper som følger buildingSMARTs åpne OpenCDE-API-er, kan også koble seg til.

- **Finnes det allerede en server?** Be den som drifter den, om adressen og en konto. Du trenger ikke installere noe.
- **Skal andre nå serveren din?** Da trenger den en adresse med https og en datamaskin som alltid er på.

## Sikkerhet, hjelp og lisens

- **Sikkerhet:** hver enkelt ser bare sine egne prosjekter, og ingenting er åpent før du har konfigurert det. Totrinnsinnlogging er med.
  Sårbarheter rapporteres etter [SECURITY.md](../../SECURITY.md).
- **Feil og forslag:** skriv en [sak](https://github.com/marwiss/Dataregium/issues), uten personopplysninger. Serveren er i beta og er ikke gransket eksternt.
- **Lisens:** fri programvare under [AGPL 3.0 eller senere](../../LICENSE). Klientbiblioteket i `client/` har LGPL 3.0 eller senere.

<sub>Modellen på bildene er buildingSMARTs Simple-Scene, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
