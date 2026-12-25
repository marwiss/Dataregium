<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-is-dark.svg">
    <img src="../images/banner-is-light.svg" width="100%" alt="Dataregium. Sameiginleg gögn frá skipulagi til reksturs. OpenCDE- og landupplýsingaþjónn, hjá þér eða á netinu.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=%C3%BAtg%C3%A1fa&color=2b6cb0" alt="Nýjasta útgáfan"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Staða prófana"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/leyfi-AGPL%203.0-4b5563" alt="Leyfi: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Sækja</b></a> ·
  <a href="#byrjaðu"><b>Byrjaðu</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <a href="../en/README.md">English</a> · <a href="../fo/README.md">Føroyskt</a> · <b>Íslenska</b> · <a href="../kl/README.md">Kalaallisut</a> · <a href="../nb/README.md">Norsk bokmål</a> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  Fleiri kóðasöfn um IFC: <b>Dataregium</b> · <a href="https://github.com/marwiss/Dataspatium">Dataspatium</a> · <a href="https://github.com/marwiss/IFC-3Way-Merge">IFC-3Way-Merge</a> · <a href="https://github.com/marwiss/IFC-DB">IFC-DB</a> · <a href="https://github.com/marwiss/IFC-Examples">IFC-Examples</a> · <a href="https://github.com/marwiss/IFC-Model-Ops">IFC-Model-Ops</a> · <a href="https://github.com/marwiss/IFC-Schema-Viewer">IFC-Schema-Viewer</a>
</p>

**Safnaðu líkönum, landupplýsingum, skjölum og málum á einn stað, frá deiliskipulagi og hönnun til byggingar og reksturs.** Allir vinna
út frá sömu gögnum, og þú ákveður hvar þjónninn er: á þinni eigin tölvu, hjá ykkur eða í skýinu.

![Verkefni á þjóninum: tíu IFC-líkön með útgáfu, dagsetningu og hver hlóð þeim upp](../images/readme-en-project.png)

## Hvað þú getur gert

| | |
|---|---|
| **Líkön og skjöl** | Safnaðu IFC-líkönum, skipulagi og skjölum eftir verkefnum. Hver útgáfa varðveitist, ásamt því hver gerði hana og hvenær. |
| **Athugun** | Hver IFC-skrá er athuguð gegn IFC-staðlinum þegar henni er hlaðið upp, og gegn IDS-kröfum verkefnisins þegar hún er birt. Berðu saman tvær útgáfur, einn byggingarhluta í einu. |
| **Mál og breytingar** | Fylgstu með málum í BCF með sýnum sem benda á byggingarhlutana. Breyting á líkani er prófuð og samþykkt áður en hún verður ný útgáfa. |
| **Landupplýsingar og skipulag** | Með landupplýsingaeiningunni verða kortalög í GeoPackage og GeoJSON að opnum kortaþjónustum (OGC API – Features og Tiles). Sænskt stafrænt deiliskipulag er athugað gegn landsforskriftinni. |
| **Allur líftíminn** | Þegar verkefninu lýkur eru birtu gögnin afhent rekstri byggingarinnar eða mannvirkisins. Kröfur verkkaupans fylgja með frá upphafi. |

| Berðu saman útgáfur | Líkönin í Dataspatium |
|---|---|
| ![Tvær útgáfur af líkani hússins bornar saman: breyttir veggir með gildinu fyrir og eftir](../images/readme-en-compare.png) | ![Tíu líkön verkefnisins saman í þrívídd í Dataspatium: húsið, vegurinn, brúin og landslagið](../images/readme-en-model.png) |

## Byrjaðu

Ræsiskráin krefst hvorki Docker né git og virkar á Windows, Linux og Mac með Apple-örgjörva. Þá er aðeins hægt að ná til þjónsins úr
þinni eigin tölvu.

1. **Sæktu** ræsiskrána úr [nýjustu útgáfunni](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` fyrir Windows, `dataregium.sh` fyrir
   Linux og Mac.
2. **Ræstu** hana: tvísmelltu í Windows, eða skrifaðu `sh ~/Downloads/dataregium.sh` í skipanaglugga. Windows gæti varað við því að skráin
   sé ekki undirrituð.
3. **Skrifaðu niður** lykilorðið sem birtist, til síðari nota. Á síðunni sem opnast ertu þegar innskráð(ur) sem `admin`.
4. **Opnaðu Dataspatium** af síðunni, og sæktu og vistaðu líkön, skjöl og mál verkefnisins þar.

Ctrl+C stöðvar þjóninn. Nýja útgáfu ræsir þú á sama hátt, og verkefnin haldast.

## Vinnið saman

[Dataspatium](https://github.com/marwiss/Dataspatium) er appið, Dataregium þjónninn. Appið virkar án þjóns; þjónn er nauðsynlegur þegar fleiri deila verkefni, eða
þegar líkan er of þungt fyrir vafrann. Önnur öpp sem fylgja opnum OpenCDE-forritaskilum buildingSMART geta líka tengst.

- **Er þjónn þegar til?** Biddu þann sem rekur hann um slóðina og aðgang. Þú þarft ekki að setja neitt upp.
- **Eiga aðrir að ná til þjónsins þíns?** Þá þarf hann slóð með https og tölvu sem er alltaf í gangi.

## Öryggi, hjálp og leyfi

- **Öryggi:** hver og einn sér aðeins sín eigin verkefni, og ekkert er opið fyrr en þú hefur stillt það. Tveggja þrepa innskráning fylgir.
  Veikleika er tilkynnt um samkvæmt [SECURITY.md](../../SECURITY.md).
- **Villur og tillögur:** skráðu [mál](https://github.com/marwiss/Dataregium/issues), án persónuupplýsinga. Þjónninn er í beta og hefur ekki verið tekinn út af utanaðkomandi
  aðila.
- **Leyfi:** frjáls hugbúnaður undir [AGPL 3.0 eða síðari](../../LICENSE). Biðlarasafnið í `client/` er undir LGPL 3.0 eða síðari.

<sub>Líkanið á myndunum er Simple-Scene frá buildingSMART, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
