# Changelog

Dataregium and [Dataspatium](https://github.com/marwiss/Dataspatium) are one
series from main, in beta from 0.1.0: a client and a server of the same tier
work together, not the same number, and the two are released the same day,
Dataspatium first. Every release lists what a client can see.

## Unreleased

- **ifc-model-ops 1.179.0**, catalogue 1.145.0. **A whole flat can be fetched out of another file**: `append_flat` copies its
  rooms, walls, doors, windows and fittings into a storey, also from a file of an earlier schema. The file is one of the
  libraries the project, the team, the file, the organisation or the user has on the server, as for `append_element`, and any
  other is refused. How many rooms the flat has is in that file, so a draft tells the flat's own ref and no number after it;
  the trial's `created` tells them all.

## 0.5.13 — 2027-01-01

- **ifc-model-ops 1.178.0**, catalogue 1.144.0 as before. Nothing changes in the tools or the REST API.

## 0.5.12 — 2027-01-01

- **ifc-model-ops 1.177.0**, catalogue 1.144.0. **A wall, floor or roof that is built up in studs, insulation and sheets can be
  changed and built up again by the rules it had**: `parts_to_layers`, the change and `layers_to_parts` with `layers` null, in
  one change set. Slabs cut by a plane or another element can be built up in parts and taken back, as can those with a curved
  edge and those that fall towards drains. No tool is added, removed or renamed.

## 0.5.11 — 2027-01-01

- **An AI's edit that fails no longer takes the edits before it with it.** In a working copy of a large model, whose edits are
  written to the file when the calls pause, an edit that failed within half a minute of one that was made lost that one as
  well, and nothing said so. What the failed edit did is now undone alone, and if that cannot be done the answer says that the
  edits are lost.
- **ifc-model-ops 1.174.0**, catalogue 1.141.0. A door or window smaller than its hole is refused in its own sizes, as they were
  given, when it cannot be made that small.

## 0.5.10 — 2027-01-01

- **ifc-model-ops 1.173.0**, catalogue 1.141.0. **Slabs, openings, doors and windows that other programs drew, such as Revit
  and Archicad, can be changed**: `edit_element`, `split_slab`, `mirror_elements`, `change_type` and `extend_walls` take them. A
  door or window that is given another size gets a copy of its type, with a GlobalId of its own and a note, and the others of
  the type stay as they are. `edit_fill_type` now refuses a type drawn about its middle or for several sizes, whose doors and
  windows it moved out of their openings or gave one size. No tool's name or arguments change.

## 0.5.9 — 2026-12-31

- **ifc-model-ops 1.172.0**, catalogue 1.140.0. A wall that gets another height is as external as it was, and a change of the
  height is made without reading the storey's topology, which was most of the time such a step took in a large model.
- **The check of a large IFC file is made in less time**, on an upload, a precheck and a trial. The schema and its rules are tried
  side by side, and a trial's quick word and its branch no longer hold the check up, where a processor and half of the memory are
  still free; on a smaller machine the steps follow one another as before. The findings are the same.
- **Others wait less while a large file comes in and is checked.** The server's own answers go before the reading of the file,
  and the workers that check it give way to the server and the database.
- **A check that a hard stop cut off starts again with the server**, not after half an hour, when no other process of the server
  is running.

## 0.5.8 — 2026-12-31

- **ifc-model-ops 1.171.0**, catalogue 1.140.0. **A step that does not change an element's shape writes only what it says**: a new
  name, property, material or class no longer brings quantities, `IsExternal` or space boundaries nobody asked for, and a wall that
  shares its type's shape leaves the type as it is when the wall is changed. The joints of walls get the same GlobalIds in the
  trial and in the approval, and a new material of an `IfcWallStandardCase` is a layer, as the schema asks.
- **A project can ask that another person approves a change than the one who proposed it**, also when an AI made the proposal in
  the person's name. New projects have it on and the projects there are keep their way of working; whoever manages the project
  chooses, on the project's page. The answers are `403 own_proposal`, and `may_approve_reason` and `approvers.available` in the trial.
- **An approval names the trial that was read.** `POST …/ifc-proposal/approve` without `proposal_id` is `409 conflict` with
  `field`, so that nobody approves something other than what they looked at. Dataspatium has always sent it.
- **A project's page has a button that uploads a file**, for those who may add documents. The file becomes a new document;
  a new version of one that is already there still comes from the app.
- **Long lists of documents come 50 at a time, the latest changed first, with a search** in titles and file names, on the
  project's page and where an app lets you select documents. What is ticked stays ticked when you search or turn the page.
- **A document's page says sizes in kB and MB and lists the newest version first**, and each version can be downloaded or
  opened in Dataspatium from its row.
- In a comparison of two versions, an element's name leads to its history.
- **A new user can be given a project and a role at once**, on the form that creates the user.
- **The audit log is written in words**: what happened, which project and person it is about, who did it and in which
  application, with one search over all of it. The event's type, the ids, the address and the details are behind "Show more" on
  each row, and the CSV follows the search. A value in it that a spreadsheet would run as a formula is text.
- The request log shows 50 requests a page, the latest first.
- **On the administration's page of a project, the parts that are seldom used are folded together**, each with what is chosen now.
- **`dataregium user set-password` signs the user out in every browser and application**, as the administration's own reset does,
  and is written in the audit log. Before, only the password changed.
- **A backup from an earlier release can be put back over a running server's database** also when a later release has changed
  the projects' table. PostgreSQL refused, and left the database as it was.

## 0.5.7 — 2026-12-27

- **Changing your password signs your other browsers out.** The applications stay, and the page offers to sign them out too.
- **Turning two-step sign-in on asks for the password**, so that nobody at a browser left open can tie the account to a phone of
  their own.
- `dataregium user reset-two-step <name>` turns it off for one who has lost both the app and the recovery codes.
- **`/mcp` lists the tools the sign-in may use**, and the two that begin a change. A sign-in that only reads gets 50 kB
  instead of 600.
- A tool of `/mcp` that only reads a model runs for at most five minutes, since the others wait for it.
- **What somebody waits for goes first in the queue of the heavy work**: a proposal's trial, a merge, a comparison and a check that
  was asked for no longer stand behind the checks that follow an upload by themselves.
- **The administration and `dataregium doctor` say when the last whole backup was made**, and warn when it is more than two days
  old. `compose.prod.yaml` lets the server read the backups' volume for it (`DATAREGIUM_BACKUP_DIR`), and
  `GET /admin/api/health` has `warning` on each check.
- **A password is kept as it was typed.** The account page and the administration took away a space at its end and cut one that
  was too long, and the sign-in page did not, so that such a password did not open the account.
- **An answer of the app through the relay with half a character in it comes through**, with the half replaced. A text cut in the
  middle of an emoji gave the app a `500` and left the AI program waiting.
- A code of the second step typed in other digits than 0–9 is a wrong code, not an error of the server.
- Attempts to sign in that are sent at the same moment wait as those that come one after another do.

## 0.5.6 — 2026-12-27

- **A step of a change set that is refused names the write tool's argument that is wrong**, as the MCP tools do.
- **`428` has a code of its own**, `precondition_required`, and the client guide's table of errors has it and `no_patch`.
- `dataregium doctor` and `upgrade-check` answer on a new database with the repositories on, too.
- **An approval reads the model in a process of its own**, as every other step does, so that the server neither keeps its
  memory nor stops with it.
- **A setting whose name nothing reads is named** in the server's log at start and by `dataregium doctor`, with the setting
  it looks like. A misspelt name left the default in force in silence.
- A `400` names the wrong field in `field` in more places, and the `Allow` of a `405` lists every method the address has.
- A database that goes away under a request always gives `503`, and a check or a trial under way when the server stops
  starts over as soon as the server is up again, not after twice the time limit.
- The forms that ask a signed-in user for the password again wait after wrong attempts, as the sign-in does, and the wait
  counts an attempt from its start.
- **The report of a file that could not be checked says why**: `error_code` (`too_large`, `timeout`, `unreadable`,
  `unavailable`, `other`) and `error` beside the status `unknown`, and the document's page says it in words.
- A question to the geodata server that is too heavy, or a number that is too large, gives `400` and not `500`.
- The guide to MCP says what each tier offers, and the example for curl reads the ETag from a `GET`.

## 0.5.5 — 2026-12-27

- **ifc-model-ops 1.169.0**, catalogue 1.140.0. A roof's net area is counted anew by every step that changes one of its slabs
  or an opening in it, and an opening's measured quantities follow each step that draws it anew.
- **The capabilities document and the administration's pages answer sooner.** The installed packages were read from disk for
  every answer, one file each; now once, when the server starts.
- **A document's page gives every time in the reader's own zone.** The time of the check stood in UTC without saying so, and the
  list of versions could name the day before.
- **A save that is merged no longer waits for the checks in the background.** A second's merge of a 14 MB model took 41 s when
  the version before it was being checked.
- **The server reads the text of an IFC file in time that follows its length**, whatever stands in it.
- **A document that is no longer an IDS or a type library stops opening its new versions by itself.** Its fixed address can
  always be stopped and removed, and the administration's page shows and withdraws each open version of a server library. An
  open file's `Last-Modified` is when it was opened, and the server keeps the file of an open version.
- **One user's calls to the MCP model tools stand behind each other**, so that another's waits for one of them at the most; a
  user may have eight waiting.
- **`dataregium restore` leaves the server as it was when it is refused or fails**, `--force` too: the backup is made ready
  first, PostgreSQL's data is replaced in one transaction, and the files that were there are kept in a folder beside. An older
  release's backup goes into a newer one's database, so that going back works. Until now `--force` emptied the database before
  it had looked at the backup.
- **A backup's git repositories come back in the image too.** They could only be restored from inside another repository.
- **A backup that fails leaves nothing behind**, so that the nightly rotation counts whole ones alone, and a version whose file
  is missing is told. `dataregium init --force` keeps the `.env` it replaces as `.env.before`.
- **A setting that is not right is named**, also a list that is not JSON, and a PostgreSQL that refuses the password or lacks the
  database is told from one that does not answer.
- The guides to upgrading, going back, backup and the quick start are corrected.

## 0.5.4 — 2026-12-27

- **ifc-model-ops 1.168.0**, catalogue 1.140.0. `stale_values` tells what a merge left that does not follow the forms.
  The quantities an element has are counted anew when a dormer, an opening, a type or what fills an opening changes its form;
  one that can no longer be counted is taken away with a note.
- **A version the server merged says what the merge left behind.** `ifc_stale_values` in its metadata counts the base
  quantities and room boundaries that do not follow the forms, as when one side raised a wall and the other measured it,
  and `ifc_stale_elements` names their elements. It is read in the background; `git.stale_values` in the capabilities.
- **A fixed open address for a type library or an IDS**, `/open/latest/<id>`, to write in the file: it gives the version that
  was opened last, for anyone. Each version is opened by itself, or every new one at once where the publisher chose so and
  confirmed it. An organisation's and the server's uploaded libraries can be opened too, and a version that is open says so in
  its metadata (`open_url`). Off until the operator sets `DATAREGIUM_OPEN_FILES_ENABLED`.
- **A document's history never lists a version under one it is built on.** Versions made within the same second could come
  in the wrong order when a conflict or a proposal had a branch of its own.

## 0.5.3 — 2026-12-26

- **ifc-model-ops 1.166.0**, catalogue 1.140.0. `set_library_information` writes what a library's file says of itself, its
  license included, and `read_library_information` reads it. `fit_spaces` draws rooms anew to the walls round them.
  `leaf_gap` is the gap under a door's leaf. `list_rooms` gives a room's outline and floor, and `read_element` where an
  element stands.
- **A backup that `age` stops says why every time.** When `age` ended as the last bytes were written, the command ended
  with "Broken pipe" in place of `age`'s own words.
- **An approved change set's commit names its topic as `Dataregium-Topic`**, among the server's own lines last in the message;
  before, "Change set" and the id stood where the sender's words do.

## 0.5.2 — 2026-12-26

- **ifc-model-ops 1.162.0**, catalogue 1.136.0. `edit_element` gives a room another `height`. The walls that were fitted to a roof or a
  slab follow it when it is changed or moved. A schedule keeps the start and the finish it was given. `create_footings`
  without `below` puts a footing under the slab its wall stands on, and not in it; `below` 0 gives the place it had before.
- **Uploads at the same moment all become versions.** When another version comes while one is made, the server merges with
  that one too, up to five times; before, one of them got a 412 without conflicts, and its completion could not be
  asked for again. A 412 of that kind now has `retry`, and the parts stay until the version is made.
- **A roof, a stair or a ramp made of slabs is tried by its slabs** in a clash check, when it has no body of its own, and
  its clash names them in `parts`. A slab under anything else is its own, as before. With `group_by`, the severity of a
  clash with such a whole, or with an assembly, comes from the parts that were hit: a duct through a roof's rafter is major.

## 0.5.1 — 2026-12-26

- **ifc-model-ops 1.156.3**, catalogue 1.130.0. A change set writes only what was asked for: from the second one on, every
  object without an owner history was given one, though nobody had touched it, which made merges conflict. Space boundaries
  and the joins of walls that are as they were keep their GlobalIds. `layers_to_parts` takes a slab that falls toward
  drains over a level underside (`taper`).
- **A document's history gives every commit's `message`**, with what the uploader wrote; before, only an upload that did not
  merge had it, and a version's took a question of its own.
- **A clash check that tried nothing says so.** A side with no elements, or none with a shape, gives `empty` and a `note` beside the 0 clashes,
  and a class the model's schema does not have, such as `IfcBuildingElement` in IFC4X3, fails the check; before, both
  answered 0 clashes and no more. `set_a` and `set_b` count the elements that were tried, and `missing` every one without
  a shape. A class still stands for its subclasses. Within one model `a` and `b` could be told the wrong way round.

## 0.5.0 — 2026-12-26

- **The relay to the app**, off by default. Claude on a tablet, or another AI program that cannot reach the device, uses the
  same person's open Dataspatium through the server. The person lets each program in and approves each change in the app;
  only the accounts the operator names may use it. See [The relay to the app](docs/en/app-relay.md).
- **Dataspatium opened as a file can sign in to a server on the same computer**, off by default
  (`DATAREGIUM_FILE_RETURN_ENABLED`, the local environment alone). A page asks the person whether they started the sign-in
  before it hands the answer to the file.
- **A conflict settled in the client stays in the history.** An upload names the upload that did not merge
  (`resolves_conflict_commit`), and the server keeps it as a parent of the new version, so that the history shows what
  each side built on, that they met and what was chosen. Before, it was gone after a day.
- **The access log leaves the query out of every address.** A sign-in's code and state stood there.
- **ifc-model-ops 1.155.0**, catalogue 1.129.0. A stair winds through two or three corners in one flight
  (`stair.more_turns`), and changes in houses of many storeys go faster. `layers_to_parts` frames walls that lean or curve,
  and `set_type_solids` rounds or bevels edges (`edges`).
- **Two versions are paired by Dataspatium's rule.** `replaced` says `why` two parts are the same: by their place and shape,
  or in a file whose GlobalIds are nearly all new by the Tag or the name. The kept comparisons are made again.

## 0.4.0 — 2026-12-26

- **ifc-model-ops 1.151.0**, catalogue 1.126.0. `create_run` lays a whole run of pipe, duct or cable along points, with its
  bends and connected ports, and `create_elements` makes several drawings in one step. A model whose unit of length cannot
  be read is not changed until `set_units` says which unit its numbers are in; before, they were taken for metres.
  `set_type_solids` turns an outline about an axis too, and cuts pockets of a depth out of a solid; `layers_to_parts` takes
  a wall that leans or curves.
- **Parts that were probably replaced.** A comparison of two versions names in `replaced_unsure` the parts that were
  removed and added again with another shape or place too, and the document's page says how many parts only got a new
  GlobalId.
- **An AI writes nowhere that something is approved.** Over MCP a status or a property that says so (`Status` = `Approved`,
  `ApprovedBy`) is refused, by the words Dataspatium refuses too, and an edit or a change set that makes or changes an
  `IfcApproval` is not taken. A person's client may do both.
- **Clashes of a part of a model.** A side of the clash check takes `where`: a storey, a system, or a property the elements
  have or lack. A side with nothing in it gives no clashes; before, the check failed. Over MCP `find_clashes` takes it too,
  and groups the clashes by element with their severity (`group_by`), as Dataspatium does.
- **Why a check failed** is said in the worker's own words, such as the storeys a model has; before, it said `RuntimeError`.

## 0.3.0 — 2026-12-26

- **Everything is called `dataregium`.** The command `opencde`, the settings `OPENCDE_…`, the Python module, the database
  and its user are `dataregium` and `DATAREGIUM_…`. The old names do not work: a server given one does not start, and says
  which to rename. The [upgrade steps](docs/en/deploy/vps-caddy.md#from-before-030) keep the data. The names the IFC-DB
  module had before, `ifc-lpg` and `ifcgraph`, are gone from the settings, the command and the extras. Everyone signs in
  again once.
- **Comparing versions with damaged parts.** The answer has `unread`, the elements of which something could not be read, and
  `nameless`, the objects without a readable GlobalId; the latter made the comparison fail.
- **ifc-model-ops 1.146.1**, catalogue 1.122.1. `set_type_solids` draws a type's form from extruded outlines, and
  `fill_to_parts` divides doors with several leaves and windows with several panes too.
- **Reading a model over MCP** by the names Dataspatium and ifc-model-ops use: `find_elements`, `read_element`,
  `list_rooms`, `suspect_classes` and `compare_versions`, beside IfcMCP's tools, which stay as they were.
- **Checking a model over MCP** by the names, arguments and answers Dataspatium has: `check_ids`, `check_schema` and
  `find_clashes`, with `get_job` for a clash check that takes more than 20 seconds.
- **An AI writes no approvals.** `set_approval` is no longer an MCP tool; a person's client still has it over
  `/model-ops/1.0`.
- **Clashes** count from 2 mm deep when `tolerance` is not given, as in Dataspatium; it was 1 mm.
- **The start file opens Dataspatium** with the local server as its source, once it has signed the browser in.
  `DATAREGIUM_LOCAL_OPENS=server` opens the server's own pages instead, as Safari and the container start files do.
- **A long comparison** of two versions on a document's page says that it is being worked out, and how much is ahead of it,
  and shows the result by itself.
- **buildingSMART's rules are tried up to four at a time** where the computer has the processors and the memory free, with
  the same findings. On a model of 14 MB they took 77 seconds two at a time and 49 three at a time, instead of 136.
- **buildingSMART's rules that did not run are said.** A rule that stopped before it tried the file is listed under
  `rules_not_run`, and the check is `failed` when no rule could try it; before, such a file had the rules' `done` with no
  findings.
- **The names in one file.** `docs/ways-in.json` lists the MCP tools with their arguments and the REST endpoints, written
  from the code, so that a client can compare them with its own.

## 0.2.0 — 2026-12-25

- **Comparing two versions.** The difference says how far a part has gone and turned (`moved`), which element an opening, a
  door or a window is in (`host`), the parts that only got another GlobalId (`replaced`) and the files' units of length
  (`unit_scale`). A part's history has `moved` too.
- **Clashes.** A whole and its parts, such as a wall of studs and boards, a stair or a truss, count once against the same
  element: `parts` lists the parts that were hit, and `parts_left_out` how many of its parts' clashes the whole's own
  stands for. `types` with `IfcWall` finds a wall also when only its parts have a body.
- **The image is called `dataregium`.** It is `ghcr.io/marwiss/dataregium` from this release on; it was
  `ghcr.io/marwiss/opencdeserver`. Whoever has a compose file of their own changes the name there. The command `opencde`
  and the settings `OPENCDE_…` are as before.
- **ifc-model-ops 1.143.0**, catalogue 1.119.0. `layers_to_parts` builds a wall, floor or roof of layers up in parts, such
  as studs, insulation and sheets, and `parts_to_layers` takes it back; `fill_to_parts` and `parts_to_fill` do the same
  with a door or window type. A type can be made of parts or before it has a form (`create_type`), and
  `update_type_from_element` makes it as an element is now. `move_origin` moves the origin of a type or an element while
  all stands still. An approval can name the requirement it answers. A cost item that covers a whole and its parts counts
  one of them, and a model is taken to a later schema sooner. `create_element` refuses a type without a form.
- **Finding a file by its checksum.** `GET …/containers?sha256=` gives the containers whose latest version is that file,
  so that a client sees whether it is in the project already; `search_sha256` in `parts` says so.
- **A trash for documents.** A manager puts a document that ended up in the wrong place in the trash, on the project's page
  or over the API (`trash` in `parts`), and takes it back with its versions and journal as they were. What is published,
  decided on or handed over stays. An administrator can remove a document in the trash for good, with its files and its
  part of the project's git history; later commits get new ids, and a clone is taken anew. The migration `0044_document_trash` is new.
- **Open files.** A project's manager can make a chosen version openly available, as a page and a file anyone may fetch
  without signing in, under a licence and until it is withdrawn. Later versions stay closed, and the manager sees which
  names an IFC file gives first. Off until the operator sets `OPENCDE_OPEN_FILES_ENABLED`; `open_files` in the
  capabilities document says so. The migration `0045_open_files` is new.
- **Sharing the link.** The start page has a title, a text and a picture for whoever shares its link, for instance on
  LinkedIn. Robots are kept out of everything else. Search engines may read the start page too, to see that it is not
  to be shown among their results.
- **The name on the pages.** Every page says Dataregium and the version at the top left, as Dataspatium does, where it said
  OpenCDE server.
- **German.** The web pages are in German too, as a draft that no native speaker has read; the guides they link to are in
  English.
- **Longer descriptions.** A description in a change to a model may be 2,000 characters instead of 200 or 255.

## 0.1.1 — 2026-12-25

- **Signing in on your own computer.** The start file opens the browser signed in, and an application is connected with
  one press on Approve instead of the password. `OPENCDE_LOCAL_SIGN_IN` chooses `link` (the default there), `password`
  or `none`; every other server asks for the password as before. The migration `0043_sign_in_links` is new.
- **Merging.** Two versions whose headers name the file, its author or the program differently merge: the latest
  version's name stands. It was a conflict on the whole file before.
- **Changes to a large model.** While a change is tried, `quick` in the trial says within seconds what the change itself
  broke in the IFC schema. Only the whole check, which goes on after it, makes the change ready to approve.
- **Uploads where files with errors are refused.** A new version above 5 MB of a model without errors is taken in once the
  quick check finds that the change broke nothing. The whole check follows, and the version is not published before it
  is done.
- **Models above 100 MB** are kept in the project's git repository in parts, and are given out byte for byte as they came,
  proved by their SHA-256. git compares the versions in little memory, and a mirror at GitHub gets them too.
- **Only what changed.** `GET …/versions/{n}/ifc-patch?from={m}` gives an IFC version as a STEP patch on one the client
  already has, and `ifc_changes.patch_out` in the capabilities says so.
- **Less on the disk.** The shapes of a model are kept for its latest version; those of an older version go a day after
  they were last asked for, and are made again when they are. Where `OPENCDE_GIT_FILES_KEPT_DAYS` is set, the archive of
  a published version that nobody has signed goes too, and is made again when it is downloaded.
- **Clashes.** A clash between two parts that are likely the same part twice says `twin: true`.
- **ifc-model-ops 1.132.0**, catalogue 1.112.1. `create_action_request` writes what someone has asked for, such as a
  reported fault, and `create_project_order` the work order it leads to. A wall's net volume no longer takes its frame
  away twice, both halves of a split room keep what the room belonged to, and a window keeps its room when it is moved.
- **Errors.** A NUL character in a parameter or a body gives `400` everywhere; in some places it was `500`.

## 0.1.0 — 2026-12-25

The first release.

- **OpenCDE.** buildingSMART's Foundation API, BCF API 3.0 and 2.1, and Documents API 1.0, with sign-in by OAuth2 and
  PKCE. What the server adds has names and OpenAPI documents of its own, and `/.well-known/dataregium` says what is on.
- **Models and documents.** Projects with roles, containers and versions. Two IFC versions are compared element by
  element, and an element's history is followed through all of them. Two people's versions of a model are merged.
- **Checks.** An IFC file is checked against the standard when it is uploaded, against the project's IDS requirements
  when it is published, and against bSDD and for clashes when asked.
- **Changes to a model.** A change set with operations from ifc-model-ops 1.129.0 (catalogue 1.111.0) is tried by the
  server and approved or rejected by a person before it becomes a version. The same operations are there for AI
  applications over MCP, which is off until it is turned on.
- **Geodata.** The geodata module serves GeoPackage and GeoJSON as OGC API – Features and Tiles, and checks Swedish
  digital detailed plans and comprehensive plans against the national specifications.
- **Pages.** The user's own projects, versions and checks, and the administration, in Swedish and English and in part in
  five more languages. Two-step sign-in is included; a server that answers on its own computer alone does not
  require it. Search engines and AI companies' robots are asked to stay away, in `/robots.txt` and in a header on every
  answer.
- **Running it.** Start files for Windows, macOS and Linux without Docker or git, container images for amd64 and arm64,
  backups with restore, and `opencde doctor`.

A server that ran a version from before this one, numbered up to 0.7.17, is upgraded in place although the number is
lower: its database and files are kept, and `opencde upgrade-check` names the migrations. Take a backup first.
