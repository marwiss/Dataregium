[Svenska](../../README.md) · [Dansk](../da/README.md) · [Norsk bokmål](../nb/README.md) · [Norsk nynorsk](../nn/README.md) · **Suomi** · [Íslenska](../is/README.md) · [English](../en/README.md)

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE -palvelin

Dataregium on palvelin, johon rakennushanke kokoaa mallinsa, asiakirjansa ja
asiansa, niin että kaikki työskentelevät saman aineiston parissa ja näkevät saman
historian. Työskentelet sovelluksessa, esimerkiksi
[Dataspatiumissa](https://github.com/marwiss/Dataspatium) selaimessa; palvelimella
itsellään on sivut kirjautumiseen, lataamiseen ja ylläpitoon. Se noudattaa
buildingSMARTin avoimia **OpenCDE-rajapintoja**, joten mikä tahansa niitä
noudattava asiakas voi muodostaa yhteyden. Tietoturva tulee ensin.

![Ylläpidon yleiskatsaus: käyttäjät, hankkeet, asiakkaat, asiat ja asiakirjat, tietokantojen tila ja viimeisimmät tapahtumat](../images/admin-overview.png)

## Palvelimen käyttäminen

Mitään ei tarvitse asentaa: pyydä palvelimen ylläpitäjältä osoite ja tili, ja
kirjaudu Dataspatiumista tai muusta OpenCDE-sovelluksesta. Sovelluksen käyttö
kuvataan sovelluksessa itsessään. Palvelin päättää, kuka saa kirjautua ja mitä
kukin saa tehdä kussakin hankkeessa.

## Kokeile omalla tietokoneellasi

Se vie noin kaksikymmentä minuuttia ja vaatii Docker Desktopin tai Podman 5:n.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # kirjoittaa .env-tiedoston uusin salasanoin; tai kopioi .env.example
docker compose up -d --build  # tai: podman compose up -d --build
docker compose exec api opencde seed
```

Palvelin vastaa osoitteessa <http://127.0.0.1:8000>. `seed` luo demokäyttäjät ja
tulostaa heidän salasanansa kerran; kirjaudu osoitteessa `/signin` käyttäjänä
`admin` ja avaa `/admin`. `/docs` näyttää jokaisen kutsun ja antaa kokeilla niitä.
Dataspatiumin kanssa seuraa [pikaopasta](quickstart.md).

## Käyttöönotto

Jotta muut voivat käyttää palvelinta, se tarvitsee https-osoitteen ja tietokoneen,
joka on aina päällä. `uv run opencde init --public-url https://cde.example.org`
kirjoittaa tuotannon `.env`-tiedoston uusin salaisuuksin, ja `opencde doctor`
tarkistaa sen. Tuotanto ei käynnisty ilman https:ää ja tietokantojen salasanoja,
eikä mikään ole auki ennen kuin se on määritetty. Oppaat hakemistossa
[deploy/](deploy/) kattavat oman palvelimen Caddyn kanssa, nginxin takana,
tunnelin, Coolifyn ja vastaavat, AWS:n, Azuren ja Google Cloudin sekä
varmuuskopioinnin. Levykuva on `ghcr.io/marwiss/opencdeserver` (amd64 ja arm64,
skannattu ja SBOM:n kanssa), ja jokainen asetus selitetään tiedostossa
[.env.example](../../.env.example).

## Tasot

Palvelin tarjoaa yhden kolmesta tasosta, jonka `OPENCDE_TIER` valitsee; jokaisessa
tasossa on kaikki, mitä edellisessä tasossa on.

| Taso | Mitä siinä on |
|---|---|
| 1, Asiakirjat (`documents`) | Foundation API ja Documents API, tietosäiliöt, verkkoylläpito ja hankkeen vastuuhenkilön hankehallinta |
| 2, BIM ja GIS (`bim-gis`), oletus | Lisäksi BCF API 3.0 ja 2.1, tarkastussuunnitelmat, MCP-päätepiste tekoälylle, ja `OPENCDE_BIM_ENABLED`-asetuksella jokaisen IFC-latauksen tarkastus, vertailut, törmäystarkastelu, kokeiltavat ja hyväksyttävät muutosjoukot sekä versiot gitissä hankekohtaisesti |
| 3, Kokeellinen (`experimental`) | Lisäksi IFC-DB-moduuli, joka tekee jokaisesta IFC-mallista häviöttömän graafin Neo4j:hin tai Memgraphiin, kyselyineen, rakennusten yhdistämisineen ja geometriana glTF:nä |

Paikkatietomoduuli (`geo` asetuksessa `OPENCDE_MODULES`) tarjoaa GeoPackage- ja
GeoJSON-tiedostot OGC API – Features- ja Tiles-muodossa tasoilla 1 ja 2. Tasot 1 ja
2 pitävät kaiken PostgreSQL:ssä.

## Rakennusmallit ja BIM

Rakennusmalli ladataan IFC-muodossa. Tasolla 2 jokainen lataus tarkastetaan
IFC-skeemaa, buildingSMARTin sääntöjä ja hankkeen IDS-vaatimuksia vasten, ja
palvelin vertailee versioita, tekee törmäystarkastelun ja näyttää tilat. Muutokset
tulevat muutosjoukkoina ihmiseltä, Dataspatiumista tai tekoälyltä MCP:n kautta, ja
ne kokeillaan, hankkeen vastuuhenkilö hyväksyy ne ja ne yhdistetään väliin tulleisiin
muutoksiin; jokainen IFC-tiedoston versio on commit hankkeen git-repossa. Mallia
koskevat asiat kulkevat BCF:n kautta, näkymin jotka osoittavat rakennusosat. Tasolla
3 mallista tulee häviötön graafi kyselyjä ja geometriaa varten.

![IFC-rakennusmalli 3D:nä Dataspatiumissa: talo, jossa on kolmetoista rakennusosaa](../images/byggnadsmodell.png)

## Digitaaliset kaavat

Lantmäterietin kansallisen määrittelyn Detaljplan 4.1 mukainen digitaalinen
asemakaava luetaan kahdeksi karttatasoksi, kaavaksi ja määräyksiksi, ja tarkastetaan
määrittelyn vaatimuksia vasten, sekä ominaisuustiedot että geometriat; virhe, joka
pysäyttäisi toimituksen kansalliselle paikkatietoalustalle, hylkää vaatimuksen, ja
määräysten sanamuoto tarkastetaan Boverketin kaavamääräysluetteloa vasten, kun
asennus on hakenut sen. Digitaalinen yleiskaava (översiktsplan) tallennetaan
asiakirjana ja avataan Dataspatiumissa. GeoPackage- ja GeoJSON-tasoista tulee OGC
API – Features -kohteita ja vektoritiiliä, ja hankkeen karttatasot voi koota
tietomalliksi.

![Digitaalinen asemakaava kaavakarttana Dataspatiumissa, käyttötarkoitusmääräyksin B, GATA ja NATUR](../images/detaljplan.png)

![Digitaalinen yleiskaava Dataspatiumissa: maan- ja vedenkäyttö, kehittämissuunta ja ilmastoon liittyvät riskit](../images/oversiktsplan.png)

## Tietosäiliöt

Jokainen asiakirja on myös tietosäiliö ISO 19650:n tarkoittamassa mielessä:
hankkeen mallipohjan mukainen tietotunniste, revisiot, jotka etenevät tilasta `wip`
tiloihin `shared` ja `published`, sekä päiväkirja siitä, kuka teki mitä. Tiimin
keskeneräisen työn näkee vain tiimi. Säiliöt muodostavat tietomalleja, kantavat
hankkeen, organisaation ja kiinteistön tietovaatimuksia, ja niitä voi hakea ja
lukita muokkauksen ajaksi. Kun hanke on valmis, se suljetaan ja luovutetaan
ylläpitoon. Mitään palvelimessa ei kutsuta ISO 19650 -yhteensopivaksi ennen kuin
sen tarkistuslista on rakennettu ja testattu.

## OpenCDE-rajapinnat

| Rajapinta | Mihin se on tarkoitettu |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Mitä rajapintoja palvelimella on, kirjautuminen OAuth2:lla ja PKCE:llä, ja kuka käyttäjä on |
| [BCF API 3.0 ja 2.1](https://github.com/buildingSMART/BCF-API) | Mallia koskevat asiat kommentteineen ja näkymineen |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Asiakirjojen ja niiden versioiden valinta, nouto ja lataus |

Palvelimen vastaukset testataan buildingSMARTin skeemoja vasten jokaisella
pushilla. Dataregiumin lisäykset ovat omannimisiä laajennuksia, joita niitä
tuntematon asiakas ei huomaa; kyvykkyysasiakirja `/.well-known/dataregium` kertoo,
mitkä ovat käytössä. Kun asiakas ja määrittely ovat eri mieltä, määrittely voittaa.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) on sovellus, Dataregium
palvelin. Saman tason sovellus ja palvelin toimivat yhdessä, ja ne julkaistaan
samana päivänä. Kaikki, mitä Dataspatium tekee, kulkee OpenCDE-rajapintojen ja
merkittyjen laajennusten kautta, joten mitään ei ole, mitä toinen asiakas ei myös
voisi käyttää. Ne asennetaan erikseen, eri lisensseillä.

## Tietoturva ja henkilötiedot

Salasanat, tunnisteet ja salaisuudet tallennetaan vain tiivisteinä, ja tunnisteet
ja istunnot vanhenevat ja palvelin siivoaa ne. Palvelin tallentaa tilit,
hankejäsenyydet, asiat, tiedostot ja versiot tekijöineen sekä tarkastuslokin; se,
joka ylläpitää palvelinta muille, on rekisterinpitäjä. Ylläpitäjä poistaa tilin
sivulla `/admin/users`. Haavoittuvuudet ilmoitetaan [SECURITY.md](../../SECURITY.md)
-tiedoston mukaisesti.

## Rajoitukset

- Se on beta: mitään ei ole vielä tarkastettu ulkopuolisesti.
- BCF API 1.0:aa ja BCFzip-vientiä ei ole palvelimella.
- IFC-DB-moduuli, ja se mihin vain graafi vastaa, kuuluvat tasolle 3.
- Paikkatietomoduuli lukee vain GeoPackagea ja GeoJSONia, ja tasoja voi vain lukea.
- Sivut ovat README:n seitsemällä kielellä; komentorivi ja rajapintojen virheilmoitukset ovat englanniksi.

## Dokumentaatio

- [Pikaopas Dataspatiumin kanssa](quickstart.md) ja [käyttöönotto](deploy/).
- [Asiakasopas](client-guide.md) asiakkaan rakentajalle,
  [ajettavine esimerkkeineen](../examples/) ja Python-kirjasto hakemistossa [client/](../../client/).
- [Arkkitehtuuri](architecture.md), [sanasto](glossary.md),
  [IFC-DB](ifc-db.md) ja [MCP-päätepiste](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) ja määrittelyversiot, joita vasten palvelin
  testataan, tiedostossa [spec/SOURCES.md](../../spec/SOURCES.md).

## Osallistuminen ja lisenssi

Ilmoita virheet ja toiveet *Issues*-osiossa GitHubissa, palvelimen version
(`/healthz`), asiakkaan ja epäonnistuneen kutsun `X-Request-ID`:n kanssa. Älä liitä
henkilötietoja tai salaisuuksia. Katso [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

Koodi noudattaa IfcOpenShellin käytäntöjä. Palvelin on lisensoitu GNU Affero
General Public License v3.0:n tai myöhemmän version alaisena ([LICENSE](../../LICENSE)),
ja asiakaskirjasto hakemistossa [client/](../../client/) LGPL-3.0-or-later-lisenssillä.
Määrittelytiedostot hakemistossa [spec/](../../spec/) ovat © buildingSMART International.
