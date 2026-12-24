# Changelog

Dataregium and [Dataspatium](https://github.com/marwiss/Dataspatium) are one
series from main, in beta from 0.1.0: a client and a server of the same tier
work together, not the same number, and the two are released the same day,
Dataspatium first. The releases 1.0.0, 2.0.0 and 3.0.0 are withdrawn; their
notes stay below. Every release lists what a client can see; internal changes
are in the commit history.

## Unreleased

- ifc-model-ops 1.122.0, catalogue 1.106.0. `array_along` repeats an element along a line, such as sleepers, and
  `shape.alignment.sections` of `create_element` sweeps a shape that changes along the line. `split_along` cuts what is
  swept along a line into stretches. `create_pavement` makes a road's courses one pavement. `create_line` draws a line
  in space, `set_line_events` says where a road's crossfall and width change and draws its edges, and
  `create_surface_feature` puts a road marking on an element. `set_port_sizes` writes the sizes of pipes and ducts on
  their ports, which new ports get by themselves; `set_performance_history` writes what a building or a meter used each
  year or month; walls, slabs and roofs can stand in a road, a railway or a bridge; `set_task_time` takes `recurrence`,
  by the day, the week, the month or the year, `set_document` takes `valid_from`, `valid_until` and `purpose`, and
  `assign_phase` takes groups. `create_opening` and `swap_fill` take `operation`, how a door opens. `create_dormer`
  takes `part_names` and `create_structural_member` `node_names`, `edit_grid` takes `extend`, which keeps the axes that
  cross a moved one crossing it, and elements from a library, reinforcing bars and stirrups can stand in a facility or a
  part of one. `create_surface_layer` lays a course, a kerb or an island in a junction, and `mark_junction` marks where
  the junction lies on the roads that meet in it. `edit_surface_feature` and `edit_sections` draw a marking, or what is
  swept along a road, anew in place, so that it keeps its GlobalId. A wall that a roof cuts keeps the cut when it is
  changed, unless `uncut` is given. `grade_terrain` takes `sections`, `set_units` a unit of pressure, and elements can
  stand directly on an IfcSite.
- `opencde init --local --tier bim-gis` writes the local engine's `.env` for tier 2, with PostgreSQL as its only
  database. Without `--tier` it is still tier 3, with Neo4j beside it.
- Each release has start files that run the server on a person's own computer, in tier 2 and for that computer alone:
  `dataregium.cmd` and `dataregium.sh` without containers and without git, and `dataregium-containers.cmd` and
  `dataregium-containers.sh` in Docker or Podman. `opencde local` is the command behind the first two.
- The geodata module runs in tier 3 too: its own process (`docker/compose.geo.yaml`) waited there for a graph it could
  not reach, and never started.
- The checks of a model run on macOS, which refuses the limit of a worker's memory; they run without it there.
- The versions of a model take much less room in a project's git repository: what is new is packed in each cleaning
  round, and once a day, when nothing was written for an hour, the packs become one. Files over 200 MB still lie whole.
  Packing holds about 1.1 GB of memory for a model close to that size. Existing repositories are packed by themselves.
- The same content is checked once in a project: the approval of a change set takes the result of its trial, and a
  restored version that of the version it restores, as long as the rules, the IDS files and the release are the same.
  A result is kept for 30 days, or for a day where bSDD is asked. It takes one new table (migration 0038).

## 0.7.15 — 2026-12-24

- ifc-model-ops 1.101.0, catalogue 1.86.0. `edit_port` takes `along`, which carries the flow on through a whole run,
  stairs take `nosing`, the sides of polygons, rooms, plots and zones may be arcs, `define_type` makes junction boxes,
  what stands along an alignment is related to it (`IfcRelPositions`), `set_document` takes `revision`, `created` and
  `revised`, and a move with `follow` gives the last pipe before equipment an offset instead of being refused. Steps in
  large models are faster.
- **Behaviour:** `compute_quantities` gives the right volume of a slab, a wall, a proxy or a geotechnical stratum that is
  swept along an alignment. Earlier versions wrote one that is slightly wrong near the origin and far too large at map
  coordinates. Values already in a file stay as they are, so compute them again; courses, pavements, beams and members
  were right.
- The server takes no person's name in `assign_actor` (`person`).

## 0.7.14 — 2026-12-23

- ifc-model-ops 1.95.0, catalogue 1.83.0. `insert_in_segment` puts a valve, a damper or a pump in a pipe, duct or
  cable, `resize_run` gives a run another section with its fittings, `set_run_fall` gives pipes a fall toward an
  outlet, and `set_clearance` says how much free space an element needs. `create_fitting` makes crosses and caps,
  `create_coverings` lays insulation round pipes, ducts and fittings, `create_elements` makes and connects many ports,
  `create_drawing` and `update_drawing` draw symbols of elements, and alignments may have corners (`turn`).
  `edit_element` changes gambrel and mansard roofs with `lower_pitch` and `break`, roofs with their dormers, and
  railings along stairs, whose ends are `start` and `end`.
- The server takes no person's name in `set_approval` (`requested_by_person`, `given_by_person`), as in
  `set_responsible_party`.

## 0.7.13 — 2026-12-23

- ifc-model-ops 1.88.0, catalogue 1.76.0. `create_opening`, `create_slab_opening` and `edit_element` take `diameter`,
  a round opening or recess, and `rotate_elements` takes `follow`, which keeps what is connected to a turned pipe, duct
  or cable connected to it. A bounded value may have a `set_point` alone.

## 0.7.12 — 2026-12-23

- The clash check no longer reports a covering against what it covers, such as a pipe against its insulation, nor a
  whole against its part.
- ifc-model-ops 1.86.1, catalogue 1.75.0, with `move_task`, which moves a task with what is nested in it to another
  place in its plan. `transform_elements` with `follow` also takes along the fittings and segments connected to a moved
  pipe, duct or cable. `create_roof` makes hip and mansard roofs over any outline, and gable and gambrel roofs over one
  with inner corners at right angles. `create_property_line` and `edit_property_line` take `further_outlines`, and the
  latter `boundary` and `distances`; `set_service_life` takes `source`, where the years come from; and `line` goes with
  a beam's `path`. What is nested in a roof, a ceiling or a cladding follows the face it sits on,
  `create_wall_framing` frames leaning and curved walls, and assemblies are mirrored part by part.
  A new wall's axis lies in the context Plan/Axis when the model has it.
- `edit_port` changes a port and with it the one it is connected to,
  `change_group_class` gives a system another class, `relate_interference` says that two elements meet or cross, and
  `set_library` refers to an entry of a library outside the model. `set_approval` takes `requested_by` and `given_by`;
  in `set_document` a field left out stays and an empty text takes it off; and `follow` goes on through the network of
  pipes. `create_wall` takes `like`, which makes the new wall as another is;
  `create_element` makes a handrail along a wall with `railing.wall`, which `edit_element` changes with `railing`; and
  the outlines of slabs, of flat and shed roofs and of openings in slabs take arcs, as corners `[x, y, tx, ty]`.
  `edit_element` bends a straight wall with `through`, and takes a pipe's ports along with its ends. A port is turned
  the way the flow goes. Copying or cutting a pipe no longer takes the flow direction from the port it is connected to.
- The team that answers for an opening, an alignment's segment or a load is asked also when the change set only names
  the wall, the alignment or the member it belongs to.

## 0.7.11 — 2026-12-23

- ifc-model-ops 1.79.0, catalogue 1.69.0, with `copy_work_schedule`, which copies a whole work schedule, such as to
  keep it as a baseline, and `edit_property_line`, which draws a plot's boundary anew in place, its setback lines with
  it. `transform_elements` and `edit_element` take `follow`, which takes the walls joined to a moved wall along, and
  `create_element` and `edit_element` a `line`, whether a beam lies by its profile's top, middle or underside.
  `create_property_line` works a setback line out of its boundary and draws easements; `create_drawing` and
  `update_drawing` take `annotations`, the drawing's signs; `create_task`, `set_task_time` and `link_tasks` count in
  working time with `worktime`; `edit_cost_item` moves an item to another place; `create_footings` takes `below`; and
  `split_slab` divides slabs with falls, with `drains`, and clipped ones. `update_coverings` also fits what lies on
  slabs and the claddings of curved and leaning walls. Second-level space boundaries follow later changes.
- **Fixed:** a digital comprehensive plan of Lantmäteriet's national specification (Översiktsplan, a `.geojson` file
  with `"feature:mediatyp": "application/vnd.lm.oversiktsplan.v2+json"`) was read as one layer without geometries. Its
  plan, decisions and contents are now the layers `oversiktsplan`, `beslut` and `innehall` of the geodata module, the
  contents with their geometries. Plans uploaded earlier are read again when the server is updated.
- **Fixed:** a detailed plan (`.geojson`) that broke a requirement in its attributes could not be read at all on a
  Linux server, so it had no layers and its check said only that the file could not be read. Such files are read again
  when the server is updated.
- The geodata module has the requirement check `oversiktsplan_natspec` (`version` 1.0): a comprehensive plan breaks none
  of the national specification's requirements that stop a delivery; the others are warnings in its words. Migrations
  0037 and geo 0007 come with this: take a backup first, which is the way back to an earlier release.

## 0.7.10 — 2026-12-23

- ifc-model-ops 1.76.0, catalogue 1.66.0, with `reference_elements`, which lets an element belong to further storeys
  beside the one that contains it, and `set_service_life`, how many years elements or types are expected to last.
  `update_coverings` also fits a wall's cladding to the wall. A change set's answer names the openings, doors, windows
  and parts that go with an element that is moved or turned, and what goes with a moved storey, among the objects it
  changed.

## 0.7.9 — 2026-12-23

- ifc-model-ops 1.72.0, catalogue 1.63.0, with `split_slab`, which parts a slab along a line, `add_classification`,
  which puts a classification system into the model before anything is classified, `remove_from_assembly`,
  `update_alike_assemblies`, which makes the assemblies of one type like the one that was changed, and
  `release_assemblies`, which leaves one out of that. `add_to_assembly` takes `move`, straight from one whole to
  another, and `create_assembly` a `storey`. `define_type` and `edit_fill_type` take a door type's transom, threshold
  and casings. A team whose door stands in a wall that `update_alike_assemblies` moves is asked for its approval.

## 0.7.8 — 2026-12-23

- **Fixed:** letters such as å, ä and ö that a program wrote straight into an IFC file, in UTF-8 or Windows-1252, were
  left out of every name when the server read the file, and so were missing in the version an approved change proposal
  made; so were emoji written as two halves of UTF-16. They are now read, and written as ISO 10303-21 writes them. The
  uploaded file is kept as it was, but a version that has lost its letters does not get them back.
- ifc-model-ops 1.69.0, catalogue 1.60.0, with `split_space`, which gives each room its own space when a wall divides
  one, `join_spaces`, which makes them one again when the wall is gone, `swap_fill`, which makes a door a window or a
  window a door in its opening, and `set_revisions`, which writes the revisions of a sheet's or a drawing's document,
  each with its status, and with `adopt` makes several documents of one identification the issues of one.
  `create_drawing` and `update_drawing` take `axes`, the lines of a grid's axes on the drawing. `copy_elements` takes
  `storeys` and then gives a ref for each element in each of them, a storey at a time; a door type's `operation` may
  be `NOTDEFINED`; `create_dimension` takes a `drawing`; and `delete_elements` a broken record that nothing refers to.
  `compute_quantities` measures swept slabs, standing coverings and doors without a size right.
- The capabilities give `ifc_changes.max_copies`, the most copies one step of `copy_elements` or `array_elements` makes.

## 0.7.7 — 2026-12-23

- **Security:** the error texts that others than the sender read, of a proposal's trial, a building merge, an IDS file
  and a geodata import, write out the characters that cannot be seen or that turn the reading direction. A failed
  geodata import names no path on the server and quotes none of SQLite's words, and an encrypted `.ifczip` is refused
  without its member's name.
- **Security:** a team whose door or window moves or leans with the wall it stands in is asked for its approval, and
  so is one whose objects get another material through their type.
- **Changed:** while someone else holds a container's lock, a revert, the approval of a change proposal and a new
  version as a STEP patch are 423 `locked`, as the other writes to the container are. An upload through the Documents
  API 1.0 is not held by the lock.
- `GET /documents/1.0/documents/{id}/commits/{commit}/file` gives a document's file as it was at a commit its history
  lists, announced as `git.file_url`.
- A browser client on another origin reaches `/model-ops/1.0` as it reaches the rest of the API, and `/mcp` when
  `OPENCDE_CORS_ORIGINS` names its origin; `*` and `null` still do not open `/mcp`. The `GET`s of `/model-ops/1.0`
  answer with an `ETag`.
- `POST …/information-models/{model_id}/element-status/batch` records the statuses of up to 500 elements in one call
  and answers for each: `recorded`, `present` or `refused`; announced as `element_status_batch`.
- **Fixed:** the clash check's `intersection` finds elements in the same place, and those that overlap between faces
  they share, such as two walls of the same height and length that go into each other by half their thickness. They
  were not reported before, so a check that is run again may show more clashes.
- A refused publication says why in `reason` (`already_published`, `checking`, `issues`, `unknown`), and an upload that
  did not merge keeps its sender's message, which the document's history gives in `message`.
- ifc-model-ops 1.66.0, catalogue 1.57.0. **Fixed:** `compute_quantities` measured a file with a project library in
  millimetres or feet too large, lengths in millimetres a thousand times; quantities written so are to be computed
  again. An element that shares its shape with another is changed or deleted without the other, so walls and slabs that
  share one are no longer refused. Openings, doors, windows, parts and ports that a file places in the storey go along
  when their element moves, and copies keep the joints and coverings the originals have to each other. Nodes, members and
  loads of a structural model are given in the building's coordinates.
- ifc-model-ops 1.65.0, catalogue 1.56.0, with `grade_terrain`, which forms the ground under and beside a road along a
  line. `remove_properties` takes quantities out of a set of any name.
- ifc-model-ops 1.64.0, catalogue 1.55.0: `create_element` sweeps a profile of one's own along `shape.path`,
  `join_walls` joins single corners as `corners` says, and `append_element` takes the doors and windows along. What only
  a removed object, type, set or relationship had is removed with it.
- ifc-model-ops 1.63.0, catalogue 1.54.0, with thirteen operations more than 1.62.0: structural analysis models with
  their nodes, members, load groups and loads, the resources of the work, and objectives with their metrics. The teams
  of the objects an objective holds for are asked for their approval when it changes.
- ifc-model-ops 1.62.0, catalogue 1.53.0, with eleven operations more than 1.61.0: `split_segment` and
  `create_fitting` for pipes, ducts and cables, `create_alignment`, `edit_alignment`, `set_stationing` and
  `place_along` (IFC 4.3), `create_wall_framing`, `create_reinforcing_bar`, `create_stirrups`,
  `compute_space_boundaries` and `append_element`, which copies an element out of a type library. `define_type` makes
  the types of members, pipes, ducts and cables, and `create_spatial` a room from its outline and height.
- The teams of what moves with an element or a storey, such as the parts of an assembly, the bars in a beam and what
  stands on the storey, are asked for their approval, and so are those of what follows an alignment that is changed.
- ifc-model-ops 1.61.0, catalogue 1.52.0, with four operations more than 1.60.0: `assign_layer`, `edit_layer`,
  `remove_layer` and `set_face_style`. Stairs may be spirals or wind through their turn, and profiles take their outer
  round corners. The teams of the elements on a layer that is renamed, merged or removed are asked for their approval.
- ifc-model-ops 1.60.0, catalogue 1.51.0, with eight operations more than 1.59.0: `move_opening`, `flip_fill`,
  `update_coverings`, `set_constituents`, `set_shape_aspect`, `set_surface_texture`, `create_plan_symbols` and
  `edit_array`. `create_element` also makes a single flight of a stair or a ramp and one of boards, and nests an
  element in another; `set_classification` takes descriptions, `create_slab_opening` a stair's clear height, and
  `cut_terrain` writes its volumes.
- ifc-model-ops 1.59.0, catalogue 1.50.0, with nineteen operations more than 1.57.0: `create_elements`, which makes up
  to 500 walls, openings, columns or the like in one step; schedules with tasks and calendars, cost schedules with
  items, `set_units`, `create_context`, `set_true_north`, `assign_actor`, `create_geographic_element` and
  `edit_curtain_wall`. `create_element` makes any class of `IfcElement`, also without a shape, `create_spaces` a room
  drawn by its outline, and `edit_element` changes the sizes of columns, beams, plates and footings, a wall's foot and
  a slab's falls. Where a step changes a unit, the teams of every object are asked for their approval; so are the teams
  of elements whose organisation or cost changes, or whose solid is shared with an element that is edited.
- **Changed** with catalogue 1.49.0 and 1.50.0: `create_element` takes `IfcBuildingElementProxy`; `copy_elements`
  copies dimensions but no other annotations; `tidy_owner_history` also empties the author, organisation and
  authorisation of the file header; `remove_phase` removes the tasks of a phase in IFC2X3 too.
- ifc-model-ops 1.57.0, catalogue 1.48.0, with sixteen new operations: `attach_fill`, `rebase_coordinates`,
  `merge_storeys`, `edit_storey`, `adopt_guids`, `renew_guids`, `remove_representation`, `rebuild_as_extrusion`,
  `merge_stacked`, `repair_geometry`, `set_group_parent`, `set_asset`, `nest_elements`, `move_spatial`, `join_walls`
  and `clip_elements`. Leaning and curved walls, slabs with falls, roofs with a pitch for each side, elements along a
  path, outdoor rooms and layers with a role of one's own; `edit_element` also changes stairs, terrains, a roof's
  outline and a slab's slope. A team's approval is found for an element that got another GlobalId, also when it is
  then deleted, and `GET …/ifc-proposal` lists such elements in `renamed` (`step_id`, `old` and `new`).
- **Changed** with catalogue 1.48.0: a courtyard is no longer a room, so `create_spaces` makes no space of it;
  `copy_elements` copies ports and their connections; `delete_elements` also deletes a material, document or class
  named by its STEP id. A field an operation does not have is refused also when it is null, and `move_spatial`,
  `set_group_parent` and `nest_elements` must say `null` to take something out.

## 0.7.6 — 2026-12-22

- **Security:** a proposed snippet is tried and approved only as it was when it was checked. One who could change the
  topic could change its snippet type and replace the snippet with bytes that were checked as no proposal, under a
  trial that waited. The trial now fails and the approval is 409 `conflict` when the snippet has been replaced. A
  proposal that was tried before this version is proposed again before it is approved.
- **Security:** the audit log's `auth.replay_detected` is written only for a code or token used a second time. A client
  could cause it by sending the words as its `grant_type`.
- `GET …/ifc-proposal` gives `steps`, the server's own line about each operation and edit of the change set that was
  tried, with the values it gives, so that the one who approves need not go by the topic's text.
- An approval names the trial that was read, `…/ifc-proposal/approve?proposal_id=…`, with the report's new
  `proposal_id`, and is 409 when the change has been proposed again since. Without it, it is as before.
- A manager publishes an information model's containers in one call, `POST
  …/information-models/{model_id}/publication`: every container named with the ETag that was read, or none of them.
  409 names each one that cannot be published and why, `dry_run` answers without publishing, and `left_out` lists the
  model's other containers. The capabilities list it as the part `model_publication`.
- A change set says who made each of its operations with `made_by`, a list of `hand`, `code` or `ai` as long as `ops`,
  and `GET …/ifc-proposal` gives it to the one who reviews. It is the client's word: neither the trial nor the
  approval depends on it. The capabilities list the values as `ifc_changes.made_by`.
- Every member of a project reads its teams at `GET /documents/1.0/projects/{project_id}/teams`, by `team_id`, `name`
  and `mine` (whether one is in the team), but not who is in them, so that the one who makes a container or an
  information model names its team. The containers' capabilities list it as the part `teams` with `teams_url`.
- A 400 names the field that is wrong in `field` where the server can tell: the first error's field of the body or
  query, `team_id` for a team the project lacks or a team that cannot be told, and `ops` for a change set's step that
  is unknown or not one the write tools make. So do the checks of a container's `fields`, `container_type`,
  `classification`, `path` and `status`, of an information requirement, an element's status and a team, and of the
  geometry's `lod`, `classes` and `storey`. The words of `message` are unchanged.
- A geodata collection links its vector tilesets with the relation `tilesets-vector` of OGC API - Tiles, so that a
  client finds them from the collection.
- ifc-model-ops 1.47.0 (was 1.43.1), catalogue 1.40.0, with seven new operations in the trial, `/model-ops/1.0`
  and the MCP endpoint: `remove_properties`, `set_quantities` (quantities of a method of measurement of one's own),
  `compute_quantities` (the base quantities measured on the geometry with IfcOpenShell's ifc5d), `create_site`,
  `create_grid`, `edit_grid` and `create_dimension` (an IfcAnnotation DIMENSION); `create_building` takes a `site`.
  The MCP tool `set_quantities` takes its quantities as an object by name.
- ifc-model-ops 1.51.0, catalogue 1.44.0: `create_spatial` makes any spatial element IFC allows under the parents
  the standards allow, and `set_properties` takes every kind of value the templates name (lists, bounds, tables,
  references and complex properties) and writes sets on materials and profiles (`materials`, `profiles`), in a
  client's change set and as an MCP tool. `create_grid` and `edit_grid` take radial grids and arc axes, and
  `remove_psets` and `remove_properties` take materials and profiles too. `set_entity_attributes` sets explicit
  attributes of any instance after the file's schema and is refused when the step breaks one of its rules.
- ifc-model-ops 1.53.1, catalogue 1.45.0, with four new operations: `add_to_assembly` makes existing elements parts
  of an assembly or another whole, `create_group` makes a group, system, zone, distribution system or circuit,
  `create_port` puts a port on a distribution element and `connect_ports` connects two ports. `create_element` makes
  plates (`IfcPlate`), parts of built elements (`IfcBuildingElementPart`) and fasteners (`IfcMechanicalFastener`),
  and `create_slab` makes a slab a part of a whole with `part_of`. In IFC 4.3 `set_group` makes a load-bearing or
  outer-shell system an `IfcBuiltSystem` and links it to the buildings it serves with
  `IfcRelReferencedInSpatialStructure`, as IFC 4.3 deprecates the classes of IFC4, and `delete_elements` takes the
  ports of a deleted element with it.
- ifc-model-ops 1.55.0, catalogue 1.46.0: the new operation `normalize_georeference` moves the site's turn and offset
  into the map conversion, as buildingSMART advises, so that every element keeps its place on the map, or gives a
  model without a conversion one from the map coordinates of its origin.
- ifc-model-ops 1.56.0, catalogue 1.47.0: `delete_elements` takes `contents`, what becomes of what a site, building,
  storey or space holds: `delete` takes it with it, `move` puts it in `container`. **Changed:** without `contents`, a
  spatial element that holds something is no longer deleted but refused, since its contents were left without a
  container. `set_site` writes the map conversion in IFC2X3 too, as the property sets `ePSet_MapConversion` and
  `ePSet_ProjectedCRS`.
- `remove_properties` and `remove_psets` without `confirm: true` are refused when the step is given, as
  `delete_elements` is, and no longer first when the change set is tried.

## 0.7.5 â€” 2026-12-21

- The template `sv-exempel` has the status codes FU, BL, BH and RH for the documents of a Swedish project's
  stages. Projects that already have the template keep theirs.
- A change set's commits in the project's repository have the topic's title as their subject, with the file and
  version and the topic's description below it, so that the history reads as the work.
- ifc-model-ops 1.43.1 (was 1.42.0), catalogue 1.36.0: the new operation `edit_type` changes a layered type's
  layers, name or predefined type in place, and fits its walls, slabs, roofs and coverings to a new thickness. It is
  in the trial, `/model-ops/1.0` and the MCP endpoint. The wall tools take a wall whose axis is up to 10 µm off, as
  Bonsai leaves some, and a closed outline drops corners closer than 0.1 mm and spikes, so that a room between
  Bonsai's walls is bounded without the faults GEM111 and SWE001 found.
- An IFC file that refers to instances it does not have is refused in every project with 422 `dangling_reference`,
  listing each reference with whether the base and the latest version have it: an upload or a STEP patch as sent
  (`origin: "upload"`, the file kept a day as a precheck), or the server's merge of it (`origin: "merge"`).
- The comparison of two versions compares a version with dangling references, which it refused before with a
  Python error, and lists them in `dangling`.
- Each row of a merge's 412 has `reason`, the merge's kind of conflict. A deleted instance the other side still
  refers to is named as itself, with its class and its own line in each file, where the row gave the referring
  instance's class and line before.
- After the server's merge of an upload or a change set, six rules over several instances are checked (one set of a
  name per object, one container, one type, one parent, one filling and one voided element per opening, one
  material): what the merged file breaks and neither side did is 412 with `origin: "merge"` and `op: "tie"` rows.
- A worker's failure no longer passes on the text of a Python exception, which may quote the file: the server's own
  refusals keep their words, anything else says its class or that the step failed.
- Everyone turns two-step sign-in on before the pages and the OAuth2 page let them in (`OPENCDE_TWO_STEP_FOR_ALL`, on
  by default; ASVS 6.3.3): the sign-in sends them to their account page, which brings them back where they were going
  once it is on. `opencde init --dev` and `--local` write it off for their demo accounts.
- A form token stays the same for a quarter of its life, so that a page asked for twice carries the same token and
  the nightly scan compares like with like; a token is good for its whole life and at most a quarter more.
- A manager records the authority's decision on a container revision, such as a building committee's on a permit:
  `POST …/containers/{document_id}/revisions/{revision_id}/decision` with the case number, the outcome (`granted`,
  `refused`, `supplement_requested`), the day and the authority, once and under `If-Match`. The server signs it as it
  signs a revision's status, with `kind` `container_revision_decision`; the journal gets `decided`. Announced as the
  containers' part `decision` with `decision_url`. Migration 0035.
- The elements' statuses on site: a performer or any role above records an element of an information model by its
  GlobalId with a status of the template's new `element_status_codes` (`not_started`, `in_progress`, `installed`,
  `inspected`, `deviation`, in Swedish in `sv-exempel`), when and why, at
  `POST …/information-models/{model_id}/element-status`, idempotent by `client_id`; every member reads the journal
  with `GET` and a `since` cursor. Announced as the part `element_status` with `element_status_url`. Migration 0036.

## 0.7.4 — 2026-12-21

- Each entry of `conflict_details` in a 412 `version_conflict` names the instance's class in `entity`, as the schema
  spells it (`IfcWall`), also for an instance deleted on one side.
- A revert's new version gets its own `version_number`, as an upload does, instead of the earlier version's; the
  earlier version is in `reverted_from_version_index`.
- ifc-model-ops 1.42.0 (was 1.40.0), catalogue 1.35.0 unchanged. When the operations bound a space anew, a boundary
  whose face is as it was keeps its geometry, so two versions that change the same room merge without a conflict on
  each of its faces. The wall tools (`edit_element`, `split_wall`, `merge_walls`, `align_walls`, `extend_walls`,
  `mirror_elements`) take a wall as Bonsai draws one, four corners with square or mitred ends, and make its ends
  square first, as a note says; its openings of Bonsai's form follow it, their bodies as drawn.

## 0.7.3 — 2026-12-20

- Updating is easier for those who run the server:
  - Each GitHub release carries `release.json`, and its notes end with a paragraph on going back. `release.json`
    holds the tag, the commit and the images' digests, which are read back from GHCR and must match the build. It
    also holds the migrations before and after, the settings added, removed or given another default, the routes
    added and removed, and whether the release before can read the database afterwards.
  - `opencde upgrade-check`, run in the new image before the restart, changes nothing. It runs the doctor's checks
    for what the process serves and names the migrations the release will apply. It also says whether going back then
    needs the backup, and whether the process writes the stored files or only reads them. It exits 1 when the upgrade
    is not safe.
  - In compose.prod.yaml a service `migrate` runs `opencde migrate` before the new server starts, so only the `api`
    container is swapped. The servers start with `OPENCDE_MIGRATE_AT_START=false` and refuse a database that lacks a
    migration.
  - The compose overlays set each service's `OPENCDE_ROLES`, so `opencde doctor` in a container checks what that
    service serves. In `geo` that means reading `/data`, which is mounted read-only.

## 0.7.2 — 2026-12-20

- A proposed IFC file may go as a STEP patch, the lines that differ from its base version's bytes (F282 a): a topic's
  `bim_snippet` of the type `DataregiumIfcPatch`, with the schema at `GET /documents/1.0/ifc-patch/schema`. The server
  applies it byte for byte, checks the SHA-256 of the base and of the file it makes, and proposes that file as a whole
  file is. `409 base_changed`, `422 invalid_patch` with `field` and `422 patch_mismatch` tell the client to send the
  whole file. Announced as `ifc_changes.patch_snippet_type`, `patch_form`, `patch_schema` and `max_patch_lines`; a
  project that takes whole files takes patches too (migration 0034).
- A new version of an IFC document may go as a STEP patch on one of its versions (F284 a): in an upload session, the
  file's patch goes to `POST /documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}` in place of the
  instructions, the parts and the completion, and the server completes the file it makes as an upload built on that
  version (the ids moved, the merge, `412 version_conflict`). `409 base_changed`, `422 invalid_patch`,
  `422 patch_mismatch` and `413` leave the file for the whole upload in the same session. Announced as
  `ifc_changes.version_patch_url`; the patch's `provenance` becomes the version's `ai_model` and `tool_call`.

## 0.7.1 — 2026-12-20

- ifc-model-ops 1.40.0 (was 1.21.0), catalogue 1.35.0: the trial, `/model-ops/1.0` and the MCP endpoint take all 64
  operations, among them `create_dormer`, `split_wall`, `merge_walls`, `create_footings`, `create_assembly`,
  `array_elements`, `create_coverings`, `create_slab_opening`, `create_terrain`, `create_building`, `create_drawing`,
  `set_status` and `create_phase`, listed in `ifc_changes.ops_tools`. An operation the server has no copy of the tool
  for, and one with a field the catalogue added to an older tool (a wall's `base`, a slab's `slope`, `copy_elements`'
  `angle` and `about`, a stair's `end` and others), is checked against the catalogue's own schema and limits; a field
  left out gets the core's default. The older MCP tools name those fields too.
- What a trial makes and changes gets the core's own owner history, with Dataregium as the application and the core's
  neutral user, instead of naming the proposer in the file; the journal names the proposer.
- A room made by `create_spaces` is drawn to the walls' inner faces, so its gross floor area is its net one.

## 0.7.0 — 2026-12-20

- An organisation's OIR and AIR may check against IDS with a file of their own: `PUT`/`GET
  /documents/1.0/organisations/{organisation_id}/information-requirements/{requirement_id}/ids`, announced as
  `organisation_requirement_ids_url` and the part `requirement_ids`. The requirement's `check` carries `ids_file`
  (`name`, `sha256`, `size`, `uploaded_at`, and `url` in the organisation's lists); the IFC check of the projects it
  reaches names it in `requirement_id`, and a container's entry follows the file's SHA-256.
- Type libraries at an asset's level: `/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries`,
  kept by the organisation's managers and reached from the files of the projects linked to the asset, announced as
  `asset_type_libraries_url`. Libraries list `asset_id`, and the level `asset` comes between the project's and the
  organisation's.
- An organisation or an asset is not deleted while it keeps type libraries (409), so that their files go with them.
- Removed: the verifikat's own signature routes, deprecated in 0.6.0: `GET /kpl/1.0/signing-key` and `GET`/`POST
  /kpl/1.0/projects/{project_id}/topics/{topic_id}/comments/{comment_id}/signature`, and `signature_url` and
  `signing_key_url` in `extensions.kpl`. A control plan's comment is signed as it arrives, as a JWS in BCF; verify it
  with `/documents/1.0/jwks`.
- An administrator reaches the administration pages and API only once two-step sign-in is on for their account
  (`OPENCDE_TWO_STEP_FOR_ADMINS`, on by default): the pages send them to `/account`, and the API answers `403` with
  `code: two_step_required`.
- `OPENCDE_BACKUP_AGE_RECIPIENTS` encrypts every backup with age to public keys: `opencde backup` writes one file,
  `opencde-backup-<time>.tar.age`, that the server itself cannot read, and `opencde restore FILE --identity KEY`
  opens it. The image carries `age`.
- The named IFC query `element-properties` (`global_id`): every property of one object, from its own property sets
  and from its type's, with `source`. IFC-DB is locked at c8d2d67 (was bfb1c49).
- buildingSMART's gherkin rules and IfcMCP's edits run shut in with Landlock as the other IFC workers do, also the
  worker that holds a large working copy: the rules read the file and run from their own environment, an edit writes
  the file in the worker's own folder and the server moves it in, and none writes anywhere else. A confined worker may
  now make and remove folders in its own temporary folder.
- On https the web session's cookie is `__Host-opencde_session`, which neither a subdomain nor plain http can set or
  overwrite. Everyone signed in to the web pages signs in again once after the update.
- `OPENCDE_SECRET_KEY_PREVIOUS` rotates the secret key: the form tokens the old key signed still hold, and the forges'
  tokens it sealed open and are sealed again with the new key at their next push.
- Two-step sign-in (TOTP, RFC 6238): each user turns it on under `/account` with an authenticator app and gets ten
  recovery codes, shown once. The sign-in page and the OAuth2 authorization page then ask for a code as well; a code
  is good once, and a wrong one counts as a failed sign-in. An administrator turns it off for a user who has lost
  both. It needs the server's own data in PostgreSQL (migration 0032), and the key is kept encrypted with the
  server's secret key.

## 0.6.0 — 2026-12-06

- ifc-model-ops 1.11.0 (catalogue 1.7.0): the new operations `change_type`, `purge_unused`, `rotate_elements`,
  `mirror_elements` and `copy_elements`, in a change set's `ops` and as MCP write tools. Each copy gets a ref, in the
  order the elements are given.
- ifc-model-ops 1.12.0 (catalogue 1.8.0): the new operation `edit_fill_type` changes a door or window type's
  lining and panels in place, and its doors and windows with it. 1.12.1 takes a library's type into an IFC2X3
  model too, and `purge_unused` no longer fails there.
- ifc-model-ops 1.14.0 (catalogue 1.10.0): `create_element` makes straight ramps (`IfcRamp` with `ramp`: length,
  rise, width, thickness and landing) and takes steel and timber sections as IFC's parameterized profiles (`shape`
  `profile` `i`, `l`, `u`, `t`, `rectangle_hollow` or `circle_hollow`, with `wall`, `flange`, `fillet` and
  `section`). The MCP tool's schema now names `ramp` and the section fields; a call gives them as null when unused.
- ifc-model-ops 1.20.0 (catalogue 1.16.0): `define_type` gives a column or beam type a `profile`, which an element
  takes with `shape.profile` `type`; `create_element` makes quarter- and half-turn stairs (`stair.turn`, `first`,
  `angle`) and railings along an edge (`railing`); `create_roof` makes gambrel and mansard roofs (`lower_pitch`,
  `break`); and the new operation `set_group` puts spaces in a zone or elements in a system. The MCP tools'
  schemas for `define_type`, `create_roof` and `create_element` are now the catalogue's.
- A type library's file answers 304 when `If-None-Match` names its SHA-256.
- The administration's page for the server's type libraries, `/admin/cde/type-libraries`, the OpenCDE module's first
  page in the administration (ADR 0033): upload a library or its next version from a form, and remove one with the
  administrator's password. A module names its pages (`admin_pages`) and the menu links them; Caddy sends
  `/admin/cde/*` to the module's process.
- The installation's processes (ADR 0033): each process writes its roles and version in `server_processes`
  (migration 0028) at every round of the cleaner, and the administration's overview lists them.
- ifc-model-ops 1.21.0 (catalogue 1.17.0): the new operation `set_approval` puts objects under an approval
  (`IfcApproval`), such as a control area released for construction, with a status, level and date; it writes no
  person.
- Deprecated: `POST`/`GET /kpl/1.0/…/comments/{c}/signature` and `GET /kpl/1.0/signing-key`. The JWS in BCF and
  `/documents/1.0/jwks` replace them; a later release removes them. `/kpl/1.0/projects` and the properties stay.
- With the IFC-DB module, an IFC version holding a control plan whose topic has the label `Kontrollplan` is signed
  as a JWS in a BCF document the topic references, `<document_id>-v<version_index>.jws`, each naming the one before.
- Fixed: `/kpl/1.0` and `/manage/1.0` answer a browser's CORS preflight like the other APIs; a browser client could
  not reach them.
- A comment on a topic with the label `Kontrollplan` is signed as it arrives, and the signature is added as a JWS in
  a BCF document the topic references, `<comment_guid>.jws`. The template `kontrollplan-pbl` has the label.
- The server's signing keys as a JWK Set at `/documents/1.0/jwks`, announced as the containers' `jwks_url`, for
  the JWS signatures of the control plan in IFC.
- A performer reads the BCF documents that a document reference of a topic assigned to it names, such as a
  verifikat's attachments, and no other document of the project.
- A type library's types name a `preview`: `…/types/{guid}/preview.glb`, the type's shape as binary glTF
  (Y up, metres, a primitive per surface colour), or null for a type without a shape of its own.
- Type libraries (ADR 0038): an IFC container of a project becomes a library of types at the project's, a team's or
  a file's level, under `/documents/1.0/projects/{project_id}/type-libraries`, announced as the containers' part
  `type_libraries`. A change set's `append_type`, `update_type` and `lift_type` name a library by its id and may
  use only those the proposer reaches from the change set's container.
- Uploaded type libraries: the server's in the administration API (`/admin/api/type-libraries`), an organisation's
  for its managers (`/documents/1.0/organisations/{organisation_id}/type-libraries`) and each user's own
  (`/documents/1.0/users/me/type-libraries`), each upload a version of its own. A member reaches the server's, the
  organisation's of a linked project and the member's own; the capabilities name `organisation_type_libraries_url`
  and `my_type_libraries_url`. Each library in the list names its file (`file_name`, `size_in_bytes`, `sha256`) and
  where it is downloaded (`links.file`), an uploaded one's at `…/type-libraries/{library_id}/file`.
- The server's signature on a container revision's status (ADR 0039): a manager has a shared or published
  revision signed with `POST …/containers/{document_id}/revisions/{revision_id}/signature`, once per state, and
  every member who sees it reads it with `GET`. The signed text names `kind` `container_revision_status` and holds
  the revision's code, status, state and its file's SHA-256; the keys are at `/documents/1.0/signing-key`, the
  same as the control plans'. Announced as the containers' part `revision_signature`; the journal gets `signed`.
- MCP: `append_type`, `update_type` and `lift_type` as write tools, and `list_type_libraries`, which gives the
  libraries a change set may take types from with their types.

## 0.5.0 — 2026-12-05

- Control plans (F228 a): two project roles, `commenter`, who reads the project and comments, and `performer`, who is
  no member and reaches only the BCF topics assigned to it, comments and adds viewpoints on them and sets their status.
- Control plans on the BCF API under `/kpl/1.0` (F229 a to F231 a), with PostgreSQL: the caller's projects and its
  role, a control point's properties under `If-Match`, the server's Ed25519 signature on a verifikat, which is then
  neither changed nor deleted, nor is its topic, and the public keys at `/kpl/1.0/signing-key`. The capabilities name it under
  `extensions.kpl`.
- The admin API makes a project from the `kontrollplan-pbl` template, and a publication takes the committee's
  `decision_case` and `decision_date`.
- Information containers on the documents, the first part (ADR 0035), with PostgreSQL: a project's template for its
  containers (the information identifier's fields and code lists, status codes, revision rule, classification system
  and container types; `neutral` and `sv-exempel` to start from), a list of the containers a member sees by path,
  type, classification and team with pages and an ETag, and a container's identifier, title, description, type,
  classification and path changed under `If-Match`. The Documents API 1.0 is unchanged. The capabilities name it
  under `extensions.containers` with the parts that are built.
- The information containers' revisions: a container is created with the Documents API's part instructions for its
  first version, with the user's own token; a version goes into the revision in work in progress, or opens a new one
  after a shared or published revision; a revision is shared after review and published after approval, with its
  code by the project's rule (P01, C01), an outcome and a reason, and an annotated tag on the version's commit; the
  journal says who moved it and when, for every member. The publication publishes the container's revision with it.
- A container's work in progress is its team's (`team_visibility`): a new container, also one uploaded through the
  Documents API 1.0, gets its uploader's team when there is exactly one; its versions in `wip` are seen only by that
  team and the project's managers, wherever a version is shown, and only they add versions to it or approve a change
  set into it (403 otherwise). The others see a container once a revision is shared. A precheck is read by its author
  and the managers only, and a change set whose base the proposer does not see is refused with 400 when it is
  uploaded, instead of failing its trial.
- A browser can write under `If-Match`: CORS allows the `If-Match` header and the `PATCH` method, so that the
  containers, their template and the control plans' properties can be changed from a web client.
- Information models (`information_models` in `extensions.containers.parts`): a project's named sets of containers,
  each with a description and a responsible team, a container in as many as it belongs to, its members added and
  taken out under `If-Match` without a new revision, and a journal; a container names its models.
- Information requirements (`requirements` in `extensions.containers.parts`): the project's (PIR) and a team's
  (EIR), each with a check for IFC (the schema, STEP, buildingSMART's rules or one of the project's IDS containers)
  and a scope by team, container type and classification. A container's revision has those of its scope with their
  results; its team adds one or takes one out with a reason while in `wip`, sharing freezes the set, and the next
  revision inherits the choices. Each container has a `requirements_summary`, and its revision a `changed_at`.
- Organisations and assets (`organisations` in `extensions.containers.parts`): the administrator keeps them, with
  members (`member`, `manager`) and teams, on the administration pages and in `/admin/api`, and links a project to an
  organisation and one of its assets. An organisation's managers keep its OIR and its assets' AIR under
  `/documents/1.0/organisations/{organisation_id}/information-requirements`; they reach the containers of its
  projects as the project's own requirements do. A member reads its organisations and a project's organisation.
  Migration 0016 makes every document's versions one shared revision, or a published one where a version was
  published.
- Checks of geodata for information requirements, with the geodata module: a GeoPackage or GeoJSON file can be read
  (`geodata_readable`), its layers are in the coordinate system the requirement names (`geodata_crs`), and it has the
  layers and fields the requirement lists (`geodata_layers`). `check_kinds` in `extensions.containers` lists the
  checks a server offers with their file types. `GET /geo/1.0/projects/{project_id}/collections?model={model_id}` gives
  the layers of an information model's containers (`model_collections_url`).
- A change set's `ops` are checked as Dataspatium's write tools check a call, whoever sends them: each operation must
  be one its tool makes, within its limits (ids, rooms, lengths, corners, texts), with each field the value the tool
  gives it or null; otherwise the change set is refused with 400, naming the step.
- An uploaded IFC file's ids are also moved above the document's history where the latest version has the same id for
  another instance: another GlobalId, a GlobalId on one side only, or another class where neither has one (F247 a), as
  when a file restored to an older state is added to. The moves are in `ifc_renumbered`, as before.
- `POST /documents/1.0/documents/{id}/revert` goes back to an earlier version as a new one (F248 b, ADR 0037): the
  earlier file as it was, its STEP ids kept and the guard of the document's history written, with
  `reverted_from_version_index`; 412 when a newer version has come since `base_version_index`. The capabilities name
  it under `extensions.revert`.
- A version's page has "Go back to this version" for whoever may add the document's versions, on any version but the
  latest; it works without JavaScript.
- The modelling operations are those of ifc-model-ops 1.7.1 (catalogue 1.3.0), now a locked dependency whose core
  applies them (ADR 0036): `set_material`, `remove_classification` and `parents` in `set_classification` are taken
  in a change set's `ops` and by the MCP write tools. Every page and the OpenAPI description show "Uses ifc-model-ops,
  https://github.com/marwiss/ifc-model-ops, licensed under AGPL-3.0-or-later."
- ifc-model-ops 1.8.0 (catalogue 1.4.0): `set_classification` and `remove_classification` take `materials`, names of
  the model's materials, beside `ids` or instead, so that a material gets a class of a system and loses it again.
- ifc-model-ops 1.9.0 (catalogue 1.5.0): the new operation `set_document` refers elements to a document outside the
  model (an IfcDocumentReference), in a change set's `ops` and as an MCP write tool.
- `OPENCDE_DATASPATIUM_URL` must be an http(s) address, since the pages make it a link.
- A change set may carry `changeset_id`: the GlobalIds its operations make are then derived from it as
  ifc-model-ops's core derives them, so that the app's preview and the server's trial agree. The MCP endpoint's
  change sets carry their handle.
- A completion that answers after its keep-alive spaces is documented in the client guide: the error body's `code`
  decides, as the status was sent first.
- The modelling operations over REST under `/model-ops/1.0` (ADR 0036): a change set opened on an IFC version, its
  steps added as operations of the catalogue and checked as the write tools check them, its step count as the ETag
  for `If-Match`, tried on demand with the GlobalIds derived from its id, and proposed on a BCF topic; `commit` is
  always 403. The capabilities name it under `extensions.model_ops`.
- A requirement may check a detailed plan against Lantmäteriet's national specification Detaljplan 4.1
  (`detaljplan_natspec`): a `.geojson` delivery is recognised by its media type in the file, its plans and provisions
  become two layers, and the requirements the national geodata platform checks are judged, the geometries in PostGIS;
  the list of requirements is `opencde/geo/natspec-detaljplan-4.1.json`.
- A project is closed and handed over to operation (K17, `handover` in the containers' parts): a manager closes it
  with a date it is kept until, its published containers go to the project's asset, every member is a viewer
  afterwards, and the asset's organisation reads and downloads what it was handed. The containers and
  `GET /kpl/1.0/projects` say `handover_state`; an administrator may open the project again.
- `DP-Krav-0017` of the detailed plans is checked where the installation has fetched Boverket's catalogue of plan
  provisions with `opencde geo catalogue --accept-terms`: a provision's reference and wording must be the catalogue's
  (a warning). The shared list marks it `needs: "catalogue"`.
- Searching a project's containers (`search` in the containers' parts): the list takes `q` (text in the title,
  description or information identifier), `state`, `status`, `revision` and `field=name:code`.
- A container's lock while one person edits it (`lock` in the containers' parts): `PUT` and `DELETE
  …/containers/{document_id}/lock`, with an expiry; while someone else holds it, every write to the container through
  the extension is 423 `locked` with `held_by` and `until`. A manager may release anyone's; the journal has `locked`
  and `unlocked`.

## 0.4.0 — 2026-11-30

- IFC Three-Way Merge is the server's only merge (F227 b): Perl and ifcmerge are gone from the image, and
  `OPENCDE_MERGE_ENGINE`, `OPENCDE_IFCMERGE_PATH` and `OPENCDE_PERL_PATH` are no longer read. The capabilities say
  `git.merge_engine: "ifc3way"`, and `git.ifcmerge` still says whether an upload on an older base is merged.
- A merge gives the upload's new instances ids above the document's highest STEP id, and a merged version's
  metadata gives `ifc_merge_resolved`, the owner histories the merge settled by itself.
- IFC Three-Way Merge 0.8.1 with its reading in Rust on x86_64, Windows and macOS: a merge of a large model takes about
  half the time, with the same result.

## 0.3.0 — 2026-11-30

- With IFC Three-Way Merge (0.7.0), an upload or a change set on an older base that was written anew with new ids is
  aligned to the base and merged instead of refused; `ifc_renumbered` maps its own ids, and `ifc_merge_aligned` gives
  the counts.
- `opencde doctor --role` checks only what a process serves. In the geodata module's service beside the
  OpenCDE server it runs the module's rows and only reads the stored files, which that service mounts read-only.
- `GET /geo/1.0/projects` gives the signed-in user and their projects, with each project's role, number of layers,
  last finished reading and links, so that a client finds a project also on a server that has the geodata module alone;
  the capabilities name it in `extensions.geo.projects_url`.
- The IFC workers (conversion, geometry, checks, comparisons, change sets, IfcMCP's reading tools and more) shut
  themselves in with Landlock where Linux has it, to the files the server gives them and their own temporary folder;
  the gherkin rules and IfcMCP's edits run as before, and `opencde doctor` shows the confinement.
- `OPENCDE_MERGE_ENGINE=ifc3way` merges an upload or a change set on an older base with IFC Three-Way Merge 0.6.1
  instead of ifcmerge, with the answers in the same form; ifcmerge stays the default.

## 0.2.0 — 2026-11-29

- Two uploads on the same base version at once no longer both become versions: the document's latest version is
  checked in the new version's transaction, so that the second gets the 412 `version_conflict` it would get later.
- Every version of an IFC file carries `ifc_max_step_id` (`integer64`) in its metadata: the highest STEP id the
  document's versions have had, kept with the document (PostgreSQL migration 0008) and raised by every new version, so
  that a client gives no id again that a version deleted.
- An upload of a new version of an IFC file no longer gives an id that an earlier version deleted: such an id is moved
  above the document's history in the whole file, and the version's metadata names the moves in `ifc_renumbered`; a
  file whose highest instance is below the history is kept with the app's guard of it (`StepIdGuard`, F98 a), the
  base's own guard when the upload left it out. A change
  set's worker numbers what it makes above the document's history, not the base file's alone.
- The comparison of two IFC versions of one document whose GlobalIds keep their STEP ids is also made instance by
  instance (`by: "step"`): each element names the STEP ids added, changed (`step_ids`, in the second file) and
  removed (`step_ids_removed`, in the first) that belong to it, and the instances no object reaches or that more than
  100 objects reach are listed as `unplaced` and `shared`; a re-export, or two documents, are compared by GlobalId
  (`by: "guid"`).
- With `OPENCDE_GIT_ENABLED` (tiers 2 and 3, the server's own data in PostgreSQL) every version of a text file is a
  commit on its project's `main`, made in the version's transaction, and its metadata names it in `git_commit`;
  an upload's file entry may give `message` for the commit, and the capabilities announce `git`. The backup holds
  each repository as a bundle and restores it, the repository goes with its project, the doctor says whether git
  answers, and the image has git. PostgreSQL migration 0009. `opencde git migrate` gives the projects without a
  repository their history from their versions, and the doctor names how many still lack it. The cleaner's round
  repacks a repository whose loose objects have grown and takes away what a deletion left.
- With the repositories, the BIM functions and ifcmerge, which the image now has at a pinned commit, an upload of
  an IFC file on an older base is merged with the versions since rather than refused: the result is the next
  version, with `merged_with_version_index`, and its commit a merge of `main` and a side commit with the upload as
  it came. What both sides changed differently, and a placement both moved, is `412 version_conflict` with
  `conflicts` and `conflict_details` as for an approval; the capabilities' `git.ifcmerge` says whether the server
  merges, and the doctor tries a merge of its own.
- ifcmerge gets each instance written `#id=CLASS(...)`, so that a file from a tool that writes `#id= CLASS` is merged
  with sides written by IfcOpenShell instead of colliding on every instance, and the actors both sides made alike,
  such as the application in their owner histories, stand once in the merged file.
- With the repositories, a change set's trial is a commit on the proposal's branch (`refs/heads/proposals/<id>`) and
  its approval a merge commit with the approver as committer. A change set approved on an older base is merged by
  ifcmerge with the latest version, as an upload is, instead of by the server's own comparison of the change sets:
  the merged file is tried against the latest version's findings, the version gets `merged_with_version_index` and
  `ifc_renumbered`, and the trial `merged_with_version_index` and `renumbered`, the ids of its new instances in the
  version. A collision is `412 version_conflict` with the keys `#<step>.<attribute>` and `merge`, as for an upload,
  and each conflict's `change_index` names the change in the change set it meets; a server without ifcmerge answers
  `["*"]`. The approval no longer reads IFC-DB's graph.
- With the repositories, `GET /documents/1.0/documents/{id}/history` lists the commits of a document's file (versions,
  uploads as they came, change sets' trials and uploads that did not merge), `GET …/versions/{index}/commit` gives a
  version's commit, and `GET /documents/1.0/documents/{id}/ifc-diff?a=&b=` compares any two of them; an upload that
  did not merge is kept a day on a conflict's branch, named in the 412 as `conflict_commit`. The capabilities give
  `git.history_url`, `git.commit_url` and `ifc_diff.sides_url`.
- With the BIM functions and PostgreSQL, the MCP endpoint offers IfcOpenShell's IfcMCP tools (ADR 0031): reading a
  version or a working copy (`ifc_summary`, `ifc_tree`, `ifc_info`, `ifc_select` and more), and on a working copy
  that `ifc_open` makes, editing with an allow-list of `ifcopenshell.api` functions, ShapeBuilder and quantities;
  `ifc_propose` makes the copy a proposal as a whole file, which a person approves. No tool loads, saves or
  draws a file; the pictures are Dataspatium's. PostgreSQL migration 0010.
- A working copy of a model of 50 MB or more keeps its IfcMCP worker between an AI's calls, so that only the first
  reads the model (`OPENCDE_IFCMCP_RESIDENTS`, 2, and `OPENCDE_IFCMCP_RESIDENT_MB`, 50); its edits are written when the
  calls pause, before `ifc_propose` and when the worker is let go after 15 minutes unused.
- The core (users, projects, sign-in, administration) and the OpenCDE server are roles of a process: `opencde serve
  --role core` or `--role cde` (`OPENCDE_ROLES`) serves one of them, with the server's own data in PostgreSQL, so
  that they can run in processes of their own against one database; without a role a process serves both, as before.
- The geodata module, off until `OPENCDE_MODULES` names `geo` (PostgreSQL with PostGIS, `docker/compose.geo.yaml`):
  it reads each version of a GeoPackage document into its layers and serves them as OGC API - Features - Part 1,
  read-only, under `/geo/1.0/projects/{project_id}/`, with a token of the Documents scope; the capabilities name it in
  `extensions.geo`.
- The geodata module also reads GeoJSON files (in CRS84, or in the EPSG code an older file names; coordinates that are
  not numbers fail the file), keeps every version
  read (`?version=`, with links between the versions and to the Documents API), filters the items with Basic CQL2 on
  the layer's queryables, and serves each layer as vector tiles (OGC API - Tiles, MVT in WebMercatorQuad) with a rate
  limit of their own (`OPENCDE_RATE_LIMIT_TILES`).
- A project's mirror can push through the server's GitHub App (`OPENCDE_GIT_GITHUB_APP_ID`,
  `OPENCDE_GIT_GITHUB_APP_KEY_FILE`): an administrator who manages the project connects it, and each push gets a
  token for that repository alone, given back once the push is done. A process that serves the geodata module refuses
  to start where it could read the app's key.
- The worker that reads a geodata file shuts itself in with Landlock (Linux 5.13 and later) to that one file, with no
  TCP, before it reads a byte of it; in production a system without Landlock leaves the files unread unless
  `OPENCDE_GEO_ALLOW_UNCONFINED` is true, and `opencde doctor` shows the geodata reader's confinement. ifcmerge runs
  shut in the same way, to the merge's folder and the system's own folders.
- A server without the OpenCDE module takes its geodata files through the module's own way in: `POST
  /geo/1.0/projects/{id}/files` (and `…/files/{file_id}/versions`) with the file as the body, checked by its first bytes
  and an optional `Content-Digest` or `?sha256=`, with `Idempotency-Key`; `GET` lists the files and their versions with
  what was read of them, and `DELETE` follows `If-Match`. `extensions.geo.files` in the capabilities,
  `OPENCDE_GEO_MAX_FILE_BYTES` and `docker/compose.geo-only.yaml`.
- A whole IFC file can be proposed on a base version as a topic's snippet of the type `DataregiumIfcFile`, with the
  base and what made it in the upload's query; it is checked as it is, given back at `…/ifc-proposal/file`, compared
  by its `commit`, and approved as a change set is. The capabilities' `ifc_changes` names it.
- With `OPENCDE_GIT_FILES_KEPT_DAYS` the cleaner's round takes the file of an old version out of the storage once
  its repository holds the same bytes and it has not been read for that many days, never the latest version of a
  document or a published one; whatever reads the version (the download, the diff, a trial, a merge, a clash
  check, a publication) reads it back out of git first. Unset, every file stays.
- With `OPENCDE_GIT_REMOTES_ENABLED` and the forges' hosts in `OPENCDE_GIT_REMOTE_HOSTS`, a project's manager can
  mirror its repository to a forge such as GitHub (ADR 0032): `PUT /manage/1.0/projects/{id}/remote` with the https
  address of an empty repository, a fine-grained token for it, when it expires and `acknowledged: true`. The token is
  kept sealed and never shown again; the server pushes `main` and the proposals' branches one way, never over a change
  made at the forge, and mirrors a commit with a file over the forge's limit without it (`Dataregium-Left-Out`).
  `GET` gives the status, `DELETE` ends it; `git.remote` in the capabilities. PostgreSQL migration 0011. The
  `postgres` extra now brings `cryptography`.
- An upload or an approval on an older base where both sides changed a complex instance (a rational B-spline, say)
  is `412 version_conflict` with `["*"]`, and a merged file with an instance left empty is refused the same way:
  ifcmerge has been seen to empty such an instance without a conflict.
- A change in a change set's `changes` on an attribute that a key of `keep_theirs` names is left out as given up,
  rather than failing on the latest version, so a client may send its changes as they were with the keys it gives up.
- The guide's command for the backup that moves a server from the graph to PostgreSQL runs in a one-off container of
  the pulled image, without the entrypoint's `opencde` and with `--no-deps`, and names the release's image tag.

## 0.1.0 — 2026-11-24

The first beta of the one series: what 3.0.0 had, in three tiers chosen with
`OPENCDE_TIER` (documents, bim-gis as the default, experimental with IFC-DB's
graph), with the server's own data in PostgreSQL in tiers 1 and 2.

- A graph's backup holds the nodes without a unique key too, by the ids the server gave them: teams with their
  members and responsible user, a version's publication, the components of viewpoints, the trials of change sets,
  clash checks, merges and request log entries. A move from the graph to PostgreSQL makes them rows; write the
  backup for it with this release, as one from an earlier release leaves them out.
- A conversion or a preparation whose project is deleted while it runs no longer leaves its model in the IFC graph and
  its geometry in the storage: the job imports nothing once its record is gone, and takes out what it made when the
  project went meanwhile.
- Deleting a project also takes its merges' models out of the IFC graph: a preparation's copy, kept a day after it
  is done, stayed in the graph with no record left to find it. PostgreSQL gets migration 0007, which redefines the
  view `project_models`.
- A topic's BIM snippet, a BCF project document and a viewpoint's snapshot are stored under keys the server makes,
  never under the guid the client chose; a change set the schema refuses is checked beside the topic's snippet and
  no longer removes the one before. A snippet stored under its topic's guid moves to the new key with its next
  upload.
- A check whose worker ends with an error, such as a MemoryError under `OPENCDE_IFC_DB_MEMORY_MB`, now stores
  that error instead of a JSON error about an empty answer: an exit code other than 0 counts as an answer only
  with something on stdout, as IFC-DB reads its own workers.
- IFC-DB is locked at bfb1c49 (was 34d7d45). Its workers tell a missing IfcOpenShell from one whose libraries do
  not load, as under a low `OPENCDE_IFC_DB_MEMORY_MB`: the conversion and `opencde ifc-db export` then name the
  ImportError where they said "IfcOpenShell is not installed", and `--verify` stops with it where it showed a
  check that needs IfcOpenShell as unknown; a merge's workers say when they run out of memory under their limit.
  The server's own workers now start in IFC-DB's worker environment (OpenBLAS on one thread, glibc's malloc on two
  arenas, unless set), as the library's workers do, so that fewer threads reserve address space under the limit.
  Deleting a project goes past a file it cannot remove, as on Windows while a conversion maps a version: it no
  longer answers 500 without its `project.delete` audit event, its other files go, and the held one stays and is
  named in the log. A model's geometry files go one by one in the same way, also in `opencde ifc-db prune`, which
  stopped at such a file.
- The BIM functions of tier 2 run on the versions' IFC files without IFC-DB's graph (F59):
  `OPENCDE_BIM_ENABLED=true`, which `opencde init --tier bim-gis` writes and tier 1 refuses, turns on the check
  of each upload and the precheck with the refusal of uploads with errors, the diff, the clash check, the rooms,
  bSDD, the change sets' trial and approval, and the query of what changed since a version, each in a worker
  process with IfcOpenShell as before; the capabilities announce the checks, the precheck, the diff, the clash
  check and the trial, and the MCP tools that try change sets and check clashes come with them, while the query
  of what changed since a version answers over the API alone (`ifc_queries` and `server_query` stay with
  IFC-DB). Without a graph an upload is converted into nothing, an approval compares the
  keys the clients wrote, and what only the graph answers (the named queries, the geometry, the merge of a
  building, what no GlobalId reaches) stays off and says so. IFC-DB brings the BIM functions too, as before, and
  `opencde doctor` says when IfcOpenShell is missing for them.
- The tier says what a server offers: `OPENCDE_TIER` is `documents` (tier 1, Documents: the Foundation and Documents
  APIs, with `OPENCDE_APIS` then `["documents"]` by default), `bim-gis` (tier 2, BIM + GIS: BCF API 3.0 and 2.1 too,
  and the MCP endpoint) or `experimental` (tier 3, Experimental: IFC-DB's graph too, `OPENCDE_IFC_DB_ENABLED` with
  Neo4j or Memgraph, and the choice of keeping the server's own data in a graph). A function can be off within the
  tier but never on above it: the server refuses to start, naming the setting, when `OPENCDE_APIS`,
  `OPENCDE_MCP_ENABLED`, `OPENCDE_BIM_ENABLED` or `OPENCDE_IFC_DB_ENABLED` asks for more than the tier offers.
  Tiers 1 and 2 keep the server's own data in PostgreSQL alone and need `OPENCDE_STORE_URL`. Unset, the tier is
  `bim-gis`, as `opencde init` writes by default: a server with IFC-DB on or with its own data in a graph, as
  before the tiers, refuses to start until `OPENCDE_TIER=experimental` is set, and the refusal says so.
  `GET /.well-known/dataregium` gives `tier` at its top level,
  and `opencde doctor` and the administration's overview show it.
- A version the server writes from a change set keeps the STEP ids as Dataspatium does since its b408004: when
  the change deletes the file's highest instance, a loose `IfcDocumentReference` named `StepIdGuard` at the next
  id holds it, so that no writer gives a deleted id again, and a guard already in the file stays (copied from
  the app's `python/dataspatium.py`).
- The check of what no GlobalId reaches (tier 3) leaves out Dataspatium's guard of the STEP ids, a loose
  `IfcDocumentReference` named `StepIdGuard`, and the server's proposal to remove what nothing reaches leaves it in
  the file.
- The local engine runs on the computer itself too (F78 a): `opencde init --local --no-container` writes a `.env`
  whose `COMPOSE_FILE` names `compose.local-databases.yaml`, which runs PostgreSQL and the graph, published on the
  computer's loopback alone, and no API container, beside `uv run opencde serve`. `opencde init --local` names the
  databases on the loopback in either way, and inside Compose the stack's own addresses replace them.
- The local engine starts in its container (F77 a): `compose.local.yaml` sets `OPENCDE_LOCAL_IN_CONTAINER=true`,
  so that `opencde serve` listens on the container's own interfaces, which Compose publishes on the computer's
  loopback alone; outside a container `opencde serve` refuses the setting on every interface, the loopback too,
  and `opencde doctor` shows where the engine listens and fails on the setting outside a container. Before, the
  engine's container never started, since `serve` refused every interface but the loopback, which a container's
  port does not reach.
- `opencde init` writes the `.env`, which holds the passwords and the secret key, readable by its owner alone
  (mode 0600), also when `--force` overwrites one; without a container, the local engine's next steps begin with
  `uv sync --extra postgres --extra ifc-db`.
- A tool call of the MCP endpoint that cannot reach PostgreSQL answers 503 `unavailable`, as the API's routes
  do, instead of an internal error.
- Compose keeps the server's own data in PostgreSQL by default (ADR 0029): `docker/compose.yaml` starts the service
  `store` (`docker.io/library/postgres:17.6-alpine`, user and database `opencde`, the password
  `OPENCDE_STORE_PASSWORD`, which Compose requires), published nowhere but on `127.0.0.1:5442` by `compose.dev.yaml`
  (`OPENCDE_DEV_POSTGRES_PORT`), and gives the api container
  `OPENCDE_STORE_URL=postgresql://opencde@store:5432/opencde`; the API and the nightly backup wait for it, and the
  backup takes it too. `OPENCDE_STACK_STORE_URL` names another PostgreSQL, such as a managed one, and set but empty
  keeps the server's own data in the graph as before PostgreSQL (tier 3 only). The graph, Neo4j, starts only with
  `COMPOSE_PROFILES=graph` in `.env` (tier 3), and `compose.memgraph.yaml`, `compose.bolt.yaml`,
  `compose.workcopy.yaml`, `compose.small.yaml` and `compose.external-db.yaml` are for tier 3.
- `opencde init` writes `OPENCDE_TIER` (`bim-gis` unless `--tier` names another tier; `experimental` after a yes to the
  guide's question about IFC-DB or the graph, and with `--local`), `OPENCDE_STORE_URL` (in development
  `postgresql://opencde@127.0.0.1:5442/opencde`, for commands run on the host, and in production
  `postgresql://opencde@store:5432/opencde`) and a random `OPENCDE_STORE_PASSWORD`. The graph's settings
  (`OPENCDE_GRAPH_DIALECT`, `_URI`, `_USER` and `_PASSWORD`, `NEO4J_HEAP`, `NEO4J_PAGECACHE` and in development the
  `OPENCDE_DEV_NEO4J_*` ports), `OPENCDE_IFC_DB_ENABLED=true` and `COMPOSE_PROFILES=graph` come only with tier 3:
  `--tier experimental`, a yes to the guide's question about IFC-DB or the graph, or `--local`, the local engine, which
  is always tier 3, with MCP. `.env.example` holds `OPENCDE_TIER`, `OPENCDE_STORE_URL` and `OPENCDE_STORE_PASSWORD`,
  with the graph's lines commented.
- A server that uses no graph, with the server's own data in PostgreSQL and IFC-DB off (tiers 1 and 2), waits for
  PostgreSQL alone at start, and `GET /readyz` answers
  `{"status":"ready","graph":"none","store":"ok","workcopy":"none","store_dialect":"postgres"}`, and 503
  `{"status":"not_ready","graph":"none","store":"unavailable"}` while PostgreSQL does not answer. The capabilities say
  `"graph_store": null` and `"bolt": null` in `extensions.ifcgraph`, `opencde ifc-db prune` and `export` refuse at
  once, and each store's part of the expiry cleaner's round runs on its own, so that one store's trouble no longer
  stops the other's.
- `OPENCDE_STORE_URL` is accepted in every environment, no longer in the test environment alone. Production and the
  local engine refuse to start without `OPENCDE_STORE_PASSWORD` when it is set, and need `OPENCDE_GRAPH_PASSWORD` only
  when a graph is used. When PostgreSQL cannot be reached or goes away, the API answers 503
  `{"message":"The database is not available right now","code":"unavailable"}`, as for the graph, with nothing of the
  driver's text. The administrators' Cypher query (`/admin/api/graph/query`, `OPENCDE_GRAPH_QUERY_ENABLED`) stays off
  while PostgreSQL holds the server's own data (ADR 0029); the administration's overview names the store's dialect
  (`postgres`), and its settings page lists `OPENCDE_STORE_URL`.
- The image installs the `postgres` extra (asyncpg) beside `ifc-db`, so that it can keep the server's own data in
  PostgreSQL: `ARG OPENCDE_EXTRAS="--extra postgres --extra ifc-db"` in `docker/Dockerfile`, and
  `--build-arg OPENCDE_EXTRAS="--extra postgres"` builds a slimmer image without IfcOpenShell.
- An installation from before, with the server's own data in the graph, moves to PostgreSQL with a backup and a
  restore: `docker compose exec api opencde backup /data/migration` with the old stack running; the checkout
  updated, with `OPENCDE_STORE_PASSWORD` (a long random value), `OPENCDE_TIER` and, to keep IFC-DB's models (tier 3),
  `COMPOSE_PROFILES=graph` in `.env`, or a new `.env` from `opencde init` with the secrets carried over;
  `docker compose up -d`; and `docker compose exec api opencde restore /data/migration/opencde-backup-<UTC time>`,
  with `--force` if it says the database is not empty. A backup of a graph restores into PostgreSQL as rows, and a
  backup of PostgreSQL does not restore into a graph. A graph's backup holds the nodes with a unique key, so the
  teams, the publications of versions, the components of viewpoints and the trials, clash checks and merges stay
  behind, and the backup says how many nodes it left out. See
  [docs/en/deploy/backup.md](docs/en/deploy/backup.md#from-the-graph-to-postgresql).
- With `OPENCDE_STORE_URL` every part of the server keeps its own data in PostgreSQL (ADR 0029): the IFC-DB service,
  the merge, the named queries and the MCP tool `list_models` read the documents, viewpoints and conversions there,
  and so do the administration's figures and the project administration; the audit log, the request log and the
  sign-in throttle have their tables in migration 0006 (`audit_events`, `request_log_entries`, `sign_in_throttles`),
  and the cleaner deletes the expired entries and throttles and keeps the audit log.
- The command line opens the server's own data where it is, PostgreSQL, waited for and migrated, when
  `OPENCDE_STORE_URL` names it, and connects no graph while IFC-DB is off: `user`, `project`, `client`, `revoke`
  (`--all` too), `cleanup`, `seed`, `ifc-db list` and `ifc-db prune` reach it. `opencde seed` refuses unless
  PostgreSQL and the graph are empty, and `--reset` empties both; `opencde doctor` reports PostgreSQL's connection and
  its migrations beside those the server ships, and the graph as not used without IFC-DB.
- A backup of a server with its own data in PostgreSQL holds the IFC graph's nodes and relationships in the same two
  files as before and the tables' rows beside them in `store.jsonl.gz`, read in one snapshot; the manifest names
  `store_dialect` `postgres`, the rows and the last migration. It restores into PostgreSQL alone, into empty tables
  (`opencde restore --force` empties them), and a database with migrations after the backup's is refused. A graph's
  backup restores into PostgreSQL by a mapping of its labels and relationships to the tables, the audit log and the
  sign-in throttle among them; what has no place is refused in one message before anything is written.
- A change set's operations follow Dataspatium at 9dc4f9f and 2cbe038, all additions to `dataspatium-tools/1`:
  `create_element` makes an IfcCurtainWall along `curtain` (`start`, `end`, `height`, `base`, `bays` or `bay_width`,
  `rows` or `row_height`) with its mullions, transoms and panels as its parts, and `define_type` has the kind
  `curtain_wall` with `panel_material`, `member_width`, `member_depth` and `panel_thickness`; the new tool
  `set_responsible_party` names the organisation that answers for the model with its role in IfcRoleEnum,
  `user_role`, `designation` and `contact_role`, and refuses a contact person's name from an AI, as the app does.
  `delete_elements` takes a whole's aggregated parts, the spaces get first-level boundaries with their faces, a moved
  wall is joined anew and its spaces fitted, a curtain wall with an Axis counts as a wall in the topology, and an
  opening that nothing fills finds its wall, so that the hole reaches the wall's spaces. The capabilities document
  lists `set_responsible_party` in `ifc_changes.ops_tools`, and the MCP endpoint offers it with the app's schema.
- A small server: `docker/compose.small.yaml`, added after `compose.memgraph.yaml` as the last file, caps Memgraph
  at 1536 MiB (`OPENCDE_MEMGRAPH_MEMORY_MIB`) and limits the graph container to 2048 MiB
  (`OPENCDE_GRAPH_CONTAINER_MIB`) and the api container to 1024 MiB (`OPENCDE_API_CONTAINER_MIB`), the defaults for
  a machine of 4 GB, so that a model too large for the machine fails alone instead of taking its memory. The section
  "A small server" in `docs/en/deploy/vps-caddy.md` gives the numbers and how to choose them; the page's update
  command is `docker compose pull && docker compose up -d`, which keeps the overlays in `COMPOSE_FILE`.
- A statement the graph has no memory for is answered with 503 `unavailable` and "The database is full and takes no
  changes", also from the named queries, the administrators' query and the MCP endpoint: on Memgraph at once, where
  the driver tried it again for half a minute before a 500, and on Neo4j after the driver's tries. After such a
  refusal the server asks Memgraph to free memory, and a failed import is removed in up to five rounds, each after the
  database gave memory back. `/readyz` answers 503 with `"graph": "full"` (or `"store": "full"`) from 95 % of
  Memgraph's limit, and `docker/compose.memgraph.yaml` takes `OPENCDE_MEMGRAPH_MEMORY_MIB` as Memgraph's
  `--memory-limit` (0, the default, leaves it to Memgraph).
- The Settings page and `/admin/api/health` check the PostgreSQL connection of a server whose own data is there, as
  `opencde doctor` does, where they showed the graph's checks for it.
- The Compose files start Memgraph with `--telemetry-enabled=false`, so that it sends its vendor no usage statistics,
  and as the graph with `--storage-wal-file-flush-every-n-tx=1`, so that an answered write is on disk, where Memgraph
  flushed its write-ahead log every 100,000 transactions. The image makes `/backups` owned by the server's user, so
  that a new backups volume is writable, and the backup sidecar waits for a healthy server and takes no new backup
  at a start within 20 hours of the last.
- The selection page's own upload closes the files of its form when the request is over, whatever the answer: a file
  refused as too large kept its temporary copy in `/tmp` until the garbage collector came by, on a busy server the
  restart, so that a few refused uploads filled `/tmp` and the next upload got a 500.

## 3.0.0 — 2026-11-12

Released again on 2026-11-12 (the fifteenth time) in step with Dataspatium 3.0.0; the releases of 2026-11-08,
2026-11-10, 2026-11-11 and earlier on 2026-11-12 are withdrawn and their notes are folded in here. The first release of the 3 series: everything in 2.0.0, and the IFC graph as a lossless model that
can be written back as a file, every upload checked against the IFC schema, buildingSMART's rules
and the IDS documents of its project, named queries for members, IFC-LPG as a library, the clash check between two versions, the base version of an
upload, the refusal of uploads with validation errors, the precheck of a file, the schema of a change set and its trial on its base version, the approval of a trial as a new version with
the merge, the version nodes and the diff between two versions, the local engine, the working copy, headless
uploads, IFC-LPG's labels without Ifc, the geometry as glTF with a box per element in the graph, the merge by
instance with the three values of a conflict, the check graph in the report with the removal of what no GlobalId reaches, the publication of a version as a whole archive, the building of one model brought into another project's model, the administration of a project by its managers, a server in a
cloud region of one's own or beside an nginx, the operations of Dataspatium's write tools in a change set, an MCP
endpoint through which AI tools read the models and propose change sets that a person approves, the rooms of each
storey, the check against bSDD, the element of each rules finding, and the server's own data in a database of its
own. Works with Dataspatium 3.0.0.

- The administration's audit page, its CSV and the overview's recent events show each event's actor, which they
  left empty; and the demo project of `opencde seed` takes change sets (`DataregiumIfcChangeSet`) as a new project
  does.
- The IFC library IFC-LPG is now IFC-DB ([IFC-DB](https://github.com/marwiss/IFC-DB), package `ifc-db`, module
  `ifc_db`), with the same calls and the same form of the graph. The module's extra is now `ifc-db`, its settings
  `OPENCDE_IFC_DB_*`, its command `opencde ifc-db` and its page [docs/en/ifc-db.md](docs/en/ifc-db.md). The old
  extras `ifc-lpg` and `ifcgraph`, the old settings `OPENCDE_IFC_LPG_*` and `OPENCDE_IFCGRAPH_*` and the old commands
  still work, and the log and `opencde doctor` name the old settings a server is given; `raw` in
  `GET /admin/api/settings` names the settings by their new names.
- A change set's operations take Dataspatium's new write tools: `define_type` makes wall, slab, roof and covering
  types with their material layers and column, beam, footing, railing, door and window types, `create_element` makes
  columns, beams, members, footings, piles, coverings, railings, chimneys, shading devices, sanitary terminals,
  furniture and straight stairs, and `edit_element` changes a wall, slab, opening or roof in place and keeps its
  GlobalId. The other tools take a type, `load_bearing`, `status`, a storey's description and long name, a room's
  number and type, a material's category and a vertical datum. After the operations the trial joins the walls that
  meet, writes base quantities and sets IsExternal from the topology, with a note where it cannot; a site's map
  conversion is in metres with the file's unit as its Scale. `set_properties` holds IFC's own sets to IfcOpenShell's
  templates and refuses a unit in a value, and `transform_elements` moves a door or window with its opening and never
  the site, the building or a storey. The capabilities document lists the three tools in `ifc_changes.ops_tools`,
  and the MCP endpoint offers them with the app's schemas.
- A finding of buildingSMART's rules that names an instance carries its class in `ifc_class` and, in
  `root_global_id`, the GlobalId of the nearest rooted entity that reaches it, forward through attributes and
  backward through inverse ones as IFC-LPG's paths do: the instance's own, or for a polyline in a wall's outline
  (GEM111) the wall's. A worker reads both from the file, so a precheck and a trial have them too. `global_id` stays
  the instance's own and both fields are optional, so a report kept before reads as it did. The version's page shows
  the class beside the instance, and the element's GlobalId where the instance has none.
- The check `bsdd` also warns of a property whose `Specification` (IFC 4.3), or `Description` in an earlier schema,
  names a bSDD property that bSDD does not know, with the property in `step_id` and its set and name in `attribute`;
  and of a bSDD URI in a classification or property facet of one of the project's IDS documents that bSDD does not
  know, with the document in `document_id` and its specification named in the message, in the report of every file
  checked against that document. Each IDS version is read once, the lookups share the check's cache, and a trial of a
  change set never counts such a URI among its own findings.
- While the MCP endpoint is on, a client may register `http://localhost` with any port as its way back, as several
  MCP programs do, and the server sends a sign-in there only when it is for the MCP endpoint alone; every other
  sign-in to localhost is refused on a page, as before, unless `OPENCDE_ALLOW_LOCALHOST_REDIRECTS` is on.
- The MCP page says how an AI program is connected: the address on the local engine and on a team server, and
  examples for Claude Code, VS Code and Cursor (`docs/en/mcp.md`).
- The capabilities' `ifcgraph` names the store the models are in, `graph_store` (`neo4j` or `memgraph`), so that a
  client offers only the queries that store answers.
- The administration's project page offers Praxi's six statuses of a Swedish review (Ny kommentar, Ska åtgärdas,
  Ny granskning, Har åtgärdats, Avvisad, Godkänd) as a ready set for the project's `topic_status`.
- A contributor has the `createDocument` project action and attaches documents through the BCF API's documents
  service, referred to from their own topics; adding documents and versions through the Documents API, and a
  precheck, stay with an editor or a manager.
- IFC-LPG at d3ccc5f: the named queries `storeys` and `areas` give each storey's height in metres, `elevation_m`,
  and where it comes from, `elevation_source` (`attribute`, or `placement` for a storey without `Elevation`, as
  in IFC4X3), beside `elevation` as the file has it; and an IDS document that restricts a value with
  `xs:restriction` is read and checked instead of refused.
- On the MCP endpoint `server_query` and the two clash tools are listed only while the IFC-LPG module is on, as
  the change sets are; a user has at most two clash checks waiting or running in all their projects together, and
  makes at most 120 tool calls a minute whatever the token; an answer holding NaN or an infinity is a tool error.
- An error in the JSON log (`OPENCDE_LOG_JSON`, the default) carries its traceback without the frames' local
  variables, which held a request's body, its arguments and the caller's token.
- The MCP endpoint proposes change sets while the IFC-LPG module is on (ADR 0028, step 2): `open_changeset` opens a
  draft on a version of an IFC document and answers its `changeset_id`; Dataspatium's write tools
  (`create_storeys_and_grid`, `create_wall`, `create_slab`, `create_roof`, `create_opening`, `create_spaces`,
  `set_properties`, `set_classification`, `assign`, `transform_elements`, `delete_elements`, `set_site`), with the
  app's schemas unchanged and `changeset_id` first, each add one operation to `ops` exactly as the app makes it, with
  the refs `new-1` … and elements named by GlobalId, STEP id or ref; `manage_changeset` lists the steps and removes
  the last or all; `change_attribute` adds a post in `changes`; `propose_changes` makes the BCF topic with the change
  set as its snippet and queues its trial, and a later call with the same handle puts the change set on the same
  topic again; `get_proposal` gives the trial, waiting up to 20 seconds, with at most 50 findings, and
  `list_proposals` the proposals against a document. The change-set tools need `mcp:propose` and the role `editor`
  or `manager` at every call (`mcp.denied` with the reason `role` otherwise); no tool approves. A draft is its user's,
  closes 24 hours after its last use and is deleted by the server; a user has at most 10 open, a draft at most 200
  steps. The audit log records `mcp.changeset.opened` and `mcp.changeset.proposed` with identifiers and counts
  (`docs/en/mcp.md`).
- The operations of a change set (`ops`) give the model Dataspatium 3.0.0 gives: every class and enumeration value
  they set is checked against the file's schema, and a value the release deprecates (bSI rule IFC102) is never
  written. A wall is `SOLIDWALL`, or `PARTITIONING` with `"partition": true`, never `STANDARD`; in IFC4X3 a storey
  has its height in its placement alone, without `Elevation`, and the lowest and the highest storey are found by
  placement, and a room is `SPACE` with `Pset_SpaceCommon.IsExternal` false instead of `INTERNAL`. Outlines close
  on their first point (GEM111). `set_classification` takes the system's `edition`, `source` and `dictionary_uri`
  (as `Location` in IFC4, `Specification` in IFC4X3), and reuses a reference only for the same system, code and
  `uri`, and without a code the same name.
- The MCP endpoint has four more tools (ADR 0028), each for every member of a project the server may give to AI
  tools, with the same refusals as the REST routes. `server_query` asks the named queries of a version's model, by
  `document_id` and `version_index` (null for the latest), with `name` an enumeration of the catalogue and a field
  for each of its parameters, both built when the server starts, so a query IFC-LPG adds appears without code here;
  `name` null lists the queries with `model_state` and `workcopy`, and a query answers at most 500 rows with `count`
  and `truncated`. `get_publication` says whether a version is published, when, by whom and the archive's name,
  size and SHA-256, never where it is downloaded. `start_clash_check` starts a clash check of two versions of a
  project, recorded in the audit log as `mcp.clash.started`, and `get_clash_check` waits at most 20 seconds for its
  report, with at most 200 clashes; both refuse while the clash check is off (`docs/en/mcp.md`).
- The MCP endpoint answers at `POST /mcp` while `OPENCDE_MCP_ENABLED` is true, which `opencde init --local` now
  sets (ADR 0028): Streamable HTTP with JSON answers only, revision 2026-07-28 with `server/discover`, `tools/list`
  and `tools/call`, its `_meta` and the headers `MCP-Protocol-Version`, `Mcp-Method` and `Mcp-Name` checked against
  the body (`-32602`, `-32020`, `-32022`, and `404` with `-32601` for a method it does not have), and the handshake
  revisions 2025-11-25, 2025-06-18 and 2025-03-26 through `initialize` and `ping`, without a session. GET and
  DELETE answer 405; a batch, and a browser origin that is neither the server's own nor named in
  `OPENCDE_CORS_ORIGINS`, are refused; every request needs a token bound to the endpoint. The first tool,
  `list_models`, gives the IFC documents of the caller's projects with the latest version, the model's state and
  its schema; a server other than the local engine does not list a `local` project and refuses it by its id, which
  the audit log records as `mcp.denied`. A body is at most 1 MB and an answer 256 kB, and a token makes at most 120
  tool calls a minute; the request log keeps the method and the tool, never the body (`docs/en/mcp.md`).
- With `OPENCDE_ROOMS_ENABLED=true` (off by default), the report of an upload, a precheck and a trial also has the
  rooms of each storey as a section of its own, `rooms`, found from the walls with a copy of Dataspatium's code: per
  storey the rooms with their area, perimeter, walls and neighbours, the external walls with the compass sector they
  face, the open wall ends with their walls, whether the storey is closed, and the walls that could not be read, every
  wall by GlobalId. The rooms are never issues: no status, refusal or state of a trial depends on them. The version's
  page shows a row per storey, the capabilities document announces them as `rooms` in `ifc_validation`, and the
  `ifc-lpg` extra declares shapely 2.
- A token can be bound to the MCP endpoint for AI tools, which is off unless `OPENCDE_MCP_ENABLED` is true:
  `resource` (RFC 8707) on the authorization and the token request accepts `<public_url>/mcp` alone, anything else
  is `invalid_target`, and the code and its token family keep it through every refresh. Such a token holds `mcp`
  (the read tools) and, when asked for, `mcp:propose` (change sets), both asked for explicitly and only with the
  resource, and every REST API refuses it with `401 invalid_token`, so that an AI's token never reaches an approval
  or a publication. `GET /.well-known/oauth-authorization-server` (RFC 8414) describes the authorization server,
  its `issuer` the `iss` of every authorization response, and while the endpoint is on
  `GET /.well-known/oauth-protected-resource/mcp` (RFC 9728) describes the endpoint as a protected resource; the
  two scopes are listed in the metadata and the capabilities document only then.
- A project has an AI policy, `ai_policy` (ADR 0028): `local`, the policy of every project until someone changes
  it, lets AI tools have the project's data only on the user's own computer, and `cloud` lets AI services in the
  cloud have it too. A project's manager sets it with `PUT /manage/1.0/projects/{id}`, whose `GET` gives the
  project, and an administrator on the project's page or with `ai_policy` in the administration API; every change
  is audited. Every member reads it with `GET /documents/1.0/projects/{id}/ai-policy` (an extension); the answers
  the OpenCDE specifications define do not carry it. `OPENCDE_MCP_ENABLED`, off by default, announces the MCP
  endpoint for AI programs as `mcp` in the capabilities document: `/mcp`, the revisions of the protocol, newest
  first, the scopes `mcp` and `mcp:propose`, `default_ai_policy` and the policy's address as `ai_policy_url`. A
  change set is proposed by an `editor` or a `manager` alone: a `contributor` who uploads one with
  `PUT …/topics/{guid}/snippet`, through BCF API 3.0 or 2.1, or asks for one with `POST …/ifc-unreachable` gets
  `403` with the reason; snippets of other types are uploaded as before.
  first, the scopes `mcp` and `mcp:propose`, `default_ai_policy` and the policy's address as `ai_policy_url`.
  the OpenCDE specifications define do not carry it.
- A change set carries Dataspatium's write tools as `ops` in the form `ops_form` `dataspatium-tools/1`:
  `create_storeys_and_grid`, `create_wall`, `create_slab`, `create_roof`, `create_opening`, `create_spaces`,
  `set_properties`, `set_classification`, `assign`, `transform_elements`, `delete_elements` and `set_site`, lengths
  in metres, an element named by its GlobalId (its STEP id where no GlobalId reaches it) and a created one by its ref
  `new-1`, `new-2` …; `create_wall` gives a wall its centre line as an `Axis`, and `create_spaces` makes the rooms the
  walls enclose spaces with their quantities and boundaries, a ref for each room it lists. The trial applies them to
  the base version with a copy of the app's own code before the changes, which may then be empty, and a change the
  operations made already counts as applied; an operation that fails is an issue of kind `op` with its index and
  tool, and the trial gives `created` (the GlobalId of each ref) and `notes`.
  `keep_theirs` lists the conflicts the proposer gave up: the change set is then tried on the latest version and
  those attributes keep its values. The capabilities document announces `ifc_changes.ops_form` and
  `ifc_changes.ops_tools`.
- With `OPENCDE_BSDD_ENABLED=true`, an upload is also checked against buildingSMART's Data Dictionary: the check
  `bsdd` of its report warns of a classification reference whose class bSDD does not know, and, in a file of IFC 4.3,
  of a `Pset_` or `Qto_` set or a property of one that bSDD's IFC dictionary does not list, each with the STEP id of
  the reference or set and the GlobalId of an object it is on. bSDD out of reach fails the check with the reason in
  its new `error`, never the file. Off by default; `OPENCDE_BSDD_API_URL`, `OPENCDE_BSDD_TIMEOUT_SECONDS` and
  `OPENCDE_BSDD_CACHE_SECONDS` tune it, and the capabilities document announces it as `bsdd` in the new
  `ifc_validation`.
- `GET /documents/1.0/documents/{id}/ifc-proposals` lists the change sets tried against a document for a member
  of its project, newest first: the topic, the trial's state, the base version, who proposed it, the version an
  approved one became, and the addresses of the trial (`proposal_url`) and of its approval (`approve_url`); cut
  at 1000 rows with `X-Total-Count` and `Link` as the BCF lists are. The capabilities document announces it as
  `ifc_changes.ifc_proposals_url` beside `proposal_url` and `approve_url`. A proposal names its base from the
  moment it is queued, so the list holds it before the trial and when the trial failed.
- The server's record of a conversion is its own node, `Conversion`, under the project (`HAS_CONVERSION`): the
  file, the lifecycle, the geometry key, the graph check and a copy of the import's facts; `Model` is IFC-LPG's
  alone, written by the library and marked whole with `imported_at`. The models of earlier releases get their
  `Conversion` when the server starts. Cypher of one's own that read `Model.state` or walked `HAS_MODEL` reads
  `Conversion` and `HAS_CONVERSION` instead, joined to the model by `model_id`.
- The server's own data can live in a graph of its own, apart from the IFC graph (ADR 0027):
  `OPENCDE_STORE_GRAPH_URI` with `OPENCDE_STORE_GRAPH_DIALECT`, `_USER`, `_PASSWORD` (required in production) and
  `_DATABASE`, another database of the same product or of another product; by default it shares the IFC graph's
  connection. The IFC-LPG service writes the models to the IFC graph and its records to the store; the command
  line, the seed, the doctor and the Settings page open both where they need both, and `/readyz` says in `store`
  whether the store is `shared`, `ok` or `unavailable` and is ready only when both answer. A backup holds both
  graphs in the same files and a restore puts each node where its label belongs, so a backup of one database
  restores into two; a user's relationships are no longer written twice into a backup.

- The named queries, the GTIN of a viewpoint's components and the constraints of the IFC graph come from IFC-LPG
  1.0.0 at 6f6d05b: a query added to the library's catalogue appears in `GET …/ifc-queries` as it is, and the
  relationship `SAME_AS` is no longer made, and the ones earlier releases made are removed when the server
  starts; the GTIN is on the component as before, and an element is found by the component's `GlobalId`,
  which is indexed. Cypher of one's own that walked `SAME_AS` joins on `GlobalId` instead.
- The server's own records in the graph are labelled `Validation`, `Precheck`, `Proposal`, `Clash` and `Merge`,
  without `Ifc`, so that a label that begins with `Ifc` is always one of IFC's classes; nodes made by earlier
  releases are relabelled when the server starts. Cypher of one's own that named the old labels must follow.
- A preparation of B that meets what A's schema has no equivalent of, such as IFC2X3's IfcWindowStyle in IFC4X3 or
  the owner histories IFC2X3 requires, ends in `conflict` with the problems and the options for each; a new
  `POST …/ifc-merge/prepare` with `resolutions` chooses, and an unknown choice is refused with 400. The converted
  copy is checked against B, and one with issues B did not have is not made (`failed`, with them in `report.new`).
  IFC-LPG is pinned at d8d75b9.
- A new version of an IDS document has the latest version of every IFC document in the project checked again, at
  most 500, so that the reports follow the project's requirements as they are now; before, an IDS applied only to
  the IFC versions uploaded after it.
- A `manager` sets up the teams of a project under `/manage/1.0/projects/{id}/teams`: a name, a responsible member
  with at least the role `editor`, the members, and an IDS document of the project that points out the team's part
  of the model. The trial of a change set lists in `teams` those whose part it touches; a change to the part of one
  team is approved by that team's responsible alone, and one across several teams' parts, or none, by a `manager`.
  The capabilities document gives `teams_url` under `project_administration`.
- A merge compares units by kind, SI base and scale, so that two spellings of the same unit count as one; a class with
  no counterpart in A's schema stops the preparation of B with what it is. IFC-LPG is pinned at 318d466.
- The report of a version gets the check `graph` once its model is converted: an instance that nothing with a
  GlobalId reaches is a warning of the kind `reachability`, with its STEP id, and a product whose shape the geometry
  pass could not build is an issue of the kind `geometry`. Neither refuses the file.
- A change set can delete an instance named by its STEP id that nothing refers to (the op `delete`); one that
  something still refers to is skipped and named in the trial. `POST /documents/1.0/projects/{id}/ifc-unreachable`
  makes the server propose such a change set for a version: a BCF topic that deletes every instance no GlobalId
  reaches, tried and approved like any other.
- A `manager` publishes a version with `POST /documents/1.0/documents/{id}/versions/{index}/publication`: the
  server keeps its file as one archive, `.ifczip` for an IFC file and `.zip` for another, and the version's
  metadata gets `published_at`, `published_by` and `publication`. A version is published once, and not while it is
  being checked or when its check found errors (409). Every member reads `GET …/publication` and downloads the
  archive from `…/publication/download`. Announced as `publication`.
- The building of one model comes into another project's model as the next version of its document:
  `POST /documents/1.0/projects/{id}/ifc-merge/report` tells a member of both projects what would come along and
  lists the objects both have with a GlobalId, with whether their content is the same; `POST …/ifc-merge` lets a
  `manager` make it as a job, with a choice for each differing object (`a`, `b` or `new`) or a `default`. The
  merged model is checked against both, written out as the next version with the base as its parent, and
  converted and checked as an upload. A conflict names the objects that lack a choice, and a base that is not the
  latest gets 412. Where B's schema or length unit is not A's, `POST …/ifc-merge/prepare` first makes a copy of B
  migrated to A's schema and with A's length unit, which stands in for B for a day. Announced as `ifc_merge`.
  A unit of a kind A has none of comes along and is listed in the report's `units_added`. IFC-LPG is pinned at
  e38a71d.
- A list of topics, comments or events without `$top`, or with one above 1000, still holds at most 1000 entries, and
  now says so when more match: `X-Total-Count` with their number and `Link: <…>; rel="next"` with the address of the
  rest, which a browser may read.
- The API document (`/openapi.json`) gives `400` with the error body for a request the server cannot read, as the
  server answers, where it said FastAPI's `422`.
- On Memgraph, an administrator's graph query that runs past its time limit is stopped on the server. Memgraph does
  not take the Bolt transaction timeout and went on running the statement for up to ten minutes after the answer
  "time limit", holding its storage so that no schema statement got through meanwhile.
- On Memgraph, a schema statement waits up to about two minutes for unique access to the storage, which a periodic
  snapshot or a long write holds for seconds: the point index made again after every import, and the schema applied
  at start. Before, it gave up after about seven seconds, and a model lost its boxes or the server did not start. A
  transient error while the point index is dropped is no longer passed over, so a stale index is not left in place.
- The production overlay starts without `OPENCDE_ACME_EMAIL`: Caddy refused an empty `email` and did not start, so
  the address was in practice required. The backup sidecar no longer inherits the image's health check, which asked
  for an API it does not run and showed it as unhealthy.
- Beside what already runs on a server: `docker/compose.proxied.yaml` is the production overlay without its Caddy,
  for a host whose own reverse proxy (nginx, Apache, Traefik) keeps ports 80 and 443 and its certificates; the API is
  published on `127.0.0.1:8010` only (`OPENCDE_PROXIED_ADDRESS`, `OPENCDE_PROXIED_PORT`) and the stack gets a project
  name of its own. The guide `docs/en/deploy/proxied.md` has the nginx site, certbot for the new name only, and how
  to remove it all again.
- Your own region on AWS, Azure or Google Cloud: `docker/cloud-init.yaml`, given as a virtual machine's user data,
  sets up the whole stack with Caddy on Ubuntu 24.04 LTS: the release checked out, `.env` with fresh secrets, HTTPS
  for the machine's DNS name or `<public address>.sslip.io` until it has one, and the first administrator, whose
  password goes to a file only root reads. The guide `docs/en/deploy/cloud.md` gives one command per cloud, the
  firewall and where the personal data is.
- Project administration by its managers (OB-41): a `manager` lists, adds (by exact user name), re-roles and removes
  the members of their project under `/manage/1.0/projects/{id}/members`, with a token holding the new `project`
  scope, which a client asks for explicitly; a project keeps at least one manager (`409 conflict`), the name changes
  through the BCF API's PUT Project, and a deletion stays with the administrators. Every write is in the audit log as
  `manage.*`. Announced as `project_administration`.
- Where the products are, and the geometry (OB-37): after a conversion IFC-LPG's geometry worker runs once over the
  file, every product gets its box in the graph (`bbox_min`, `bbox_max`, `bbox_centre` as points on the `Entity`,
  with a point index on `bbox_centre`, in the archive and the working copy), and
  `GET /documents/1.0/documents/{id}/versions/{index}/ifc-geometry` answers with a binary glTF of the version
  (`lod=full` or `box`, `classes=`, `storey=`; every shared mesh once, a node per product under its storey, `ETag`
  and `304`), built from the records the first time and kept. `OPENCDE_IFC_LPG_SPATIAL` (on) and
  `OPENCDE_IFC_LPG_GEOMETRY_THREADS`; announced as `ifc_geometry`.
- The merge at the approval compares the instances, not the keys the clients wrote: each change is resolved in the
  version it was made on and named by its canonical path (IFC-LPG's `ifc_lpg.paths`), so two changes that reach one
  shared instance from different GlobalIds collide. The `412 version_conflict` of an approval carries
  `conflict_details` beside `conflicts`: per conflict the key, the proposal's own locator, what the base held
  (`base`), what the latest version holds (`theirs`), what the proposal sets (`ours`) and the version that changed it.
- IFC-LPG's form version 2: a styled item (`IfcStyledItem`) is always a node in the skeleton form, so that every
  style can be changed, and a path reaches a mesh's style and layer from an instance in a block; new conversions
  carry `form_version` 2, and models converted before keep form 1. IFC-LPG is locked at 6a8e2cb.

- IFC-LPG names its own labels without Ifc (its release of 2026-11-10): `Model` and `Entity` instead of `IfcModel`
  and `IfcEntity`; `StepBlock`, `model_id`, `step_id`, the relationships and the properties are as before, and a
  `Model` carries `format` (`step`) and `form_version`. The server relabels what was converted before at startup,
  so nothing needs converting again; Cypher of your own that names `IfcModel` or `IfcEntity` changes to the new
  names. IFC-LPG is locked at 61a2d69.
- Headless uploads: a confidential client an administrator approved for it (*May upload documents without the
  browser page*, also `headless_uploads` in the administration API) names `project_id` and the titles in
  `POST /documents/1.0/upload-documents` and goes straight to the instructions; every such upload is in the audit
  log as `documents.headless_upload`. Announced as `headless_uploads` in the capabilities document.
- The working copy: with `OPENCDE_WORKCOPY_GRAPH_URI` a second graph, Memgraph in memory, holds the head model of
  every document too, imported from the same records, and answers the named queries for it; the archive keeps
  every version. `docker/compose.workcopy.yaml` adds the Memgraph; `GET …/ifc-queries` says `workcopy`, `/readyz`
  reports its state, the capabilities document announces it in `ifcgraph.workcopy` (ADR 0024).
- The local engine: `OPENCDE_ENVIRONMENT=local` for Dataregium on a person's own computer behind Dataspatium
  (ADR 0023). The server keeps to the loopback (public URL, interface, a `421` for any other `Host`), needs a
  database password and a secret key, names its CORS origins and answers Chrome's Private Network Access
  preflight. `opencde init --local` writes the `.env`, and `docker/compose.local.yaml` publishes the API on
  127.0.0.1 only.
- An approved change set gives its topic a viewpoint that selects the changed elements, so that the topic shows
  in 3D what the version changed.
- Two named queries more: `entity?global_id=` gives one rooted entity with every literal attribute and what it
  refers to and is referred to by, and `changed-since?since=` lists what changed in the document since a version,
  from the change sets of the versions between (one row with `whole_file` for a whole-file upload).
- Two IFC versions are compared element by element: `GET /documents/1.0/documents/{id}/versions/{index}/ifc-diff/{other}`
  (an extension announced as `ifc_diff`; `?other_document_id=` for another document of the project) answers with
  what was added, removed and changed, by GlobalId and path, computed on request; the version's page shows the
  same as lists.
- A version built on another is a node with its parent: `parent_version_index` and a `DERIVED_FROM` link, on a
  version approved from a change set and on an upload with `base_version_index`. A version approved from a
  change set carries `approved_by`, `change_set_id` and the changes, which
  `GET /documents/1.0/documents/{id}/versions/{index}/ifc-changes` gives (an extension; 404 for a whole-file
  upload).
- The server merges at the approval: when the document has moved on since the change set's base, the changes of
  the versions in between are compared attribute by attribute with the proposal's; when none collide, the change
  set is tried again on the latest version and approved on it, else `412 version_conflict` names the colliding
  attributes in `conflicts` (`*` when a version in between was uploaded as a whole file).
- A `manager` approves a clean trial with `POST /bcf/3.0/projects/{id}/topics/{guid}/ifc-proposal/approve`: the
  applied file becomes the next version of the base document, with `base_version_index`, `change_set_id`,
  `proposed_by`, `approved_by` and, where an AI proposed it, `ai_model` and `tool_call` in its metadata; the topic
  gets a comment with the version's address and the status `Closed` where the project has it. `412
  version_conflict` when the document has moved on since the base, `409` when the trial is not clean.
  `ifc_changes` in the capabilities document carries `approve_url`.
- A change set is tried on its base version when it is uploaded as a topic's snippet and the IFC-LPG module is
  on: a worker applies the changes to the base version's file, the result gets the checks an upload gets, and
  `GET /bcf/3.0/projects/{id}/topics/{guid}/ifc-proposal` gives the trial: `clean` when every change applied and
  no finding is new compared with the base, else `issues`, with the new findings and a `proposal` issue per
  change that could not be applied. `ifc_changes` in the capabilities document carries `tried` and
  `proposal_url`.

- The form of a proposed change to an IFC model: a change set as the `bim_snippet` of a BCF 3.0 topic, with
  `snippet_type` `DataregiumIfcChangeSet` (among a new project's values) and the published JSON Schema
  `GET /documents/1.0/ifc-changes/schema` as its `reference_schema`. `PUT …/topics/{guid}/snippet` holds such a
  snippet to the schema and answers `400` with what is wrong. The capabilities document announces it as
  `ifc_changes`. The changes are checked against the model when a proposal is tried, in a later release.
- A project can refuse uploads with validation errors: *Refuse uploads with validation errors* on its page in the
  administration (`block_on_validation_errors` in the administration API). The checks then run before the file
  becomes a version, and a file with errors is refused with `422 ifc_validation_failed` and the address of its
  report; warnings pass. A file can also be checked without becoming a version:
  `POST /documents/1.0/projects/{id}/ifc-precheck` with the file as the body (an extension announced as
  `ifc_precheck`), and `GET …/ifc-precheck/{id}` gives the report for a day.
- An upload can say which version it builds on: `base_version_index` on a file entry of
  `POST /documents/1.0/upload-documents` (an extension). The completion answers `412 version_conflict` when the
  document already has a newer version, and the new version's metadata carries `base_version_index`.
- The `IfcModel` node records which form IFC-LPG converted the model in (`geometry`: `skeleton`, `blocks` or
  `nodes`); the skeleton is the default since IFC-LPG 1.0.0 of 2026-11-10, with points for coordinate lists.
- A clash check between two IFC document versions of a project, as an extension of the Documents API:
  `POST /documents/1.0/projects/{id}/ifc-clash` starts it (IfcClash in a worker process; modes `intersection` and
  `clearance`), `GET …/ifc-clash/{id}` gives the report in the form Dataspatium's own clash core writes, and
  `POST …/ifc-clash/{id}/topics` makes BCF topics with a viewpoint of chosen clashes, on request only. Off until
  `OPENCDE_IFC_LPG_CLASH_ENABLED=true`; the capabilities document announces it as `ifc_clash`. `ifcclash` joins the
  `ifc-lpg` extra.

- The Docker files live in `docker/`: the Compose files, the Dockerfile and the Caddyfile. `.env` names the
  Compose files to combine (`COMPOSE_FILE`, written by `opencde init`), so the commands are `docker compose up -d`
  and so on, without `-f` options; an overlay such as Memgraph is added to that line.
- The server is called Dataregium; it was Kontroll until 8 November 2026. The capabilities document is
  `GET /.well-known/dataregium`, and `/.well-known/kontroll` answers the same as an alias; `server.name` in it says
  `Dataregium OpenCDE server`. The Compose project is named `dataregium`; an installation that keeps its volumes from
  the old name sets `COMPOSE_PROJECT_NAME=kontroll` in `.env` (see docs/en/deploy/local.md).
- An IFC model can be written back from the graph as a file that holds the same model, on Neo4j and on Memgraph:
  `opencde ifc-lpg export <model id> model.ifc`, with `--verify` to compare it with the upload. See
  [docs/en/ifc-lpg.md](docs/en/ifc-lpg.md).
- A model is converted in a new form by default. It has the same nodes, relationships and values as before, so queries
  keep working. Added to them are `position` on the relationships of forward attributes, `<attribute>__type` beside typed
  values and `<attribute>__step` for references to what is no node. Geometry is compressed text on `StepBlock` nodes, which
  a query should not return whole. `OPENCDE_IFC_LPG_LOSSLESS=false` gives the old form. Models already converted keep
  theirs, and cannot be written back until uploaded again.
- A file written from the graph is validated against the IFC standard, and an issue the upload does not have ends the
  command with an error. The `ifc-lpg` extra now includes pytest, which IfcOpenShell's validator needs at run time.
- Every IFC file uploaded as a document version is checked against the IFC schema in the background, and the upload is
  never held back by it. The version's metadata says how it went (`ifc_validation_status`, `ifc_validation_issues`,
  `ifc_validation_checked_at`, `ifc_validation_ruleset`) and where the report is (`ifc_validation_report`). The report is
  an extension, `GET /documents/1.0/documents/{id}/versions/{index}/ifc-validation`, with up to 10,000 issues and the
  GlobalId of each element. The version's page shows the first 100. `OPENCDE_IFC_LPG_VALIDATE_UPLOADS=false` turns it
  off.
- Uploads are also checked against buildingSMART's ifc-gherkin-rules, the rules of buildingSMART's validation service,
  where `OPENCDE_IFC_LPG_GHERKIN_ENV` names an environment for them. `python -m ifc_lpg.gherkin_install` makes
  one from pinned downloads. The published image leaves them out; the image tagged `-gherkin`, such as `3.0.0-gherkin`
  or `latest-gherkin`, has them and is about 1.1 GB, as is an image built with `--build-arg OPENCDE_GHERKIN=1` or by
  docker compose with `OPENCDE_GHERKIN=1`. A finding is an issue of the kind `gherkin` with the rule's code in
  `rule`. `ifc_validation_status` gains `warnings`, for a file whose issues are all warnings, and `issues` now means at
  least one error. `ifc_validation_ruleset` has one value per check. The report gains `error_count` and `checks`, which
  lists each check with the rules that could not run. See ADR 0012.
- Uploads are also checked against the IDS documents of their project, the latest version of every document whose name
  ends in `.ids`, with IfcOpenShell's IfcTester as Dataspatium runs it. A finding is an issue of the kind `ids`, an
  error, with its document in `document_id`. The check `ids` lists the documents used and every specification with
  its verdict, and the version's page shows them in a table. An IDS that cannot be read, such as one with a DTD, is
  listed under `rules_not_run`. See ADR 0015.
- A member of a project can ask a version's IFC graph named queries, through an extension of the Documents
  API: `GET /documents/1.0/documents/{id}/versions/{index}/ifc-queries` lists them and `…/ifc-queries/{name}`
  asks one, with its parameters in the query string. The seven are `element-classes`, `elements`, `storeys`,
  `spaces`, `areas`, `materials` and `property`. An answer has columns and rows, at most 10,000, and the
  capabilities document announces the queries in `ifc_queries`. See
  ADR 0016.
- `python -m ifc_lpg.equivalence first.ifc second.ifc` says whether two IFC files hold the same model.
- `GET /admin/api/settings` has `ifcgraph.lossless` and `ifcgraph.validate_uploads`.
- The round trip and the checks of the IFC-LPG module are the library [IFC-LPG](https://github.com/marwiss/IFC-LPG),
  installed from its repository at a fixed commit until it is on PyPI. The server always has its graph side, which
  needs no IfcOpenShell, and the `ifc-lpg` extra adds the workers with IfcOpenShell, as before. Building the image
  fetches it with git. See ADR 0014.

## 2.0.0 — 2026-11-07

The single release of the 2 series: everything up to and including 2.7.0, with the deletion of a
project put right and the IFC-graph module renamed IFC-LPG, on the branch `release-2`. The 2.0.0
and 2.0.1 released earlier the same day are withdrawn under the rule above, together with
Dataspatium's, and this release takes the first number again. The commits
stay, and only the earlier releases and tags went; later the same day every commit got the noreply
address of its author, with the same content and new hashes. Works with Dataspatium 2.0.0, which also
speaks BCF API 2.1, so that a server with 2.1 alone can be its source, and draws the IFC graph.

- The server is called Dataregium; it was Kontroll until 8 November 2026. The capabilities document is
  `GET /.well-known/dataregium`, and `/.well-known/kontroll` answers the same as an alias; `server.name` in it says
  `Dataregium OpenCDE server`. The Compose project is named `dataregium`; an installation that keeps its volumes from
  the old name sets `COMPOSE_PROJECT_NAME=kontroll` in `.env` (see docs/en/deploy/local.md).
- A server can offer only some of its APIs. `OPENCDE_APIS=["bcf-2.1"]` makes it a server for BCF API 2.1 alone,
  without the Foundation API, and `["documents"]` a document server with the Foundation API and the Documents API.
  The version lists, the capabilities document and `apis` in `GET /admin/api/settings` say what is offered, and an
  API that is not offered answers 404. All three are offered by default.
- The IFC-graph module is now IFC-LPG, the name of its library,
  [IFC–LPG round-tripping](https://github.com/marwiss/IFC-LPG). Its settings are `OPENCDE_IFC_LPG_*`, its command
  `opencde ifc-lpg`, its extra `ifc-lpg` and its page [docs/en/ifc-lpg.md](docs/en/ifc-lpg.md). The old names
  `OPENCDE_IFCGRAPH_*`, `opencde ifcgraph` and `ifcgraph` still work, so a server keeps its configuration across the
  upgrade, and the log and `opencde doctor` name the old settings it is given. The administration API and the
  capabilities document keep their keys, except that `raw` in `GET /admin/api/settings` names the settings by their
  new names.
- Deleting a project deletes only what the project owns. Before, it followed every relationship from the project,
  so it also deleted each user who had created a topic, comment or viewpoint or uploaded a document in it, then the
  other projects those users were members of, and the topics and documents directly in those. The administration's
  list of files to remove followed the same paths, so it could delete files of other projects.
- Deleting a project deletes all the entities of its IFC models. Those more than a few steps from the project stayed
  behind before.
- `DELETE /admin/api/projects/{id}` frees the project's stored files, as the administration's page did.
- BCF API 2.1 is served next to 3.0, under `/bcf/2.1`, on the same data, so that a client that implements only
  2.1 can connect. `GET /foundation/versions` and `GET /bcf/versions` list both versions, the newest first.
  A topic made through one version can be read and changed through the other; the client guide says what differs.
- An administrator can mark a confidential client that may sign in without PKCE, since BCF API 2.1 knows nothing of
  it: on the client's page, with `pkce_optional` in the administration API, or with
  `opencde client create --without-pkce`. A client that registers at the address in `GET /bcf/2.1/auth` is marked the
  same way. Every other client must use PKCE as before.
- `opencde_client` speaks BCF API 2.1 with `bcf_version="2.1"`, and takes the newest version a server offers with
  `bcf_version="auto"`, also on a server that has 2.1 alone.
- A client's description may hold 4000 characters, as the specifications say.
- `GET /.well-known/kontroll` has `bcf_versions`.
- In the IFC graph, a model's `IfcOwnerHistory` is linked from its `IfcProject` only, as the documentation
  said. Until now every entity that shared it got an `OWNER_HISTORY` relationship, which made one node the
  centre of the graph. A model imported earlier keeps them until it is uploaded again.
- The documentation of the IFC graph says where the method comes from: the article by Zhu, Wu and Lei
  (2023), and where the conversion differs from it.
- The APIs take the schemas' types at their word: a text where a boolean or a number should be,
  such as `"yes"` or `"5"`, is refused with 400 where it was once converted. A number may still
  be written without decimals. The length limits count what was sent, whitespace included.
- The API document says that a deletion and an uploaded part answer with no body, as they do.
- The forms on the administration's pages for a user, a project and a client save without the
  page reloading. Without JavaScript they work as before.
- `opencde init` without options asks for what it needs, in a terminal, and then says what comes
  next, including the administrator and the first client.
- The health checks on the settings page speak the language of the page. The command line and
  the administration API go on in English.
- `opencde seed` builds the graph of the sample model when the IFC graph is on, so the quick
  start's query answers without an upload first.
- The start page says where to start: trying the server, seeing how it is built, running it for
  others and building a client. The API document has examples of the main request bodies.
- `compose.external-db.yaml` runs the stack against a database elsewhere, with its address in
  `OPENCDE_STACK_GRAPH_URI`, and leaves the database container out.
- A generated or reset password has to be changed before anything else works, as the
  documentation said. It only led to the account page once, and a client could get tokens with it
  for as long as it liked. A sign-in through OAuth2 now goes through the change and on to the client.
- A user's page in the administration could not be saved without one's own password, since a
  browser silently refuses a form over a required field in a collapsed section. The password
  is only needed when the administrator flag changes, as the page says.
- A conversion to the IFC graph that a stopped server left behind starts over; it used to stay
  queued or running for good.
- A registration that asks to come back to `http://localhost` is refused with its own code,
  `localhost_redirect`, and a message that says what to do, so that a client can translate it.
- The limit per address on the API, which the documentation described but no code applied,
  now holds at 600 requests a minute, with 240 on the administration. `OPENCDE_RATE_LIMIT_API`
  raises it for an office behind one address, as `OPENCDE_RATE_LIMIT_SIGN_IN` does the limit on
  signing in, and several server processes can share the counts
  through `OPENCDE_RATE_LIMIT_STORAGE`.
- Outside production a client can register 60 times an hour rather than five, since someone
  trying a server out registers again and again.
- Signing out on a page that asks for another account leads to the sign-in and back to that
  page, so that the upload or selection continues in the same window.
- Dynamic registration can be limited further: `OPENCDE_DYNAMIC_CLIENT_REGISTRATION_TOKEN`
  asks for an initial access token, and `OPENCDE_DYNAMIC_CLIENT_APPROVAL` keeps a new client
  disabled until an administrator approves it under `/admin/clients` or with
  `opencde client approve`. The capabilities document says which applies.
- A refresh token left unused for two weeks stops working, inside the absolute lifetime
  of 30 days (`OPENCDE_REFRESH_TOKEN_IDLE_SECONDS`).
- Failed sign-ins make a user name wait, on both sign-in forms: after five in a row a
  wait that doubles from 30 seconds up to 15 minutes, on top of the limit per address.
- `opencde doctor` runs the checks of the settings page, and both now also look at the
  schema, the CORS origins and the headers and certificate at the public address. It
  exits with 1 when a check fails.
- Local development uses `http://127.0.0.1:8000` throughout, in the development
  overlay, `opencde init --dev` and the documentation. A redirect to `127.0.0.1` needs
  no setting, so the quick start has one line less to change in `.env`. `localhost`
  keeps working as an address, and `OPENCDE_ALLOW_LOCALHOST_REDIRECTS` still exists.
- The server removes a service worker that another app left on the same address, by answering
  the browser's check for its script with one that removes it, empties its caches and reloads
  the windows. Such a worker answers with old copies of the pages, so that the sign-in fails
  with an expired form. It works while a saved page is showing, and needs nothing in the pages.
- The quick start covers everything it takes to sign in to Dataregium from
  Dataspatium: what you need, exactly which lines of `.env` to change and why, the
  words on the screen in each language, and a troubleshooting table that quotes each
  message with its cause and what to do. It was followed literally from an empty
  folder in Firefox and Chromium.
- `opencde seed` run right after `docker compose up` no longer risks a deadlock with
  the starting server, which restarted the server and killed the seed without output.
- The page that refuses an authorization request states its reason in the user's
  language, not only in English.
- Dataspatium brings IfcOpenShell into the browser, checks IDS, shows downloads with their progress and draws the
  IFC graph. Apart from BCF API 2.1 above, none of it needs anything new from the server.
- `docs/dataspatium-coordination.md` now records what the two projects share and
  the owner's decisions, without planning.
- The language cookie `opencde_lang` is `HttpOnly`, since the pages' scripts
  never read it, and the security suite proves that only a known language code
  can reach it.
- The personal data page links to Dataspatium's half in each language, and the
  READMEs no longer say that the contribution to IfcOpenShell waits for an
  answer: nothing has been sent.
- The nightly job that tests the pair now runs Dataspatium's live suite and
  requires passed tests. It used to report success without running one,
  because the browser aborted on the runner; the live runs recorded in
  `docs/acceptance.md` from the owner's machine are not affected.
- The documentation exists in the seven languages of the README: the client
  guide, the OAuth2 and Documents API flows, the graph schema, the IFC-graph
  page, the style guide and the security pages are under `docs/<language>/`
  next to the quick start and the deployment guides. The project logs, the
  architecture decisions and the upstream drafts stay in English.
- The quick start follows Dataspatium: a source is added from the left
  column of *Inhämta*, with the client id left empty so that the app registers
  itself.
- The Danish pages say *kodeord* for a password throughout, and the Icelandic
  pages say *tóki* for a token, as Dataspatium does.
- `SECURITY.md` separates what runs on every push, every night and every
  release from what is done by hand (OAuch and testssl.sh, not yet run against
  a production deployment), and the supported versions follow the rule above.
- The validation messages of the administration and account pages (user
  names, passwords, project names and extension lists, clients and their
  redirect URIs) follow the page language; the CLI and the API keep the
  English texts.
- The development overlay's public URL follows `OPENCDE_DEV_PORT`, so a
  second local stack on another port signs in correctly; the quick start and
  the local guide explain the `kontroll-graph-1 is unhealthy` stop (a
  password under 16 characters, or an old database volume) and how two
  checkouts share one machine (`COMPOSE_PROJECT_NAME`).
- The pages a client opens in a pop-up (the authorization page, the
  Documents API selection and upload pages, the sign-in) no longer send
  `Cross-Origin-Opener-Policy: same-origin`, which cut the pop-up's link to
  the application and left the user on the callback page with its address;
  the administration and account pages keep the isolation.
- The authorization page and the Documents API selection and upload pages
  name the client's origin in their `form-action` policy, so Chrome and Edge
  follow the redirect that answers the form; before, those browsers stayed
  on the sign-in page (Chromium checks `form-action` against the redirect)
  while Firefox went on.
- Without `OPENCDE_SECRET_KEY` (allowed outside production) the server now
  keeps its generated key in `OPENCDE_DATA_DIR/secret_key`, so that a
  restart or a rebuild no longer answers every open sign-in form with "the
  form has expired" and no longer ends every browser session.
- The quick start names the demo user it signs in as, `inspection_manager`
  (the editor of *Building permit*), instead of a user that the seed does
  not create.
- Foundation API 1.0, BCF API 3.0 and Documents API 1.0, validated against
  the buildingSMART schemas pinned in `spec/`; OAuth2 authorization code
  with PKCE for every client, rotating refresh tokens, token revocation (RFC
  7009) and dynamic client registration with public clients (RFC 7591,
  `software_id`/`software_version` stored).
- Extensions outside the specifications, each marked as such: the
  capabilities document `GET /.well-known/kontroll`; a stable `code` in every
  error body (`validation_error`, `unauthenticated`, `invalid_token`,
  `insufficient_scope`, `forbidden`, `reauthentication_required`,
  `not_found`, `conflict`, `payload_too_large`, `upload_too_large`,
  `rate_limited`, `internal_error`, `unavailable`); the request log
  (`/admin/requests`, `GET /admin/api/requests`); the IFC-graph module with
  `SAME_AS` links from BCF components to building elements; deep links into
  Dataspatium from the project and document pages.
- The administration API under `/admin/api/` in the resource shapes agreed
  with Dataspatium: a flat overview with `uptime_s` and
  `models`, users with `name` and their project roles, projects with inline
  `members`, clients with `public`, sessions with an `id` that
  `DELETE /admin/api/sessions/{id}` accepts, `DELETE /admin/api/sessions?user=`,
  structured settings with the raw values under `raw`, `PUT` beside `PATCH`,
  `POST …/reset-password`, `POST …/rotate-secret`, `initial_password` in the
  answer to a created user without a given password; dangerous writes need
  a sign-in from the last ten minutes.
- A read-only graph query for administrators, off by default
  (`OPENCDE_GRAPH_QUERY_ENABLED`): `POST /admin/api/graph/query` with
  `{cypher, params}` answers `{columns, rows, truncated}`, nodes,
  relationships and paths as JSON objects, within `max_rows` and
  `timeout_seconds` announced in the capabilities document; writing clauses,
  procedures other than the schema procedures and protected properties are
  refused, and every call is audited.
- Web pages (sign-in and consent, Documents API selection and upload,
  account, administration) in seven languages (English, Swedish, Danish,
  Norwegian Bokmål and Nynorsk, Finnish, Icelandic), chosen by `?lang=`, a
  cookie or `Accept-Language`, with Dataspatium's design (tokens, Inter,
  component looks) by the permission of its copyright holder.
- Deployment: compose overlays for local use, production behind Caddy, a
  tunnel, Memgraph, and `compose.bolt.yaml` for publishing the database
  port with TLS on purpose; a published multi-arch image with an SBOM; a
  seed with the three-wall sample model, one topic, viewpoint and comment
  under fixed ids.
- Documentation: README, the joint quick start and the deployment guides in
  seven languages, the client guide, the security pages (threat model,
  controls, ASVS checklist, personal data), the coordination plan with
  Dataspatium, and `CONTRIBUTING.md`.
