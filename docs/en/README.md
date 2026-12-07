[Svenska](../../README.md) · [Dansk](../da/README.md) · [Norsk bokmål](../nb/README.md) · [Norsk nynorsk](../nn/README.md) · [Suomi](../fi/README.md) · [Íslenska](../is/README.md) · **English**

<img src="../../opencde/ui/static/icon-192.png" alt="" width="64" height="64" align="left">

# Dataregium OpenCDE server

Dataregium is the server where a building project keeps its models, documents and
issues, so that everyone works from the same material and sees the same history.
You work in an app, such as [Dataspatium](https://github.com/marwiss/Dataspatium)
in the browser; the server itself has pages for signing in, uploading and
administration. It follows buildingSMART's open **OpenCDE APIs**, so any client
that follows them can connect. Security comes first.

![The administration's overview: users, projects, clients, issues and documents, the databases' state and the latest events](../images/admin-overview.png)

## Using a server

You install nothing: ask whoever runs the server for its address and an account,
and sign in from Dataspatium or another OpenCDE app. How to work in the app is
described in the app itself. The server decides who may sign in and what each
person may do in each project.

## Trying it on your computer

It takes about twenty minutes and needs Docker Desktop or Podman 5.

```sh
git clone https://github.com/marwiss/Dataregium.git
cd Dataregium
uv run opencde init           # writes .env with new passwords; or copy .env.example
docker compose up -d --build  # or: podman compose up -d --build
docker compose exec api opencde seed
```

The server answers on <http://127.0.0.1:8000>. `seed` makes demo users and prints
their passwords once; sign in at `/signin` as `admin` and open `/admin`. `/docs`
shows every call and lets you try them. With Dataspatium, follow the
[quick start](quickstart.md).

## Deploying

For others to use the server it needs an https address and a computer that is
always on. `uv run opencde init --public-url https://cde.example.org` writes a
production `.env` with new secrets, and `opencde doctor` checks it. Production
refuses to start without https and database passwords, and nothing is open until
it is configured. The guides in [deploy/](deploy/) cover your own server with
Caddy, behind nginx, a tunnel, Coolify and the like, AWS, Azure and Google Cloud,
and backups. The image is `ghcr.io/marwiss/opencdeserver` (amd64 and arm64,
scanned and with an SBOM), and every setting is explained in
[.env.example](../../.env.example).

## Tiers

A server offers one of three tiers, chosen by `OPENCDE_TIER`; each tier has
everything the tier before it has.

| Tier | What it has |
|---|---|
| 1, Documents (`documents`) | Foundation API and Documents API, the information containers, the web administration and project administration by the project's manager |
| 2, BIM and GIS (`bim-gis`), the default | Also BCF API 3.0 and 2.1, control plans, the MCP endpoint for AI, and with `OPENCDE_BIM_ENABLED` a check of every IFC upload, comparisons, clash detection, change sets that are tried and approved, and versions in git per project |
| 3, Experimental (`experimental`) | Also the IFC-DB module, which makes every IFC model a lossless graph in Neo4j or Memgraph, with queries, merging of buildings and geometry as glTF |

The geodata module (`geo` in `OPENCDE_MODULES`) serves GeoPackage and GeoJSON
files as OGC API – Features and Tiles, in tiers 1 and 2. Tiers 1 and 2 keep
everything in PostgreSQL.

## Building models and BIM

A building model is uploaded as IFC. In tier 2 every upload is checked against the
IFC schema, buildingSMART's rules and the project's IDS requirements, and the
server compares versions, detects clashes and shows the spaces. Changes come as
change sets, from a person, from Dataspatium or from an AI through MCP, and are
tried, approved by a project manager and merged with what came in between; every
version of an IFC file is a commit in the project's git repository. Issues about
the model go through BCF, with viewpoints that point out the building elements. In
tier 3 the model becomes a lossless graph for queries and geometry.

![A building model in IFC shown in 3D in Dataspatium: a house of thirteen building elements](../images/byggnadsmodell.png)

## Digital plans

A digital detailed plan after Lantmäteriet's national specification Detaljplan 4.1
is read as two map layers, the plan and its provisions, and checked against the
specification's requirements, both the attributes and the geometries; a fault that
would stop the delivery to the national geodata platform fails the requirement,
and the provisions' wording is checked against Boverket's catalogue of plan
provisions where the installation has fetched it. A digital comprehensive plan is
kept as a document and opened in Dataspatium. Layers in GeoPackage and GeoJSON
become OGC API – Features and vector tiles, and a project's map layers can be
gathered in an information model.

![A digital detailed development plan as a plan map in Dataspatium, with the land-use provisions B, GATA and NATUR](../images/detaljplan.png)

![A digital comprehensive plan in Dataspatium, with land and water use, development direction and climate-related risks](../images/oversiktsplan.png)

## Information containers

Every document is also an information container in the sense of ISO 19650: an
information identifier by the project's template, revisions that go from `wip` to
`shared` and `published`, and a journal of who did what. A team's work in
progress is seen only by the team. Containers make up information models, carry
information requirements from the project, the organisation and the asset, and
can be searched and locked while someone edits. When the project is done it is
closed and handed over to operation. Nothing in the server is called compliant
with ISO 19650 until its checklist is built and tested.

## The OpenCDE APIs

| API | What it is for |
|---|---|
| [Foundation API 1.0](https://github.com/buildingSMART/foundation-API) | Which APIs the server has, signing in with OAuth2 and PKCE, and who the user is |
| [BCF API 3.0 and 2.1](https://github.com/buildingSMART/BCF-API) | Issues about a model, with comments and viewpoints |
| [Documents API 1.0](https://github.com/buildingSMART/documents-API) | Choosing, fetching and uploading documents and their versions |

The server's answers are tested against buildingSMART's schemas on every push.
What Dataregium adds are extensions under their own names, which a client that
does not know them does not notice; the capabilities document
`/.well-known/dataregium` says which are on. When a client and the specification
disagree, the specification wins.

## Dataspatium

[Dataspatium](https://github.com/marwiss/Dataspatium) is the app, Dataregium the
server. An app and a server of the same tier work together, and the two are
released the same day. Everything Dataspatium does goes through the OpenCDE APIs
and the marked extensions, so there is nothing another client cannot use as
well. They are installed separately, under different licences.

## Security and personal data

Passwords, tokens and secrets are stored only as hashes, and tokens and sessions
expire and are cleaned up by the server. What the server must read again, a
forge's token and a two-step key, is encrypted with its secret key. Each user can
turn on two-step sign-in under `/account`: the sign-in then also asks for a code
from an authenticator app, and ten recovery codes stand in for a lost phone.
An administrator reaches the administration only once two-step sign-in is on. The server stores accounts, project
memberships, issues, files and versions with who made them, and an audit log;
whoever runs the server for others is the controller of this data. An
administrator deletes an account under `/admin/users`. Report vulnerabilities as
[SECURITY.md](../../SECURITY.md) says.

## Limitations

- It is a beta: nothing has been reviewed externally yet.
- BCF API 1.0 and BCFzip export are not on the server.
- The IFC-DB module, and what only the graph answers, belong to tier 3.
- The geodata module reads only GeoPackage and GeoJSON, and its layers are read-only.
- The pages are in the README's seven languages; the command line and the APIs' error messages are in English.

## Documentation

- [Quick start with Dataspatium](quickstart.md) and [deployment](deploy/).
- [The client guide](client-guide.md), for whoever builds a client, with
  [runnable examples](../examples/) and the Python library in [client/](../../client/).
- [The architecture](architecture.md), [the glossary](glossary.md),
  [IFC-DB](ifc-db.md) and [the MCP endpoint](mcp.md).
- [CHANGELOG.md](../../CHANGELOG.md) and the specification versions the server is
  tested against in [spec/SOURCES.md](../../spec/SOURCES.md).

## Contributing and licence

Report bugs and wishes as *Issues* on GitHub, with the server's version
(`/healthz`), the client and the `X-Request-ID` of the call that failed. Attach no
personal data or secrets. See [CONTRIBUTING.md](../../CONTRIBUTING.md).

```sh
uv sync
uv run pytest -m "not integration and not e2e and not ui"
uv run ruff format . && uv run ruff check . && uv run ty check opencde
```

The code follows IfcOpenShell's conventions. The server is licensed under the GNU
Affero General Public License v3.0 or later ([LICENSE](../../LICENSE)), and the
client library in [client/](../../client/) under LGPL-3.0-or-later. The
specification files under [spec/](../../spec/) are © buildingSMART International.
