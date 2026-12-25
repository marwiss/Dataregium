<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-da-dark.svg">
    <img src="../images/banner-da-light.svg" width="100%" alt="Dataregium. Ét fælles grundlag fra plan til drift. Server til OpenCDE og geodata, hos dig eller på nettet.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=udgivelse&color=2b6cb0" alt="Seneste udgivelse"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Testenes tilstand"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/licens-AGPL%203.0-4b5563" alt="Licens: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Download</b></a> ·
  <a href="#kom-i-gang"><b>Kom i gang</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <b>Dansk</b> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <a href="../fo/README.md">Føroyskt</a> · <a href="../is/README.md">Íslenska</a> · <a href="../kl/README.md">Kalaallisut</a> · <a href="../nb/README.md">Norsk bokmål</a> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Flere repositories om IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataregium-dark.svg"><img src="../images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataspatium-dark.svg"><img src="../images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-3way-merge-dark.svg"><img src="../images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-db-dark.svg"><img src="../images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-examples-dark.svg"><img src="../images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-model-ops-dark.svg"><img src="../images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-schema-viewer-dark.svg"><img src="../images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

**Saml modeller, geodata, dokumenter og sager ét sted, fra detaljplan og projektering til byggeri og drift.** Alle arbejder ud fra det
samme grundlag, og du vælger, hvor serveren står: på din egen computer, hos jer eller i skyen.

![Et projekt på serveren: ti IFC-modeller med version, dato og hvem der uploadede dem](../images/readme-sv-project.png)

## Hvad du kan

| | |
|---|---|
| **Modeller og dokumenter** | Saml IFC-modeller, planer og dokumenter pr. projekt. Hver version bliver liggende, med hvem der lavede den og hvornår. |
| **Kontrol** | Hver IFC-fil kontrolleres mod IFC-standarden, når den uploades, og mod projektets IDS-krav, når den publiceres. Sammenlign to versioner bygningsdel for bygningsdel. |
| **Sager og ændringer** | Følg sager i BCF med visninger, der udpeger bygningsdelene. En ændring af en model prøves og godkendes, før den bliver en ny version. |
| **Geodata og planer** | Med geodatamodulet bliver kortlag i GeoPackage og GeoJSON til åbne korttjenester (OGC API – Features og Tiles). Svenske digitale detaljplaner prøves mod den nationale specifikation. |
| **Hele livscyklussen** | Når projektet er færdigt, overdrages det publicerede grundlag til driften af bygningen eller anlægget. Bygherrens krav følger med fra begyndelsen. |

| Sammenlign versioner | Modellerne i Dataspatium |
|---|---|
| ![To versioner af husets model sammenlignet: ændrede vægge med værdien før og efter](../images/readme-sv-compare.png) | ![Projektets ti modeller sammen i 3D i Dataspatium: huset, vejen, broen og terrænet](../images/readme-sv-model.png) |

## Kom i gang

Startfilen kræver hverken Docker eller git og virker på Windows, Linux og Mac med Apple-processor. Serveren kan da kun nås fra din
egen computer.

1. **Download** startfilen fra den [seneste udgivelse](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` til Windows, `dataregium.sh` til
   Linux og Mac.
2. **Start** den: dobbeltklik i Windows, eller skriv `sh ~/Downloads/dataregium.sh` i en terminal. Windows kan advare om, at filen ikke
   er signeret.
3. **Skriv** adgangskoden **ned**, når den vises, til senere brug. På siden, der åbnes, er du allerede logget ind som `admin`.
4. **Åbn Dataspatium** fra siden, og hent og gem projektets modeller, dokumenter og sager dér.

Ctrl+C stopper serveren. En ny udgivelse starter du på samme måde, og projekterne bliver liggende.

## Arbejd sammen

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium serveren. Appen klarer sig uden server; serveren er nødvendig, når flere skal dele et
projekt, eller når en model er for tung til browseren. Andre apps, der følger buildingSMARTs åbne OpenCDE-API'er, kan også forbinde sig.

- **Findes der allerede en server?** Bed den, der driver den, om adressen og en konto. Du skal ikke installere noget.
- **Skal andre nå din server?** Så skal den have en adresse med https og en computer, der altid er tændt.

## Sikkerhed, hjælp og licens

- **Sikkerhed:** hver person ser kun sine egne projekter, og intet er åbent, før du har konfigureret det. Totrinslogin er med.
  Sårbarheder rapporteres efter [SECURITY.md](../../SECURITY.md).
- **Fejl og forslag:** opret en [issue](https://github.com/marwiss/Dataregium/issues), uden personoplysninger. Serveren er i beta og er ikke gennemgået eksternt.
- **Licens:** fri software under [AGPL 3.0 eller senere](../../LICENSE). Klientbiblioteket i `client/` har LGPL 3.0 eller senere.

<sub>Modellen på billederne er buildingSMARTs Simple-Scene, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
