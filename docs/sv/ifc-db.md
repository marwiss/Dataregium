# IFC-DB

Den valfria IFC-DB-modulen gör en uppladdad IFC-modell till grafdata, så att
komponenterna i en BCF-viewpoint kan kopplas till de byggnadsdelar de pekar
på, och så att frågor om modellen kan ställas i Cypher bredvid ärendena och
dokumenten.

Slå på den med `DATAREGIUM_IFC_DB_ENABLED=true` och installera extrapaketet
`ifc-db` (`uv sync --extra ifc-db`). Modulen hör till nivå 3
(`DATAREGIUM_TIER=experimental`): en server i en lägre nivå, som en utan inställningen,
vägrar starta med den på och namnger inställningen. Dess graf, Neo4j eller
Memgraph, håller modellerna, med PostgreSQL bredvid för serverns egna data som
standard ([nedan](#serverns-egna-data-skilda-från-ifc-grafen)); docker compose
startar grafen med `COMPOSE_PROFILES=graph` i `.env`. `dataregium init` skriver de
raderna och grafens inställningar med `--tier experimental`, med ett ja på dess
fråga om IFC-DB eller grafen, och med `--local`. Docker-avbildningen innehåller
extrapaketet som standard, bredvid `postgres` för PostgreSQL
(`ARG DATAREGIUM_EXTRAS="--extra postgres --extra ifc-db"` i Dockerfile); `ifc-db`
mer än dubblar dess storlek (ungefär 680 MB, eller 1,1 GB med buildingSMARTs
regler, mot 300 MB). Bygg med `--build-arg DATAREGIUM_EXTRAS="--extra postgres"`
för en slankare avbildning utan IfcOpenShell när modulen förblir avstängd.

Utan grafen, i nivå 2, kör `DATAREGIUM_BIM_ENABLED=true` (som `dataregium init`
skriver för `bim-gis`) kontrollerna av uppladdningar och förhandskontrollen,
diffen, krocktestet, rummen, bSDD och ändringssetens prövning och godkännande
på versionernas filer, med samma arbetsprocesser och samma rapporter som nedan,
och svarar med geometrin och med en byggdel och dess egenskaper ur filen.
Det som bara grafen svarar på är avstängt där och säger det: de andra namngivna
frågorna, sammanfogningen av en byggnad, det som inget GlobalId når
och GTIN som kopieras till viewpoints; ett godkännande jämför då nycklarna som
klienterna skrev.

Dess inställningar heter `DATAREGIUM_IFC_DB_*`.

Konverteringen, skrivningen av en fil och kontrollerna kommer från biblioteket
[IFC-DB](https://github.com/marwiss/IFC-DB), som Dataregium installerar från dess
repo vid en bestämd commit och vars README beskriver hur en modell lagras i
grafen. Serverns egen process använder den del som inte behöver IfcOpenShell;
extrapaketet `ifc-db` lägger till de arbetsprocesser som gör det.

## Vad som händer vid uppladdning

1. En Documents API-uppladdning slutförs (eller en fil laddas upp från
   urvalssidan, eller ett BCF-projektdokument postas) med ett `.ifc`- eller
   `.ifczip`-namn.
2. Servern skapar en `Conversion`-post (tillstånd `queued`) kopplad till
   projektet och startar en konvertering i bakgrunden, en i taget.
3. En separat arbetsprocess (`python -m ifc_db.worker`) läser
   filen. Den körs med en tidsgräns
   (`DATAREGIUM_IFC_DB_TIMEOUT_SECONDS`, 15 minuter), en adressrymdsgräns på
   POSIX (`DATAREGIUM_IFC_DB_MEMORY_MB`, 4 GiB) och ett tak för antalet
   entiteter (`DATAREGIUM_IFC_DB_MAX_ENTITIES`). En krasch eller en hängning
   dödar arbetsprocessen, inte servern. `.ifczip` packas upp med
   uppladdningens storleksgräns. Där Linux har Landlock (5.13 och senare)
   spärras den här arbetsprocessen och de andra nedan in till de filer de får
   och sin egen tillfälliga mapp, så att en fil som tar över IfcOpenShell inte
   kan öppna andra projekts filer eller serverns nycklar. Gherkin-reglerna
   spärras också in, med sin egen miljö att läsa och köra från, och likaså
   IfcMCP:s ändringar, som skriver i sin egen mapp så att servern flyttar in
   filen, också när en arbetare håller en stor arbetskopia mellan anropen;
   `dataregium doctor` säger om systemet har Landlock.
4. Posterna importeras i batchar av `UNWIND … CREATE` (portabel Cypher,
   ingen APOC). `Conversion` hamnar i tillståndet `done` med antal och
   `IfcProject`-guid, eller `failed` med ett fel.
5. En konvertering, en kontroll eller en provning som en stoppad server lämnat efter sig börjar om så snart servern
   är tillbaka. Medan en annan av serverns processer är igång väntar en som pågick tills dubbla tidsgränsen har
   passerat, eftersom den kan pågå där.

`dataregium seed` konverterar exempelmodellen på samma sätt när modulen är på.

## Kontroll av uppladdningar mot IFC-schemat

Varje `.ifc`- eller `.ifczip`-fil som laddas upp som dokumentversion kontrolleras
också mot IFC-schemat, med samma validerare som kontrollerar en skriven fil
([Skriva tillbaka en modell](#skriva-tillbaka-en-modell)): attributens typ och
antal, uppräkningar, inversa attribut, GlobalId och reglerna i EXPRESS-schemat.
Kontrollen körs i bakgrunden före konverteringen, i en arbetsprocess med samma
gränser. Som standard stoppar den aldrig en uppladdning: filen sparas som den kom,
vad kontrollen än hittar; ett projekt kan välja annorlunda ([nedan](#avvisa-filer-med-fel-och-kontrollera-en-fil-i-förväg)). Ett BCF-projektdokument kontrolleras inte, eftersom det
saknar metadata. `DATAREGIUM_IFC_DB_VALIDATE_UPLOADS=false` stänger av kontrollen.

Resultatet finns i versionens metadata, som varje klient för Documents API kan läsa:

| Post | Typ | Värde |
|---|---|---|
| `ifc_validation_status` | `string` | `pending` tills filen är kontrollerad, sedan `passed`, `warnings` när varje anmärkning är en varning, `issues` när minst en är ett fel, eller `unknown` när den inte gick att kontrollera |
| `ifc_validation_issues` | `integer32` | Hur många anmärkningar filen har |
| `ifc_validation_checked_at` | `date-time` | När den kontrollerades |
| `ifc_validation_ruleset` | `string` | Vad den kontrollerades med, ett värde per kontroll |
| `ifc_validation_not_run` | `string` | Bara när det finns några: de kontroller som inte gjordes eller misslyckades, som `ids` när versionen inte har prövats mot projektets IDS-dokument; statusen är de andras |
| `ifc_validation_report` | `url` | Var rapporten finns |

Rapporten är ett tillägg till Documents API. Varje medlem i projektet får den med
samma Bearer-token. När `status` är `unknown` säger rapporten varför filen inte
kunde kontrolleras: `error_code` är `too_large`, `timeout`, `unreadable` (inte
IFC, eller skadad), `unavailable` eller `other`, och `error` har serverns ord på
engelska.

```http
GET /documents/1.0/documents/{document_id}/versions/{version_index}/ifc-validation
```

```json
{
  "status": "issues",
  "checked_at": "2026-11-07T10:05:25.123Z",
  "ruleset": "IfcOpenShell 0.9.0.post1: schema and EXPRESS rules; ifc-gherkin-rules 893f827 with IfcOpenShell 0.8.6",
  "issue_count": 2,
  "error_count": 2,
  "truncated": false,
  "checks": [
    {"name": "schema", "state": "done", "ruleset": "IfcOpenShell 0.9.0.post1: schema and EXPRESS rules", "issue_count": 1, "rules_not_run": [], "documents": [], "specifications": []},
    {"name": "gherkin", "state": "done", "ruleset": "ifc-gherkin-rules 893f827 with IfcOpenShell 0.8.6", "issue_count": 1, "rules_not_run": [{"rule": "GEM004", "error": "FileNotFoundError"}], "documents": [], "specifications": []}
  ],
  "issues": [
    {
      "kind": "schema",
      "severity": "error",
      "message": "On instance:\n    #373=IfcWallStandardCase('1Xezbq735AdBO_4DerG66G',...)\n...\nRule IfcRoot.UR1:\n    The attribute GlobalId should be unique\n...",
      "step_id": 373,
      "global_id": "1Xezbq735AdBO_4DerG66G"
    },
    {
      "kind": "gherkin",
      "rule": "GEM111",
      "severity": "error",
      "message": "GEM111 - No duplicated points within a polyloop or polyline. ...",
      "step_id": 202,
      "ifc_class": "IfcPolyline",
      "root_global_id": "1Xezbq735AdBO_4DerG66G"
    }
  ]
}
```

Den listar upp till 10 000 anmärkningar, var och en med sin instans och, för en
rotad entitet, dess GlobalId, så att en modellvy kan hitta elementet. `kind` säger
vad som hittade anmärkningen: `schema`, `entity_rule`, `simpletype_rule` eller
`global_rule` i IFC-schemat, eller `gherkin` för en av buildingSMARTs regler,
vars kod står i `rule`. `checks` håller isär kontrollerna. Ett meddelande kan
citera en rad ur filen och kortas vid 1 000 tecken. Versionens sida i webbläsaren visar de första 100 anmärkningarna och
erbjuder hela rapporten som fil.

Många filer bryter redan mot någon regel när de kommer från sitt program: 12 av
26 exempelfiler gör det, en från Tekla med 5 711 anmärkningar. Att kontrollera en
exempelfil och dess skrivna kopia tog 3 till 66 sekunder tillsammans.

### buildingSMARTs ifc-gherkin-rules

När `DATAREGIUM_IFC_DB_GHERKIN_ENV` pekar ut en miljö för dem kontrolleras
uppladdningar också mot buildingSMARTs `ifc-gherkin-rules`: de normativa
reglerna och den branschpraxis som buildingSMARTs valideringstjänst kontrollerar
utöver schemat (ADR 0012).
De körs efter schemakontrollen, i samma slags arbetsprocess med samma gränser,
och så som regeluppsättningens egna tester kör dem: med behave och IfcOpenShell
0.8.6, som regeluppsättningens CI använder. På regeluppsättningens 722 testfiler
ger det det utslag som dess tester väntar sig för varenda en.

Reglerna får en egen miljö, eftersom en av deras hjälpfunktioner inte fungerar
med den IfcOpenShell 0.9 som Dataregium använder.
`python -m ifc_db.gherkin_install <mapp>` gör den av fastlåsta
nedladdningar, var och en kontrollerad mot sin SHA-256: regeluppsättningen vid
en bestämd commit, IfcOpenShells bygge av 0.8.6 för plattformen och
Python-paketen med sina hashar. Två små filer från IFC-DB ersätter
regeluppsättningens Django-delar, som bara skriver resultat till
valideringstjänstens databas.
Den publicerade avbilden utelämnar dem, eftersom de lägger till omkring 425 MB.
Avbilden med taggen `-gherkin`, som `latest-gherkin` eller `0.5.13-gherkin`, har
miljön i `/opt/gherkin` och låter `DATAREGIUM_IFC_DB_GHERKIN_ENV` peka på den,
liksom en avbild byggd med `--build-arg DATAREGIUM_GHERKIN=1`. Med docker compose
väljer `DATAREGIUM_IMAGE_TAG` eller `DATAREGIUM_GHERKIN=1` i `.env`.

Ett fynd av en regel är en anmärkning av sorten `gherkin`, med regelns kod, som
`IFC106`, och allvarlighetsgraden `error` eller `warning`. Regler för
branschpraxis varnar bara, och en fil vars anmärkningar alla är varningar får
statusen `warnings`, eftersom buildingSMARTs valideringstjänst håller en sådan
fil för giltig. En regel som kastade ett undantag i stället för att hitta något
saknar utslag och listas under `rules_not_run` i sin kontroll. Om reglerna inte
går att köra alls blir deras kontroll `failed`, och schemats kontroll står för
sig själv. Reglerna prövas upp till fyra åt gången när datorn har processorerna och
dubbelt så mycket minne ledigt som de behöver, annars en åt gången, med samma
fynd. Schemat och dess egna regler, rummen och en provnings snabba besked prövas
sida vid sida på samma sätt.

Ett fynd som pekar ut en instans har också dess klass i `ifc_class` och, i
`root_global_id`, GlobalId för den närmaste rotade entitet som når den: dess
eget för en rotad entitet, och för en `IfcPolyline` i konturen till en väggs
kropp, som GEM111 hittar, väggens. Den når instansen som IFC-DB:s sökvägar
gör, framåt genom attribut och bakåt genom inversa attribut. En arbetsprocess
läser båda ur filen, så modellen behöver inte vara konverterad, medan
`global_id` förblir instansens eget. Versionens sida visar klassen bredvid
instansen, och elementets GlobalId där instansen saknar ett, så att också en
klient kan peka ut elementet. Ett fynd som inte pekar ut någon instans står
kvar som det är, och ett vars instans ingenting når har bara sin klass.

Reglerna tar längre tid än schemakontrollen: på åtta exempelmodeller från 5
sekunder för den minsta till omkring 5 minuter för den största, och mellan en
halv och två minuter för de flesta.

### Information Delivery Specifications (IDS)

En version kontrolleras mot varje IDS-dokument i sitt projekt när någon publicerar eller delar den på servern,
inte varje gång den ändras (F301 a): ett dokument vars senaste version har ett namn som slutar på `.ids`, högst 50
(ADR 0015).
IFC-DB:s kontroll läser varje IDS säkert och lämnar den till IfcOpenShells
IfcTester, samma kontrollant som Dataspatium kör i webbläsaren, så att de två
ger samma utslag. Den körs efter de andra kontrollerna, i samma slags
arbetsprocess med samma gränser.

Den görs när en version publiceras, för sig, med sin container eller med en
informationsmodell, och när en container som ett krav av slaget `ids` gäller
delas. Är versionen inte prövad mot dokumenten som de är nu startar servern
kontrollen och svarar `409` med `reason` `checking`, `checks` `["ids"]` och
`Retry-After`; skicka begäran igen när den är klar. En förhandskontroll och en
beställd kontroll (`ifc-runs`) görs alltid mot dem. I alla andra rapporter har
kontrollen `ids` tillståndet `not_run` och listar dokumenten som gäller: `status`
säger då inget om dem. En ny version av ett IDS-dokument gör inte att någon modell
kontrolleras av sig själv.

Varje krav som ett element inte uppfyller blir en anmärkning av slaget `ids`,
med allvarligheten `error`, specifikationens identifierare eller namn i `rule`
och IDS-dokumentet i `document_id`. Det blir också en obligatorisk specifikation
som inte gäller något i filen, och ett element som en förbjuden specifikation
gäller. Rapportens kontroll `ids` listar dokumenten den använde, med version,
och varje specifikation med dess användning, utslag (`passed`, `failed` eller
`not applicable`), hur många element den gäller och hur många anmärkningar den
gav. Ett IDS-dokument som inte kan läsas, till exempel ett med en DTD, listas
under `rules_not_run` med skälet, och de andra kontrolleras ändå. Versionens
sida visar specifikationerna i en egen tabell.

IDS-filerna i de OIR och AIR som når projektet, högst 50 till, kontrolleras på samma sätt. En anmärkning från en
sådan anger kravet i `requirement_id` i stället för `document_id`, och kontrollen listar det med `level`, `title`
(kod och titel) och filens `sha256`.

### buildingSMART Data Dictionary (bSDD)

Med `DATAREGIUM_BSDD_ENABLED=true` kontrolleras en uppladdning också mot buildingSMARTs Data Dictionary, efter
IDS-kontrollen. En arbetsprocess läser filens hänvisningar dit: varje `IfcClassificationReference` vars `Location` är
en bSDD-URI, som `https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0/class/L-BD`, eller vars
`Identification` (`ItemReference` i IFC2X3) är en kod i den ordbok vars URI dess `Location` eller dess klassificering
har, med objekten den sitter på; varje egenskap i en egenskapsmängd vars `Specification` (IFC 4.3), eller
`Description` i ett tidigare schema, är URI:n för en egenskap i bSDD, som
`https://identifier.buildingsmart.org/uri/buildingsmart/ifc/4.3/prop/FireRating`, med objekten som dess mängd sitter
på; och egenskaperna i varje egenskapsmängd som heter `Pset_…` eller `Qto_…`. En annan arbetsprocess läser de
bSDD-URI:er som projektets IDS-dokument anger i `uri` på sina klassificerings- och egenskapsfacetter, en gång för
varje version av ett dokument och på samma sätt som IDS-kontrollen läser det. Servern frågar sedan bSDD:s API på
`DATAREGIUM_BSDD_API_URL` (`https://api.bsdd.buildingsmart.org`) om varje URI, med en tidsgräns för varje fråga
(`DATAREGIUM_BSDD_TIMEOUT_SECONDS`, 10 sekunder) och två nya försök när bSDD svarar 429 eller 5xx, och behåller varje
svar i minnet ett dygn (`DATAREGIUM_BSDD_CACHE_SECONDS`, 86400; 0 frågar varje gång), så att bSDD bara tillfrågas en gång
om en URI som flera filer eller IDS-dokument namnger. Inget som filen namnger hämtas: en URI går till bSDD:s API som
en parameter, och en på en annan värd än `identifier.buildingsmart.org` rapporteras i stället. Kontrollen är avstängd
som standard, eftersom den skickar URI:erna i filen och i IDS-dokumenten, och namnen på filens egenskapsmängder, till
bSDD; i produktion måste adressen vara https.

Allt den hittar är en varning av slaget `bsdd`, med klassificeringsreferensen, egenskapen eller egenskapsmängden i
`step_id`, GlobalId för ett av objekten den sitter på i `global_id` och objektets klass i meddelandet:

- en klassificeringsreferens vars klass eller egenskap bSDD inte känner till, med ordboken i `rule` och attributet som
  namnger den i `attribute`; en modell kan använda en ordbok som bSDD inte har publicerat;
- en egenskap vars `Specification` eller `Description` namnger en egenskap som bSDD inte känner till, med ordboken i
  `rule` och mängden och egenskapen i `attribute`, som `Pset_WallCommon.FireRating`;
- i en fil i IFC 4.3, en egenskapsmängd som bSDD:s IFC-ordbok (`buildingsmart/ifc/4.3`) inte har, eller en egenskap
  som den inte listar i den mängden, med mängden och egenskapen i `attribute`, som `Pset_WallCommon.Colour`;
- en URI i ett av projektets IDS-dokument som bSDD inte känner till, med ordboken i `rule`, dokumentet i
  `document_id` och dess specifikation och facett i meddelandet, men varken `step_id` eller `global_id`, eftersom den
  inte säger något om filen: den står i rapporten för varje fil som kontrolleras mot dokumentet, och prövningen av ett
  ändringsset räknar den aldrig till sina egna fynd.

bSDD publicerar bara den IFC-ordboken, så egenskapsmängderna i en fil i IFC4 eller IFC2X3, vars scheman definierar dem
på annat sätt, kontrolleras inte; och `Reference`, som IFC 4.3 ger nästan varje egenskapsmängd och bSDD utelämnar ur
dem alla, rapporteras inte. Kontrollens `ruleset` namnger bSDD:s värd och ordböckerna som filen och dess IDS-dokument
kontrollerades mot. Den läser högst 1 000 referenser, 1 000 egenskaper som namnger bSDD och 500 egenskapsmängder i en
fil, och 1 000 URI:er i ett IDS-dokument, och en varning säger till när en fil eller ett dokument har fler. Ett
IDS-dokument som inte går att läsa lämnas åt IDS-kontrollen, som rapporterar det. När bSDD inte går att nå, eller inte
svarar som dess API gör, är kontrollen `failed` med skälet i sitt `error`, och de andra kontrollerna står sig: att
bSDD inte går att nå är aldrig ett fel i modellen. Förhandskontrollen och prövningen av ett ändringsset gör också
kontrollen, och kapabilitetsdokumentet säger om den är på, som `bsdd` i `ifc_validation`.

### Rummen på varje våning

Med `DATAREGIUM_ROOMS_ENABLED=true` får rapporten för en uppladdning, en förhandskontroll och en prövning också rummen på
varje våning, funna ur dess väggar så som Dataspatium finner dem: en arbetsprocess kör kärnan i ifc-model-ops med
IfcOpenShell och shapely, efter kontrollerna och med samma gränser. En väggs mittlinje är dess `Axis`-representation,
som väggarna Dataspatium gör har, eller annars den långa axeln i dess kropps fotavtryck; ändarna fogas samman inom
halva våningens tjockaste vägg plus 0,05 m, och de mittlinjer som sluter minst 0,5 m² och 0,5 m i bredd bildar ett
rum. Rapportens `rooms` har varje våning, i höjdordning, med:

- `rooms`: varje rums `index` på våningen, dess `area` (m²) och `perimeter` (m) längs mittlinjerna, GlobalId för dess
  `walls` och dess `neighbours` efter index;
- `external`: väggarna längs rummens utsida, var och en med sitt `global_id`, `name`, sin `length` där och det
  väderstreck den vetter mot (`facing`, `N`, `NE` … `NW`), med norr från kartkonverteringen, annars `TrueNorth`,
  annars modellens y-axel, som `north` säger (`map`, `true_north` eller `model`);
- `dangles` och `dangling_walls`: de lösa väggändarna, `[x, y]` i meter i modellens plan, och deras väggar;
- `closed`: om våningen har ett rum och ingen lös ände;
- `walls`, `unread` och `unread_walls`: hur många väggar våningen har, och hur många och vilka som inte gav någon
  mittlinje;
- `tolerance`: hur långt isär, i meter, två ändar får vara och ändå fogas samman.

```json
"rooms": {
  "storeys": [
    {
      "storey": "Level 1", "elevation": 0.0, "closed": true,
      "rooms": [{"index": 1, "area": 60.0, "perimeter": 32.0, "walls": ["0iZ0AvLQ5C8f7TH4npBFwH", "…"], "neighbours": []}],
      "external": [{"global_id": "1pD0WEwnf1UeV30DigCQgn", "name": "North", "facing": "N", "length": 10.0}, "…"],
      "dangles": [], "dangling_walls": [], "walls": 4, "unread": 0, "unread_walls": [],
      "tolerance": 0.15, "north": "model"
    }
  ],
  "cut": false
}
```

Rummen är ett eget avsnitt och aldrig en anmärkning: de ändrar varken status eller antal, ett projekt som avvisar
filer med fel avvisar aldrig en fil för dess rum, och en prövning är `clean` eller `issues` hur dess rum än ser ut; de
är den tillämpade filens. Versionens sida visar en rad per våning med väggar. Listorna kapas vid 100 våningar, 500 rum
per våning och 200 poster i varje annan lista, och `cut` säger till, och en modell med fler än 2 000 väggar får inga.
När rummen inte går att hitta saknar rapporten `rooms`, och loggen säger varför (`ifc_rooms_failed`) utan det som
filen säger. Avstängt som standard; kapabilitetsdokumentet säger om det är på, som `rooms` i `ifc_validation`.

### Det den konverterade modellen visar

När modellen är konverterad får rapporten en egen kontroll, `graph`, med två slags anmärkningar. En instans som inget
med ett GlobalId når, framåt eller bakåt, är en varning av slaget `reachability`, med sitt STEP-id i `step_id` och sin
klass i meddelandet: bara det numret namnger den, som en placering som inget använder, så ett ändringsset kan peka ut
den bara med sitt STEP-id. Dataspatiums vakt för STEP-id:na, en lös `IfcDocumentReference` med namnet `StepIdGuard`
som håller det högsta id dokumentet har haft, är ingen sådan varning: den är lös med avsikt, och servern föreslår
aldrig att den tas bort. En produkt vars form geometripasset inte kunde bygga är en anmärkning av slaget `geometry`,
med sitt GlobalId. Ingen av dem avvisar filen: de kommer efter uppladdningen, och en varning ger statusen `warnings`.
Innan modellen är konverterad har rapporten ingen kontroll `graph`.
En instans som hålls med geometrin i ett STEP-block, som en lös punkt, listas inte:
kontrollen ser bara noderna.

### Avvisa filer med fel, och kontrollera en fil i förväg

En administratör kan kryssa i *Avvisa uppladdningar med valideringsfel* på
projektets sida (`block_on_validation_errors` i administrations-API:et).
Kontrollerna körs då innan filen blir en version, i uppladdningens avslut och
på uppladdningssidan, och en fil med ett eller flera fel avvisas med
`422 ifc_validation_failed`; varningar släpps igenom. Den avvisade filen finns
kvar ett dygn som förhandskontroll, och `report` i felet säger var rapporten
finns. En fil som inte alls kunde kontrolleras släpps igenom, som `unknown`, så
att en trasig validerare aldrig stoppar arbetet. Projektets IDS-dokument avvisar
ingen uppladdning: de gäller leveransen. En fil som godkänns
kontrolleras en gång: resultatet blir versionens, som om kontrollen hade körts
efteråt.

En ny version över 5 MB väntar inte på hela kontrollen när versionen före är utan fel: servern prövar det som ändrats,
och det som hänvisar till det, på några sekunder. Är inget fel där blir filen en version, `pending`, och hela
kontrollen följer efter; versionen publiceras inte förrän den är klar. Den prövar också reglerna för filen som helhet
och kan därför ändå hitta ett fel, och då står versionen som `issues`. Hittar den snabba kontrollen något, eller kan
den inte avgöra det, bestämmer hela kontrollen först, som ovan.

En fil som refererar till en post den inte har avvisas i alla projekt, ikryssat
eller inte, med `422 dangling_reference` (F287 a): IfcOpenShell läser en sådan
referens som ingenting, så att en placering, en form eller en
egenskapsuppsättning skulle gå förlorad utan ett ord. Kroppen listar varje
referens i `dangling`, med den refererande posten, attributet och det saknade
id:t, och om basversionen och den senaste har posten; `origin` säger om det är
den skickade filen (`upload`) eller serverns sammanfogning av den med den
senaste versionen (`merge`) som har dem. En avvisad uppladdning finns kvar ett
dygn som förhandskontroll på `report`.

Varje redaktör eller förvaltare kan också kontrollera en fil utan att göra den
till en version, med samma bearer-token och oavsett projektets inställning:

```http
POST /documents/1.0/projects/{project_id}/ifc-precheck
Content-Disposition: attachment; filename="model.ifc"
```

Kroppen är filen. Svaret är `202` med rapportens `url`, `pending` tills
kontrollerna är klara; sedan har den samma form som en versions rapport, med
filens namn och när förhandskontrollen går ut. Den som gjorde den och
projektets managers läser den, i ett dygn. Kapabilitetsdokumentet annonserar förhandskontrollen som `ifc_precheck`.

## Grafen

Varje entitet blir en `Entity`-nod som bär sin klass och alla sina
supertyper som etiketter, till exempel `Entity:IfcWallStandardCase:IfcWall:
IfcBuildingElement:IfcElement:IfcProduct:IfcObject:IfcObjectDefinition:IfcRoot`.

| Egenskap | Betydelse |
|---|---|
| `id` | `<modell-id>:<STEP-id>`, unikt |
| `model_id`, `step_id` | modellen och `#123`-numret i filen |
| `ifc_class` | den konkreta klassen |
| `GlobalId`, `Name`, `Description`, `Tag`, … | varje literalt attribut hos entiteten, med sitt IFC-namn |

Attribut som pekar på andra entiteter blir relationer namngivna efter
attributet, skrivna som varje relationstyp i grafen med versaler och
understreck vid ordgränserna:
`(:IfcRelDefinesByProperties)-[:RELATING_PROPERTY_DEFINITION]->(:IfcPropertySet)-[:HAS_PROPERTIES]->(:IfcPropertySingleValue)`.
Inversa attribut blir också relationer, så att båda riktningarna läses
naturligt: `(:IfcWall)-[:IS_DEFINED_BY]->(:IfcRelDefinesByProperties)`.
Select-värden packas upp (`IfcLabel('3')` blir `"3"`).

Inga noder som standard (`DATAREGIUM_IFC_DB_INCLUDE_GEOMETRY=false`):
representationsobjekt, representationer, profiler, placeringar och stilar; de
utgör merparten av en modell och är sällan vad en CDE-fråga behöver, och de finns
kvar som text i grafen, enligt Skriva tillbaka en modell. `IfcOwnerHistory` är en
nod bara för `IfcProject`.

## Varifrån metoden kommer

Omvandlingen följer IFC-Graph-metoden av Zhu, Wu och Lei: en nod per instans,
klasshierarkin som etiketter, literala attribut som egenskaper och attribut som
pekar på andra instanser, inversa attribut inräknade, som relationer namngivna
efter attributet. Prototypen från 2023 använde artikelns kod. Den här serverns
konvertering är nyskriven.

Junxiang Zhu, Peng Wu och Xiang Lei: "IFC-graph for facilitating building
information access and query". *Automation in Construction* 148 (2023), 104778.
[doi:10.1016/j.autcon.2023.104778](https://doi.org/10.1016/j.autcon.2023.104778),
öppet tillgänglig under CC BY 4.0.

Den skiljer sig från artikeln på dessa punkter:

- Geometri blir inte noder om det inte efterfrågas. Artikeln konverterar allt och
  nämner grafens storlek som en begränsning.
- Posterna skrivs i omgångar med `CREATE` från en separat process. Artikeln slår
  samman varje nod och relation, vilket söker efter dubbletter i grafen och går
  långsammare ju större grafen blir.
- Select-värden blir egenskaper på sin nod. Artikeln ger dem egna noder med en
  genererad identifierare.
- Flera modeller delar en databas och skiljs åt med `model_id`. Artikeln har en
  modell per databas.
- Relationstyperna skrivs med versaler, och kopian av GTIN till BCF-komponenterna
  är ett tillägg här.

Artikeln påpekar att dess graf förlorar ordningen i listor, eftersom en relation
inte säger var i en lista dess mål stod. Här säger `position` det.

## Skriva tillbaka en modell

Grafen rymmer hela modellen, och filen kan skrivas tillbaka från den: samma
instanser med samma id, och samma värden i samma ordning, alltså också samma
geografiska information.

```sh
uv run dataregium ifc-db export <modell-id> model.ifc            # skriv filen och validera den
uv run dataregium ifc-db export <modell-id> model.ifc --verify   # och jämför den med den uppladdade
```

Noderna är de som frågor behöver. Det de utelämnar skrivs ut som STEP och
komprimeras till text på `StepBlock`-noder som hänger på `Model`: det finns i
grafen men utom räckhåll för Cypher, och det kan inte ändras där. Det kan inte vara
egenskaper på produkterna, eftersom mycket av det delas mellan dem. Med
`DATAREGIUM_IFC_DB_INCLUDE_GEOMETRY=true` blir varje instans en nod i stället, till
flera gånger storleken och importtiden; frågor tog ungefär lika lång tid i
mätningarna.
En stilsatt post (`IfcStyledItem`) är alltid en nod, så att varje stil kan ändras, och `form_version` på `Model` anger vilken form grafen har (2 sedan IFC-DB:s utgåva 2026-11-10).

| I filen | I grafen |
|---|---|
| En referens | En relation med `position`, `[rad, kolumn]` i en lista av listor; inversa relationer har ingen |
| En referens till en instans i ett block | Dess id, som i `Representation__step: 1234` |
| Ett typat värde, `IFCLABEL('3')` | `NominalValue: "3"`, och `NominalValue__type: "IFCLABEL"` bredvid |
| En lista av listor av tal | JSON-text |
| Det som saknar enkel form, som en lista av typade värden | Märkt JSON, med `$json` som typ |
| Headern | `ifc_header` på `Model` |
| En instans i ett block | Text i ett `StepBlock` |

Filen skrivs från det grafen rymmer och kopieras inte, så en egenskap eller en
relation som ändras i grafen syns i den. En grafdatabas har inget schema att hålla
en ändring mot, så filen valideras mot IFC-standarden med IfcOpenShells validerare:
attributens typ och antal, uppräkningar, inversa attribut, GlobalId och reglerna i
EXPRESS-schemat. Filer som används bryter ofta redan mot någon regel, så det som
räknas är en anmärkning som den uppladdade filen inte har. Kommandot listar den då
och slutar med ett fel. `--no-validate` hoppar över detta. En export avbryts också
om ett block saknas.

Projektmedlemmar får filer genom Documents API, och det finns ingen annan väg ut ur
servern. En skriven fil som ska ersätta en modell laddas upp som en ny version av
sitt dokument, vilket också konverterar den.

Den här formen läses inte med IfcOpenShell, som här bara står för schemat.
IfcOpenShell ändrar vissa värden vid läsning (`.NULLENUM.` blir `$`, och `($,$)` blir
`()`), och filer från Tekla och Archicad har sådana. Därför läser arbetsprocessen
filen själv och refuserar det den inte kan läsa. ADR 0010 säger varför,
och ADR 0011 hur en fil valideras.

`--verify` frågar om de två filerna rymmer samma modell, enligt definitionen i
ADR 0009: ett till ett, värde för värde och utan tolerans, med
georeferensen namngiven i rapporten. Med `--geometry` byggs också varje produkts
mesh, och de jämförs bit för bit. Två valfria filer kan jämföras med
`python -m ifc_db.equivalence first.ifc second.ifc`.

Med `DATAREGIUM_IFC_DB_LOSSLESS=false` konverteras en modell på det äldre sättet: den läses
med IfcOpenShell, och det som inte är noder utelämnas helt. En sådan modell, liksom
en som konverterats av en tidigare version, kan inte skrivas tillbaka.

## Underhåll

Varje uppladdning av en IFC-fil lägger till en `Conversion` och en modell med sina entiteter,
så ett projekt som får nya versioner samlar på sig grafer som ingen frågar.
Kommandoraden listar och rensar dem; dokumenten och deras filer finns alltid
kvar:

```sh
uv run dataregium ifc-db list --project <projekt-id>
uv run dataregium ifc-db prune                     # misslyckade modeller, och färdiga modeller ersatta av en nyare
                                                # färdig version av samma dokument
uv run dataregium ifc-db prune --project <id> --all   # varje modell i ett projekt (en teststack, till exempel)
```

Köade och pågående modeller rensas aldrig. Frågor som vill ha en graf per
dokument bör själva välja den senaste färdiga modellen, eftersom äldre
versioner finns kvar tills de rensas:

```cypher
MATCH (:Project {project_id: $project})-[:HAS_CONVERSION]->(m:Conversion {state: 'done'})
WITH coalesce(m.document_id, m.bcf_document_guid) AS doc, m
ORDER BY m.version_index DESC, m.done_at DESC
WITH doc, collect(m)[0] AS latest
MATCH (e:IfcProduct {model_id: latest.id})
RETURN latest.file_name AS model, count(e) AS products
```

## Koppla BCF-komponenter

När en viewpoint skapas med komponenter får varje komponent vars `ifc_guid`
matchar `GlobalId` hos en byggnadsdel i någon av projektets importerade
modeller värdet av den konfigurerade egenskapen
(`DATAREGIUM_IFC_DB_GTIN_PROPERTY_SET=Reuse`, `DATAREGIUM_IFC_DB_GTIN_PROPERTY=GTIN`)
som `gtin`, när byggnadsdelen har en: servern slår upp GlobalId i modellen
genom IFC-DB:s `property_values` och sparar värdet på komponenten, och gör
ingen relation in i modellen; byggnadsdelen hittas genom sitt `GlobalId`. Samma
uppslag körs för varje befintlig komponent i projektet när en modell blir
färdigimporterad, så viewpoints som skapats innan modellen laddades upp, eller
medan den ännu konverterades, får också sina GTIN. Det är användningsfallet i
forskningsrapporten från 2023: en besiktning (BCF-ärende) som pekar på
byggprodukter identifierade med GTIN.

```cypher
// Vilka produkter pekar den här viewpointen på, och vilka GTIN har de?
MATCH (:Viewpoint {guid: $viewpoint})-[:HAS_COMPONENT]->(c:Component)
MATCH (e:IfcProduct {GlobalId: c.ifc_guid})
RETURN c.ifc_guid, e.Name, c.gtin
```

```cypher
// Rapportens fråga, direkt på modellen: GTIN för varje vägg.
MATCH (w:IfcWall)-[:IS_DEFINED_BY]->(:IfcRelDefinesByProperties)-[:RELATING_PROPERTY_DEFINITION]
      ->(:IfcPropertySet {Name: 'Reuse'})-[:HAS_PROPERTIES]->(p:IfcPropertySingleValue {Name: 'GTIN'})
RETURN w.GlobalId, w.Name, p.NominalValue
```

```cypher
// Varje ärende som berör en given byggnadsdel.
MATCH (:Component {ifc_guid: $guid})<-[:HAS_COMPONENT]-(v:Viewpoint)<-[:HAS_VIEWPOINT]-(t:Topic)
RETURN DISTINCT t.server_assigned_id, t.title, t.topic_status
```

BCF-tjänsten `files_information` visar importerade modellers
`IfcProject`-guid som `ifc_project`, vilket låter klienter fylla i filerna i
ärendets huvud.

## Namngivna frågor

En medlem i ett projekt ställer frågor till en versions modell med namn, med
samma bearer-token som för Documents API; fri Cypher förblir administratörernas
(ADR 0016).
Frågorna är IFC-DB:s katalog (`ifc_db.queries`), så en som läggs till i
biblioteket dyker upp här.
`GET /documents/1.0/documents/{id}/versions/{index}/ifc-queries` listar
frågorna med deras parametrar och kolumner och säger i `model_state` hur långt
konverteringen av modellen har kommit. `GET …/ifc-queries/{name}` ställer en
fråga, med parametrarna i frågesträngen, och svarar med kolumnerna och raderna,
varje rad en lista i kolumnernas ordning. I nivå 2, utan graf, besvaras `entity`,
`element-properties` och `changed-since` ur filen, med `409` och `Retry-After` medan den läses första gången;
`names` i `ifc_queries` säger vilka frågor servern har:

```http
GET /documents/1.0/documents/{id}/versions/1/ifc-queries/property?pset=Reuse&property=GTIN
```

```json
{"name": "property", "columns": ["global_id", "class", "name", "value", "type"],
 "rows": [["1Xezbq735AdBO_4DerG66G", "IfcWallStandardCase", "YVT-A", "3", "IFCLABEL"]],
 "truncated": false}
```

| Fråga | Parametrar | Vad den svarar på |
|---|---|---|
| `element-classes` | | Hur många element modellen har av varje klass |
| `elements` | `class` | Elementen av en klass, med den rumsliga struktur som innehåller vart och ett |
| `storeys` | | Våningarna, deras nivå som filen anger den och i meter (`elevation_m`, ur attributet eller placeringen som `elevation_source` säger), och hur många element och rum var och en rymmer |
| `spaces` | | Rummen, deras våning och deras netto- och bruttogolvarea |
| `areas` | | Nettogolvarean för varje vånings rum, summerad, med våningens nivå i meter |
| `materials` | `class` | Varje elements material: ett eget, eller dess skikts, listas eller beståndsdelars |
| `property` | `pset`, `property`, `class` | Värdet av en egenskap på varje objekt som har den, med dess IFC-typ |
| `element-properties` | `global_id` | Varje egenskap hos ett objekt, ur dess egna egenskapsuppsättningar och ur dess typs: uppsättningen, egenskapen, värdet och IFC-typen, och `source` (`occurrence` eller `type`) |
| `entity` | `global_id` | En rotad entitet: dess klass, varje literalt attribut och vad den refererar till och refereras av, var och en med IFC-attribut, STEP-id och klass |
| `site` | | Var byggnaden står: tomtens referenslatitud, -longitud och -höjd, och kartomvandlingen med sitt koordinatsystem (östlig och nordlig koordinat, höjd, vridning och skala) där modellen har en |
| `changed-since` | `since` | Vad som ändrats i dokumentet sedan en version: en rad per ändring i varje versions ändringsset fram till den här, eller en rad med `whole_file` för en version som laddats upp som hel fil; svaras ur versionerna, så den behöver ingen graf |

`class` namnger en IFC-klass, till exempel `IfcWall`, och tar med sig dess
underklasser: obligatorisk för `elements`, valfri för de andra. Ett svar rymmer
högst 10 000 rader, och `truncated` säger när det fanns fler; en fråga avbryts
efter 10 sekunder. Varje fråga börjar vid medlemmen och når modellen genom
projektet, läser bara och tar sina värden som parametrar. En version utan
modell, eller en som användaren inte får se, svarar 404, och en vars modell
fortfarande konverteras svarar 409. Kapabilitetsdokumentet annonserar frågorna
i `ifc_queries`.

## Ändringsset

En föreslagen ändring av en modell färdas som `bim_snippet` i ett BCF 3.0-ärende
(ADR 0021): `snippet_type` är `DataregiumIfcChangeSet`, `reference_schema` är
`GET /documents/1.0/ifc-changes/schema`, som vem som helst får läsa, och själva
snippeten laddas upp med `PUT …/topics/{guid}/snippet`, där servern håller den
till schemat och svarar `400` med vad som är fel. Ett nytt projekt tillåter
snippettypen; en administratör lägger till den bland ett äldre projekts värden.
Ett ändringsset anger sin basversion, vem som föreslog det, med AI-modellen och
verktygsanropet där en AI gjorde det, och sina ändringar, var och en på ett
attribut hos en instans. Instansen anges med ett GlobalId och en sökväg
från den rotade entiteten i IFC:s attributnamn med index, och med sitt STEP-id
bara när inget GlobalId når den. `set` ger attributet ett värde, `add` och `remove` ändrar en medlem i
ett aggregat, och `copy` begär en kopia av en instans som flera delar, som
annars ändras för alla. Ett värde är ett skalärt värde, en instans
(`{"step_id": 120}`, eller ett GlobalId med sökväg), ett typat värde
(`{"type": "IfcLengthMeasure", "value": 3.2}`), en uppräkning
(`{"enum": "NOTDEFINED"}`) eller en lista av dem. Kapabilitetsdokumentet
annonserar formen som `ifc_changes`. Vad ändringarna gör med modellen prövas när
förslaget prövas, nästa steg; i dag håller servern formen.

```json
{
  "schema": "https://cde.example/documents/1.0/ifc-changes/schema",
  "base": {"document_id": "…", "version_index": 3},
  "provenance": {"user": "anna", "ai_model": "claude-opus-5-5", "tool_call": "rename_element"},
  "changes": [
    {"guid": "1Xezbq735AdBO_4DerG66G", "attribute": "Name", "op": "set", "old": "Wall 1", "new": "Wall 1b"},
    {"guid": "1Xezbq735AdBO_4DerG66G", "path": "IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[2]",
     "attribute": "NominalValue", "op": "set", "new": {"type": "IfcLengthMeasure", "value": 3.2}}
  ]
}
```

Bara en `editor` eller en `manager` i projektet föreslår ett ändringsset (ADR
0028): en `contributor` som laddar upp ett, också till ett eget ärende, får
`403` med skälet, och inget sparas, medan en snippet av en annan typ laddas upp
som förut. Detsamma gäller ändringssetet som servern föreslår nedan.

`delete` tar bort en instans som pekas ut med sitt STEP-id och som inget refererar till, som en som inget GlobalId
når; en instans som något fortfarande refererar till hoppas över och nämns i prövningen. Servern föreslår själv ett
sådant ändringsset med `POST /documents/1.0/projects/{id}/ifc-unreachable` och versionen som `document_id` och
`version_index`: den gör ett ärende vars snippet tar bort varje instans som versionens kontroll `graph` finner utom
räckhåll, och ändringssetet prövas och godkänns som alla andra, så versionen det kom från behåller instanserna. Svaret
namnger ärendet, hur många instanser det tar bort och var prövningen finns; `404` när versionen inte har någon
konverterad modell, och `409` när inget i den är utom räckhåll. Kapabilitetsdokumentet listar åtgärderna i
`ifc_changes.ops` och adressen som `ifc_changes.unreachable_url`.

En version som servern skriver ur ett ändringsset behåller STEP-id:na som Dataspatium gör: när ändringen tar bort
filens högsta instans får den nya versionen en lös `IfcDocumentReference` med namnet `StepIdGuard` på nästa id,
vars `Identification` (`ItemReference` i IFC2X3) är det högsta id som basen hade eller dess vakter håller, så att
ingen skrivare ger ett borttaget id igen. En vakt som redan finns i filen står kvar, aldrig flyttad eller ändrad,
och av flera bara den högsta.

Ett ändringsset som gjorts med Dataspatiums skrivverktyg bär också deras operationer som `ops`, med `ops_form`
`dataspatium-tools/1`, så att nya element, raderingar och samband kommer med i förslaget. Varje operation anger sitt
verktyg som `tool` och har verktygets argument bredvid sig, längder i meter: `create_storeys_and_grid`, `define_type`,
`create_wall`, `create_slab`, `create_roof`, `create_opening`, `create_element`, `create_spaces`, `set_properties`,
`set_classification` (med `parents`, klasserna ovanför klassen, och `materials`, namnen på modellens material som
också klassas, bredvid `ids` eller i stället), `remove_classification` (också med `materials`), `assign`, `set_material`,
`edit_element`, `transform_elements`, `delete_elements`, `set_site`, `set_responsible_party`, `set_document`
(element som hänvisas till ett dokument utanför modellen, som detaljplanen en tomt ligger i; servern följer aldrig
dess `location`), `set_group` (utrymmen i en zon eller element i ett system, som en lägenhet eller ett värmesystem), `set_approval` (objekt under ett godkännande, som ett kontrollområde som släppts för byggnation, med status, nivå och datum; ingen person skrivs, eftersom vem som godkände står i serverns journal och signatur), `change_type` (element som får en annan typ av sin klass), `purge_unused` (typer, material och
profiler som inget använder tas bort, med `confirm`), `rotate_elements`, `mirror_elements`, `copy_elements` (varje
kopia får en ref, i den ordning elementen anges) och `edit_fill_type` (en dörr- eller fönstertyps karm och bågar
ändras på plats), och katalogens senare operationer, som `create_dormer`, `split_wall`, `split_space`, `create_footings`,
`create_assembly`, `array_elements`, `create_coverings`, `create_terrain`, `create_drawing`, `set_status`,
`create_phase`, `edit_type` (en skiktad typs skikt, namn eller fördefinierade typ ändras på plats, och dess element
anpassas till en ny tjocklek), `remove_properties`, `set_quantities` (mängder efter en egen mätmetod, i en egen
mängduppsättning), `compute_quantities` (basmängderna mätta på geometrin med IfcOpenShells ifc5d), `create_site`,
`create_grid`, `edit_grid`, `create_dimension` (ett mått skrivet som en IfcAnnotation DIMENSION), `create_spatial`
(varje rumsligt element IFC tillåter, under de föräldrar standarderna tillåter), `set_entity_attributes`
(explicita attribut på valfri instans efter filens schema, vägrat när steget bryter en regel i schemat som gällde före
det, och aldrig GlobalId, en klass eller STEP-id-vakten), `add_to_assembly` (befintliga element görs till delar av en
sammansättning eller en annan helhet), `create_group` (en grupp, ett system, en zon, ett distributionssystem eller en
krets, som modellens schema har dem), `create_port` (en anslutning på ett distributionselement), `connect_ports`
(två anslutningar kopplas ihop, flödet från källan) och `normalize_georeference` (platsens vridning och förskjutning
flyttas in i kartomvandlingen, som buildingSMART råder, eller en omvandling görs ur origos kartkoordinater):
operationerna i
katalogen i [ifc-model-ops](https://github.com/marwiss/IFC-Model-Ops) (1.145.0, ifc-model-ops 1.179.0), som kapabiliteterna listar som
`ifc_changes.ops_tools`. Katalogens operationer på ett typbibliotek (`append_type`, `update_type`, `lift_type`, `append_element` och `append_flat`)
namnger biblioteket med dess `id` ur `GET …/type-libraries`; servern öppnar bara de som den som föreslår når
från ändringssetets container, och vägrar alla andra med 400 på `library`, sagt likadant för varje orsak (ADR
0038). De är också MCP-skrivverktyg, bredvid `list_type_libraries`. Servern
prövar först varje operation som skrivverktygen prövar ett anrop, i ordning: verktyget ska göra den, inom sina
gränser (id, rum, längder, hörn, texter), och varje fält ska ha det värde verktyget ger det, eller null för dess
standardvärde; annars vägras ändringssetet med 400, med steget utpekat. En operation som servern inte har någon
kopia av verktyget för, och en som bär ett fält som katalogen lagt till ett äldre verktyg (som en väggs `base`, ett
bjälklags `slope` eller `angle` och `about` i `copy_elements`), prövas i stället mot katalogens eget schema och
gränser, med varje ref bland dem som getts före den; ett fält som lämnas null eller utelämnas får verktygets
standardvärde, som kärnan ger. Den kör
dem med kärnan i ifc-model-ops, samma kod som appen kör, ett låst beroende (ADR 0036), så att samma operationer ger samma modell i appen och
på servern, i filens enhet. Där filen har ägare får det som operationerna gör och ändrar kärnans egen ägarhistorik,
med servern som applikation och kärnans neutrala användare, aldrig en person; den som föreslog står i serverns
journal. Det som typ-,
vägg-, bjälklags-, tak-, öppnings- och elementoperationerna skapar heter `new-1`, `new-2` … i deras ordning, och så
gör varje rum som `create_spaces` eller `split_space` listar och varje kopia som `copy_elements` gör. `append_flat`, som hämtar en hel lägenhet ur ett bibliotek, också ett av äldre schema, ger så många som
lägenheten har rum i den filen: ett utkast säger lägenhetens egen ref och ingen efter den, och prövningens `created` säger alla. En operation anger ett element eller en typ med dess GlobalId, med dess
STEP-id bara där inget GlobalId når det, eller med en sådan ref, och en våning med dess namn. Ett ändringsset med
`changeset_id` (högst 200 tecken) får de GlobalId som dess operationer gör härledda ur det, så som ifc-model-ops
`derived_global_id` ger dem, så att appens förhandsvisning och serverns prövning ger ett element samma GlobalId; ett
som basen redan har gör att prövningen misslyckas och namnger det. MCP-ändpunktens ändringsset bär sitt handtag som
det. `create_wall` ger en
vägg dess mittlinje som en `Axis`-representation, och `create_spaces` gör rummen som väggarna sluter, funna så som
rapportens `rooms` finns, till utrymmen (`IfcSpace`) på sin våning, ur filen som den är vid det steget: vart och ett
med rummets kontur upp till nästa våning, `Qto_SpaceBaseQuantities` och fysiska utrymmesgränser mot väggarna längs
dess kant och mot dörrarna och fönstren i dem; en dörr eller ett fönster som görs senare i en sådan vägg gränsar också
mot utrymmet. `changes` får då vara tom: bredvid operationerna beskriver ändringarna vad operationerna gör med
befintliga instanser, så som appen fann det, för sammanfogningen, och en ändring som operationerna redan gjort räknas
som tillämpad. Kapabilitetsdokumentet annonserar formen som `ifc_changes.ops_form` och verktygen som
`ifc_changes.ops_tools`.

Ett steg med `copy_elements` eller `array_elements` gör högst `ifc_changes.max_copies` kopior, elementen gånger
våningarna eller de ytterligare platserna i raden; ett som skulle göra fler nekas med 400 och ges som flera steg.

`made_by` (valfritt, med `ifc_changes.made_by` i kapabiliteterna) anger bredvid operationerna vem som gjort var och en,
i deras ordning och lika många: `hand` (en person), `code` (kod som en person kört) eller `ai`. Annars vägras
ändringssetet med 400 och `field` `made_by`. `GET …/ifc-proposal` ger listan tillbaka, så att den som granskar ser vilka
steg en AI gjort, bredvid `steps`: när
prövningen är klar, serverns egen rad om varje operation, med värdena den ger (ett långt avkortat med ett
märke) och antalet element, och sedan om
varje ändring i `changes`, ur just de byte som tillämpades; de första 200, och sedan hur många som inte listas. Visa
dem som text: de citerar klienten. En snippet som bytts ut efter att den föreslogs varken prövas eller godkänns (409
`conflict`). Ett godkännande namnger prövningen som lästes (`…/approve?proposal_id=…`): utan den, och när ändringen
har föreslagits på nytt sedan dess, blir svaret 409 med `field` `proposal_id`. Det är klientens uppgift, som servern inte kan kontrollera: den når aldrig operationerna och
påverkar varken prövningen eller godkännandet.

```json
{
  "schema": "https://cde.example/documents/1.0/ifc-changes/schema",
  "base": {"document_id": "…", "version_index": 3},
  "provenance": {"user": "anna", "ai_model": "claude-opus-5-5", "tool_call": "create_wall,create_opening"},
  "ops_form": "dataspatium-tools/1",
  "ops": [
    {"tool": "create_wall", "storey": "Level 1", "start": [0, 0], "end": [6, 0], "thickness": 0.2, "height": 3},
    {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "fill": "door"}
  ],
  "made_by": ["hand", "ai"],
  "changes": []
}
```

`define_type` gör en väggtyp, bjälklagstyp, taktyp eller beklädnadstyp med materialskikt (vart och ett med material,
tjocklek, materialets kategori och skiktets roll), eller en pelar-, balk-, grundläggnings-, räckes-, dörr- eller
fönstertyp med material; en dörrtyp har sitt öppningssätt `operation` och en fönstertyp sin indelning `partitioning`,
båda med `width`, `height` och `lining_depth`, och IfcOpenShell ritar deras geometri. `create_wall`, `create_slab`,
`create_roof`, `create_opening` och `create_element` tar en sådan typ som `type`: elementet får typen och sin tjocklek
ur skikten, och en dörr eller ett fönster typens storlek och geometri, i liv med väggens vänstra sida eller, med
`side` `right`, dess högra. `create_element` gör de byggdelar som inte har ett eget verktyg: pelare, balkar, stänger,
grundläggning, pålar, beklädnader, räcken, skorstenar, solskydd, sanitetsdon, möbler och raka trappor, en `IfcStair`
med trapplopp och vilplan, och raka ramper, en `IfcRamp` med längd, höjd och vilplan, dess lutning angiven i
`Pset_RampFlightCommon`. En form är en rektangel, en cirkel, en kontur eller en stål- eller träprofil som IFC:s egen
profil: `i`, `l`, `u`, `t`, `rectangle_hollow` eller `circle_hollow`, med sina godstjocklekar och sin beteckning,
till exempel IPE 300, angivna i meter så som tabellerna ger dem, eller `type`, profilen som en pelar- eller
balktyp bär genom `define_type`s `profile`. En trappa svänger en kvarts eller halv varv över ett vilplan med `turn`,
`first` och `angle`, ett räcke löper längs en kant med `railing`, och `create_roof` gör brutna sadeltak (`gambrel`) och mansardtak (`mansard`) med
`lower_pitch` och `break`; `part_of` gör ett element till en del av ett annat, och `host` anger vad en beklädnad
täcker. `edit_element` ändrar en vägg, ett bjälklag, en öppning med dess dörr eller fönster, eller ett tak på plats,
så att det behåller sitt GlobalId. `create_wall` och `create_slab` tar `load_bearing`, de och `create_roof` `status`,
`assign` materialets `category`, en våning `description` och `long_name`, ett listat rum `number` och `room_type`, och
`set_site` ett `vertical_datum`; kartkonverteringen är i meter med filens enhet som Scale. Efter operationerna knyter
servern, som appen, ihop väggarna som möts, ger det som skapats eller ändrats basmängder och sätter `IsExternal` ur
topologin; det den inte kan göra blir en rad i `notes`. `set_properties` prövar en mängd som heter `Pset_` eller
`Qto_` mot IfcOpenShells mall för filens schema och avvisar en okänd egenskap, ett värde av fel typ och ett tal med
sin enhet; en egen mängd får inte börja så. Ett värde kan också vara en lista, gränser, en tabell, en referens eller en
sammansatt egenskap, av det slag mallen anger, och mängden kan läggas på material och profiler (`materials`,
`profiles`) bredvid eller i stället för `ids`. `transform_elements` flyttar en dörr eller ett fönster med sin öppning och
aldrig tomten, byggnaden eller en våning. I IFC4X3 har en våning sin höjd enbart i sin placering, och ett utrymme är
`SPACE`, aldrig `INTERNAL` eller `EXTERNAL` (buildingSMART:s regel IFC102).

`create_element` gör också en glasfasad, en `IfcCurtainWall` längs `curtain` (start, slut, höjd, bas, och fack och
rader efter antal eller avstånd), med sina profiler, tvärprofiler och paneler som delar, av en typ `curtain_wall` från
`define_type` med ramens och panelernas material och mått. `set_responsible_party` anger den organisation som svarar
för modellen, med sin roll i `IfcRoleEnum`, som en `IfcActor` tilldelad projektet; en persons namn kommer aldrig från
en AI. `delete_elements` tar med sig en helhets delar, och en tomt, en byggnad, en våning eller ett rum som
innehåller något tas bort bara med `contents`: `delete` tar med sig innehållet, och `move` lägger det i `container`,
eller i det närmaste som får hålla det. Från katalogen 1.48.0 lagar katalogen också
filer som andra program skrivit och flyttar det en modell innehåller (`merge_storeys`, `move_spatial`,
`rebase_coordinates`, `rebuild_as_extrusion`, `repair_geometry`, `join_walls`, `clip_elements` med flera).
`adopt_guids` och `renew_guids` ger objekt andra GlobalId, och ärenden, elementens status och tidigare versioner
behåller dem de hade: prövningen listar dem i `renamed` (`step_id`, `old`, `new`), så att en klient kan flytta det som
går efter det gamla. Den här servern tar `adopt_guids` bara med `pairs`, eftersom den inte öppnar någon tidigare
version som `library`. Ett fält som en operation inte har vägras, också när det är null.

Från katalogen 1.50.0 gör `create_elements` upp till 500 element av en och samma operation i ett steg: `common` har de
fält de delar och `items` ett objekt var med sina egna. Varje del kontrolleras som ett steg av den operationen, ger en
ref i sin ordning och får hänvisa till en tidigare dels; en del som inte går att göra gör att steget vägras.
`create_element` gör vilken klass som helst av `IfcElement`, och med `shape` null får elementet sin typs form eller bara
en plats. Katalogen skriver också tidplaner, kostnader och kalendrar. `set_units` ändrar projektets enheter: då berörs
varje objekt, så varje team vars del har något av dem får frågan om godkännande. Från katalogen 1.51.0 görs en trappas eller en ramps lopp också ett
i taget, som delar av en `IfcStair` eller `IfcRamp` med sin `predefined_type` och utan egen form.

Rummen får rumsgränser av första nivån med sina ytor, som
görs om när en vägg, ett bjälklag eller en dörr nära dem ändras.

Prövningen tillämpar först operationerna och sedan ändringarna, och räknar båda i `change_count`. En operation som
inte kan tillämpas är en anmärkning av slaget `op` med sitt index (`op`) och `tool`, med orden i appens kod, som kan
citera dess argument och filen; operationerna efter den och ändringarna tillämpas inte, som i appen. Prövningen ger
också `created`, GlobalId för varje skapat element efter dess ref, så att klienten kan para ihop sina egna, och
`notes`, vad en operation inte kunde göra i filens schema, eller lämnade ute och varför.

När IFC-DB-modulen är på prövar servern varje ändringsset när det laddas upp:
en arbetare tillämpar ändringarna på basversionens fil, resultatet går genom
de kontroller en uppladdning får (IFC-schemat och buildingSMARTs regler), och prövningen är `clean` när varje ändring kunde
tillämpas och ingen anmärkning är ny jämfört med basversionens rapport, annars
`issues`. `GET /bcf/3.0/projects/{id}/topics/{guid}/ifc-proposal` ger
tillståndet, hur många ändringar som tillämpades och de nya anmärkningarna, var
och en som i en versions rapport; en ändring som inte kunde tillämpas är en
anmärkning av slaget `proposal` som säger varför, utan att citera filen. När
prövningen är klar säger `may_approve` om den som frågar får godkänna, och
`approvers` vem som får det: `role` är `manager`, eller `team_responsible` med
gruppens namn i `team`, och `username` för en manager och den ansvarige.
`may_approve_reason` är `own_proposal` när den som frågar själv har föreslagit
ändringen och en annan person godkänner den (nedan), och `available` i
`approvers` är falskt när ingen annan i projektet får göra det. En ny
snippet ersätter prövningen, och prövningen följer med ärendet när det tas
bort. `ifc_changes` i kapabilitetsdokumentet säger om ändringsset prövas
(`tried`) och var prövningen finns (`proposal_url`).

Medan en prövning är `running` säger `quick` inom några sekunder vad själva ändringen bröt i IFC-schemat, också i en
stor modell: `ok`, `errors`, högst 50 `findings` som basen saknar, och hur många av filens `instances` som är
`checked`; `why` när bara den hela kontrollen kan säga det. Det godkänner inget: bara den hela kontrollen gör en
prövning `clean`, och bara en sådan prövning kan godkännas. En modell som inte ryms i minnet för den hela kontrollen
är `failed`, alltså inte kontrollerad, och behåller sin `quick`.

`GET /documents/1.0/documents/{id}/ifc-proposals` listar de ändringsset som
prövats mot ett dokument, för en medlem i dess projekt, nyast först: per rad
ärendets guid, titel och de första 200 tecknen av dess beskrivning,
prövningens tillstånd, basversionen, hur många ändringar setet håller, vem
som föreslog det, när prövningen slutade, versionen det blev där det
godkändes, och adresserna till prövningen (`proposal_url`) och dess
godkännande (`approve_url`). Ett förslag namnger sin bas från det ögonblick
det köas, så listan håller det före prövningen och när prövningen
misslyckades. `$top` och `$skip` bläddrar i listan som i BCF-listorna; en
lista servern kapat bär `X-Total-Count` och `Link: <…>; rel="next"`. `404`
för ett dokument medlemmen inte får se, och när IFC-DB-modulen är av.
Kapabilitetsdokumentet ger adressen som `ifc_changes.ifc_proposals_url`.

En hel IFC-fil kan också föreslås, när ett ändringsset inte kan säga allt (ett
tillägg, F204 a): ärendets `bim_snippet` har typen `DataregiumIfcFile`, och
`PUT …/snippet?base_document_id=&base_version_index=` laddar upp filen i STEP
som `application/octet-stream`, högst serverns `max_upload_bytes`, med
`ai_model` och `tool_call` i frågan där en AI gjorde den. Basen måste vara en
version av ett IFC-dokument i projektet (annars `400`). Filen kontrolleras som
den är, utan att något tillämpas, efter skyddsnätet för STEP-id:na mot basen;
prövningen säger `kind: "file"`, teamen är de vars delar det som skiljer från
basen rör, och `GET …/ifc-proposal/file` ger filen tillbaka till varje medlem.
Med repona ger prövningen sin `commit`, så att klienten kan jämföra den med
basen genom `ifc-diff?a={bas}&b={commit}`. Den godkänns som ett ändringsset.

En stor fil som skiljer sig från sin bas på några rader kan i stället gå som en
STEP-patch (ett tillägg, F282 a): ärendets `bim_snippet` har typen
`DataregiumIfcPatch` och `reference_schema`
`GET /documents/1.0/ifc-patch/schema`, som vem som helst får läsa, och
`PUT …/snippet` laddar upp patchen som JSON:

```json
{
  "form": "dataregium-ifc-patch/1",
  "base": {"document_id": "…", "version_index": 3, "sha256": "<versionens byte>"},
  "header": null,
  "lines": [[242, "#242=IFCWALL('1Xezbq735AdBO_4DerG66G',#32,'Vägg A',$,$,#190,#236,$,$);"], [250, null],
            [9001, "#9001=IFCLABEL('ny');"]],
  "result_sha256": "<hela filen den gör>",
  "provenance": {"ai_model": "…", "tool_call": "…"}
}
```

Servern tillämpar den på basversionens byte som servern ger dem, utan att
normalisera någon: `header`, där den inte är null, ersätter basens
HEADER-avsnitt, från `HEADER;` till dess `ENDSEC;`; `[id, text]` ersätter
instansen `#id`, från `#id=` (blanktecken får stå före `=`) till det `;` som
avslutar den utanför strängar och kommentarer; `[id, null]` tar bort den, med
radslutet efter där den står ensam på sin rad; och `[id, text]` för ett id som
basen saknar lägger till instansen före DATA-avsnittets `ENDSEC;`, i listans
ordning, var och en följd av basens radslut (dess första: CRLF eller LF). En
text är hela instansen på en rad med 7-bitarstecken (tabb och 0x20 till 0x7E,
med `\X2\`-escape), högst 1 MiB; listan har varje id en gång och högst
`max_patch_lines` (1 000 000). Filen den gör måste ha SHA-256 `result_sha256`,
och den föreslås, prövas och godkänns sedan som en hel fil; ärendets snippet
förblir patchen. `409 base_changed` när basens byte inte är de som
`base.sha256` anger, `422 invalid_patch` med `field` (till exempel `lines[17]`)
när patchen inte har sin form eller inte passar sin bas, och
`422 patch_mismatch` när filen den gör är en annan: klienten skickar då hela
filen. Förmågorna ger typen, formen och schemat som
`ifc_changes.patch_snippet_type`, `patch_form` och `patch_schema`.

Servern ger samma patch åt andra hållet, för en klient som har en version och vill ha en annan:
`GET /documents/1.0/documents/{id}/versions/{n}/ifc-patch?from={m}` är det som skiljer byten i version `n` från dem i `m`,
av samma dokument, med `provenance` null. `ETag` är `result_sha256` inom citattecken, så `If-None-Match` ger `304` till en
klient som redan har versionen, och svaret komprimeras för den som tar emot gzip. `409 no_patch` har ett `reason`:
`too_large` för en patch som är större än filen eller än 64 MiB, `too_many_lines` över `ifc_changes.patch_out.max_lines`, och
`not_exact` där formen inte kan ge filen byte för byte, till exempel för en som skrivits i en annan ordning: klienten
hämtar då filen. `404` när någon av versionerna saknas eller är dold för den som frågar.

En ny version av ett IFC-dokument kan gå som samma patch, utan ärende
(F284 a). Klienten börjar en uppladdning som Documents API beskriver den, med
dokumentets `document_id` för filen, och i stället för att be om
instruktionerna skickar den patchen som JSON till
`POST /documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}`,
där `session_id` är ledet i `upload_documents_url` före `/instructions` och
`session_file_id` det den angav. Patchens bas är en version av det dokumentet,
och den version filen anger som `base_version_index`, där den anger någon;
basens SHA-256 är versionens metadatapost `sha256`. Servern tillämpar patchen
och slutför filen som en uppladdning byggd på den versionen: de flyttade id:na,
sammanfogningen med versionerna sedan dess och kontrollerna är en uppladdnings,
`412 version_conflict` inräknad, och svaret är slutförandets, den nya
versionen, med eventuella mellanslag för att hålla förbindelsen före. Patchens
`provenance` blir versionens metadata `ai_model` och `tool_call`. Efter
`409 base_changed`, `422 invalid_patch`, `422 patch_mismatch` eller `413` är
filen som förut, och klienten ber om instruktionerna och laddar upp hela filen
i samma session. Förmågorna ger adressen som `ifc_changes.version_patch_url`.

En `manager` godkänner en ren prövning med `POST …/ifc-proposal/approve`:
den tillämpade filen blir basdokumentets nästa version, med
`base_version_index`, `change_set_id` (ärendets guid), `proposed_by` och
`approved_by` i sina metadata, och AI-modellen och verktygsanropet där en AI
föreslog den; svaret är den nya versionen som Documents API ger den, och den
konverteras och kontrolleras som en uppladdning. Ärendet får en kommentar med
versionens adress, en viewpoint som markerar de ändrade elementen, och
statusen `Closed` där projektet har det värdet.
`412 version_conflict` säger att dokumentet har gått vidare sedan basen och att
de två inte kunde sammanfogas (nedan); `409` att prövningen inte är ren, redan är
godkänd eller avslagen, eller har ett nytt fynd efter sammanfogningen. En AI
föreslår bara: godkännandet är en människas.

I ett projekt med `approval_by_another` godkänns ett ändringsset av en annan
person än den som föreslog det, också när en AI föreslog det i personens namn:
förslagsställarens eget godkännande får `403 own_proposal`. När ett teams
ansvarige har föreslagit ändringen av teamets del godkänner en `manager` den.
Förslagsställaren får fortfarande avslå det som hen annars hade fått godkänna,
för att ta tillbaka det. Ett nytt projekt har inställningen på, ett projekt som
gjordes före 0.5.8 har den av, och en `manager` ändrar den på projektets sida
eller med `PUT /manage/1.0/projects/{id}`; varje ändring står i granskningsloggen.
Ett projekt som `dataregium user create --project` gör åt en person har den av.

De som godkänner ett ändringsset kan också avslå det, när prövningen är klar och
vad den än fann (`may_reject`): `POST …/ifc-proposal/reject` med `proposal_id`,
prövningen som lästes, ett `reason` (`wrong_solution`, `incomplete`,
`conflicts`, `out_of_scope` eller `other`) och, om de vill, en `comment` på högst
2 000 tecken. Prövningen är sedan `rejected`, med `rejected_by`, `rejected_at`,
`reason` och `comment`, och ärendet får detsamma som en kommentar och förblir
öppet: en ny snippet är ett nytt förslag. `409` har ett `reason`:
`already_approved`, `already_rejected` (det svarar också godkännandet med)
eller `not_ready` medan prövningen pågår; ett annat `reason` än de här är `400`
med `field` och de giltiga `reasons`. Kapabiliteterna ger `reject_url`,
`reject_reasons` och `max_reject_comment` under `ifc_changes`.

Där projektet har team listar prövningen i `teams` de team vars del av modellen
ändringssetet rör: det som specifikationerna i ett teams IDS-dokument gäller för, i
basens fil eller den ändrade. Ett ändringsset som rör ett enda teams del godkänns av
teamets ansvarige ensam, inte av en `manager`; ett som rör flera teams delar, eller
ingens, av en `manager`, och likaså ett vars delar inte kunde hittas (`teams_error`).

Med repona påslagna (`DATAREGIUM_GIT_ENABLED`, ADR 0030) är prövningens fil en
commit på förslagets gren, `refs/heads/proposals/<id>` med serverns eget id för
förslaget, på basversionens commit och med förslagsställaren som författare;
godkännandet är en sammanfogningscommit av projektets main och den commiten, med
den som godkände som committer och `Dataregium-Approved-By` i meddelandet, och
grenen tas bort. En gren vars prövning ersatts, eller försvunnit med sitt ärende,
tas bort i städrundan.

När dokumentet har gått vidare sedan basen sammanfogar IFC Three-Way Merge prövningens fil
med den senaste versionen, som en uppladdning på en äldre bas sammanfogas
([client-guide.md](client-guide.md)): de aktörer båda sidor skapat, som
serverns program i deras ägarhistorier, står en gång; den sammanfogade filen
kontrolleras mot den senaste versionens fynd, dess team tas fram på nytt, och den
blir versionen, med `merged_with_version_index` bredvid `base_version_index` i
metadatan. Prövningen ger då `merged_with_version_index`, och dess status, fynd
och team är den sammanfogade filens; ett nytt fynd ger `409`, och ändringssetet
föreslås igen på den senaste versionen. Sammanfogningen flyttar ändringssetets nya
instanser förbi den senaste versionens högsta STEP-id: den godkända prövningens
`renumbered` ger för varje flyttat id i prövningens fil, som sträng, dess id i
versionen (de 1000 första, `renumbered_count` därutöver), och versionen har dem i
`ifc_renumbered` som en uppladdning har; GlobalId:na i `created` står kvar.

Det båda sidor ändrat olika, och en placering båda flyttat, ger `412
version_conflict` med `conflicts`, `conflict_details` och `merge` överst i
kroppen, som för en uppladdning: nyckeln namnger instansen med dess STEP-id,
`#123.Name`, eller `#123` när ena sidan tagit bort den eller bytt dess klass, och
`conflict_details` ger per krock `key`, `guid` (instansens egen, där den har
en), `step_id`, `entity` (dess klass som schemat stavar den, `IfcWall`),
`attribute` och `op`, vad basen höll (`base`), vad den senaste
versionen håller (`theirs`) och vad prövningens fil håller (`ours`), i
ändringssetets värdeform, den senaste versionen (`version_index`), och
`change_index`, platsen i `changes` för den ändring som når samma instans och
attribut i basen, eller `null` för en krock som bara operationerna gjort;
STEP-id:na är basens, som en instans som krockar behåller i varje version. Filer
som inte kan sammanfogas som de är, och en server utan repona, ger
`["*"]`: klienten föreslår då ändringssetet igen på den senaste versionen. En
klient som inte kan skära ut en enda ändring ur sina operationer skickar dem
igen med de nycklar den ger upp i `keep_theirs`: servern prövar då ändringssetet
mot dokumentets senaste version och ger vart och ett av de attributen tillbaka
den senaste versionens värde efter operationerna och ändringarna. En ändring i
`changes` på ett attribut som en nyckel namnger lämnas ute som uppgiven, så att
klienten kan skicka sina ändringar som de var.

Sammanfogningen görs av [IFC Three-Way Merge](https://github.com/marwiss/IFC-3Way-Merge),
ur tillvalet `ifc-db`, i en arbetsprocess som spärras in som de andra. En fil av ett annat schema och en fil den inte kan läsa ger
`["*"]`. Där den ena sidan tagit bort en instans som
den andra ändrat ger `conflict_details` också `duplicate_if_kept`: de instanser hos
den sida som tog bort den som skulle få samma GlobalId om den fick stå kvar. Två
poster som skulle få samma GlobalId i den sammanfogade filen är en egen krock,
med `op` `duplicate`. Varje rad har `reason`, sammanfogningens slag av krock
(`attribute_conflict`, `class_changed`, `entity_deleted_and_modified`,
`required_entity_deleted` eller `duplicate_global_id`), så att en borttagen
instans som den andra sidan ändrat och en som den andra sidan fortfarande
refererar till kan skiljas åt; den senares rad anger den borttagna instansen,
dess klass och dess egen rad i varje fil.

Varje sida kan hålla en regel som den sammanfogade filen bryter: två användare
ger var sin vägg en `Pset_WallCommon`, och sammanfogningen skulle ha två. Efter
sammanfogningen prövar servern sex sådana band per objekt (en egenskaps- eller
mängduppsättning med ett namn, den rumsliga behållaren, typen, föräldern som
aggregerar eller nästlar det, en öppnings fyllnad och det element den gör hål
i, och materialet), och ett som den sammanfogade filen bryter och ingen av
sidorna bröt ger `412 version_conflict` med `origin: "merge"`. Nyckeln är
`<GlobalId>/<uppsättningens namn eller relationsklassen>`; raden anger objektet
(`step_id`, `entity`, `guid`), med `op` `tie`, `reason` `same-tie`,
`attribute` och `base` null, och `theirs` och `ours` de instanser som den
senaste versionen och uppladdningen förde med sig (`{step_id, entity, name}`,
för en uppsättning också `values`, dess fem första egenskaper som
`"<namn> = <värde>"`, med `values_count`). En sammanfogad fil som refererar
till poster den saknar ger `422 dangling_reference` med `origin: "merge"`. Den sammanfogade versionens metadata ger
`ifc_merge_encodings`, ett JSON-objekt per indata (`{"side", "encoding",
"certain", "mixed", "replaced"}`): `certain` false är en gissad kodning, och
`replaced` de byte som inte var tecken och står kvar som U+FFFD.
`ifc_merge_reencoded` räknar strängarna som skrevs i en annan form.
`ifc_merge_resolved` räknar ägarhistorikerna som sammanfogningen avgjorde
själv för den senaste versionen. Uppladdningens nya instanser får id över
dokumentets högsta STEP-id, inte bara över de tre filernas, så att ingen får
id:t av en instans som en tidigare version raderat; av två vakter
(`StepIdGuard`) behålls bara den högre. Kapabiliteterna säger
`git.merge_engine`, `ifc3way`.

En uppladdning eller ett ändringsset på en äldre bas som skrivits ut på nytt, med andra STEP-id för samma instanser, riktas in mot
basen först och sammanfogas sedan, i stället för att vägras med `["*"]`. Posterna får
basens id där de kan visas vara samma instanser: genom GlobalId, genom
referenserna från poster som annars är lika, och som lösa poster med samma text.
En post som inte kan paras blir en borttagen och en tillagd, så att en gissning
aldrig sammanfogas obemärkt. Den senaste versionen behåller alltid sina id.
`ifc_renumbered` ger då uppladdningens egna id och versionens, och
`ifc_merge_aligned` ger antalen som ett JSON-objekt, `{"pairs": {"globalId",
"references", "loose"}, "unpaired": {"base", "side"}, "blocked": {"base",
"side"}}`; det saknas när inget riktades in.

En version som bygger på en annan är en nod med sin förälder:
`parent_version_index` och en länk till förälderversionen, på en version
godkänd från ett ändringsset och på en uppladdning som angav
`base_version_index`. En version godkänd från ett ändringsset bär också
`approved_by`, `change_set_id` (ärendets guid) och själva ändringarna, som
`GET /documents/1.0/documents/{id}/versions/{index}/ifc-changes` ger i
schemats form, med basen och vem som föreslog och godkände den; en version
som laddats upp som hel fil svarar `404` där. Varje version är fortfarande en
hel fil, hämtad som förut; `dataregium ifc-db prune` tar bort äldre versioners
grafer, eftersom huvudversionen och kedjan av ändringsset säger vad som
ändrades.

### Modelleringsoperationer över REST (tillägg)

När kapabiliteterna säger `"enabled": true` i `model_ops` bygger en klient ett
ändringsset steg för steg under `/model-ops/1.0` (ADR 0036), med samma token
som Documents API, för en IFC-version i ett projekt där den får lägga till
dokument (`editor` eller `manager`):

- `POST /model-ops/1.0/change-sets` med `document_id` och `version_index`
  (`null` för den senaste) öppnar ett: `201` med dess `changeset_id`,
  `ETag: "0"` och `Location`. En användare har högst `max_open` (10) öppna;
  nästa blir `409 conflict` med `open`, de som finns. Ett ändringsset stängs 24
  timmar efter senaste användningen.
- `POST …/change-sets/{id}/steps` med `ops`, operationer ur katalogen
  `ops_tools` i den form ett ändringsset bär dem (`tool` och dess fält, `new-n`
  för det ett tidigare steg skapade), lägger till dem i ordning, högst
  `max_steps` (200) totalt. Var och en kontrolleras som MCP-ändpunktens
  skrivverktyg kontrollerar ett anrop; den första som inte är en sådan ger `400
  validation_error` med `field` `ops[i]`, och inget läggs till. Svaret ger varje
  stegs `index`, `tool` och `refs`; GlobalId:na kommer från provkörningen.
- ETag räknar stegen: `If-Match: "2"` på ett anrop som ändrar dem ger `412
  version_conflict` med `steps` när ändringssetet har ett annat antal.
  `DELETE …/steps/last` tar bort det sista steget; `DELETE …/change-sets/{id}`
  stänger det.
- `POST …/try` kör operationerna på basversionen, där inget behålls utom vad de
  gjorde: `202` med `status_url`, som `GET` besvarar med `state` (`running`,
  `done`, `failed`, och `none` igen när stegen ändras) och `result`: `applied`,
  `created` (ett GlobalId per ref), `objects`, `removed`, `notes`, `failed`
  (null, eller operationen som stoppade dem: `op` från 0, `tool`, `error`, och `global_id` för ett härlett GlobalId som
  basen redan har) och ändringarnas `problems`.
- `POST …/proposals` med `title` (och `description`) lägger ändringssetet på
  ett BCF-ärende som dess snippet, som i [Ändringsset](#ändringsset), samma
  ärende igen senare: `201` med `topic_guid` och `proposal_url`, provkörningen
  som en person godkänner. `mode: "commit"` är alltid `403`.

GlobalId:na som operationerna skapar härleds ur `changeset_id`, som
ifc-model-ops `derived_global_id` ger dem, så att provkörningen i `try`,
förslagets provkörning och en klients egen förhandsvisning skapar samma.
Ett ändringsset är bara dess användares: alla andra får `404`. Granskningsloggen
behåller `model_ops.opened` och `model_ops.proposed` med identifierare och antal.

## Jämföra två versioner

En medlem jämför två IFC-versioner element för element, med samma bearer-token
som Documents API: en version med en annan av samma dokument, eller med
`?other_document_id=` en version av ett annat dokument i projektet.
Arbetaren parar de rotade entiteterna efter GlobalId och svarar med `added`
(bara den andra har dem), `removed` (bara den här har dem) och `changed` (i
båda, med attribut som skiljer sig), varje element angivet med GlobalId,
klass, namn och våning, och för ett ändrat de sökvägar som skiljer sig med
gammalt och nytt värde: ett direkt attribut med sitt namn, en egenskap som
`Pset.Property`, `ObjectPlacement` (4×4-matrisen), `Representation` (ett
fingeravtryck av formen), `Container` (våningen) och `Type`. Samband och
egenskapsmängder vävs in i elementen de hör till, och varje lista håller högst
10 000 element. Varje versions skillnad mot IFC-versionen närmast
före räknas fram när versionen görs och behålls så länge den finns; andra
räknas fram på begäran, och en stor modell tar en stund. Versionens sida erbjuder samma jämförelse som listor, och
kapabilitetsdokumentet annonserar den som `ifc_diff`.

Två versioner av ett dokument vars GlobalId behåller sina STEP-id jämförs också
instans för instans, och svaret säger `by: "step"`: blanktecken och kommentarer
räknas inte, ett flyttal läses som `%.10g`, och appens `StepIdGuard` lämnas
utanför. Varje instans som lagts till, tagits bort eller ändrats förs till de
närmaste objekt som når den (en punkt i en profil till sin vägg, en egenskap
till objekten i sin mängd, ett samband till de objekt det tog in eller släppte),
och deras poster anger den: `step_ids` i b:s fil och `step_ids_removed` i a:s,
högst 1000 vardera, med `step_ids_count` eller `step_ids_removed_count` när de
kapats. Ett objekt vars jämförda sökvägar är lika men där en instans under det
ändrats står i `changed` utan attribut. En instans som inget objekt når, som en
ägarhistorik, står i `unplaced`, och en som fler än 100 objekt når, som en stil
eller en enhet, i `shared`, förd till inget av dem; var och en med sitt STEP-id,
sin klass, `side` (`a` eller `b`) och `change`, högst 10 000, med
`unplaced_count` eller `shared_count` när de kapats. När den ena filen är en
omexport (ett GlobalId med ett annat STEP-id), eller för två dokument, säger
svaret `by: "guid"` och har inga STEP-id. En version från innan servern avvisade
trasiga referenser jämförs ändå: det den saknar jämförs som ingenting, och varje
sådan referens står i `dangling` med sin `side`, som i avvisningen av en
uppladdning (högst 1000, `dangling_count` när listan kapats).

`unit_scale` säger hur många meter varje fils längdenhet är, den som talen i en `ObjectPlacement` står i. En ändrad
byggdel som har flyttats har `moved`: `vector` och `distance` i meter, och hur många grader den har vridits (`turned`).
En öppning, en dörr eller ett fönster har `host`, GlobalId för byggdelen den sitter i. `replaced` namnger de delar som
togs bort och lades till igen med ett annat GlobalId, `old` och `new`, och `why`: `place` är samma klass, plats och form;
i en fil där nästan alla GlobalId är nya säger `tag` och `name` vad som skilde dem åt i stället. De står i `removed`
och `added` ändå. `replaced_unsure` namnger de som troligen är samma del fast formen eller platsen också ändrats, med
`why` (`shape`, `moved` eller `name`) och `shared`, hur stor del av deras utrymme som båda tar upp; en människa får avgöra, och
`undrawn` räknar det som inte gick att pröva.
`unread` namnger de byggdelar där något inte gick att läsa, med `side` och `what`, och `nameless` de objekt som saknar ett
läsbart GlobalId och därför inte jämförs; fälten finns bara när det finns något att säga.

```http
GET /documents/1.0/documents/{document_id}/versions/{version_index}/ifc-diff/{other_index}
```

## Krocktest

En medlem jämför två IFC-dokumentversioner i ett projekt med avseende på
krockar, med samma bearer-token som Documents API:
`POST /documents/1.0/projects/{project_id}/ifc-clash` med de två versionerna,
läget (`intersection`: element som går in i varandra djupare än `tolerance`;
`clearance`: element närmare varandra än `clearance`, båda i meter) och, om man
vill, varje sidas IFC-klasser. Testet körs i en arbetsprocess bakom
konverteringskön; svarets `url` ger rapporten, `done` eller `failed` efter en
stund. Varje krock namnger båda elementen (dokument, version, STEP-id, GlobalId,
klass, namn, våning), sitt slag, djupet eller avståndet och punkten där det
mättes, i den form Dataspatiums egen krockkärna skriver, så att appen visar
serverns resultat som sitt eget. En beklädnad och det den täcker, som ett rör och
dess isolering, och en helhet och dess del, som endera filen relaterar dem, är ingen
krock. Element som ska rivas, med `Status` `DEMOLISH` i sitt eget `Pset_*Common` eller annars i typens,
helhetens eller, för en dörr eller ett fönster, väggens, utelämnas och räknas som `demolished`; `with_demolished` i begäran prövar också dem. Två delar av samma
klass som har nio tiondelar av den störres volym gemensam är troligen samma del två gånger, och deras krock har
`twin: true`; servern letar efter sådana par i högst en minut.

En helhet och dess delar (`IfcRelAggregates`), till exempel en vägg av reglar och skivor, en trappa eller en
takstol, räknas en gång mot samma element. Har helheten ingen annan kropp än delarnas blir deras krockar en krock på
helheten, med det största djupet eller det minsta avståndet bland dem, och `parts` listar delarna som träffades, var och
en med `side`, `global_id`, `class` och `name`. Har den också en egen kropp gäller dess egen krock, och `parts_left_out`
säger hur många av delarnas som utelämnats, på krocken och summerat i rapporten; en krock som bara en del har står kvar.
En axel, en låda eller en plansymbol är ingen kropp.

- En del hör till närmaste vägg, platta, tak, glasfasad, dörr, fönster, trappa eller ramp ovanför den, annars till den
  yttersta helheten. De är egna element: en dörr är ingen del av sin vägg.
- En helhet krockar inte med sina egna delar, på något djup, och inte med sin egen beklädnad (`IfcRelCoversBldgElements`).
- Två delar av samma helhet slås aldrig ihop, och deras krock står på dem. Den utelämnas när de bara ligger nära
  varandra, och när den ena är ett fästdon i det den fäster ihop, om det inte är ritat två gånger.
- `types` som namnger delarna ger delarna, och den som namnger helheten hittar den också när bara delarna har en kropp.
- En krock mellan två sådana helheter har `twin: true` bara när varje del i båda har sin dubblett i den andra.
- En typs delar säger hur dess förekomster är gjorda, och räknas inte.

`POST …/ifc-clash/{id}/topics` gör valda
krockar till BCF-ärenden med varsin viewpoint, bara på begäran.
Kapabilitetsdokumentet annonserar testet som `ifc_clash` när operatören har satt
`DATAREGIUM_IFC_DB_CLASH_ENABLED=true`; en rapport behåller högst
`DATAREGIUM_IFC_DB_CLASH_MAX_CLASHES` krockar.

```http
POST /documents/1.0/projects/{project_id}/ifc-clash
{"a": {"document_id": "…", "version_index": 1, "types": ["IfcWall"]},
 "b": {"document_id": "…", "version_index": 2, "where": {"storey": "Plan 1"}},
 "mode": "intersection", "tolerance": 0.002}
```

En sidas `where` avgränsar den utöver klasserna, och allt som anges gäller
samtidigt: `storey` och `system` med sina exakta namn, och `property` med
`set`, `name` och `value` (null för vilket värde som helst), eller `missing` för
elementen som saknar den. En text jämförs som den är, ett tal i filens enhet,
och elementets eget värde går före typens. Ett namn som modellen inte har gör
att testet misslyckas, och `error` nämner några som den har.

En klass i `types` står också för sina underklasser, så `IfcElement` är varje element. Ett namn som inte är en klass i
modellens schema gör att testet misslyckas. En sida utan element, eller utan något som har en form, ger `count` 0, och rapporten har då `empty` med sidan
och en `note`: inget prövades, vilket inte är detsamma som inga krockar.

### En byggdels historik

`GET /documents/1.0/documents/{document_id}/ifc-history/{guid}` följer en byggdel
genom dokumentets versioner efter dess GlobalId, för varje medlem: `steps` har
varje version som rörde den, den äldsta först, med vem som gjorde den och när,
och `change`: `added`, `changed` med attributen som skiljer sig från versionen
före, `removed`, eller `returned` när en tidigare version hade tagit bort den.
Versionens sida och jämförelsens visar samma sak.

Historiken sätts ihop av de sparade skillnaderna, som servern räknar fram i
bakgrunden, en i taget, även för versioner från innan den sparade dem. `waiting`
namnger versionerna som inte är jämförda ännu, och `untold` dem som inget säger:
en som inte gick att jämföra, eller vars version före den som frågar inte ser.
Kapabilitetsdokumentet annonserar den som `ifc_history`; den kräver serverns egna
data i PostgreSQL och når de 500 senaste versionerna.

## Tungt arbete på en modell

Att ändra eller kontrollera en stor modell tar mer minne än en webbläsare har.
En `editor` eller `manager` beställer det i stället av servern, med samma
bearer-token som Documents API: `POST /documents/1.0/projects/{project_id}/ifc-runs`.
Med `kind` `change` provas ett [ändringsset](#ändringsset) på sin
utgångsversion. Med `propose` false står det settet skulle göra bara i körningens
`trial`; med `propose` true och en `title` gör servern ett ärende med det, vars
prov en person godkänner som vilket annat som helst. Med `kind` `check` görs en
versions kontroller om och dess rapport förnyas. Ingen körning skriver en version
på egen hand.

Svaret är 202 med körningen och dess `Location`. Dess `state` är `queued`,
`running`, `done`, `failed`, `cancelled` eller `timed_out`, och `position` säger
hur många jobb på hela servern som ligger före: ett görs i taget, i samma kö som
kontrollerna av uppladdningar. `DELETE` avbryter en körning, även en som pågår.
Samma ändringsset en gång till ger den körning som redan finns.

- En körning ses av den som beställde den och av projektets `manager`.
- En person har högst tre körningar i ett projekt som inte är klara.
- En version får vara högst en åttondel av `DATAREGIUM_IFC_DB_MEMORY_MB`, och en
  arbetsprocess får ta högst `DATAREGIUM_IFC_DB_TIMEOUT_SECONDS`.
- En körning raderas efter sju dagar och finns inte i någon säkerhetskopia.

`GET …/ifc-runs` listar körningarna och säger först om den som frågar får
beställa en: `allowed`, eller `reason` med `off`, `tier` eller `role`, och
gränserna. Kapabilitetsdokumentet annonserar körningarna som `ifc_runs` med
`DATAREGIUM_IFC_RUNS_ENABLED=true`, som `dataregium init` skriver för en ny
installation med BIM-funktionerna; en befintlig lägger till den i sin `.env`. De
kräver serverns egna data i PostgreSQL. En administratör stänger av dem för ett
projekt på projektets sida.

```http
POST /documents/1.0/projects/{project_id}/ifc-runs
{"kind": "change", "propose": false,
 "change_set": {"schema": "https://cde.example/documents/1.0/ifc-changes/schema", "base": {"document_id": "…", "version_index": 3}, "ops": ["…"]}}

{"kind": "check", "document_id": "…", "version_index": 3}
```

## En byggnad in i en annan modell

En byggnad ur en modell kommer in i ett annat projekts modell som nästa version av
dess dokument; de två modellerna ändras inte. Modell A är en version i det här
projektet, modell B en version i vilket projekt som helst som anroparen är medlem i,
och båda ska vara konverterade, med samma schema och längdenhet.
`POST /documents/1.0/projects/{project_id}/ifc-merge/report` visar varje medlem av
båda projekten vad som skulle hända: hur många objekt och instanser som följer med,
objekten med ett GlobalId som båda har (`collisions`, med `same` och det `choice`
som gäller), sambanden som lämnas utanför för att de bara pekar ut ur byggnaden, och
A:s kontexter och placeringar som används. Där innehållet i ett sådant objekt
skiljer sig görs ett val för det: `a` behåller A:s, `b` sätter B:s i dess ställe, och
`new` behåller båda, B:s med ett nytt GlobalId; `default` ger ett val för alla.
En enhet av ett slag som A saknar, som en areaenhet, följer med in i A:s enheter och
listas i `units_added`; en enhet av ett slag som båda har måste vara densamma.

En `manager` i projektet startar sammanfogningen med `POST …/ifc-merge` och samma
kropp. Den körs som ett jobb i konverteringskön, och svarets `url` ger dess
tillstånd: `conflict` med objekten som ännu saknar val, `failed` med orsaken, eller
`done` med `version_index`, den nya versionen av A:s dokument. Den sammanfogade
modellen kontrolleras först mot A och B och får inte ha någon anmärkning som de
saknar; sedan skrivs den ut som nästa version, med A:s version som förälder och
`merged_from_document`, `merged_from_version` och `merged_building` i sin metadata,
och konverteras och kontrolleras som en uppladdning. A:s version måste vara
dokumentets senaste (annars 412 `version_conflict`). Kapabilitetsdokumentet
annonserar den som `ifc_merge`.

Där B:s schema eller längdenhet inte är A:s säger rapporten det (422), och en
`editor` eller `manager` förbereder först B med `POST …/ifc-merge/prepare` och `base`
och `other`: ett jobb som gör en kopia av B migrerad till A:s schema och med sina
längder i A:s enhet. När det är `done` gör dess `merge_id`, givet som
`other.prepared`, att kopian står för B i rapporten och sammanfogningen till
`expires_at`, ett dygn senare; sedan tar servern bort den. En annan enhet som skiljer
sig konverteras inte, och jobbet misslyckas med den.
Det som A:s schema saknar motsvarighet till, som IFC2X3:s IfcWindowStyle i IFC4X3
eller de ägarhistoriker IFC2X3 kräver, ger jobbet läget `conflict`:
`report.problems` listar varje problem med sin `key`, vad det rör och sina
`options` (`type`, `proxy`, `leave_out`, `polyline`, `owner`, `virtual`, `dated`,
`assignment`, `context`), och ett nytt `POST …/ifc-merge/prepare` med `resolutions`, det valda
alternativet per nyckel, gör kopian. Kopian kontrolleras sedan mot B: en med en
anmärkning som B inte hade görs inte, och jobbet blir `failed` med dem i `report.new`.

```http
POST /documents/1.0/projects/{project_id}/ifc-merge
{"base": {"document_id": "…", "version_index": 3},
 "other": {"project_id": "…", "document_id": "…", "version_index": 1},
 "building": "3AMeTOOFsdVLZuNV0$27s5", "choices": {"1Xezbq735AdBO_4DerG66G": "b"}}
```

## Arbetskopian

Bredvid arkivet kan servern hålla en arbetskopia: en andra graf, Memgraph i
minnet, dit huvudversionens modell för varje dokument också importeras
(ADR 0024). Arkivet behåller varje version och förblir sanningen; arbetskopian
håller en modell per dokument, den senast konverterade, och svarar på de
namngivna frågorna för den, så att en stor modell läses ur minnet.
`DATAREGIUM_WORKCOPY_GRAPH_URI` anger den (`DATAREGIUM_WORKCOPY_GRAPH_DIALECT`,
`_USER`, `_PASSWORD` och `_DATABASE` bredvid); överlägget
`docker/compose.workcopy.yaml` lägger Memgraph till vilken stack som helst,
opublicerad. En konvertering importerar samma poster i båda graferna i IFC-DB:s
dialektneutrala form, ersätter dokumentets tidigare modell i arbetskopian och
misslyckas aldrig på arbetskopians grund: en kopia som inte kunde göras
märks `failed` där och arkivet rörs inte. En modell som arkivet inte längre har
lämnar arbetskopian vid nästa städomgång. `GET …/ifc-queries` säger i
`workcopy` om versionens modell finns där, `/readyz` rapporterar
arbetskopians tillstånd utan att bero på den, och kapabilitetsdokumentet säger
i `ifcgraph.workcopy` om en är konfigurerad.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.local.yaml:docker/compose.workcopy.yaml
docker compose up -d
```

## Serverns egna data skilda från IFC-grafen

Servern håller sina egna data (konton, projekt, team, dokument och deras
versioner, ärenden, kommentarer och viewpoints, och sina jobb: kontroller,
förhandskontroller, provningar, krocktester, sammanslagningar och
konverteringar) skilda från IFC-grafen, som håller IFC-DB:s modeller
(`Model`, `Entity`, `StepBlock`); de två möts bara genom värden, som en
konverterings `model_id` och en komponents GlobalId (ADR 0027). Som standard
ligger serverns egna data i PostgreSQL (`DATAREGIUM_STORE_URL`, ADR 0029), som
docker compose startar bredvid grafen, och grafen håller bara modellerna. Den
Cypher på den här sidan som når projekt, konverteringar, viewpoints, komponenter
eller ärenden kräver serverns egna data i IFC-grafen, som före PostgreSQL: utan
`DATAREGIUM_STORE_URL` (i docker compose `DATAREGIUM_STACK_STORE_URL` satt men tom)
delar de IFC-grafens anslutning. `DATAREGIUM_STORE_GRAPH_URI`, som utesluter
`DATAREGIUM_STORE_URL`, ger i stället serverns egna data en egen graf, med
`DATAREGIUM_STORE_GRAPH_DIALECT` (`neo4j` som standard), `_USER`, `_PASSWORD` och
`_DATABASE` bredvid; produktion och den lokala miljön kräver lösenordet.
Lagret och IFC-grafen kan vara olika databaser i samma
produkt, två Neo4j eller två Memgraph, eller i olika produkter, som serverns
egna data i Neo4j och modellerna i Memgraph; Neo4j:s community-utgåva håller en
databas per server, så där är två databaser två servrar. IFC-DB-tjänsten
skriver modellerna till IFC-grafen och sina poster till lagret, och varje annan
rutt läser och skriver lagret. Kommandoraden öppnar lagret för det som rör
serverns egna data och båda för `seed`, `backup`, `restore`, `ifc-db prune`
och `ifc-db export`, och de två sista vägrar genast på en server utan graf;
`dataregium doctor` och sidan Inställningar kontrollerar båda, och `/readyz` säger
i `store` om lagret är `shared`, `ok` eller `unavailable`, med
`"store_dialect": "postgres"` för PostgreSQL, och är redo bara när båda svarar.
Utan graf (nivå 1 och 2) säger den `"graph": "none"` och är redo när PostgreSQL
svarar. En publicerad Bolt-port ([deploy/bolt.md](deploy/bolt.md)) och
administrationens graffråga når en graf var: porten IFC-grafen, frågan lagret,
och därför är frågan avstängd med PostgreSQL (ADR 0029). Servern flyttar inte
det en databas redan håller: sätt lagret på en ny installation, eller flytta
data med `dataregium backup` och `dataregium restore`. En säkerhetskopia av en graf
återställs till PostgreSQL som rader; en säkerhetskopia av PostgreSQL
återställs inte till en graf
([deploy/backup.md](deploy/backup.md#från-grafen-till-postgresql)).

```sh
# .env
DATAREGIUM_STACK_STORE_URL=
DATAREGIUM_STORE_GRAPH_URI=bolt://store-graph:7687
DATAREGIUM_STORE_GRAPH_DIALECT=neo4j
DATAREGIUM_STORE_GRAPH_USER=neo4j
DATAREGIUM_STORE_GRAPH_PASSWORD=<ett eget lösenord>
DATAREGIUM_STORE_GRAPH_DATABASE=neo4j
```

## Var byggdelarna är, och geometrin

Efter en konvertering kör servern IFC-DB:s geometriarbetare en gång över
filen (`python -m ifc_db.spatial`; `DATAREGIUM_IFC_DB_SPATIAL`, på som standard
med extrat): IfcOpenShell bygger varje byggdels form, och arbetaren skriver en
låda per byggdel i projektkoordinater och mesherna, varje delad mesh en gång.
Lådorna går in i grafen som punkterna `bbox_min`, `bbox_max` och `bbox_centre`
på byggdelens `Entity`, med ett punktindex på `bbox_centre` i arkivet och i
arbetskopian, så att en fråga hittar det som är nära en punkt eller inuti en
volym; `Model` bär `spatial_at`, `spatial_products` och `spatial_failed`.
Posterna sparas i lagringen, och `GET …/ifc-geometry` bygger en binär glTF ur
dem första gången den efterfrågas: varje delad mesh en gång, en nod per
byggdel som instansierar den med byggdelens matris, namngiven med sitt
GlobalId och med klass, STEP-id och våning i `extras`, under en nod per
våning, och en rot som vrider modellen från IFC:s Z upp till glTF:s Y upp.
`lod=box` ger lådorna i stället, en kub som varje byggdel instansierar, några
byte var; `classes` (IFC-klasser, kommaseparerade) och `storey` (ett GlobalId)
väljer byggdelarna. Filen sparas och kommer med en `ETag` för modellen och
filtren, så att `If-None-Match` besvaras med `304`. Geometripasset fäller
aldrig en konvertering: misslyckas det antecknar modellen `spatial_error` och
rutten svarar `404`; medan versionen ännu konverteras, `409`.
Kapabilitetsdokumentet annonserar det som `ifc_geometry`.

I nivå 2, utan graf, svarar samma adress ur filen. Första gången någon frågar om en version läser servern den i
bakgrunden och svarar `409` med `Retry-After` och `reason` `not_ready` tills det är klart; en fil som inte kan läsas
ger `404` med `reason` `final`. Byggdelarna har då också sitt `name` i `extras`, och våningarna `name` och
`elevation` i meter. Det som lästs sparas per projekt och innehåll, så att samma fil läses en gång, och tas bort
30 dagar efter att det senast användes eller med projektet. Det som kom ur en version som har en nyare efter sig
försvinner ett dygn efter att det senast användes; det läses på nytt när någon frågar, med `409` under tiden. `DATAREGIUM_IFC_DB_SPATIAL=false` stänger av geometrin.

```http
GET /documents/1.0/documents/{document_id}/versions/{version_index}/ifc-geometry?lod=full&classes=IfcWall,IfcSlab
```

```cypher
// Byggdelarna inom två meter från en vägg, i samma modell
MATCH (w:Entity:IfcWall {GlobalId: $guid})
MATCH (e:Entity {model_id: w.model_id}) WHERE e.bbox_centre IS NOT NULL AND e <> w
  AND point.distance(e.bbox_centre, w.bbox_centre) < 2.0
RETURN e.GlobalId, e.ifc_class, point.distance(e.bbox_centre, w.bbox_centre) AS distance ORDER BY distance
```

## Fråga från Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium), webbläsarklienten som
utvecklas tillsammans med den här servern, kör Cypher mot den här grafen
genom sin Neo4j-källa över Bolt (WebSocket på Bolt-porten) när operatören
exponerar databasen, som utvecklingsöverlagringen gör på `127.0.0.1:7697`.
Dess Dataregium-arbetsyta använder mönstren ovan (modeller, klasser,
komponenter genom `GlobalId`, den senaste färdiga modellen per dokument);
frågorna finns i Dataspatiums dokumentation (`docs/grafer.md`). En
produktionsserver publicerar inte Bolt; administrations-API:ts graffråga
(`DATAREGIUM_GRAPH_QUERY_ENABLED`, [client-guide.md §7](client-guide.md)) ger
administratörer läsande Cypher utan porten, men är avstängd när PostgreSQL
håller serverns egna data (ADR 0029). Appen ritar också
grafen, i sitt kort IFC-DB, genom den frågan eller över Bolt.

## Gränser och status

- En konvertering i taget; stora modeller köas. Konverteringar, kontroller och
  sammanslagningar delar kön: det en person eller en app har bett om går före
  de kontroller och konverteringar som följer av sig själva på en uppladdning.
  Exempelmodellen (248
  entiteter) importeras på ungefär en sekund; en arkitektmodell på 200 MB tar
  minuter.
- `Conversion` bär `state`, `entities`, `relationships`,
  `lossless`, `geometry`, `schema`, `ifc_project_guid`, tidsstämplar och `error`. Där en graf
  håller serverns egna data kan administratörer granska den i Neo4j Browser eller Memgraph Lab:
  `MATCH (c:Conversion) RETURN c.file_name, c.state, c.entities, c.error`.
- När ett projekt tas bort tas dess modellers entiteter bort med det.
- En modell kommer tillbaka identisk från båda databaserna upp till 224 496 instanser och
  19 MB, i varje form som mätts. Inget större har provats.
