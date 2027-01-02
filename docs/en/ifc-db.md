# IFC-DB

The optional IFC-DB module turns an uploaded IFC model into graph data, so
that a BCF viewpoint's components can be joined to the building elements they
point at, and so that questions about the model can be asked in Cypher next to
the issues and documents.

Turn it on with `DATAREGIUM_IFC_DB_ENABLED=true` and install the `ifc-db`
extra (`uv sync --extra ifc-db`). The module is tier 3
(`DATAREGIUM_TIER=experimental`): a server of a lower tier, as one without the setting,
refuses to start with it on and names the setting. Its graph, Neo4j or
Memgraph, holds the models, with PostgreSQL beside it for the server's own
data by default ([below](#the-servers-own-data-apart-from-the-ifc-graph));
docker compose starts the graph with `COMPOSE_PROFILES=graph` in `.env`.
`dataregium init` writes these lines and the graph's settings with
`--tier experimental`, with a yes to its question about IFC-DB or the graph,
and with `--local`. The Docker image includes the extra by default, beside
`postgres` for PostgreSQL (`ARG DATAREGIUM_EXTRAS="--extra postgres --extra ifc-db"`
in the Dockerfile); `ifc-db` more than doubles its size (about 680 MB, or
1.1 GB with buildingSMART's rules, against 300 MB). Build with
`--build-arg DATAREGIUM_EXTRAS="--extra postgres"` for a slimmer image without
IfcOpenShell when the module stays off.

Without the graph, in tier 2, `DATAREGIUM_BIM_ENABLED=true` (which `dataregium init`
writes for `bim-gis`) runs the checks of uploads and the precheck, the diff,
the clash check, the rooms, bSDD and the change sets' trial and approval on the
versions' files, with the same workers and the same reports as below, and answers
with the geometry and with an element and its properties from the file. What only
the graph answers stays off there and says so: the other named queries, the merge of a building, what no GlobalId reaches and the GTIN copied onto
viewpoints; an approval then compares the keys the clients wrote.

Its settings are named `DATAREGIUM_IFC_DB_*`.

The conversion, the writing of a file and the checks come from the library
[IFC-DB](https://github.com/marwiss/IFC-DB), which Dataregium installs from its
repository at a fixed commit, and whose README describes how a model is kept in
the graph. The server's own process uses the part that needs no IfcOpenShell;
the `ifc-db` extra adds the worker processes that do.

## What happens on upload

1. A Documents API upload completes (or a file is uploaded from the selection
   page, or a BCF project document is posted) with a `.ifc` or `.ifczip` name.
2. The server creates a `Conversion` record (state `queued`) under the
   project and starts a conversion in the background, one at a time.
3. A separate worker process (`python -m ifc_db.worker`) reads the
   file. It runs with a time limit
   (`DATAREGIUM_IFC_DB_TIMEOUT_SECONDS`, 15 minutes), an address-space limit on
   POSIX (`DATAREGIUM_IFC_DB_MEMORY_MB`, 4 GiB) and an entity cap
   (`DATAREGIUM_IFC_DB_MAX_ENTITIES`). A crash or a hang kills the worker, not
   the server. `.ifczip` is unpacked with the upload size cap. Where Linux has
   Landlock (5.13 and later), this worker and the others below are shut in to
   the files they are given and their own temporary folder, so that a file made
   to take over IfcOpenShell cannot open another project's files or the
   server's keys. The gherkin rules are shut in too, with their own
   environment to read and run from, and so are IfcMCP's edits, which write
   in their own folder for the server to move the file in, also when a worker
   holds a large working copy between the calls; `dataregium doctor` says
   whether the system has Landlock.
4. The records are imported in batches of `UNWIND … CREATE` (portable Cypher,
   no APOC). The `Conversion` ends in state `done` with counts and the
   `IfcProject` guid, or `failed` with an error.
5. A conversion, a check or a trial that a stopped server left behind starts over as soon as the server is back.
   While another process of the server is running, one that was under way waits until twice the time limit has
   passed, since it could be running there.

`dataregium seed` converts the sample model the same way when the module is on.

## Checking uploads against the IFC schema

Every `.ifc` or `.ifczip` file uploaded as a document version is also checked
against the IFC schema, with the validator that checks a written file
([Writing a model back](#writing-a-model-back)): the type and number of
attributes, enumerations, inverse attributes, GlobalIds, and the rules of the
EXPRESS schema. The check runs in the background before the conversion, in a
worker process with the same limits. By default it never stops an upload: the file
is stored as it came, whatever the check finds; a project can choose
otherwise ([below](#refusing-files-with-errors-and-checking-a-file-first)). A BCF project document is not
checked, since it has no metadata. `DATAREGIUM_IFC_DB_VALIDATE_UPLOADS=false`
turns the check off.

The result is in the version's metadata, which any Documents API client can read:

| Entry | Type | Value |
|---|---|---|
| `ifc_validation_status` | `string` | `pending` until the file is checked, then `passed`, `warnings` when every issue is a warning, `issues` when one or more is an error, or `unknown` when it could not be checked |
| `ifc_validation_issues` | `integer32` | How many issues the file has |
| `ifc_validation_checked_at` | `date-time` | When it was checked |
| `ifc_validation_ruleset` | `string` | What it was checked with, one value per check |
| `ifc_validation_not_run` | `string` | Only when there are any: the checks that were not made or failed, such as `ids` when the version was not tried against the project's IDS documents; the status is that of the others |
| `ifc_validation_report` | `url` | Where the report is |

The report is an extension of the Documents API. Every member of the project
gets it with the same Bearer token. When `status` is `unknown` the report says
why the file could not be checked: `error_code` is `too_large`, `timeout`,
`unreadable` (not IFC, or broken), `unavailable` or `other`, and `error` has the
server's words in English.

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

It lists up to 10,000 issues, each with its instance and, for a rooted entity,
its GlobalId, so that a model view can find the element. `kind` says what found
the issue: `schema`, `entity_rule`, `simpletype_rule` or `global_rule` of the
IFC schema, or `gherkin` for one of buildingSMART's rules, whose code is in
`rule`. `checks` tells the checks apart. A message may quote a line of the file
and is cut at 1,000 characters. The version's page in the browser shows the
first 100 issues and offers the whole report as a file.

Many files break a rule already as they come from their program: 12 of 26
samples do, one from Tekla with 5,711 issues. Checking a sample and its written
copy took 3 to 66 seconds together.

### buildingSMART's ifc-gherkin-rules

When `DATAREGIUM_IFC_DB_GHERKIN_ENV` names an environment for them, uploads are
also checked against buildingSMART's `ifc-gherkin-rules`: the normative rules
and the industry practice that buildingSMART's validation service checks beyond
the schema (ADR 0012).
They run after the schema check, in the same kind of worker with the same
limits, and as the rule set's own tests run them: with behave and IfcOpenShell
0.8.6, which the rule set's CI uses. On the rule set's 722 test files this gives
the verdict its tests expect for every one.

The rules get an environment of their own, since one of their helpers does not
work with the IfcOpenShell 0.9 that Dataregium uses.
`python -m ifc_db.gherkin_install <folder>` makes it from pinned
downloads, each checked against its SHA-256: the rule set at a fixed commit,
IfcOpenShell's build of 0.8.6 for the platform, and the Python packages with
their hashes. Two small files of IFC-DB's own replace the rule set's Django
parts, which only write results into the validation service's database.
The published image leaves them out, since they add about 425 MB. The image
tagged `-gherkin`, such as `latest-gherkin` or `0.5.13-gherkin`, has the
environment in `/opt/gherkin` and points `DATAREGIUM_IFC_DB_GHERKIN_ENV` at it,
as does an image built with `--build-arg DATAREGIUM_GHERKIN=1`. With docker
compose, `DATAREGIUM_IMAGE_TAG` or `DATAREGIUM_GHERKIN=1` in `.env` makes the choice.

A finding of a rule is an issue of the kind `gherkin`, with the code of the
rule, such as `IFC106`, and the severity `error` or `warning`. Rules of industry
practice only warn, and a file whose issues are all warnings gets the status
`warnings`, since buildingSMART's validation service holds such a file valid. A
rule that raised an exception, rather than finding something, has no verdict and
is listed under `rules_not_run` of its check. If the rules cannot run at all,
their check is `failed` and the schema's check stands alone. The rules are
tried up to four at a time when the computer has the processors and twice the
memory they need free, and one at a time otherwise, with the same findings.
The schema and its own rules, the rooms and a trial's quick word are tried side
by side in the same way.

A finding that names an instance also has its class in `ifc_class` and, in
`root_global_id`, the GlobalId of the nearest rooted entity that reaches it:
its own for a rooted entity, and for an `IfcPolyline` in the outline of a
wall's body, which GEM111 finds, the wall's. It reaches the instance as
IFC-DB's paths do, forward through attributes and backward through inverse
ones. A worker reads both from the file, so the model need not be converted,
while `global_id` stays the instance's own. The version's page shows the class
beside the instance, and the element's GlobalId where the instance has none, so
that a client too can point at the element. A finding that names no instance
stays as it is, and one whose instance nothing reaches has only its class.

The rules take longer than the schema check: on eight sample models from 5
seconds for the smallest to about 5 minutes for the largest, and between half a
minute and two minutes for most.

### Information Delivery Specifications (IDS)

A version is checked against every IDS document of its project when it is
published or shared on the server, not each time it is changed (F301 a): a document whose latest version has a name ending in `.ids`, at most 50 of them
(ADR 0015).
IFC-DB's check reads each IDS safely and gives it to IfcOpenShell's IfcTester,
the checker Dataspatium runs in the browser, so that the two give the same
verdict. It runs after the other checks, in the same kind of worker with the
same limits.

It is made when a version is published, by itself, with its container or with an
information model, and when a container that an `ids` requirement reaches is
shared. When the version is not tried against the documents as they are now, the
server starts the check and answers `409` with `reason` `checking`, `checks`
`["ids"]` and `Retry-After`; send the request again when it is done. A precheck
and an ordered check (`ifc-runs`) are always made against them. In every other
report the check `ids` has the state `not_run` and lists the documents that
apply: its `status` says nothing of them. A new version of an IDS document has
no model checked by itself.

Every requirement an element fails is an issue of the kind `ids`, with the
severity `error`, the specification's identifier or name in `rule`, and the IDS
document in `document_id`. So is a required specification that applies to
nothing in the file, and an element that a prohibited specification applies to.
The report's check `ids` lists the documents it used, each with its version,
and every specification with its usage, its verdict (`passed`, `failed` or
`not applicable`), how many elements it applies to and how many issues it gave.
An IDS document that cannot be read, such as one with a DTD, is listed under
`rules_not_run` with the reason, and the others are checked all the same. The
version's page shows the specifications in a table of their own.

The IDS files of the OIR and AIR that reach the project, at most 50 more, are checked the same way. A finding
from one names the requirement in `requirement_id` instead of `document_id`, and the check lists it with `level`,
`title` (code and title) and the file's `sha256`.

### buildingSMART Data Dictionary (bSDD)

With `DATAREGIUM_BSDD_ENABLED=true`, an upload is also checked against buildingSMART's Data Dictionary, after the IDS
check. A worker reads the file's references to it: every `IfcClassificationReference` whose `Location` is a bSDD URI,
such as `https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0/class/L-BD`, or whose `Identification`
(`ItemReference` in IFC2X3) is a code in the dictionary whose URI its `Location` or its classification holds, with the
objects it is on; every property of a property set whose `Specification` (IFC 4.3), or `Description` in an earlier
schema, is the URI of a bSDD property, such as
`https://identifier.buildingsmart.org/uri/buildingsmart/ifc/4.3/prop/FireRating`, with the objects its set is on; and
the properties of every set named `Pset_…` or `Qto_…`. Another worker reads the bSDD URIs that the project's IDS
documents give in the `uri` of their classification and property facets, once for each version of a document, reading
it as the IDS check does. The server then asks bSDD's API at `DATAREGIUM_BSDD_API_URL`
(`https://api.bsdd.buildingsmart.org`) about each URI, with a time limit on each question
(`DATAREGIUM_BSDD_TIMEOUT_SECONDS`, 10 seconds) and two retries when bSDD answers 429 or 5xx, and keeps each answer in
memory for a day (`DATAREGIUM_BSDD_CACHE_SECONDS`, 86400; 0 asks every time), so that a URI that several files or IDS
documents name is asked about once. Nothing the file names is fetched: a URI goes to bSDD's API as a parameter, and
one on another host than `identifier.buildingsmart.org` is reported instead. The check is off by default, since it
sends the URIs of the file and of the IDS documents, and the names of the file's sets, to bSDD; in production its
address must be https.

Everything it finds is a warning of the kind `bsdd`, with the classification reference, the property or the set in
`step_id`, the GlobalId of one of the objects it is on in `global_id`, and that object's class in the message:

- a classification reference whose class or property bSDD does not know, with the dictionary in `rule` and the
  attribute that names it in `attribute`; a model may use a dictionary that bSDD has not published;
- a property whose `Specification` or `Description` names a property that bSDD does not know, with the dictionary in
  `rule` and the set and the property in `attribute`, as in `Pset_WallCommon.FireRating`;
- in a file of IFC 4.3, a set that bSDD's IFC dictionary (`buildingsmart/ifc/4.3`) does not have, or a property that
  it does not list in that set, with the set and the property in `attribute`, as in `Pset_WallCommon.Colour`;
- a URI of one of the project's IDS documents that bSDD does not know, with the dictionary in `rule`, the document in
  `document_id` and its specification and facet in the message, but neither `step_id` nor `global_id`, since it says
  nothing of the file: it is in the report of every file checked against the document, and the trial of a change set
  never counts it among its own findings.

bSDD publishes that one IFC dictionary, so the sets of an IFC4 or IFC2X3 file, whose schemas define them otherwise,
are not checked; and `Reference`, which IFC 4.3 gives nearly every set and bSDD leaves out of all of them, is not
reported. The check's `ruleset` names bSDD's host and the dictionaries that the file and its IDS documents were
checked against. It reads at most 1,000 references, 1,000 properties that name bSDD and 500 sets of a file, and 1,000
URIs of an IDS document, and a warning says when a file or a document has more. An IDS document that cannot be read
is left to the IDS check, which reports it. When bSDD cannot be reached, or does not answer as its API does, the
check is `failed` with the reason in its `error`, and the other checks stand: bSDD out of reach is never an error of
the model. The precheck and the trial of a change set make the check too, and the capabilities document says whether
it is on, as `bsdd` in `ifc_validation`.

### The rooms of each storey

With `DATAREGIUM_ROOMS_ENABLED=true`, the report of an upload, of a precheck and of a trial also gets the rooms of each
storey, found from its walls as Dataspatium finds them: a worker runs the core of ifc-model-ops with IfcOpenShell and
shapely, after the checks and with the same limits. A wall's centre line is its `Axis` representation, which the
walls Dataspatium makes carry, or else the long axis of its body's footprint; the ends are joined within half the
storey's thickest wall plus 0.05 m, and the centre lines that enclose at least 0.5 m² and 0.5 m across make a room.
The report's `rooms` holds every storey, by elevation, with:

- `rooms`: each room's `index` on the storey, its `area` (m²) and `perimeter` (m) along the centre lines, the
  GlobalIds of its `walls`, and its `neighbours` by index;
- `external`: the walls along the outside of the rooms, each with its `global_id`, `name`, `length` there and the
  compass sector it faces (`facing`, `N`, `NE` … `NW`), north coming from the map conversion, else `TrueNorth`,
  else the model's y axis, as `north` says (`map`, `true_north` or `model`);
- `dangles` and `dangling_walls`: the open wall ends, `[x, y]` in metres in the model's plan, and their walls;
- `closed`: whether the storey has a room and no open end;
- `walls`, `unread` and `unread_walls`: how many walls the storey holds, and how many and which gave no centre line;
- `tolerance`: how far apart, in metres, two ends may be and still be joined.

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

The rooms are a section of their own and never an issue: they change neither the status nor the counts, a project
that refuses files with errors never refuses one for its rooms, and a trial is `clean` or `issues` whatever its rooms,
which are those of the applied file. The version's page shows a row per storey with walls. The lists are cut at 100
storeys, 500 rooms a storey and 200 entries in every other list, with `cut` saying so, and a model with more than
2,000 walls gets none. When the rooms cannot be found, the report has no `rooms`, and the log says why
(`ifc_rooms_failed`) without what the file says. Off by default; the capabilities document says whether it is on, as
`rooms` in `ifc_validation`.

### What the converted model shows

Once the model is converted, the report gets a check `graph` of its own, with two kinds of issues. An instance that
nothing with a GlobalId reaches, forward or backward, is a warning of the kind `reachability`, with its STEP id in
`step_id` and its class in the message: only that number names it, as with an unused placement, so a change set can
address it by its STEP id alone. Dataspatium's guard of the STEP ids, a loose `IfcDocumentReference` named
`StepIdGuard` that holds the highest id the document has had, is no such warning: it is loose by design, and the
server never proposes removing it. A product whose shape the geometry pass could not build is an issue of the kind
`geometry`, with its GlobalId. Neither refuses the file: they come after the upload, and a warning leaves the status at
`warnings`. Until the model is converted, the report has no check `graph`.
An instance kept with the geometry in a STEP block, such as a loose point, is not
listed: the check sees the nodes only.

### Refusing files with errors, and checking a file first

An administrator can tick *Refuse uploads with validation errors* on the
project's page (`block_on_validation_errors` in the administration API). The
checks then run before the file becomes a version, in the upload's completion
and on the upload page, and a file with one or more errors is refused with
`422 ifc_validation_failed`; warnings pass. The refused file stays for a day as
a precheck, and `report` in the error names where its report is. A file that
could not be checked at all goes through, as `unknown`, so that a broken
validator never stops the work. The project's IDS documents refuse no upload:
they are for the delivery. A file that passes is checked once: the result
is the version's, as if the check had run afterwards.

A new version above 5 MB does not wait for the whole check when the version before it has no errors: the server tries
what changed, and what refers to it, within seconds. When nothing there is wrong the file becomes a version, `pending`,
and the whole check follows; the version is not published before it is done. That check also tries the rules of the
file as a whole, so it may still find an error, and the version then says `issues`. When the quick check finds
something, or cannot tell, the whole check decides first, as above.

A file that refers to an instance it does not have is refused in every
project, ticked or not, with `422 dangling_reference` (F287 a): IfcOpenShell
reads such a reference as nothing, so a placement, a shape or a property set
would be lost without a word. The body lists each reference in `dangling`, by
the referring instance, the attribute and the missing id, with whether the base
version and the latest have it; `origin` says whether the file sent (`upload`)
or the server's merge of it with the latest version (`merge`) has them. A
refused upload stays for a day as a precheck at `report`.

Any editor or manager can also check a file without making it a version, with
the same bearer token and whatever the project's setting:

```http
POST /documents/1.0/projects/{project_id}/ifc-precheck
Content-Disposition: attachment; filename="model.ifc"
```

The body is the file. The answer is `202` with the report's `url`, `pending`
until the checks are done; then it has the form of a version's report, with the
file's name and when the precheck expires. Its author and the project's managers read it, for a day.
The capabilities document announces the precheck as `ifc_precheck`.

## The graph

Every entity becomes an `Entity` node carrying its class and all its
supertypes as labels, for example `Entity:IfcWallStandardCase:IfcWall:
IfcBuildingElement:IfcElement:IfcProduct:IfcObject:IfcObjectDefinition:IfcRoot`.

| Property | Meaning |
|---|---|
| `id` | `<model id>:<STEP id>`, unique |
| `model_id`, `step_id` | the model and the `#123` number in the file |
| `ifc_class` | the concrete class |
| `GlobalId`, `Name`, `Description`, `Tag`, … | every literal attribute of the entity, by its IFC name |

Attributes that point at other entities become relationships named after the
attribute, written like every relationship type in the graph in upper case
with underscores at the word boundaries:
`(:IfcRelDefinesByProperties)-[:RELATING_PROPERTY_DEFINITION]->(:IfcPropertySet)-[:HAS_PROPERTIES]->(:IfcPropertySingleValue)`.
Inverse attributes become relationships too, so both directions read
naturally: `(:IfcWall)-[:IS_DEFINED_BY]->(:IfcRelDefinesByProperties)`.
Select values are unwrapped (`IfcLabel('3')` becomes `"3"`).

No nodes by default (`DATAREGIUM_IFC_DB_INCLUDE_GEOMETRY=false`): representation
items, representations, profiles, placements and styles; they are most of a
model and seldom what a CDE query needs, and they are kept as text in the graph,
as under Writing a model back. `IfcOwnerHistory` is a node for the `IfcProject`
only.

## Where the method comes from

The mapping follows the IFC-Graph method of Zhu, Wu and Lei: one node per
instance, the class hierarchy as labels, literal attributes as properties, and
attributes that point at other instances, inverse attributes included, as
relationships named after the attribute. The 2023 prototype used the article's
code. This server's conversion is written anew.

Junxiang Zhu, Peng Wu and Xiang Lei: "IFC-graph for facilitating building
information access and query". *Automation in Construction* 148 (2023), 104778.
[doi:10.1016/j.autcon.2023.104778](https://doi.org/10.1016/j.autcon.2023.104778),
open access under CC BY 4.0.

It differs from the article in these ways:

- Geometry is no nodes unless asked for. The article converts everything and
  names the size of the graph as a limitation.
- Records are written in batches with `CREATE`, from a separate process. The
  article merges every node and relationship, which checks the graph for
  duplicates and slows down as the graph grows.
- Select values become properties of their node. The article gives them nodes
  of their own with a generated identifier.
- Several models share one database, told apart by `model_id`. The article
  keeps one model per database.
- Relationship types are written in upper case, and the copy of the GTIN onto
  BCF components is added here.

The article notes that its graph loses the order of lists, since a relationship
does not say where in a list its target stood. Here `position` says that.

## Writing a model back

The graph holds all of a model, and the file can be written back from it: the
same instances with the same ids, and the same values in the same order, so the
same geographic information too.

```sh
uv run dataregium ifc-db export <model id> model.ifc            # write the file and validate it
uv run dataregium ifc-db export <model id> model.ifc --verify   # and compare it with the uploaded one
```

The nodes are the ones queries need. What they leave out is written out as STEP
and compressed into text on `StepBlock` nodes that hang off the `Model`: it is
in the graph, but out of Cypher's reach, and it cannot be changed there. It cannot
be properties of the products, since much of it is shared between them. With
`DATAREGIUM_IFC_DB_INCLUDE_GEOMETRY=true` every instance becomes a node instead, at
several times the size and the import time; queries took about as long in
the measurements.
A styled item (`IfcStyledItem`) is always a node, so that every style can be changed, and `form_version` on the `Model` says which shape the graph has (2 since IFC-DB's release of 2026-11-10).

| In the file | In the graph |
|---|---|
| A reference | A relationship with `position`, `[row, column]` in a list of lists; inverse relationships have none |
| A reference to an instance in a block | Its id, as in `Representation__step: 1234` |
| A typed value, `IFCLABEL('3')` | `NominalValue: "3"`, and `NominalValue__type: "IFCLABEL"` beside it |
| A list of lists of numbers | JSON text |
| What has no plain form, such as a list of typed values | Tagged JSON, with `$json` as its type |
| The header | `ifc_header` on the `Model` |
| An instance in a block | Text in a `StepBlock` |

The file is written from what the graph holds, not copied, so a property or a
relationship changed in the graph shows up in it. A graph database has no schema
to hold a change to, so the file is validated against the IFC standard with
IfcOpenShell's validator: the type and number of attributes, enumerations, inverse
attributes, GlobalIds, and the rules of the EXPRESS schema. Files in use often
break a rule already, so what counts is an issue the uploaded file does not have.
The command then lists it and ends with an error. `--no-validate` leaves this out.
An export also stops if a block has gone missing.

Project members get files through the Documents API, and there is no other way
out of the server. A written file that is to replace a model is uploaded as a new
version of its document, which also converts it.

This form is not read with IfcOpenShell, which takes only the schema here.
IfcOpenShell changes some values on reading (`.NULLENUM.` becomes `$`, and `($,$)`
becomes `()`), and files from Tekla and Archicad have them. So the worker reads the
file itself, and refuses what it cannot read. ADR 0010 says why, and
ADR 0011 how a file is validated.

`--verify` asks whether the two files hold the same model, by the definition in
ADR 0009: one to one, value by value and with no tolerance, georeference
named in the report. With `--geometry` it also builds every product's mesh, and
compares them bit for bit. Any two files can be compared with
`python -m ifc_db.equivalence first.ifc second.ifc`.

With `DATAREGIUM_IFC_DB_LOSSLESS=false` a model is converted in the older way: read
with IfcOpenShell, and what is no node left out altogether. Such a model, like one
converted by an earlier version, cannot be written back.

## Housekeeping

Every upload of an IFC file adds a `Conversion` and a model with its entities, so a project
that receives new versions accumulates graphs nobody queries. The command line
lists and prunes them; the documents and their files always stay:

```sh
uv run dataregium ifc-db list --project <project id>
uv run dataregium ifc-db prune                     # failed models, and finished models superseded by a newer
                                                # finished version of the same document
uv run dataregium ifc-db prune --project <id> --all   # every model of one project (a test stack, for example)
```

Queued and running models are never pruned. Queries that want one graph per
document should pick the latest finished model themselves, since older
versions stay until pruned:

```cypher
MATCH (:Project {project_id: $project})-[:HAS_CONVERSION]->(m:Conversion {state: 'done'})
WITH coalesce(m.document_id, m.bcf_document_guid) AS doc, m
ORDER BY m.version_index DESC, m.done_at DESC
WITH doc, collect(m)[0] AS latest
MATCH (e:IfcProduct {model_id: latest.id})
RETURN latest.file_name AS model, count(e) AS products
```

## Linking BCF components

When a viewpoint is created with components, every component whose `ifc_guid`
matches the `GlobalId` of an element in one of the project's imported models
gets the value of the configured property
(`DATAREGIUM_IFC_DB_GTIN_PROPERTY_SET=Reuse`, `DATAREGIUM_IFC_DB_GTIN_PROPERTY=GTIN`)
as `gtin`, when the element has one: the server looks the GlobalIds up in the
model through IFC-DB's `property_values` and keeps the value on the component,
and makes no relationship into the model; the element is found by its
`GlobalId`. The same lookup runs for every existing component of the project
when a model finishes importing, so viewpoints created before the model was
uploaded, or while it was still converting, get their GTINs too. This is the
use case of the 2023 research report: an inspection (BCF topic) pointing at
building products identified by GTIN.

```cypher
// Which products does this viewpoint point at, and what are their GTINs?
MATCH (:Viewpoint {guid: $viewpoint})-[:HAS_COMPONENT]->(c:Component)
MATCH (e:IfcProduct {GlobalId: c.ifc_guid})
RETURN c.ifc_guid, e.Name, c.gtin
```

```cypher
// The report's query, directly on the model: GTIN of every wall.
MATCH (w:IfcWall)-[:IS_DEFINED_BY]->(:IfcRelDefinesByProperties)-[:RELATING_PROPERTY_DEFINITION]
      ->(:IfcPropertySet {Name: 'Reuse'})-[:HAS_PROPERTIES]->(p:IfcPropertySingleValue {Name: 'GTIN'})
RETURN w.GlobalId, w.Name, p.NominalValue
```

```cypher
// Every issue that touches a given element.
MATCH (:Component {ifc_guid: $guid})<-[:HAS_COMPONENT]-(v:Viewpoint)<-[:HAS_VIEWPOINT]-(t:Topic)
RETURN DISTINCT t.server_assigned_id, t.title, t.topic_status
```

The BCF `files_information` service shows the `IfcProject` guid of imported
models as `ifc_project`, which lets clients fill in the topic header's files.

## Named queries

A member of a project asks a version's model questions by name, with the same
bearer token as the Documents API; free Cypher stays with administrators
(ADR 0016).
The queries are IFC-DB's catalogue (`ifc_db.queries`), so one added to the
library appears here.
`GET /documents/1.0/documents/{id}/versions/{index}/ifc-queries` lists the
queries with their parameters and columns, and says in `model_state` how far
the model's conversion has come. `GET …/ifc-queries/{name}` asks one, with its
parameters in the query string, and answers with the columns and the rows, each
row a list in the order of the columns. In tier 2, without a graph, `entity`,
`element-properties` and `changed-since` are answered from the file, with `409` and `Retry-After` while it is read
the first time; `names` in `ifc_queries` says which queries the server has:

```http
GET /documents/1.0/documents/{id}/versions/1/ifc-queries/property?pset=Reuse&property=GTIN
```

```json
{"name": "property", "columns": ["global_id", "class", "name", "value", "type"],
 "rows": [["1Xezbq735AdBO_4DerG66G", "IfcWallStandardCase", "YVT-A", "3", "IFCLABEL"]],
 "truncated": false}
```

| Query | Parameters | What it answers |
|---|---|---|
| `element-classes` | | How many elements the model has of each class |
| `elements` | `class` | The elements of a class, with the spatial structure that contains each |
| `storeys` | | The storeys, their elevation as the file gives it and in metres (`elevation_m`, from the attribute or the placement as `elevation_source` says), and how many elements and spaces each holds |
| `spaces` | | The spaces, their storey, and their net and gross floor areas |
| `areas` | | The net floor area of each storey's spaces, added up, with the storey's elevation in metres |
| `materials` | `class` | The materials of each element: its own, or those of its layers, list or constituents |
| `property` | `pset`, `property`, `class` | The value of one property on every object that has it, with its IFC type |
| `element-properties` | `global_id` | Every property of one object, from its own property sets and from its type's: the set, the property, its value and IFC type, and `source` (`occurrence` or `type`) |
| `entity` | `global_id` | One rooted entity: its class, every literal attribute, and what it refers to and is referred to by, each by IFC attribute, STEP id and class |
| `site` | | Where the building stands: the site's reference latitude, longitude and elevation, and the map conversion with its coordinate reference system (eastings, northings, height, rotation and scale) where the model has one |
| `changed-since` | `since` | What changed in the document since a version: one row per change of each version's change set up to this one, or one row with `whole_file` for a version uploaded as a whole file; answered from the versions, so it needs no graph |

`class` names an IFC class, such as `IfcWall`, and takes its subclasses with
it: required for `elements`, optional for the others. An answer holds at most
10,000 rows, and `truncated` says when there were more; a query stops after 10
seconds. Every query starts at the member and reaches the model through the
project, only reads, and takes its values as parameters. A version without a
model, or one the user may not see, answers 404, and one whose model is still
being converted answers 409. The capabilities document announces the queries in
`ifc_queries`.

## Change sets

A proposed change to a model travels as the `bim_snippet` of a BCF 3.0 topic
(ADR 0021): `snippet_type` is `DataregiumIfcChangeSet`, `reference_schema` is
`GET /documents/1.0/ifc-changes/schema`, which anyone may read, and the snippet
itself is uploaded with `PUT …/topics/{guid}/snippet`, where the server holds
it to the schema and answers `400` with what is wrong. A new project allows the
snippet type; an administrator adds it to an older project's values. A change
set names its base version, who proposed it, with the AI model and the tool
call where an AI did, and its changes, each on one attribute of one instance.
The instance is named by a GlobalId and a path from the rooted entity in
IFC's attribute names with indexes, and by its STEP id only where no GlobalId
reaches it. `set` gives the attribute
a value, `add` and `remove` change one member of an aggregate, and `copy` asks
for a copy of an instance that several share, which otherwise changes for all
of them. A value is a scalar, an instance (`{"step_id": 120}`, or a GlobalId
with a path), a typed value (`{"type": "IfcLengthMeasure", "value": 3.2}`), an
enumeration (`{"enum": "NOTDEFINED"}`) or a list of them. The capabilities
document announces the form as `ifc_changes`. What the changes do to the model
is checked when the proposal is tried, the next step; today the server keeps
the form.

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

Only an `editor` or a `manager` of the project proposes a change set (ADR 0028):
a `contributor` who uploads one, even to a topic of their own, gets `403` with
the reason, and nothing is kept, while a snippet of another type is uploaded as
before. The same holds for the change set the server proposes below.

`delete` removes an instance named by its STEP id that nothing refers to, such as one that no GlobalId reaches;
an instance something still refers to is skipped and named in the trial. The server proposes such a change set
itself with `POST /documents/1.0/projects/{id}/ifc-unreachable` and the version as `document_id` and
`version_index`: it makes a topic whose snippet deletes every instance that the version's check `graph` finds out of
reach, and the change set is tried and approved like any other, so the version it came from keeps the instances. The
answer names the topic, how many instances it deletes and where the trial is; `404` when the version has no
converted model, and `409` when nothing in it is out of reach. The capabilities document lists the operations
in `ifc_changes.ops` and the address as `ifc_changes.unreachable_url`.

A version the server writes from a change set keeps the STEP ids as Dataspatium does: when the change deletes the
file's highest instance, the new version carries a loose `IfcDocumentReference` named `StepIdGuard` at the next
id, whose `Identification` (`ItemReference` in IFC2X3) is the highest id the base had or its guards hold, so
that no writer gives a deleted id again. A guard already in the file stays, never moved or edited, and of
several only the highest.

A change set made with Dataspatium's write tools also carries their operations as `ops`, with `ops_form`
`dataspatium-tools/1`, so that new elements, deletions and relationships reach the proposal. Each operation names
its tool as `tool` and holds the tool's arguments beside it, lengths in metres: `create_storeys_and_grid`,
`define_type`, `create_wall`, `create_slab`, `create_roof`, `create_opening`, `create_element`, `create_spaces`,
`set_properties`, `set_classification` (with `parents`, the classes above the class, and `materials`, the names of
the model's materials it also classes, beside `ids` or instead), `remove_classification` (also with `materials`),
`assign`, `set_material`, `edit_element`, `transform_elements`, `delete_elements`, `set_site`,
`set_responsible_party`, `set_document` (elements referred to a document outside the model, such as the detailed
plan a site lies in; the server never follows its `location`), `set_group` (spaces in a zone or elements in a system, such as a flat or a heating system), `set_approval` (objects under an approval, such as a control area released for construction, with a status, level and date; no person is written, since who approved is the server's journal and signature), `change_type` (elements given another type of their
class), `purge_unused` (types, materials and profiles that nothing uses removed, with `confirm`),
`rotate_elements`, `mirror_elements`, `copy_elements` (each copy named by a ref, in the order the elements are
given) and `edit_fill_type` (a door or window type's lining and panels changed in place), and the catalogue's later
operations, such as `create_dormer`, `split_wall`, `split_space`, `create_footings`, `create_assembly`, `array_elements`,
`create_coverings`, `create_terrain`, `create_drawing`, `set_status`, `create_phase`, `edit_type` (a layered type's layers, name or predefined type changed in place, and its elements fitted to a new thickness), `remove_properties`, `set_quantities` (quantities of a method of measurement of one's own, in a quantity set of one's own), `compute_quantities` (the base quantities measured on the geometry with IfcOpenShell's ifc5d), `create_site`, `create_grid`, `edit_grid`, `create_dimension` (a measurement written as an IfcAnnotation DIMENSION), `create_spatial` (any spatial element IFC allows, under the parents the standards allow), `set_entity_attributes` (explicit attributes of any instance after the file's schema, refused when the step breaks a rule of the schema that held before it, and never the GlobalId, a class or the STEP id guard), `add_to_assembly` (existing elements made parts of an assembly or another whole), `create_group` (a group, system, zone, distribution system or circuit, as the model's schema has them), `create_port` (a port on a distribution element), `connect_ports` (two ports connected, the flow from the source) and `normalize_georeference` (the site's turn and offset moved into the map conversion, as buildingSMART advises, or a conversion made from the map coordinates of the origin): the operations of the catalogue of [ifc-model-ops](https://github.com/marwiss/IFC-Model-Ops)
(1.145.0, ifc-model-ops 1.179.0), which the capabilities list as `ifc_changes.ops_tools`. The catalogue's operations on a library of types
(`append_type`, `update_type`, `lift_type`, `append_element` and `append_flat`) name the library by its `id` from `GET …/type-libraries`; the server opens only those the proposer reaches from the change set's container, and refuses any other with 400 on `library`, said alike for every cause (ADR 0038). They are MCP write tools too, beside `list_type_libraries`. The server first checks each operation as the write tools check a call, in order:
the tool must make it, within its limits (ids, rooms, lengths, corners, texts), and each field must hold the value
the tool gives it, or null for its default; otherwise the change set is refused with 400, naming the step. An
operation the server has no copy of the tool for, and one that carries a field the catalogue added to an older tool
(such as a wall's `base`, a slab's `slope` or the `angle` and `about` of `copy_elements`), is checked against the
catalogue's own schema and limits instead, with every ref within those given before it; a field left null or out is
the tool's default, which the core gives. It runs them with the core of ifc-model-ops, the code the app runs too, a locked dependency (ADR 0036), so that the same
operations give the same model in the app and on the server, in the file's unit. Where the file records owners, what
the operations make and change gets the core's own owner history, with this server as the application and the
core's neutral user, never a person; the proposer is in the server's journal. What the type, wall, slab, roof, opening and element operations create
is named `new-1`, `new-2` … in their order, and so is each room that `create_spaces` or `split_space` lists and each copy that
`copy_elements` makes. `append_flat`, which fetches a whole flat out of a library, also one of an earlier schema, gives as
many as the flat has rooms in that file: a draft tells the flat's own ref and none after it, and the trial's `created` tells all.
An operation names an
element or a type by its GlobalId, by its STEP id only where no GlobalId reaches it, or by such a ref, and a storey
by its name. A change set with `changeset_id` (at most 200 characters) gets the GlobalIds its operations make
derived from it, as ifc-model-ops's `derived_global_id` gives them, so that the app's preview and the server's trial
give an element the same GlobalId; one the base holds already fails the trial, naming it. The MCP endpoint's
change sets carry their handle as it. `create_wall` gives a wall its centre line as an `Axis` representation, and `create_spaces` makes the
rooms the walls enclose, found as the report's `rooms` are, spaces (`IfcSpace`) of their storey, from the file as it
stands at that step: each with the room's outline up to the next storey, `Qto_SpaceBaseQuantities`, and physical
space boundaries to the walls along its edge and to the doors and windows in them; a door or window made later in
such a wall bounds the space too. `changes` may then be empty: beside the operations they describe what the
operations do to existing instances, as the app found it, for the merge, and a change the operations made already
counts as applied. The capabilities document announces the form as `ifc_changes.ops_form` and the tools as
`ifc_changes.ops_tools`.

A step of `copy_elements` or `array_elements` makes at most `ifc_changes.max_copies` copies, the elements times the
storeys or the further places in the row; one that would make more is refused with 400, and is given as several steps.

`made_by` (optional, with `ifc_changes.made_by` in the capabilities) says beside the operations who made each of them,
in their order and as many: `hand` (a person), `code` (code a person ran) or `ai`. Otherwise the change set is refused
with 400 and `field` `made_by`. `GET …/ifc-proposal` gives the list back, so that the one who reviews sees which steps
an AI made, beside `steps`:
once the trial is over, the server's own line about each operation, with the values it gives (a long one cut
with a mark) and the number of elements, and then about each edit in `changes`, of the very bytes that were applied; the first 200, and then how many
are not listed. Show them as text: they quote the client. A snippet replaced after it was proposed is neither tried
nor approved (409 `conflict`). An approval names the trial that was read (`…/approve?proposal_id=…`): without it, and
when the change has been proposed again since, the answer is 409 with `field` `proposal_id`. It is the client's word, which the server cannot check: it never reaches the operations, and bears on
neither the trial nor the approval.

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

`define_type` makes a wall, slab, roof or covering type with its material layers (each with its material, thickness,
the material's category and the layer's role), or a column, beam, footing, railing, door or window type with its
material; a door type has its `operation` and a window type its `partitioning`, both with `width`, `height` and
`lining_depth`, and IfcOpenShell draws their geometry. `create_wall`, `create_slab`, `create_roof`, `create_opening`
and `create_element` take such a type as `type`: the element gets the type and its thickness from the layers, and a
door or window the type's size and geometry, flush with the wall's left face or, with `side` `right`, its right
face. `create_element` makes the building elements that have no tool of their own: columns, beams, members,
footings, piles, coverings, railings, chimneys, shading devices, sanitary terminals, furniture and straight stairs,
an `IfcStair` with its flight and a landing, and straight ramps, an `IfcRamp` with its length, rise and a landing,
its slope stated in `Pset_RampFlightCommon`. A shape is a rectangle, a circle, an outline, or a steel or timber
section as IFC's own profile: `i`, `l`, `u`, `t`, `rectangle_hollow` or `circle_hollow`, with its thicknesses and
its designation, such as IPE 300, given in metres as the tables give them, or `type`, the profile a column or beam
type carries from `define_type`'s `profile`. A stair turns a quarter or half turn over a landing with `turn`, `first`
and `angle`, a railing runs along an edge with `railing`, and `create_roof` makes gambrel and mansard roofs with
`lower_pitch` and `break`; `part_of` makes an element a part of another, and `host` names what a
covering covers. `edit_element` changes a wall, a slab, an opening with its door or window, or a roof in place, so
that it keeps its GlobalId. `create_wall` and `create_slab` take `load_bearing`, they and `create_roof` `status`,
`assign` the material's `category`, a storey `description` and `long_name`, a listed room `number` and `room_type`,
and `set_site` a `vertical_datum`; the map conversion is in metres with the file's unit as its Scale. After the
operations the server, as the app does, joins the walls that meet, gives what was made or changed its base
quantities and sets `IsExternal` from the topology; what it cannot do becomes a line in `notes`. `set_properties`
holds a set named `Pset_` or `Qto_` to IfcOpenShell's template for the file's schema and refuses an unknown
property, a value of the wrong type and a number with its unit; a set of the model's own may not begin so. A value may
also be a list, bounds, a table, a reference or a complex property, of the kind the template names, and the set may go
on materials and profiles (`materials`, `profiles`) beside or instead of `ids`.
`transform_elements` moves a door or window with its opening and never the site, the building or a storey. In IFC4X3
a storey has its height in its placement alone and a space is `SPACE`, never `INTERNAL` or `EXTERNAL`
(buildingSMART's rule IFC102).

`create_element` also makes a curtain wall, an `IfcCurtainWall` along `curtain` (start, end, height, base, and bays
and rows by count or spacing), with its mullions, transoms and panels as its parts, of a `define_type`
`curtain_wall` type with its frame's and panels' materials and sizes. `set_responsible_party` names the organisation
that answers for the model, with its role in `IfcRoleEnum`, as an `IfcActor` assigned to the project; a person's
name never comes from an AI. `delete_elements` takes a whole's parts with it, and a site,
a building, a storey or a space that holds something is deleted only with `contents`: `delete` takes what it holds
with it, and `move` puts it in `container`, or in the nearest that may hold it. Since catalogue 1.48.0 the catalogue also repairs files other
programs wrote and moves what a model holds (`merge_storeys`, `move_spatial`, `rebase_coordinates`,
`rebuild_as_extrusion`, `repair_geometry`, `join_walls`, `clip_elements` and more). `adopt_guids` and `renew_guids`
give objects other GlobalIds, and issues, element statuses and earlier versions keep the ones they had: the trial
lists them in `renamed` (`step_id`, `old`, `new`), so that a client can move what goes by the old one. This server
takes `adopt_guids` with `pairs` only, since it opens no earlier version as a `library`. A field an operation does not
have is refused, also when it is null.

Since catalogue 1.50.0 `create_elements` makes up to 500 elements of one create operation in one step: `common` holds
the fields they share and `items` one object each with its own. Every item is checked as a step of that operation, gives
a ref in its order, and may name an earlier item's; one that cannot be made refuses the step. `create_element` makes any
class of `IfcElement`, and with `shape` null it has its type's shape or a place alone. The catalogue also writes
schedules, costs and calendars. `set_units` changes the project's units: every object is then reached, so every team
whose part holds one is asked for its approval. Since catalogue 1.51.0 a stair's or a ramp's flights are also made one by
one, as parts of an `IfcStair` or `IfcRamp` with its `predefined_type` and no form of its own.

The spaces get first-level space boundaries with their faces, made anew when a wall, slab or door near them changes.

The trial applies the operations first, then the changes, and counts both in `change_count`. An operation that
cannot be applied is a finding of kind `op` with its index (`op`) and `tool`, in the words of the app's code, which
may quote its arguments and the file; the operations after it and the changes are not applied, as in the app. The
trial also gives `created`, the GlobalId of each created element by its ref, so that the client can map its own,
and `notes`, what an operation could not do in the file's schema, or left out and why.

When the IFC-DB module is on, the server tries every change set as it is
uploaded: a worker applies the changes to the base version's file, the result
goes through the checks an upload gets (the IFC schema and buildingSMART's
rules), and the trial is `clean` when every change
applied and no finding is new compared with the base version's report, else
`issues`. `GET /bcf/3.0/projects/{id}/topics/{guid}/ifc-proposal` gives the
state, how many changes applied and the new findings, each as in a version's
report; a change that could not be applied is a finding of kind `proposal`
that says why, without quoting the file. Once the trial is over, `may_approve`
says whether the caller approves, and `approvers` who does: `role` is
`manager`, or `team_responsible` with the team's name in `team`, and `username`
for a manager and the responsible. `may_approve_reason` is `own_proposal` when
the caller proposed it and another person approves it (below), and `available` in
`approvers` is false when the project has nobody else who may. A new snippet replaces the trial, and
the trial goes with the topic. `ifc_changes` in the capabilities document says
whether change sets are tried (`tried`) and where the trial is (`proposal_url`).

While a trial is `running`, `quick` says within seconds what the change itself broke in the IFC schema, also in a
large model: `ok`, `errors`, at most 50 `findings` that the base lacks, and how many of the file's `instances` were
`checked`; `why` when only the whole check can say it. It clears nothing: only the whole check makes a trial `clean`,
and only a clean trial is approved. A model the whole check has no room for is `failed`, not checked, and keeps
its `quick`.

`GET /documents/1.0/documents/{id}/ifc-proposals` lists the change sets tried
against a document, for a member of its project, newest first: per row the
topic's guid, title and the first 200 characters of its description, the
trial's state, the base version, how many changes the set holds, who proposed
it, when the trial ended, the version it became where it was approved, and
the addresses of the trial (`proposal_url`) and of its approval
(`approve_url`). A proposal names its base from the moment it is queued, so
the list holds it before the trial and when the trial failed. `$top` and
`$skip` page through the list as in the BCF lists; a list the server cut
carries `X-Total-Count` and `Link: <…>; rel="next"`. `404` for a document the
member may not see, and when the IFC-DB module is off. The capabilities
document gives the address as `ifc_changes.ifc_proposals_url`.

A whole IFC file can be proposed too, when a change set cannot say all of it
(an extension, F204 a): the topic's `bim_snippet` has the type
`DataregiumIfcFile`, and `PUT …/snippet?base_document_id=&base_version_index=`
uploads the file in STEP as `application/octet-stream`, at most the server's
`max_upload_bytes`, with `ai_model` and `tool_call` in the query where an AI made
it. The base must be a version of an IFC document of the project (`400`
otherwise). The file is checked as it is, with nothing applied, after the safety
net of the STEP ids against the base; the trial says `kind: "file"`, the teams
are those whose parts what differs from the base touches, and
`GET …/ifc-proposal/file` gives the file back to every member. With the
repositories the trial gives its `commit`, for the client to compare it with the
base through `ifc-diff?a={base}&b={commit}`. It is approved as a change set is.

A large file that differs from its base in a few lines can go as a STEP patch
instead (an extension, F282 a): the topic's `bim_snippet` has the type
`DataregiumIfcPatch` and the `reference_schema`
`GET /documents/1.0/ifc-patch/schema`, which anyone may read, and
`PUT …/snippet` uploads the patch as JSON:

```json
{
  "form": "dataregium-ifc-patch/1",
  "base": {"document_id": "…", "version_index": 3, "sha256": "<the version's bytes>"},
  "header": null,
  "lines": [[242, "#242=IFCWALL('1Xezbq735AdBO_4DerG66G',#32,'Wall A',$,$,#190,#236,$,$);"], [250, null],
            [9001, "#9001=IFCLABEL('new');"]],
  "result_sha256": "<the whole file it makes>",
  "provenance": {"ai_model": "…", "tool_call": "…"}
}
```

The server applies it to the base version's bytes as the server gives them,
never normalising one: `header`, where it is not null, takes the place of the
base's HEADER section, from `HEADER;` to its `ENDSEC;`; `[id, text]` replaces
the instance `#id`, from `#id=` (whitespace may stand before `=`) to the `;`
that ends it outside strings and comments; `[id, null]` removes it, with the
line ending after it where it stands alone on its line; and `[id, text]` for an
id the base lacks adds the instance before the DATA section's `ENDSEC;`, in the
list's order, each followed by the base's line ending (its first: CRLF or LF).
A text is the whole instance on one line of 7-bit characters (tab and 0x20 to
0x7E, with `\X2\` escapes), at most 1 MiB; the list holds each id once and at
most `max_patch_lines` (1,000,000). The file it makes must have the SHA-256
`result_sha256`, and it is then proposed, tried and approved as a whole file
is; the topic's snippet stays the patch. `409 base_changed` when the base's bytes
are not those `base.sha256` names, `422 invalid_patch` with `field` (such as
`lines[17]`) when the patch is not in its form or does not fit its base, and
`422 patch_mismatch` when the file it makes is another: the client then sends
the whole file. The capabilities give the type, form and schema as
`ifc_changes.patch_snippet_type`, `patch_form` and `patch_schema`.

The server gives the same patch the other way, for a client that holds one version and wants another:
`GET /documents/1.0/documents/{id}/versions/{n}/ifc-patch?from={m}` is what differs in the bytes of version `n` from those of
`m`, of the same document, with `provenance` null. The `ETag` is the quoted `result_sha256`, so `If-None-Match` gives `304`
to a client that has the version, and the answer is compressed for one that takes gzip. `409 no_patch` has a `reason`:
`too_large` for a patch larger than the file or than 64 MiB, `too_many_lines` above `ifc_changes.patch_out.max_lines`,
and `not_exact` where the form cannot give the file byte for byte, such as for one written in another order: the
client then downloads the file. `404` when either version is missing or hidden from the caller.

A new version of an IFC document can go as the same patch, without a topic
(F284 a). The client starts an upload as the Documents API has it, with the
document's `document_id` for the file, and instead of asking for the
instructions it sends the patch as JSON to
`POST /documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}`,
where `session_id` is the segment of `upload_documents_url` before
`/instructions` and `session_file_id` the one it named. The patch's base is a
version of that document, and the version the file names as
`base_version_index`, where it names one; the base's SHA-256 is the version's
`sha256` metadata entry. The server applies the patch and completes the file as
an upload built on that version: the ids moved, the merge with the versions
since and the checks are those of an upload, `412 version_conflict` included,
and the answer is the completion's, the new version, with any keep-alive
whitespace before it. The patch's `provenance` becomes the version's `ai_model`
and `tool_call` metadata. After `409 base_changed`, `422 invalid_patch`,
`422 patch_mismatch` or `413` the file is as it was, and the client asks for the
instructions and uploads the whole file in the same session. The capabilities
give the address as `ifc_changes.version_patch_url`.

A `manager` approves a clean trial with `POST …/ifc-proposal/approve`: the
applied file becomes the next version of the base document, with
`base_version_index`, `change_set_id` (the topic's guid), `proposed_by` and
`approved_by` in its metadata, and the AI model and tool call where an AI
proposed it; the answer is the new version as the Documents API gives it, and
it is converted and checked as an upload is. The topic gets a comment with the
version's address, a viewpoint that selects the changed elements, and the
status `Closed` where the project has that value.
`412 version_conflict` says the document has moved on since the base and the
two could not be merged (below); `409` that the trial is not clean, was
approved or rejected already, or has a new finding once merged. An AI only
proposes: approval is a person's.

In a project with `approval_by_another`, another person than the one who
proposed a change set approves it, also when an AI proposed it in the person's
name: the proposer's own approval is `403 own_proposal`. When a team's
responsible has proposed the change to its part, a `manager` approves it. The
proposer may still reject what they would otherwise have approved, to take it
back. A new project has the setting on, a project made before 0.5.8 has it off,
and a `manager` changes it on the project's page or with
`PUT /manage/1.0/projects/{id}`; each change is in the audit log. A project
that `dataregium user create --project` makes for one person has it off.

Those who approve a change set may also reject it, once its trial is over and
whatever the trial found (`may_reject`): `POST …/ifc-proposal/reject` with
`proposal_id`, the trial that was read, a `reason` (`wrong_solution`,
`incomplete`, `conflicts`, `out_of_scope` or `other`) and, if they like, a
`comment` of at most 2,000 characters. The trial is then `rejected`, with
`rejected_by`, `rejected_at`, `reason` and `comment`, and the topic gets the same
as a comment and stays open: a new snippet is a new proposal. `409` has a
`reason`: `already_approved`, `already_rejected` (the approval answers with it
too) or `not_ready` while the trial runs; another `reason` than those is `400`
with `field` and the valid `reasons`. The capabilities give `reject_url`,
`reject_reasons` and `max_reject_comment` under `ifc_changes`.

Where the project has teams, the trial lists in `teams` those whose part of the
model the change set touches: what the specifications of a team's IDS document
apply to, in the base file or the changed one. A change set that touches the part
of one team is approved by that team's responsible alone, not by a `manager`; one
that touches the parts of several teams, or of none, by a `manager`, and so is one
whose parts could not be found (`teams_error`).

With the repositories on (`DATAREGIUM_GIT_ENABLED`, ADR 0030), the trial's file
is a commit on the proposal's branch, `refs/heads/proposals/<id>` with the
server's own id of the proposal, on the base version's commit and with the
proposer as its author; the approval is a merge commit of the project's main
and that commit, with the one who approved it as the committer and
`Dataregium-Approved-By` in its message, and the branch goes. A branch whose
trial was replaced, or went with its topic, goes in the cleaner's round.

When the document has moved on since the base, IFC Three-Way Merge merges the
trial's file with the latest version, as it merges an upload on an older base
([client-guide.md](client-guide.md)): the actors both sides made, such as the server's
application in their owner histories, stand once; the merged file is checked
against the latest version's findings, its teams are found again, and it
becomes the version, with `merged_with_version_index` beside
`base_version_index` in its metadata. The trial then gives
`merged_with_version_index`, and its state, issues and teams are those of the
merged file; a new finding is `409`, and the change set is proposed again on
the latest version. The merge moves the new instances of the change set past
the latest version's highest STEP id: the approved trial's `renumbered` maps
each moved id of the trial's file, as a string, to its id in the version (the
first 1000, `renumbered_count` beyond), and the version has them in
`ifc_renumbered` as an upload has; the GlobalIds in `created` stay as they
are.

What both sides changed differently, and a placement both moved, is `412
version_conflict` with `conflicts`, `conflict_details` and `merge` at the top
of the body, as for an upload: the key names the instance by its STEP id,
`#123.Name`, or `#123` when one side deleted it or changed its class, and
`conflict_details` gives per conflict `key`, `guid` (the instance's own, where
it has one), `step_id`, `entity` (its class as the schema spells it, `IfcWall`),
`attribute` and `op`, what the base held (`base`),
what the latest version holds (`theirs`) and what the trial's file holds
(`ours`), in the change set's value form, the latest version
(`version_index`), and `change_index`, the place in `changes` of the change
that reaches the same instance and attribute in the base, or `null` for a
conflict that only the operations made; the STEP ids are the base's, which an
instance that collides keeps in every version. Files that cannot be merged as they are, and a server without
the repositories, give `["*"]`: the client proposes the
change set again on the latest version. A client that cannot cut one change
out of its operations sends them again with the keys it gives up in
`keep_theirs`: the server then tries the change set on the document's latest
version and gives each of those attributes back the latest version's value
after the operations and the changes. A change in `changes` on an attribute a
key names is left out as given up, so the client may send its changes as they
were.

The merge is [IFC Three-Way Merge](https://github.com/marwiss/IFC-3Way-Merge),
from the `ifc-db` extra, in a worker shut in like the others. A file of another schema and a file it cannot read are
`["*"]`. Where one side deleted an instance the other changed,
`conflict_details` also gives `duplicate_if_kept`: the instances of the deleting
side that would share its GlobalId if it were kept. Two records that would
share a GlobalId in the merged file are a conflict of their own, with `op`
`duplicate`. Each row has `reason`, the merge's kind of conflict
(`attribute_conflict`, `class_changed`, `entity_deleted_and_modified`,
`required_entity_deleted` or `duplicate_global_id`), so that a deleted instance
the other side changed and one the other side still refers to can be told
apart; the latter's row names the deleted instance, its class and its own line
in each file.

Each side may keep a rule that the merged file breaks: two users each give a
wall a `Pset_WallCommon`, and the merge would hold two. After the merge the
server checks six such ties per object (a property or quantity set of one
name, the spatial container, the type, the parent that aggregates or nests it,
an opening's filling and the element it voids, and the material), and one that
the merged file breaks and neither side did is `412 version_conflict` with
`origin: "merge"`. Its key is `<GlobalId>/<set name or relationship class>`;
the row names the object (`step_id`, `entity`, `guid`), with `op` `tie`,
`reason` `same-tie`, `attribute` and `base` null, and `theirs` and `ours` the
instances the latest version and the upload brought (`{step_id, entity,
name}`, for a set also `values`, its first five properties as
`"<name> = <value>"`, with `values_count`). A merged file that refers to
instances it lacks is `422 dangling_reference` with `origin: "merge"`. The merged version's metadata gives `ifc_merge_encodings`, one JSON
object per input (`{"side", "encoding", "certain", "mixed", "replaced"}`):
`certain` false is a guessed encoding, and `replaced` the bytes that were no
character and are kept as U+FFFD. `ifc_merge_reencoded` counts the strings
written in another form, and `ifc_merge_resolved` the owner histories the merge
settled by itself for the latest version. The upload's new instances get ids
above the document's highest STEP id, not only above the three files', so that
none takes the id of an instance an earlier version deleted; of two guards
(`StepIdGuard`) only the higher is kept. The capabilities say
`git.merge_engine`, `ifc3way`.

An upload or a change set on an older base that was written anew, with other STEP ids for the same instances, is aligned to the
base first and then merged, rather than refused with `["*"]`. Its records take
the base's ids where they can be shown to be the same instances: by GlobalId,
through the references of records that are otherwise equal, and as loose records
with the same text. A record that cannot be paired becomes a deleted and an added
one, so a guess never merges unnoticed. The latest version always keeps its own
ids. `ifc_renumbered` then maps the upload's own ids to the version's, and
`ifc_merge_aligned` gives the counts as one JSON object, `{"pairs": {"globalId",
"references", "loose"}, "unpaired": {"base", "side"}, "blocked": {"base",
"side"}}`; it is absent when nothing was aligned.

A version built on another is a node with its parent: `parent_version_index`
and a link to the parent version, on a version approved from a change set and
on an upload that named `base_version_index`. A version approved from a change
set also carries `approved_by`, `change_set_id` (the topic's guid) and the
changes themselves, which `GET /documents/1.0/documents/{id}/versions/{index}/ifc-changes`
gives in the form of the schema, with its base and who proposed and approved
it; a version uploaded as a whole file answers `404` there. Every version is
still a whole file, downloaded as before; `dataregium ifc-db prune` removes the
graphs of older versions, since the head version and the chain of change sets
tell what changed.

### Modelling operations over REST (extension)

When the capabilities say `"enabled": true` in `model_ops`, a client builds a
change set step by step under `/model-ops/1.0` (ADR 0036), with the same token
as the Documents API, for an IFC version of a project where it may add
documents (`editor` or `manager`):

- `POST /model-ops/1.0/change-sets` with `document_id` and `version_index`
  (`null` for the latest) opens one: `201` with its `changeset_id`, `ETag: "0"`
  and `Location`. A user has at most `max_open` (10) open; the next is `409
  conflict` with `open`, the ones there are. A change set closes 24 hours after
  its last use.
- `POST …/change-sets/{id}/steps` with `ops`, operations of the catalogue
  `ops_tools` in the form a change set carries them (`tool` and its fields,
  `new-n` for what an earlier step created), appends them in order, at most
  `max_steps` (200) in all. Each is checked as the MCP endpoint's write tools
  check a call; the first that is not one is `400 validation_error` with
  `field` `ops[i]`, and none is added. The answer gives each step's `index`,
  `tool` and `refs`; the GlobalIds come from the trial.
- The ETag counts the steps: `If-Match: "2"` on a call that changes them is
  `412 version_conflict` with `steps` when the change set holds another count.
  `DELETE …/steps/last` takes the last step off; `DELETE …/change-sets/{id}`
  closes it.
- `POST …/try` runs the operations on the base version, nothing kept but what
  they did: `202` with `status_url`, which `GET` answers with `state`
  (`running`, `done`, `failed`, and `none` again when the steps change) and
  `result`: `applied`, `created` (a GlobalId for each ref), `objects`,
  `removed`, `notes`, `failed` (null, or the operation that stopped them: `op`
  from 0, `tool`, `error`, and `global_id`
  for a derived GlobalId the base holds already) and the changes' `problems`.
- `POST …/proposals` with `title` (and `description`) puts the change set on a
  BCF topic as its snippet, as in [Change sets](#change-sets), the same topic
  again later: `201` with `topic_guid` and `proposal_url`, the trial a person
  approves. `mode: "commit"` is always `403`.

The GlobalIds the operations make are derived from `changeset_id`, as
ifc-model-ops's `derived_global_id` gives them, so the trial of `try`, the
proposal's trial and a client's own preview make the same ones. A change set is
its user's alone: anyone else gets `404`. The audit log keeps
`model_ops.opened` and `model_ops.proposed` with identifiers and counts.

## Comparing two versions

A member compares two IFC versions element by element, with the same bearer
token as the Documents API: a version with another of the same document, or
with `?other_document_id=` a version of another document of the project. The
worker pairs the rooted entities by GlobalId and answers with `added` (only
the other has them), `removed` (only this one has them) and `changed` (in
both, with attributes that differ), each element named by GlobalId, class,
name and storey, and for a changed one the paths that differ with the old and
the new value: a direct attribute by its name, a property as `Pset.Property`,
`ObjectPlacement` (the 4 by 4 matrix), `Representation` (a fingerprint of the
shape), `Container` (the storey) and `Type`. Relationships and property sets
are folded into the elements they belong to, and each list keeps at most
10,000 elements. Each version's difference from the IFC version before it is
made when the version is and kept as long as it is; any other is computed on
request, and a large model takes a while. The version's page offers the same comparison as
lists, and the capabilities document announces it as `ifc_diff`.

Two versions of one document whose GlobalIds keep their STEP ids are also
compared instance by instance, and the answer says `by: "step"`: blanks and
comments do not count, a real is read as `%.10g`, and the app's `StepIdGuard`
is left out. Each instance added, removed or changed is brought to the nearest
objects that reach it (a point of a profile to its wall, a property to the
objects of its set, a relationship to the objects it took in or let go), and
their entries name it: `step_ids` in b's file and `step_ids_removed` in a's,
at most 1000 each, with `step_ids_count` or `step_ids_removed_count` when cut.
An object whose compared paths are the same but under which an instance
changed is in `changed` with no attributes. An instance that no object
reaches, such as an owner history, is in `unplaced`, and one that more than
100 objects reach, such as a style or a unit, in `shared`, brought to none of
them; each with its STEP id, its class, `side` (`a` or `b`) and `change`, at
most 10,000, with `unplaced_count` or `shared_count` when cut. When one file is
a re-export (a GlobalId with another STEP id), or for two documents, the answer
says `by: "guid"` and has no STEP ids. A version from before the server refused
dangling references is compared all the same: what it lacks is compared as
nothing, and each such reference is in `dangling` with its `side`, as in the
refusal of an upload (at most 1000, `dangling_count` when cut).

`unit_scale` says how many metres each file's unit of length is, which the
numbers of an `ObjectPlacement` are in. A changed element that has gone
elsewhere has `moved`: the `vector` and the `distance` in metres, and how many
degrees it `turned`. An opening, a door or a window has `host`, the GlobalId of
the element it is in. `replaced` names the parts that were removed and added
again under another GlobalId, `old` and `new`, and `why`: `place` is the same
class, place and shape; in a file whose GlobalIds are nearly all new, `tag` and
`name` say what told them apart instead.
They are in `removed` and `added` all the same. `replaced_unsure` names those
that probably are one part though its shape or place changed too, with `why`
(`shape`, `moved` or `name`) and `shared`, how much of their room both take up; a person
has to say, and `undrawn` counts what could not be looked at for it. `unread` names the elements of
which something could not be read, with `side` and `what`, and `nameless` the
objects without a readable GlobalId, which are not compared; each is there only
when there are any.

```http
GET /documents/1.0/documents/{document_id}/versions/{version_index}/ifc-diff/{other_index}
```

## Clash check

A member compares two IFC document versions of a project for clashes, with the
same bearer token as the Documents API: `POST /documents/1.0/projects/{project_id}/ifc-clash`
with the two versions, the mode (`intersection`: elements that go into each other
deeper than `tolerance`; `clearance`: elements closer to each other than
`clearance`, both in metres) and, if wanted, the IFC classes of each side. The
check runs in a worker process behind the conversion queue; the answer's `url`
gives the report, `done` or `failed` after a while. Each clash names both
elements (document, version, STEP id, GlobalId, class, name, storey), its kind,
the depth or distance and the point where it was measured, in the form
Dataspatium's own clash core writes, so the app shows the server's result as it
shows its own. A covering and what it covers, such as a pipe and its insulation, and
a whole and its part, as either file relates them, are no clash. Elements to be
demolished, by `Status` `DEMOLISH` in their own `Pset_*Common` or else in their type's, their whole's
or, for a door or window, that of the wall it is in,
are left out and counted as `demolished`; `with_demolished` in the request checks them as well. Two of one
class that have nine tenths of the larger one's space in common are likely the same part twice, and their clash says `twin: true`;
the server looks for such pairs for a minute at most.

A whole and its parts (`IfcRelAggregates`), such as a wall of studs and boards, a stair or a truss, count once against
the same element. When the whole has no body but its parts', their clashes are one on the whole, with the greatest depth
or the least distance among them, and `parts` lists the parts that were hit, each with `side`, `global_id`, `class` and
`name`. When it has a body of its own too, its own clash stands and `parts_left_out` says how many of its parts' were
left out, on the clash and summed in the report; a clash that only a part has stays. An axis, a box or a plan symbol is
no body.

- A part belongs to the nearest wall, slab, roof, curtain wall, door, window, stair or ramp over it, else to the
  outermost whole. Those are elements of their own: a door is no part of its wall.
- A whole does not clash with its own parts, at any depth, nor with its own covering (`IfcRelCoversBldgElements`).
- Two parts of one whole are never made one, and their clash stays on them. It is left out when they only lie near each
  other, and when one is a fastener in what it joins, unless it is drawn twice.
- `types` that names the parts gives the parts, and one that names the whole finds it also when only its parts have a body.
- A clash between two such wholes says `twin: true` only when every part of both has its twin in the other.
- The parts of a type say how its occurrences are made, and are not counted.

`POST …/ifc-clash/{id}/topics` turns chosen clashes into BCF
topics with a viewpoint each, on request only. The capabilities document
announces the check as `ifc_clash` once the operator has set
`DATAREGIUM_IFC_DB_CLASH_ENABLED=true`; a report keeps at most
`DATAREGIUM_IFC_DB_CLASH_MAX_CLASHES` clashes.

```http
POST /documents/1.0/projects/{project_id}/ifc-clash
{"a": {"document_id": "…", "version_index": 1, "types": ["IfcWall"]},
 "b": {"document_id": "…", "version_index": 2, "where": {"storey": "Plan 1"}},
 "mode": "intersection", "tolerance": 0.002}
```

A side's `where` narrows it beside its classes, and all that is given holds at
once: `storey` and `system` by their exact names, and `property` with `set`,
`name` and `value` (null for any value), or `missing` for the elements without
it. A text is compared as it is, a number in the file's unit, and an element's
own value goes before its type's. A name the model does not have fails the
check, and `error` names some that it has.

A class in `types` stands for its subclasses too, so `IfcElement` is every element. A name that is no class of the
model's schema fails the check. A side with no elements, or none with a shape, gives `count` 0, and the report then has `empty` with the side
and a `note`: nothing was tried, which is not the same as no clashes.

### An element's history

`GET /documents/1.0/documents/{document_id}/ifc-history/{guid}` follows an
element through the document's versions by its GlobalId, for every member:
`steps` has each version that touched it, the oldest first, with who made it and
when, and `change`: `added`, `changed` with the attributes that differ from the
version before, `removed`, or `returned` when an earlier version had removed it.
The version's page and the comparison's show the same.

The history is put together from the kept differences, which the server makes in
the background, one at a time, also for versions from before it kept them.
`waiting` names the versions not compared yet, and `untold` those that say
nothing: one that could not be compared, or whose version before the caller does
not see. The capabilities document announces it as `ifc_history`; it needs the
server's own data in PostgreSQL, and reaches the latest 500 versions.

## Heavy work on a model

Changing or checking a large model takes more memory than a browser has. An
`editor` or a `manager` orders it from the server instead, with the same bearer
token as the Documents API: `POST /documents/1.0/projects/{project_id}/ifc-runs`.
With `kind` `change` a [change set](#change-sets) is tried on its base. With
`propose` false what it would do is in the run's `trial` alone; with `propose`
true and a `title` the server makes a topic with it, whose trial a person
approves as any other. With `kind` `check` a version's checks are made again and
its report renewed. No run writes a version by itself.

The answer is 202 with the run and its `Location`. Its `state` is `queued`,
`running`, `done`, `failed`, `cancelled` or `timed_out`, and `position` says how
many jobs of the whole server are before it: one is done at a time, in the same
queue as the checks of uploads. `DELETE` cancels a run, also one that runs. The
same change set sent again gives the run there is.

- A run is seen by the one who ordered it and by the project's managers.
- A person has at most three runs in a project that are not over.
- A version may be at most an eighth of `DATAREGIUM_IFC_DB_MEMORY_MB`, and a
  worker process at most `DATAREGIUM_IFC_DB_TIMEOUT_SECONDS` long.
- A run is deleted after seven days and is in no backup.

`GET …/ifc-runs` lists the runs and says first whether the caller may order one:
`allowed`, or `reason` with `off`, `tier` or `role`, and the limits. The
capabilities document announces the runs as `ifc_runs` with
`DATAREGIUM_IFC_RUNS_ENABLED=true`, which `dataregium init` writes for a new
installation with the BIM functions; an existing one adds it to its `.env`. They
need the server's own data in PostgreSQL. An administrator turns them off for a
project on the project's page.

```http
POST /documents/1.0/projects/{project_id}/ifc-runs
{"kind": "change", "propose": false,
 "change_set": {"schema": "https://cde.example/documents/1.0/ifc-changes/schema", "base": {"document_id": "…", "version_index": 3}, "ops": ["…"]}}

{"kind": "check", "document_id": "…", "version_index": 3}
```

## A building into another model

A building of one model comes into another project's model as the next version of
its document; the two models do not change. Model A is a version of this project,
model B a version of any project the caller is a member of, and both must be
converted, with the same schema and length unit.
`POST /documents/1.0/projects/{project_id}/ifc-merge/report` tells any member of
both projects what would happen: how many objects and instances come along, the
objects with a GlobalId that both have (`collisions`, with `same` and the `choice`
that holds), the relationships left out because they point outside the building
alone, and the contexts and placements of A that are used. Where the content of such
an object differs, a choice is made for it: `a` keeps A's, `b` puts B's in its
place, and `new` keeps both, B's with a new GlobalId; `default` gives one choice for
all of them.
A unit of a kind A has none of, such as an area unit, comes along into A's units
and is listed in `units_added`; a unit of a kind both have must be the same.

A `manager` of the project starts the merge with `POST …/ifc-merge` and the same
body. It runs as a job in the conversion queue, and the answer's `url` gives its
state: `conflict` with the objects that still lack a choice, `failed` with the
reason, or `done` with `version_index`, the new version of A's document. The merged
model is first checked against A and B and may have no issue that they lack; then it
is written out as the next version, with A's version as its parent and
`merged_from_document`, `merged_from_version` and `merged_building` in its metadata,
and converted and checked as an upload is. A's version must be the document's
latest (412 `version_conflict` otherwise). The capabilities document announces it as
`ifc_merge`.

Where B's schema or length unit is not A's, the report says so (422), and an
`editor` or a `manager` first prepares B with `POST …/ifc-merge/prepare` and `base`
and `other`: a job that makes a copy of B migrated to A's schema and with its lengths
in A's unit. When it is `done`, its `merge_id` given as `other.prepared` makes the
copy stand in for B in the report and the merge until `expires_at`, a day later;
then the server takes it out. Another unit that differs is not converted, and the
job fails with it.
What A's schema has no equivalent of, such as IFC2X3's IfcWindowStyle in
IFC4X3 or the owner histories IFC2X3 requires, ends the job in `conflict`:
`report.problems` lists each problem with its `key`, what it affects and its
`options` (`type`, `proxy`, `leave_out`, `polyline`, `owner`, `virtual`, `dated`,
`assignment`, `context`), and a new `POST …/ifc-merge/prepare` with `resolutions`, the chosen
option per key, makes the copy. The copy is then checked against B: one with an
issue B did not have is not made, and the job is `failed` with them in `report.new`.

```http
POST /documents/1.0/projects/{project_id}/ifc-merge
{"base": {"document_id": "…", "version_index": 3},
 "other": {"project_id": "…", "document_id": "…", "version_index": 1},
 "building": "3AMeTOOFsdVLZuNV0$27s5", "choices": {"1Xezbq735AdBO_4DerG66G": "b"}}
```

## The working copy

Beside the archive, the server can keep a working copy: a second graph,
Memgraph in memory, where the head model of every document is imported too
(ADR 0024). The archive keeps every version and stays the truth; the working
copy holds one model per document, the latest converted, and answers the named
queries for it, so that a large model is read from memory. `DATAREGIUM_WORKCOPY_GRAPH_URI`
names it (`DATAREGIUM_WORKCOPY_GRAPH_DIALECT`, `_USER`, `_PASSWORD` and `_DATABASE`
beside it); the overlay `docker/compose.workcopy.yaml` adds the Memgraph to
any stack, unpublished. A conversion imports the same records into both graphs
in IFC-DB's dialect-neutral form, replaces the document's model from before
in the working copy, and never fails on the working copy's account: a copy
that could not be made is marked `failed` there and the archive is untouched. A
model the archive no longer has leaves the working copy at the next cleanup
round. `GET …/ifc-queries` says in `workcopy` whether the version's model is
there, `/readyz` reports the working copy's state without depending on it, and
the capabilities document says in `ifcgraph.workcopy` whether one is
configured.

```sh
# .env: COMPOSE_FILE=docker/compose.yaml:docker/compose.local.yaml:docker/compose.workcopy.yaml
docker compose up -d
```

## The server's own data apart from the IFC graph

The server keeps its own data (accounts, projects, teams, documents and their
versions, topics, comments and viewpoints, and its jobs: checks, prechecks,
trials, clash checks, merges and conversions) apart from the IFC graph, which
holds IFC-DB's models (`Model`, `Entity`, `StepBlock`); the two meet by values
only, such as a conversion's `model_id` and a component's GlobalId (ADR 0027).
By default the server's own data is in PostgreSQL (`DATAREGIUM_STORE_URL`,
ADR 0029), which docker compose starts beside the graph, and the graph holds
the models alone. The Cypher on this page that reaches projects, conversions,
viewpoints, components or topics needs the server's own data in the IFC graph,
as before PostgreSQL: without `DATAREGIUM_STORE_URL` (in docker compose,
`DATAREGIUM_STACK_STORE_URL` set but empty) both share the IFC graph's connection.
`DATAREGIUM_STORE_GRAPH_URI`, which excludes `DATAREGIUM_STORE_URL`, gives the
server's own data a graph of its own instead, with
`DATAREGIUM_STORE_GRAPH_DIALECT` (`neo4j` by default), `_USER`, `_PASSWORD` and
`_DATABASE` beside it; production and the local environment want the password.
The store and the IFC graph can be different databases of the same product,
two Neo4j or two Memgraph, or of different products, such as the server's own
data in Neo4j and the models in Memgraph; Neo4j's community edition holds one
database per server, so there two databases are two servers. The IFC-DB
service writes the models to the IFC graph and its records to the store, and
every other route reads and writes the store. The command line opens the store
for what touches the server's own data and both for `seed`, `backup`,
`restore`, `ifc-db prune` and `ifc-db export`, and the last two refuse at once
on a server without a graph; `dataregium doctor` and the Settings page check both,
and `/readyz` says in `store` whether the store is `shared`, `ok` or
`unavailable`, with `"store_dialect": "postgres"` for PostgreSQL, and is ready
only when both answer. Without a graph (tiers 1 and 2) it says `"graph": "none"`
and is ready when PostgreSQL answers. A published Bolt port
([deploy/bolt.md](deploy/bolt.md)) and the administration's graph query reach
one graph each: the port the IFC graph, the query the store, which is why the
query stays off with PostgreSQL (ADR 0029). The server does not move what a
database already holds: set the store on a new installation, or move the data
with `dataregium backup` and `dataregium restore`. A backup of a graph restores into
PostgreSQL as rows; a backup of PostgreSQL does not restore into a graph
([deploy/backup.md](deploy/backup.md#from-the-graph-to-postgresql)).

```sh
# .env
DATAREGIUM_STACK_STORE_URL=
DATAREGIUM_STORE_GRAPH_URI=bolt://store-graph:7687
DATAREGIUM_STORE_GRAPH_DIALECT=neo4j
DATAREGIUM_STORE_GRAPH_USER=neo4j
DATAREGIUM_STORE_GRAPH_PASSWORD=<a password of its own>
DATAREGIUM_STORE_GRAPH_DATABASE=neo4j
```

## Where the products are, and the geometry

After a conversion the server runs IFC-DB's geometry worker once over the
file (`python -m ifc_db.spatial`; `DATAREGIUM_IFC_DB_SPATIAL`, on by default
with the extra): IfcOpenShell builds every product's shape, and the worker
writes a box per product in project coordinates and the meshes, each shared
mesh once. The boxes go into the graph as the points `bbox_min`, `bbox_max`
and `bbox_centre` on the product's `Entity`, with a point index on
`bbox_centre` in the archive and in the working copy, so that a query finds
what is near a point or inside a volume; the `Model` carries `spatial_at`,
`spatial_products` and `spatial_failed`. The records are kept in the storage,
and `GET …/ifc-geometry` builds a binary glTF from them the first time it is
asked for: every shared mesh once, a node per product that instances it with
the product's matrix, named by its GlobalId with its class, STEP id and storey
in `extras`, under a node per storey, and a root that turns the model from
IFC's Z up to glTF's Y up. `lod=box` gives the boxes instead, one cube that
every product instances, a few bytes each; `classes` (IFC classes,
comma-separated) and `storey` (a GlobalId) pick the products. The file is
kept, and comes with an `ETag` of the model and the filters, so
`If-None-Match` answers `304`. The geometry pass never fails a conversion:
when it fails, the model notes `spatial_error` and the route answers `404`;
while the version is still being converted, `409`. The capabilities document
announces it as `ifc_geometry`.

In tier 2, without a graph, the same address answers from the file. The first time anyone asks about a version the
server reads it in the background and answers `409` with `Retry-After` and `reason` `not_ready` until it is done; a
file that cannot be read gives `404` with `reason` `final`. The products then have their `name` in `extras` too, and
the storeys `name` and `elevation` in metres. What was read is kept by project and content, so that the same file is
read once, and goes 30 days after it was last used or with the project. What came from a version that has a newer one
after it goes a day after it was last used; it is read again when it is asked for, with `409` meanwhile. `DATAREGIUM_IFC_DB_SPATIAL=false` turns the
geometry off.

```http
GET /documents/1.0/documents/{document_id}/versions/{version_index}/ifc-geometry?lod=full&classes=IfcWall,IfcSlab
```

```cypher
// The products within two metres of a wall, in the same model
MATCH (w:Entity:IfcWall {GlobalId: $guid})
MATCH (e:Entity {model_id: w.model_id}) WHERE e.bbox_centre IS NOT NULL AND e <> w
  AND point.distance(e.bbox_centre, w.bbox_centre) < 2.0
RETURN e.GlobalId, e.ifc_class, point.distance(e.bbox_centre, w.bbox_centre) AS distance ORDER BY distance
```

## Querying from Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium), the browser client
developed together with this server, runs Cypher against this graph through
its Neo4j source over Bolt (WebSocket on the Bolt port) when the operator
exposes the database, as the development overlay does on `127.0.0.1:7697`.
Its Dataregium workspace uses the patterns above (models, classes, components
by `GlobalId`, the latest finished model per document); the queries live in
Dataspatium's documentation (`docs/grafer.md`). A production server does not publish Bolt;
the administration API's graph query (`DATAREGIUM_GRAPH_QUERY_ENABLED`,
[client-guide.md §7](client-guide.md)) gives administrators read-only Cypher
without the port, but stays off when PostgreSQL holds the server's own data
(ADR 0029). The app also draws the graph, in
its card IFC-DB, through that query or over Bolt.

## Limits and status

- One conversion at a time; large models queue. The conversions, checks and
  merges share the queue: what a person or an app has asked for goes before the
  checks and conversions that follow an upload by themselves. The example model (248
  entities) imports in about a second; a 200 MB architectural model takes
  minutes.
- The `Conversion` carries `state`, `entities`, `relationships`,
  `lossless`, `geometry`, `schema`, `ifc_project_guid`, timestamps and `error`. Where a graph
  holds the server's own data, administrators can inspect it in Neo4j Browser or Memgraph Lab:
  `MATCH (c:Conversion) RETURN c.file_name, c.state, c.entities, c.error`.
- Deleting a project deletes its models' entities with it.
- A model comes back identical from both databases at up to 224,496 instances and 19 MB, in
  every form measured. Nothing larger has been tried.
