<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-kl-dark.svg">
    <img src="../images/banner-kl-light.svg" width="100%" alt="Dataregium. Paasissutissat ataatsimut pilersaarummiit ingerlatsinermut. OpenCDE-server geodatallu, qarasaasianni internettimiluunniit.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=saqqummersitaq&color=2b6cb0" alt="Saqqummersitaq kingulleq"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Misiliinerit killiffiat"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/akuersissut-AGPL%203.0-4b5563" alt="Akuersissut: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Aajuk</b></a> ·
  <a href="#aallartigit"><b>Aallartigit</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <a href="../fo/README.md">Føroyskt</a> · <a href="../is/README.md">Íslenska</a> · <b>Kalaallisut</b> · <a href="../nb/README.md">Norsk bokmål</a> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Repositoryt allat IFC pillugu: <b>Dataregium</b> · <a href="https://github.com/marwiss/Dataspatium">Dataspatium</a> · <a href="https://github.com/marwiss/IFC-3Way-Merge">IFC-3Way-Merge</a> · <a href="https://github.com/marwiss/IFC-DB">IFC-DB</a> · <a href="https://github.com/marwiss/IFC-Examples">IFC-Examples</a> · <a href="https://github.com/marwiss/IFC-Model-Ops">IFC-Model-Ops</a> · <a href="https://github.com/marwiss/IFC-Schema-Viewer">IFC-Schema-Viewer</a>
</p>

> **Missingersuut.** Una nutserneq qarasaasiamik suliaavoq, kalaallisullu oqaasilimmit suli misissorneqarnikuunngilaq.
> [Naqqiissutit](https://github.com/marwiss/Dataregium/issues) tikilluaqqusaapput.
>
> *Dansk: Udkast. Oversættelsen er lavet med computer og er ikke gennemlæst af en grønlandsktalende. Brug [den danske side](../da/README.md), hvis noget er uklart.*

**Ilusiliat, geodata, allakkiat suliassallu ataatsimi katersukkit, pilersaarummiit sanaartornermut ingerlatsinermullu.** Suleqatigiit
tamarmik paasissutissat assigiit atortarpaat. Server qarasaasianni nammineq internettimiluunniit inissinneqarsinnaavoq.

![Suliniut serverimi: IFC-ilusiliat qulit](../images/readme-sv-project.png)

## Suut sapinngilatit

| | |
|---|---|
| **Ilusiliat allakkiallu** | IFC-ilusiliat, pilersaarutit allakkiallu suliniummi ataatsimi katersukkit. Saqqummersitat tamarmik toqqortarineqarput. |
| **Misissuineq** | IFC-filit tamarmik IFC-standard malillugu misissorneqartarput, saqqummiunneqaraangatalu suliniutip IDS-piumasaqaatai malillugit. Saqqummersitat marluk assersuukkit. |
| **Suliassat allannguutillu** | Suliassat BCF-ikkut malinnaaffigikkit. Ilusiliap allanngortinnera misilinneqartarpoq akuerineqartarlunilu. |
| **Geodata pilersaarutillu** | Geodata-modul atorlugu GeoPackage aamma GeoJSON ammasumik takutinneqarsinnaapput (OGC API – Features aamma Tiles). |
| **Ingerlanera tamaat** | Suliniut naammassigaangat paasissutissat saqqummiunneqarsimasut illup ingerlannissaanut tunniunneqartarput. |

| Saqqummersitat assersuukkit | Ilusiliat Dataspatiumimi |
|---|---|
| ![Illup ilusiliaata saqqummersitai marluk assersuunneqartut](../images/readme-sv-compare.png) | ![Suliniutip ilusiliai qulit 3D-mi: illu, aqqusineq, ikaartarfik nunalu](../images/readme-sv-model.png) |

## Aallartigit

Docker git-ilu pisariaqanngillat. Windowsimi, Linuximi Macimilu (Apple-processor) ingerlasinnaavoq.

1. Fili **aajuk** [saqqummersitami kingullermi](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` (Windows), `dataregium.sh` (Linux aamma Mac).
2. Fili **aallartiguk**: Windowsimi marloriarlugu tooruk, imaluunniit terminalimi allaguk: `sh ~/Downloads/dataregium.sh`.
3. Isissutissaq takutinneqartoq **allaguk**.
4. **Dataspatium ammaruk** qupperneq atorlugu, suliniutillu ilusiliai, allakkiat suliassallu aallerlugit toqqortarikkit.

Ctrl+C atorlugu server unitsinneqassaaq. Saqqummersitaq nutaaq taamatut aallartinneqassaaq, suliniutillu toqqortaassapput.

## Suleqatigiigitsi

[Dataspatium](https://github.com/marwiss/Dataspatium) appiuvoq, Dataregium serveriuvoq. App serverertaqanngikkaluarluni atorneqarsinnaavoq. Suleqatigiit suliniummik
avitseqatigiikkaangata server pisariaqartarpoq. Appit allat buildingSMART-ip OpenCDE-API-iinik atuisut aamma atassuserneqarsinnaapput.

- **Serverertaqareerpa?** Serverimik ingerlatsisoq adresse-mik kontomillu qinnuigiuk. Sumik ikkussisoqassanngilaq.
- **Allat serverinnut isersinnaassappat?** Adresse https-ilik qarasaasiarlu ikumaannartoq pisariaqarput.

## Isumannaallisaaneq, ikiuineq akuersissullu

- **Isumannaallisaaneq:** atuisut suliniutitik kisiisa takusinnaavaat. Takuuk [SECURITY.md](../../SECURITY.md).
- **Kukkunerit siunnersuutillu:** [uani](https://github.com/marwiss/Dataregium/issues) allagit, inuit paasissutissartaat ilanngunnagit. Server suli betaavoq.
- **Akuersissut:** [AGPL 3.0](../../LICENSE) kingusinnerusumilluunniit. `client/`: LGPL 3.0 kingusinnerusumilluunniit.

<sub>Ilusiliaq assimiittoq: buildingSMART, Simple-Scene, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
