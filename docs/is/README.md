[Svenska](../../README.md) · [Dansk](../da/README.md) · [Norsk bokmål](../nb/README.md) · [Norsk nynorsk](../nn/README.md) · [Suomi](../fi/README.md) · **Íslenska** · [English](../en/README.md)

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE-þjónn

Dataregium er þjónninn þar sem byggingarverkefni safnar líkönum sínum, skjölum og
málum, svo að allir vinni út frá sömu gögnum og sjái sömu sögu. Þú vinnur í appi,
til dæmis [Dataspatium](https://github.com/marwiss/Dataspatium) í vafranum;
þjónninn sjálfur hefur síður fyrir innskráningu, upphleðslu og stjórnun. Hann
fylgir opnum **OpenCDE-forritaskilum** buildingSMART, svo hver biðlari sem fylgir
þeim getur tengst. Öryggið kemur fyrst.

![Yfirlit stjórnunarinnar: notendur, verkefni, biðlarar, mál og skjöl, staða gagnagrunnanna og nýjustu atburðirnir](../images/admin-overview.png)

## Að nota þjón

Þú þarft ekki að setja neitt upp: biddu þann sem rekur þjóninn um slóðina og
aðgang, og skráðu þig inn úr Dataspatium eða öðru OpenCDE-appi. Hvernig unnið er í
appinu er lýst í appinu sjálfu. Þjónninn ákveður hver má skrá sig inn og hvað hver
og einn má gera í hverju verkefni.

## Prófaðu á tölvunni þinni

Það tekur um tuttugu mínútur og krefst Docker Desktop eða Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # skrifar .env með nýjum lykilorðum; eða afritaðu .env.example
docker compose up -d --build  # eða: podman compose up -d --build
docker compose exec api opencde seed
```

Þjónninn svarar á <http://127.0.0.1:8000>. `seed` býr til sýninotendur og prentar
lykilorð þeirra einu sinni; skráðu þig inn á `/signin` sem `admin` og opnaðu
`/admin`. `/docs` sýnir hvert kall og leyfir þér að prófa þau. Með Dataspatium
fylgir þú [flýtileiðbeiningunum](quickstart.md).

## Uppsetning í rekstur

Eigi aðrir að nota þjóninn þarf hann slóð með https og tölvu sem er alltaf í gangi.
`uv run opencde init --public-url https://cde.example.org` skrifar `.env` fyrir
rekstur með nýjum leyndarmálum, og `opencde doctor` athugar hana. Rekstur neitar að
ræsast án https og lykilorða gagnagrunna, og ekkert er opið fyrr en það hefur verið
stillt. Leiðbeiningarnar í [deploy/](deploy/) ná yfir eigin þjón með Caddy, á bak
við nginx, göng, Coolify og þess háttar, AWS, Azure og Google Cloud, og
öryggisafritun. Myndin er `ghcr.io/marwiss/opencdeserver` (amd64 og arm64, skönnuð
og með SBOM), og hver stilling er útskýrð í [.env.example](../../.env.example).

## Stig

Þjónn býður eitt af þremur stigum, sem `OPENCDE_TIER` velur; hvert stig hefur allt
sem stigið á undan hefur.

| Stig | Hvað það hefur |
|---|---|
| 1, Skjöl (`documents`) | Foundation API og Documents API, upplýsingagámarnir, vefstjórnunin og verkefnastjórnun fyrir verkefnisstjórann |
| 2, BIM og GIS (`bim-gis`), sjálfgefið | Einnig BCF API 3.0 og 2.1, eftirlitsáætlanir, MCP-endapunkturinn fyrir gervigreind, og með `OPENCDE_BIM_ENABLED` athugun á hverri IFC-upphleðslu, samanburður, árekstraprófun, breytingasett sem eru prófuð og samþykkt, og útgáfur í git fyrir hvert verkefni |
| 3, Tilraunastig (`experimental`) | Einnig IFC-DB-einingin, sem gerir hvert IFC-líkan að tapslausu grafi í Neo4j eða Memgraph, með fyrirspurnum, samruna bygginga og rúmfræði sem glTF |

Landupplýsingaeiningin (`geo` í `OPENCDE_MODULES`) birtir GeoPackage- og
GeoJSON-skrár sem OGC API – Features og Tiles, á stigi 1 og 2. Stig 1 og 2 geyma
allt í PostgreSQL.

## Byggingarlíkön og BIM

Byggingarlíkani er hlaðið upp sem IFC. Á stigi 2 er hver upphleðsla athuguð gegn
IFC-skemanu, reglum buildingSMART og IDS-kröfum verkefnisins, og þjónninn ber saman
útgáfur, prófar árekstra og sýnir rýmin. Breytingar koma sem breytingasett, frá
manneskju, frá Dataspatium eða frá gervigreind um MCP, og eru prófaðar, samþykktar
af verkefnisstjóra og sameinaðar því sem kom inn á milli; hver útgáfa IFC-skrár er
commit í git-geymslu verkefnisins. Mál um líkanið fara um BCF, með sjónarhornum sem
benda á byggingarhlutana. Á stigi 3 verður líkanið tapslaust graf fyrir fyrirspurnir
og rúmfræði.

![Byggingarlíkan í IFC sýnt í þrívídd í Dataspatium: hús með þrettán byggingarhlutum](../images/byggnadsmodell.png)

## Stafrænar skipulagsáætlanir

Stafrænt deiliskipulag samkvæmt sænsku landsforskriftinni Detaljplan 4.1 frá
Lantmäteriet er lesið inn sem tvö kortalög, skipulagið og ákvæðin, og prófað gegn
kröfum forskriftarinnar, bæði eigindunum og rúmfræðinni; villa sem myndi stöðva
afhendingu til sænska landupplýsingavettvangsins fellir kröfuna, og orðalag
ákvæðanna er prófað gegn ákvæðaskrá Boverket þar sem uppsetningin hefur sótt hana.
Stafrænt aðalskipulag (översiktsplan) er geymt sem skjal og opnað í Dataspatium. Lög
í GeoPackage og GeoJSON verða OGC API – Features og vigurflísar, og kortalögum
verkefnis má safna í upplýsingalíkan.

![Stafrænt deiliskipulag sem skipulagsuppdráttur í Dataspatium, með landnotkunarákvæðunum B, GATA og NATUR](../images/detaljplan.png)

![Stafrænt aðalskipulag í Dataspatium, með land- og vatnsnotkun, þróunarstefnu og loftslagstengdri áhættu](../images/oversiktsplan.png)

## Upplýsingagámar

Hvert skjal er einnig upplýsingagámur í skilningi ISO 19650: upplýsingaauðkenni
eftir sniðmáti verkefnisins, endurskoðanir sem fara úr `wip` í `shared` og
`published`, og dagbók um hver gerði hvað. Aðeins teymið sér yfirstandandi vinnu
teymisins. Gámar mynda upplýsingalíkön, bera upplýsingakröfur frá verkefninu,
stofnuninni og eigninni, og hægt er að leita í þeim og læsa þeim á meðan einhver
breytir. Þegar verkefninu er lokið er því lokað og það afhent rekstrinum. Ekkert í
þjóninum er sagt samræmast ISO 19650 fyrr en gátlisti hans hefur verið byggður og
prófaður.

## OpenCDE-forritaskilin

| Forritaskil | Til hvers þau eru |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Hvaða forritaskil þjónninn hefur, innskráning með OAuth2 og PKCE, og hver notandinn er |
| [BCF API 3.0 og 2.1](https://github.com/buildingSMART/BCF-API) | Mál um líkan, með athugasemdum og sjónarhornum |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Að velja, sækja og hlaða upp skjölum og útgáfum þeirra |

Svör þjónsins eru prófuð gegn skemum buildingSMART við hvert push. Það sem
Dataregium bætir við eru viðbætur undir eigin nöfnum, sem biðlari sem þekkir þær
ekki tekur ekki eftir; getuskjalið `/.well-known/dataregium` segir hverjar eru
virkar. Þegar biðlari og forskriftin eru ósammála ræður forskriftin.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) er appið, Dataregium
þjónninn. App og þjónn á sama stigi vinna saman, og þau eru gefin út sama dag.
Allt sem Dataspatium gerir fer um OpenCDE-forritaskilin og merktu viðbæturnar, svo
ekkert er til sem annar biðlari getur ekki líka notað. Þau eru sett upp hvort fyrir
sig, með ólíkum leyfum.

## Öryggi og persónuupplýsingar

Lykilorð, tókar og leyndarmál eru aðeins geymd sem tætigildi, og tókar og lotur
renna út og þjónninn hreinsar þau. Þjónninn geymir aðganga, aðild að verkefnum,
mál, skrár og útgáfur með því hver gerði þær, og endurskoðunarskrá; sá sem rekur
þjóninn fyrir aðra er ábyrgðaraðili. Stjórnandi eyðir aðgangi undir `/admin/users`.
Veikleikar eru tilkynntir samkvæmt [SECURITY.md](../../SECURITY.md).

## Takmarkanir

- Þetta er beta: ekkert hefur enn verið rýnt utanaðkomandi.
- BCF API 1.0 og útflutningur á BCFzip eru ekki á þjóninum.
- IFC-DB-einingin, og það sem aðeins grafið svarar, tilheyra stigi 3.
- Landupplýsingaeiningin les aðeins GeoPackage og GeoJSON, og lögin eru aðeins til lestrar.
- Síðurnar eru á sjö tungumálum README; skipanalínan og villuboð forritaskilanna eru á ensku.

## Skjölun

- [Flýtileiðbeiningar með Dataspatium](quickstart.md) og [uppsetning í rekstur](deploy/).
- [Biðlarahandbókin](client-guide.md), fyrir þann sem byggir biðlara, með
  [keyranlegum dæmum](../examples/) og Python-safninu í [client/](../../client/).
- [Högunin](architecture.md), [orðalistinn](glossary.md),
  [IFC-DB](ifc-db.md) og [MCP-endapunkturinn](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) og útgáfur forskriftanna sem þjónninn er
  prófaður gegn, í [spec/SOURCES.md](../../spec/SOURCES.md).

## Framlög og leyfi

Tilkynntu villur og óskir sem *Issues* á GitHub, með útgáfu þjónsins (`/healthz`),
biðlaranum og `X-Request-ID` kallsins sem mistókst. Láttu engar
persónuupplýsingar eða leyndarmál fylgja. Sjá [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Kóðinn fylgir venjum IfcOpenShell. Þjónninn er gefinn út undir GNU Affero General
Public License v3.0 eða síðari ([LICENSE](../../LICENSE)), og biðlarasafnið í
[client/](../../client/) undir LGPL-3.0-or-later. Forskriftaskrárnar undir
[spec/](../../spec/) eru © buildingSMART International.
