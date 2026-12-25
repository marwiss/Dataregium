<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../images/banner-en-dark.svg">
    <img src="../images/banner-en-light.svg" width="100%" alt="Dataregium. One shared source from plan to operation. OpenCDE and geodata server, on your computer or online.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><img src="https://img.shields.io/github/v/release/marwiss/Dataregium?label=release&color=2b6cb0" alt="Latest release"></a>
  <a href="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml"><img src="https://github.com/marwiss/Dataregium/actions/workflows/ci.yml/badge.svg?branch=main" alt="Test status"></a>
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-4b5563" alt="Windows, macOS, Linux">
  <img src="https://img.shields.io/badge/OpenCDE-BCF%203.0%20%C2%B7%20Documents%201.0-4b5563" alt="OpenCDE: BCF 3.0, Documents 1.0">
  <img src="https://img.shields.io/badge/OGC%20API-Features%20%C2%B7%20Tiles-4b5563" alt="OGC API: Features, Tiles">
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/licence-AGPL%203.0-4b5563" alt="Licence: AGPL 3.0"></a>
</p>

<p align="center">
  <a href="https://github.com/marwiss/Dataregium/releases/latest"><b>Download</b></a> ·
  <a href="#get-started"><b>Get started</b></a> ·
  <a href="https://github.com/marwiss/Dataspatium"><b>Dataspatium</b></a>
</p>

<p align="center">
  <a href="../da/README.md">Dansk</a> · <a href="../de/README.md">Deutsch</a> · <b>English</b> · <a href="../fo/README.md">Føroyskt</a> · <a href="../is/README.md">Íslenska</a> · <a href="../kl/README.md">Kalaallisut</a> · <a href="../nb/README.md">Norsk bokmål</a> · <a href="../nn/README.md">Norsk nynorsk</a> · <a href="../fi/README.md">Suomi</a> · <a href="../../README.md">Svenska</a>
</p>

<p align="center">
  More repositories about IFC:<br>
  <picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataregium-dark.svg"><img src="../images/repos/dataregium-light.svg" height="36" alt="Dataregium"></picture>
  <a href="https://github.com/marwiss/Dataspatium"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/dataspatium-dark.svg"><img src="../images/repos/dataspatium-light.svg" height="36" alt="Dataspatium"></picture></a>
  <a href="https://github.com/marwiss/IFC-3Way-Merge"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-3way-merge-dark.svg"><img src="../images/repos/ifc-3way-merge-light.svg" height="36" alt="IFC-3Way-Merge"></picture></a>
  <a href="https://github.com/marwiss/IFC-DB"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-db-dark.svg"><img src="../images/repos/ifc-db-light.svg" height="36" alt="IFC-DB"></picture></a><br>
  <a href="https://github.com/marwiss/IFC-Examples"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-examples-dark.svg"><img src="../images/repos/ifc-examples-light.svg" height="36" alt="IFC-Examples"></picture></a>
  <a href="https://github.com/marwiss/IFC-Model-Ops"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-model-ops-dark.svg"><img src="../images/repos/ifc-model-ops-light.svg" height="36" alt="IFC-Model-Ops"></picture></a>
  <a href="https://github.com/marwiss/IFC-Schema-Viewer"><picture><source media="(prefers-color-scheme: dark)" srcset="../images/repos/ifc-schema-viewer-dark.svg"><img src="../images/repos/ifc-schema-viewer-light.svg" height="36" alt="IFC-Schema-Viewer"></picture></a>
</p>

**Keep models, geodata, documents and issues in one place, from detailed plan and design to construction and operation.** Everyone
works from the same material, and you choose where the server runs: on your own computer, in your office or in the cloud.

![A project on the server: ten IFC models with version, date and who uploaded them](../images/readme-en-project.png)

## What you can do

| | |
|---|---|
| **Models and documents** | Keep IFC models, plans and documents by project. Every version stays, with who made it and when. |
| **Checks** | Every IFC file is checked against the IFC standard when it is uploaded, and against the project's IDS requirements when it is published. Compare two versions element by element. |
| **Issues and changes** | Follow issues in BCF with views that point out the elements. A change to a model is tried and approved before it becomes a new version. |
| **Geodata and plans** | With the geodata module, map layers in GeoPackage and GeoJSON become open map services (OGC API – Features and Tiles). Swedish digital detailed plans are checked against the national specification. |
| **The whole life cycle** | When the project is done, the published material is handed over to the operation of the building or facility. The client's requirements are there from the start. |

| Compare versions | The models in Dataspatium |
|---|---|
| ![Two versions of the house model compared: changed walls with the value before and after](../images/readme-en-compare.png) | ![The project's ten models together in 3D in Dataspatium: the house, the road, the bridge and the terrain](../images/readme-en-model.png) |

## Get started

The start file needs neither Docker nor git, and works on Windows, Linux and Macs with an Apple processor. The server is then reached
from your own computer only.

1. **Download** the start file from the [latest release](https://github.com/marwiss/Dataregium/releases/latest): `dataregium.cmd` for Windows, `dataregium.sh` for
   Linux and Mac.
2. **Start** it: double-click it in Windows, or type `sh ~/Downloads/dataregium.sh` in a terminal. Windows may warn that the file is not
   signed.
3. **Write down** the password it shows, for later. The browser is signed in as `admin` by itself.
4. **Connect** the server in Dataspatium, which opens with the server filled in, and fetch and save the project's models, documents and issues there.

Ctrl+C stops the server. Start a new release in the same way; your projects stay.

## Work together

[Dataspatium](https://github.com/marwiss/Dataspatium) is the app, Dataregium the server. The app does without a server; you need one when several people share a
project, or when a model is too heavy for the browser. Other apps that follow buildingSMART's open OpenCDE APIs can connect too.

- **Is there a server already?** Ask whoever runs it for the address and an account. You install nothing.
- **Should others reach your server?** Then it needs an address with https and a computer that is always on.

## Security, help and licence

- **Security:** people see only their own projects, and nothing is open until you have set it up. Two-step sign-in is included.
  Report vulnerabilities as described in [SECURITY.md](../../SECURITY.md).
- **Faults and suggestions:** fill in [the form](https://github.com/marwiss/Dataregium/issues/new/choose), without personal data. IFC files are welcome, but code from outside is not taken in. The server is in beta and has not been audited externally.
- **Licence:** free software under [AGPL 3.0 or later](../../LICENSE). The client library in `client/` has LGPL 3.0 or later.

<sub>The model in the pictures is buildingSMART's Simple-Scene, © buildingSMART International Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).</sub>
