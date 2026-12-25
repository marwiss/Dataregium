<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-sv-dark.svg">
    <img src="docs/images/banner-sv-light.svg" width="100%" alt="Dataregium. Ett gemensamt underlag från plan till förvaltning. Server för OpenCDE och geodata, hos dig eller på nätet.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=utg%C3%A5va&color=2b6cb0" alt="Senaste utgåvan"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Provens läge"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licens-AGPL%203.0-4b5563" alt="Licens: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Ladda ned</b></a> ·
  <a href="#kom-igång"><b>Kom igång</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="docs/da/README.md">Dansk</a> · <a href="docs/de/README.md">Deutsch</a> · <a href="docs/en/README.md">English</a> · <a href="docs/fo/README.md">Føroyskt</a> · <a href="docs/is/README.md">Íslenska</a> · <a href="docs/kl/README.md">Kalaallisut</a> · <a href="docs/nb/README.md">Norsk bokmål</a> · <a href="docs/nn/README.md">Norsk nynorsk</a> · <a href="docs/fi/README.md">Suomi</a> · <b>Svenska</b>
</p>

<p align="center">
  Fler repon om IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/dataregium-dark.svg"><img src="docs/images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/dataspatium-dark.svg"><img src="docs/images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/ifc-3way-merge-dark.svg"><img src="docs/images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/ifc-db-dark.svg"><img src="docs/images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/ifc-examples-dark.svg"><img src="docs/images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/ifc-model-ops-dark.svg"><img src="docs/images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/repos/ifc-schema-viewer-dark.svg"><img src="docs/images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

**Samla modeller, geodata, dokument och ärenden på ett ställe, från detaljplan och projektering till byggande och förvaltning.** Alla
arbetar mot samma underlag, och du väljer var servern står: på din egen dator, hos er eller i molnet.

![Ett projekt på servern: tio IFC-modeller med version, datum och vem som laddade upp dem](docs/images/readme-sv-project.png)

## Vad du kan göra

| | |
|---|---|
| **Modeller och dokument** | Samla IFC-modeller, planer och dokument per projekt. Varje version finns kvar, med vem som gjorde den och när. |
| **Kontroll** | Varje IFC-fil kontrolleras mot IFC-standarden när den laddas upp, och mot projektets IDS-krav när den publiceras. Jämför två versioner byggdel för byggdel. |
| **Ärenden och ändringar** | Följ ärenden i BCF med vyer som pekar ut byggdelarna. En ändring av en modell prövas och godkänns innan den blir en ny version. |
| **Geodata och planer** | Med geodatamodulen blir kartlager i GeoPackage och GeoJSON öppna karttjänster (OGC API – Features och Tiles). Digitala detaljplaner prövas mot den nationella specifikationen. |
| **Hela livscykeln** | När projektet är klart lämnas det publicerade underlaget över till förvaltningen av byggnaden eller anläggningen. Beställarens krav följer med från början. |

| Jämför versioner | Modellerna i Dataspatium |
|---|---|
| ![Två versioner av husets modell jämförda: ändrade väggar med värdet före och efter](docs/images/readme-sv-compare.png) | ![Projektets tio modeller tillsammans i 3D i Dataspatium: huset, vägen, bron och terrängen](docs/images/readme-sv-model.png) |

## Kom igång

Startfilen kräver varken Docker eller git och fungerar på Windows, Linux och Mac med Apple-processor. Servern nås då bara från din
egen dator.

1. **Ladda ned** startfilen från den [senaste utgåvan](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` för Windows, `dataregium.sh` för
   Linux och Mac.
2. **Starta** den: dubbelklicka i Windows, eller skriv `sh ~/Downloads/dataregium.sh` i en terminal. Windows kan varna för att filen
   inte är signerad.
3. **Skriv upp** lösenordet som visas, för senare bruk. Webbläsaren loggas in som `admin` av sig själv.
4. **Anslut** servern i Dataspatium, som öppnas med servern ifylld, och hämta och spara projektets modeller, dokument och ärenden där.

Ctrl+C stoppar servern. En ny utgåva startar du på samma sätt, och projekten ligger kvar.

## Arbeta tillsammans

[Dataspatium](https://github.com/marwiss/Dataspatium) är appen, Dataregium servern. Appen klarar sig utan server; servern behövs när flera ska dela ett projekt,
eller när en modell är för tung för webbläsaren. Andra appar som följer buildingSMART:s öppna OpenCDE-API:er kan också ansluta.

- **Finns det redan en server?** Be den som sköter den om adressen och ett konto. Du behöver inget installera.
- **Ska andra nå din server?** Då behöver den en adress med https och en dator som alltid är på.

## Säkerhet, hjälp och licens

- **Säkerhet:** var och en ser bara sina egna projekt, och inget är öppet förrän du har ställt in det. Tvåstegsinloggning finns.
  Sårbarheter rapporteras enligt [SECURITY.md](SECURITY.md).
- **Fel och förslag:** fyll i [formuläret](https://github.com/marwiss/Dataregium/issues/new/choose), utan personuppgifter. IFC-filer är välkomna, men kod utifrån tas inte emot. Servern är i beta och har inte granskats externt.
- **Licens:** fri programvara under [AGPL 3.0 eller senare](LICENSE). Klientbiblioteket i `client/` har LGPL 3.0 eller senare.

<sub>Modellen i bilderna är buildingSMART:s Simple-Scene, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
