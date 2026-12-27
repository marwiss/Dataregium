# Säkerhetskopiering och återställning

**Spara `.env` också, skild från kopiorna.** `DATAREGIUM_SECRET_KEY` finns inte i
någon kopia, och det är den som öppnar varje användares tvåstegsinloggning och
forgarnas token: med en annan nyckel behöver alla en återställningskod för att
logga in.

`dataregium backup KATALOG` skriver en mapp `KATALOG/dataregium-backup-<UTC-tid>/` med

| Fil | Innehåll |
|---|---|
| `nodes.jsonl.gz` | varje nod: etiketter och egenskaper, ett JSON-objekt per rad |
| `relationships.jsonl.gz` | varje relation, med start- och slutnod angivna genom sina unika nycklar |
| `store.jsonl.gz` | med PostgreSQL: varje tabellrad med serverns egna data, ett JSON-objekt per rad |
| `storage.tar.gz` | lagringskatalogen: dokument, snapshots, bitmaps, snippets |
| `git/<projektets id>.bundle` | med `DATAREGIUM_GIT_ENABLED`: varje projekts repo, alla refs |
| `manifest.json` | format, tid, serverversion, dialekt, antal, SHA-256 för varje fil |

Noder identifieras med schemats unika nycklar (`id`, `guid`, `project_id`, …),
aldrig med databasinterna id:n, så en säkerhetskopia tagen från Neo4j kan
återställas i Memgraph och tvärtom (ADR 0006). Databasen fortsätter köra under
säkerhetskopieringen; en kopia tagen medan uppladdningar pågår kan sakna
delarna av de uppladdningarna, vilket klienterna helt enkelt gör om. En
förhandskontroll, filen och rapporten, är borta efter ett dygn och kommer
aldrig med i en säkerhetskopia.

Med serverns egna data i PostgreSQL (`DATAREGIUM_STORE_URL`), som `dataregium init`
och Compose-filerna ställer in det, ligger dess rader i `store.jsonl.gz`, varje
rad `{"table": ..., "row": {...}}`, tabell efter tabell i ordningen för deras
främmande nycklar och alla från samma ögonblicksbild av databasen.
`nodes.jsonl.gz` och `relationships.jsonl.gz` håller då bara IFC-DB:s modeller,
och ingenting på en server utan graf (nivå 1 och 2). `manifest.json` anger
`postgres` i `store_dialect`, antalet rader i `rows`, databasens senaste
migrering i `store_migration` och `none` i `dialect` när det inte finns någon
graf. En server som har ett repo per projekt (`DATAREGIUM_GIT_ENABLED`) skriver
vart och ett som en bundle efter raderna, så att det rymmer varje commit de
nämner, med sin SHA-256 bland de andra och antalet i `repos`; återställningen
prövar var och en och gör projektets repo av den, och vägrar en kopia med repon
om inte `DATAREGIUM_GIT_ENABLED` är satt. Med `DATAREGIUM_GIT_FILES_KEPT_DAYS` tar
städrundan en gammal versions fil ur lagringen när dess repo har samma bytes
och den inte lästs på så många dagar (aldrig ett dokuments senaste version
eller en publicerad), och läser tillbaka den ur git när den behövs:
säkerhetskopian har då en sådan version bara i projektets bundle, så en
återställning behöver repona. Arkivet för en publicerad version som ingen har
signerat tas bort på samma sätt, när ett nytt arkiv får samma bytes, och görs
on när det laddas ner.

Med serverns egna data i en egen graf (`DATAREGIUM_STORE_GRAPH_URI`,
[ifc-db.md](../ifc-db.md)) håller en säkerhetskopia båda graferna i samma
filer, IFC-DB:s noder från IFC-grafen och resten från lagret, och
`manifest.json` anger lagrets dialekt i `store_dialect`. En återställning
lägger varje nod där dess etikett hör hemma, vilka grafer kopian än kom från,
så en kopia av en databas återställs i två och tvärtom; den vägrar om inte
båda är tomma eller `--force` ges, och utelämnar en relation mellan de två
slagen, som bara en databas från före ADR 0027 kan hålla.

## Återställning

```sh
dataregium restore KATALOG/dataregium-backup-20261105T031700Z           # till en tom databas
dataregium restore KATALOG/dataregium-backup-20261105T031700Z --force   # ersätt nuvarande innehåll
```

`restore` kontrollerar kontrollsummorna, vägrar en icke-tom databas utan
`--force`, gör filerna och repositorierna klara bredvid lagringen, lägger
tillbaka alla data och flyttar sedan in filerna. Med PostgreSQL lämnar en
återställning som vägras eller misslyckas servern som den var, även med
`--force`. Filerna och repositorierna som fanns där ligger kvar i
`replaced-<UTC-tid>` i `DATAREGIUM_DATA_DIR`, som du tar bort när du inte längre
behöver dem; disken måste rymma båda under tiden. Sessioner och tokens återställs också; kör
`dataregium revoke --all` efteråt om kopian är gammal eller kommer från en annan
server.

Till PostgreSQL tömmer `restore` serverns tabeller, eller gör dem på nytt för en
kopia från en annan migrering, lägger tillbaka raderna och kör de senare migreringarna över dem, allt i en
transaktion. En kopia från en äldre utgåva går alltså in också i en nyares
databas; en från en nyare utgåva vägras. Geodatamodulens tabeller, som ingen
kopia innehåller, töms. En grafs kopia återställs också i PostgreSQL:
serverns egna noder och relationer blir rader, och IFC-DB:s noder går till
grafen. Det som saknar plats i tabellerna vägras, allt i ett meddelande, och
ingen rad går in. En kopia som håller IFC-DB:s modeller kräver en server med
graf (nivå 3), och en kopia av PostgreSQL återställs inte i en graf.

## Krypterade säkerhetskopior

Med `DATAREGIUM_BACKUP_AGE_RECIPIENTS`, en eller flera publika nycklar för
[age](https://age-encryption.org) åtskilda med komman, skriver `dataregium backup`
varje säkerhetskopia som en fil, `dataregium-backup-<UTC-tid>.tar.age`, krypterad
till de nycklarna, och tar bort mappen den skrev först. Servern har bara de
publika nycklarna: den kan skriva en säkerhetskopia men inte läsa den, så varken
en kopia av volymen eller en stulen server röjer säkerhetskopiorna. Gör ett
nyckelpar någon annanstans än på servern och förvara den privata nyckeln där
(två nycklar på två ställen, om en kan gå förlorad):

```sh
age-keygen -o backup-key.txt          # den privata nyckeln: aldrig på servern
age-keygen -y backup-key.txt          # den publika nyckeln, age1…, till inställningen
```

Vid återställning anges den privata nyckeln; filen packas upp i en arbetsmapp
(`--work-dir`, annars systemets temporära mapp) som tas bort efteråt:

```sh
dataregium restore DIR/dataregium-backup-20261105T031700Z.tar.age --identity backup-key.txt
```

Imagen har `age`. Utan inställningen är säkerhetskopiorna vanliga mappar, som
förut; kryptera då volymen.

## I Docker Compose

`docker/compose.prod.yaml` kör en tjänst `backup` som anropar `dataregium backup /backups`
en gång om dagen och behåller de 14 nyaste mapparna, eller krypterade filerna, i volymen `backups`. Den
väntar på PostgreSQL och säkerhetskopierar den med de lagrade filerna och, i
nivå 3, grafens modeller. Kopiera den volymen någon annanstans (en annan värd,
objektlagring); en säkerhetskopia på samma disk som datat är bara en halv
säkerhetskopia. Administrationens första sida och `dataregium doctor` säger när
den senaste hela säkerhetskopian gjordes och varnar när den är mer än två dygn
gammal (`DATAREGIUM_BACKUP_DIR`, som den filen anger):

```sh
docker run --rm -v dataregium_backups:/backups -v "$PWD":/out alpine \
  tar czf /out/dataregium-backups.tgz -C /backups .
```

En installation som behållit det gamla projektnamnet har volymen som `kontroll_backups`.

För att återställa på en ny värd: lägg den gamla `.env` på plats, starta
stacken, kopiera en säkerhetskopiemapp till datavolymen, det enda stället i
containern som går att skriva i, och återställ den:

```sh
docker compose cp dataregium-backup-<UTC-tid> api:/data/
docker compose exec api dataregium restore /data/dataregium-backup-<UTC-tid> --force
docker compose restart api
```

## Från grafen till PostgreSQL

En installation från före PostgreSQL har serverns egna data i grafen. Den
flyttar till PostgreSQL med en säkerhetskopia och en återställning. En
säkerhetskopia som den här utgåvan skriver för med sig alla noder i serverns
egna data: de med en unik nyckel, och team, en versions publicering,
viewpointernas komponenter, provningarna, krocktesterna, sammanslagningarna och
anropsloggens poster efter de id servern gav dem. En säkerhetskopia från en
tidigare utgåva lämnar de senare och säger hur många noder den lämnade (`WARN …
nodes without a key were not exported`). Uppdatera därför först utcheckningen
och hämta den här utgåvans image (`build api` i stället för `pull api` för en
utcheckning som bygger sin egen), och skriv sedan, med den gamla `.env` och den
gamla stackens graf igång, säkerhetskopian till datavolymen, som den nya stacken
behåller, med den här utgåvans `dataregium backup` i en engångscontainer. Det
kommandot behöver `DATAREGIUM_TIER=experimental`, eftersom den här utgåvan har
serverns egna data i en graf bara i nivå 3. Imagens startkommando är `dataregium`,
så kommandot ges utan det, och containern körs som användaren 10001, som måste
kunna skriva i mappen (`/data` tillhör den). Ange utgåvan i `DATAREGIUM_IMAGE_TAG`,
eftersom den gamla `.env` kan ha den gamla:

```sh
DATAREGIUM_IMAGE_TAG=<release> docker compose pull api
DATAREGIUM_IMAGE_TAG=<release> docker compose run --rm --no-deps -e DATAREGIUM_TIER=experimental api backup /data/migration
```

Ta sedan bort `DATAREGIUM_STORE_GRAPH_URI` ur `.env` om
den är satt, och lägg till `DATAREGIUM_STORE_PASSWORD` (ett långt slumpat värde)
och `DATAREGIUM_TIER` i `.env`, och `COMPOSE_PROFILES=graph` för att behålla
IFC-DB:s modeller i nivå 3 (`DATAREGIUM_TIER=experimental`); eller flytta undan den
gamla `.env`, skriv en ny med `dataregium init` (`--tier experimental` för att
behålla IFC-DB:s modeller) och för över hemligheterna, som `DATAREGIUM_SECRET_KEY`
och `DATAREGIUM_GRAPH_PASSWORD`. Starta den nya stacken och återställ kopian:

```sh
docker compose up -d
docker compose exec api dataregium restore /data/migration/dataregium-backup-<UTC-tid>
```

Lägg till `--force` om den säger att databasen inte är tom. En säkerhetskopia av
en graf återställs i PostgreSQL som rader, och en säkerhetskopia av PostgreSQL
återställs inte i en graf.

## Testa din återställning

En säkerhetskopia du aldrig har återställt är en förhoppning, inte en
säkerhetskopia. Integrationstestet `tests/integration/test_backup.py`
återställer en kopia i en tom databas på både Neo4j och Memgraph, och
`tests/integration/test_postgres_cli.py` återställer kopior av PostgreSQL och
av en graf i PostgreSQL; gör samma sak en gång på en testinstans när
produktionen är uppsatt.
