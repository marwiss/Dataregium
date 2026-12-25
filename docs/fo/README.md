<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-fo-dark.svg">
    <img src="../images/banner-fo-light.svg" width="100%" alt="Dataregium. Eitt felags grundarlag frá ætlan til rakstur. OpenCDE- og geodátaambætari, hjá tær ella á netinum.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=%C3%BAtg%C3%A1va&color=2b6cb0" alt="Nýggjasta útgávan"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Støðan á royndunum"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/loyvi-AGPL%203.0-4b5563" alt="Loyvi: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Heinta</b></a> ·
  <a href="#kom-í-gongd"><b>Kom í gongd</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <b>Føroyskt</b> · <a href="../is/README.md">Íslenska</a> · <a href="../kl/README.md">Kalaallisut</a> · <a href="../nb/README.md">Norsk bokmål</a> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Fleiri goymslur um IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataregium-dark.svg"><img src="../images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataspatium-dark.svg"><img src="../images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-3way-merge-dark.svg"><img src="../images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-db-dark.svg"><img src="../images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-examples-dark.svg"><img src="../images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-model-ops-dark.svg"><img src="../images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-schema-viewer-dark.svg"><img src="../images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

> **Uppskot.** Henda týðingin er gjørd við teldu, og eingin føroyingur hevur lisið hana ígjøgnum enn. [Rættingar](https://github.com/marwiss/Dataregium/issues) eru vælkomnar.
> Síðurnar hjá ambætaranum eru ikki á føroyskum.

**Savna modell, geodátur, skjøl og mál á einum stað, frá ætlan og projektering til bygging og rakstur.** Øll arbeiða út frá sama
grundarlagi, og tú velur, hvar ambætarin stendur: á tíni egnu teldu, hjá tykkum ella í skýnum.

![Ein verkætlan á ambætaranum: tíggju IFC-modell við útgávu, dagfesting og hvør legði tey upp](../images/readme-sv-project.png)

## Hvat tú kanst gera

| | |
|---|---|
| **Modell og skjøl** | Savna IFC-modell, ætlanir og skjøl fyri hvørja verkætlan. Hvør útgáva verður verandi, við hvør gjørdi hana og nær. |
| **Kanning** | Hvør IFC-fíla verður kannað eftir IFC-standardinum, tá ið hon verður løgd upp, og eftir IDS-krøvunum hjá verkætlanini, tá ið hon verður útgivin. Samanber tvær útgávur, bygningslut fyri bygningslut. |
| **Mál og broytingar** | Fylg málum í BCF við sýnum, sum vísa á bygningslutirnar. Ein broyting av einum modelli verður roynd og góðkend, áðrenn hon verður ein nýggj útgáva. |
| **Geodátur og ætlanir** | Við geodátamodulinum verða kortløg í GeoPackage og GeoJSON til opnar korttænastur (OGC API – Features og Tiles). Svenskar talgildar ætlanir (detaljplaner) verða kannaðar eftir tjóðarásetingini. |
| **Allur lívsskeiðurin** | Tá ið verkætlanin er liðug, verður útgivna tilfarið handað til raksturin av bygninginum ella anlegginum. Krøvini hjá byggiharranum fylgja við frá byrjan. |

| Samanber útgávur | Modellini í Dataspatium |
|---|---|
| ![Tvær útgávur av húsmodellinum samanbornar: broyttir veggir við virðinum áðrenn og eftir](../images/readme-sv-compare.png) | ![Tey tíggju modellini hjá verkætlanini saman í 3D í Dataspatium: húsið, vegurin, brúgvin og lendið](../images/readme-sv-model.png) |

## Kom í gongd

Byrjanarfílan krevur hvørki Docker ella git og virkar á Windows, Linux og Mac við Apple-processara. Tá kann ambætarin bara røkkast frá
tíni egnu teldu.

1. **Heinta** byrjanarfíluna úr [nýggjastu útgávuni](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` til Windows, `dataregium.sh` til
   Linux og Mac.
2. **Byrja** hana: tvíklikk í Windows, ella skriva `sh ~/Downloads/dataregium.sh` í einum terminali. Windows kann ávara um, at fílan ikki
   er undirskrivað.
3. **Skriva** loyniorðið **niður**, tá ið tað verður víst. Á síðuni, sum letur upp, ert tú longu ritað(ur) inn sum `admin`.
4. **Lat Dataspatium upp** frá síðuni, og heinta og goym modellini, skjølini og málini hjá verkætlanini har.

Ctrl+C steðgar ambætaranum. Eina nýggja útgávu byrjar tú á sama hátt, og verkætlanirnar verða verandi.

## Arbeiðið saman

[Dataspatium](https://github.com/marwiss/Dataspatium) er appin, Dataregium ambætarin. Appin klárar seg uttan ambætara; tørvur er á ambætaranum, tá ið fleiri skulu deila
eina verkætlan, ella tá ið eitt modell er ov tungt hjá kaganum. Aðrar appir, sum fylgja opnu OpenCDE-API'unum hjá buildingSMART, kunnu
eisini binda í.

- **Er ein ambætari longu til?** Bið tann, sum rekur hann, um adressuna og eina kontu. Tú nýtist ikki at leggja nakað inn.
- **Skulu onnur røkka ambætara tínum?** Tá tørvar honum eina adressu við https og eina teldu, sum altíð er tendrað.

## Trygd, hjálp og loyvi

- **Trygd:** hvør einstakur sær bara sínar egnu verkætlanir, og einki er opið, fyrr enn tú hevur sett tað upp. Innritan í tveimum stigum er við.
  Veikleikar verða fráboðaðir eftir [SECURITY.md](../../SECURITY.md).
- **Feilir og uppskot:** skriva eitt [mál](https://github.com/marwiss/Dataregium/issues), uttan persónsupplýsingar. Ambætarin er í beta og er ikki kannaður av uttanhýsis.
- **Loyvi:** frítt ritbúnað undir [AGPL 3.0 ella seinni](../../LICENSE). Klientsavnið í `client/` hevur LGPL 3.0 ella seinni.

<sub>Modellið á myndunum er Simple-Scene hjá buildingSMART, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
