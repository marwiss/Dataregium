<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-nn-dark.svg">
    <img src="../images/banner-nn-light.svg" width="100%" alt="Dataregium. Eitt felles grunnlag frå plan til forvalting. Tenar for OpenCDE og geodata, hos deg eller på nettet.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=utgjeving&color=2b6cb0" alt="Siste utgjeving"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Tilstanden til testane"></a>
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
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <a href="../fo/README.md">Føroyskt</a> · <a href="../is/README.md">Íslenska</a> · <a href="../kl/README.md">Kalaallisut</a> · <a href="../nb/README.md">Norsk bokmål</a> · <b>Norsk nynorsk</b> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Fleire repo om IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataregium-dark.svg"><img src="../images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataspatium-dark.svg"><img src="../images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-3way-merge-dark.svg"><img src="../images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-db-dark.svg"><img src="../images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-examples-dark.svg"><img src="../images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-model-ops-dark.svg"><img src="../images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-schema-viewer-dark.svg"><img src="../images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

**Samle modellar, geodata, dokument og saker på éin stad, frå detaljplan og prosjektering til bygging og forvalting.** Alle arbeider
mot det same grunnlaget, og du vel kvar tenaren står: på di eiga datamaskin, hos dykk eller i skya.

![Eit prosjekt på tenaren: ti IFC-modellar med versjon, dato og kven som lasta dei opp](../images/readme-sv-project.png)

## Kva du kan gjere

| | |
|---|---|
| **Modellar og dokument** | Samle IFC-modellar, planar og dokument per prosjekt. Kvar versjon vert liggjande, med kven som laga han og når. |
| **Kontroll** | Kvar IFC-fil vert kontrollert mot IFC-standarden når ho vert lasta opp, og mot IDS-krava i prosjektet når ho vert publisert. Samanlikn to versjonar bygningsdel for bygningsdel. |
| **Saker og endringar** | Følg saker i BCF med visningar som peikar ut bygningsdelane. Ei endring av ein modell vert prøvd og godkjend før ho vert ein ny versjon. |
| **Geodata og planar** | Med geodatamodulen vert kartlag i GeoPackage og GeoJSON opne karttenester (OGC API – Features og Tiles). Svenske digitale detaljplanar vert prøvde mot den nasjonale spesifikasjonen. |
| **Heile livsløpet** | Når prosjektet er ferdig, vert det publiserte grunnlaget overlevert til forvaltinga av bygningen eller anlegget. Krava frå byggherren følgjer med frå starten. |

| Samanlikn versjonar | Modellane i Dataspatium |
|---|---|
| ![To versjonar av modellen av huset samanlikna: endra veggar med verdien før og etter](../images/readme-sv-compare.png) | ![Dei ti modellane i prosjektet saman i 3D i Dataspatium: huset, vegen, brua og terrenget](../images/readme-sv-model.png) |

## Kom i gang

Startfila krev verken Docker eller git og fungerer på Windows, Linux og Mac med Apple-prosessor. Tenaren kan då berre nåast frå di
eiga datamaskin.

1. **Last ned** startfila frå den [siste utgjevinga](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` for Windows, `dataregium.sh` for
   Linux og Mac.
2. **Start** ho: dobbeltklikk i Windows, eller skriv `sh ~/Downloads/dataregium.sh` i ein terminal. Windows kan åtvare om at fila ikkje
   er signert.
3. **Skriv ned** passordet som vert vist, til seinare bruk. På sida som vert opna, er du alt logga inn som `admin`.
4. **Opne Dataspatium** frå sida, og hent og lagre modellane, dokumenta og sakene i prosjektet der.

Ctrl+C stoppar tenaren. Ei ny utgjeving startar du på same måten, og prosjekta vert liggjande.

## Arbeid saman

[Dataspatium](https://github.com/marwiss/Dataspatium) er appen, Dataregium tenaren. Appen klarer seg utan tenar; tenaren trengst når fleire skal dele eit prosjekt,
eller når ein modell er for tung for nettlesaren. Andre appar som følgjer dei opne OpenCDE-API-ane til buildingSMART, kan òg kople seg til.

- **Finst det alt ein tenar?** Be den som driftar han, om adressa og ein konto. Du treng ikkje installere noko.
- **Skal andre nå tenaren din?** Då treng han ei adresse med https og ei datamaskin som alltid er på.

## Tryggleik, hjelp og lisens

- **Tryggleik:** kvar einskild ser berre sine eigne prosjekt, og ingenting er ope før du har konfigurert det. Totrinnsinnlogging er med.
  Sårbarheiter vert rapporterte etter [SECURITY.md](../../SECURITY.md).
- **Feil og framlegg:** skriv ei [sak](https://github.com/marwiss/Dataregium/issues), utan personopplysingar. Tenaren er i beta og er ikkje granska eksternt.
- **Lisens:** fri programvare under [AGPL 3.0 eller seinare](../../LICENSE). Klientbiblioteket i `client/` har LGPL 3.0 eller seinare.

<sub>Modellen på bileta er Simple-Scene frå buildingSMART, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
