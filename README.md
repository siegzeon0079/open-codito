# open-codito (`open-co3`)

> **Early Development (0.x):** `open-codito` is in early `0.x` development and younger than its sibling inspectors. Formats and the JSON schema may still change between minor versions.

Clean-room, pure-stdlib offline inspector and ISA-101.01 visualizer for CODESYS V2.3 / V3 project, library, and PLCopen XML files. It parses files locally without the vendor IDE, with zero runtime dependencies, and never executes project code. Live client-side browser viewer (Pyodide, files never leave RAM): **<https://siegzeon0079.github.io/open-codito/>**.

English | [Español](README.es.md)

[![Version](https://img.shields.io/badge/version-v0.6.0-2563EB)](https://github.com/siegzeon0079/open-codito/releases/tag/v0.6.0)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776AB)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-zero%20(stdlib)-16A34A)](#supported-formats--features)
[![License: MIT](https://img.shields.io/badge/license-MIT-0F172A)](LICENSE)
[![Live Web App](https://img.shields.io/badge/web%20app-GitHub%20Pages-0EA5E9)](https://siegzeon0079.github.io/open-codito/)

---

## Supported Formats & Features

| Format | Extensions / Kind | What `open-co3` Extracts |
| --- | --- | --- |
| **CODESYS V3 PLCopen XML** | `.xml` (TC6 v2.0/v2.01) | ST, SFC, CFC (connector wire collapsing & `executionOrderId`), LD/FBD, GVLs, Tasks, Libraries, `ProjectStructure` |
| **CODESYS V3 ZIP Containers** | `.project`, `.compiled-library`, `.package` | `__shared_data_storage_*`, `0x28092002` deserializer, `.meta` tree, ST (`TextLines` & SP19+ `TextBlobForSerialisation`), NWL, SP22 LD2 (`LadderDataModel`), CFC/`CFC_Page`, SFC, POU Actions, `PersistentVars`/`TaskLocalGVL`, `__lmd__.auxiliary` signatures |
| **CODESYS V3 Native Export** | `.export` | Recursive XML POUs, declarations, actions, SP22 `TextBlobForSerialisation` (96 MiB cap), `CFC_Page`, LD/FBD/SFC/ST bodies |
| **CODESYS V2.3** | `.pro`, `.lib`, `.exp` | `CoDeSys+` header, embedded library cache, tasks, GVLs, `VAR_CONFIG`, DUTs, ST/FBD POUs, multi-object plaintext `.exp` |
| **File-Based Storage (FBS)** | `.fbsproj`, `.fbslib`, `.fbslibpack` | Folder/zip trees with ST, GVL/DUT, OOP members, devices, tasks (`.fbsws` classified with warning) |
| **Symbol Config & Fallbacks** | `Symbolconfiguration.xsd`, `.projectarchive`, `.compileinfo`, `.opt` | Symbol XML; Git LFS stubs, 7z/Rar notices, UTF-16 `.opt` files classified safely with warnings |

- **Cross-Referencing (`--xref`):** Indexes every symbol as read / write / call across GVLs, declarations, ST, NWL/CFC/SFC operands, and tasks, flagging unused declarations.
- **ISA-101.01 SVG Rendering (`--svg <dir>`):** Deterministic ladder, IEC 61131-3 FBD (with NWL-to-ST lowering), grid-normalized CFC, SFC, and device-tree SVGs with `data-sim-*` seams.
- **Zero-Bundler Browser Viewer:** 4 instant pre-baked demos (`<100 ms`), lazy Pyodide drop-zone for local files, 7-tab ISA-101.01 shell, `LAD | FBD | CFC | ST` toggles, and `Fit | 100%` / `PNG` / `SVG` export.

---

## Install & CLI Quickstart

```bash
pip install -e . --no-build-isolation

open-co3 --version                       # 0.6.0
open-co3 <file_or_dir> [...]             # human-readable report
open-co3 --json -o out.json <path>       # JSON payload (schema v0.1)
open-co3 --nwl [POU_NAME] <path>         # LD/NWL topology dump
open-co3 --xref <file_or_dir> [...]      # cross-reference report
open-co3 --recover-strings sp13.project  # recover SP13 downgrade strings
open-co3 --svg out_svg <path>            # ISA-101.01 SVG export
```

Directory targets recurse automatically and stop at `.fbsproj` / `.fbslib` roots. Run the test suite and linter with `ruff check . && pytest -q`.

---

## Documentation & Tools

| Document | Contents |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | Package DAG, hard rules, JSON schema v0.1, web viewer internals, development commands |
| [`docs/codesys_format.md`](docs/codesys_format.md) | File formats (`0x28092002`, `.export`, PLCopen XML, V2.3, FBS, SP13/SP22 notes, clean-room limits) |
| [`docs/CODESYS_LADDER_FBD_SPEC.md`](docs/CODESYS_LADDER_FBD_SPEC.md) | NWL/CFC/SFC graph IR, deterministic `node_id`/`wire_id`/`tag` seams, SVG `data-sim-*` contract |
| [`docs/CODESYS_ST_AGENT_GUIDE.md`](docs/CODESYS_ST_AGENT_GUIDE.md) | ST/IL scopes, standard FB pins, V2.3/V3 differences, pitfalls |
| [`docs/CODESYS_GRAPHICAL_SPEC.md`](docs/CODESYS_GRAPHICAL_SPEC.md) | LD/FBD/CFC/SFC authoring, renderer rules, coordinate guidance |
| [`docs/design_guidelines.md`](docs/design_guidelines.md) | ISA-101.01 visual language specification |
| [`docs/TODO.md`](docs/TODO.md) | Roadmap (CD1–CD4) |
| [`tools/README.md`](tools/README.md) | Optional Windows-only CODESYS V3.5 Scripting API batch exporter (`tools/codesys_export/`) |

---

## Sibling Ecosystem

| Repository | Target Platform | Formats |
| --- | --- | --- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | Siemens STEP 7 (Classic) | `.s7p`, `.zip` |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | Siemens TIA Portal | `.zap*`, `.ap*` |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |
| **[open-cimu](https://github.com/siegzeon0079/open-cimu)** | CADe_SIMU | `.cad` |
| **[open-codito](https://github.com/siegzeon0079/open-codito)** | **CODESYS V2.3 / V3** | **`.project`, `.export`, `.xml`, `.pro`, `.lib`, `.exp`, `.compiled-library`, `.fbsproj`, `.fbslib`** |

---

## License

MIT — see [`LICENSE`](LICENSE).

## Disclaimers & Notices

### 1. Clean-room provenance
`open-co3` is a **clean-room** implementation written from scratch based solely on observable file structures and public documentation. No vendor source code, binaries, or licensed material was decompiled, disassembled, copied, or embedded.

### 2. Trademarks & attribution
"CODESYS" is a registered trademark of 3S-Smart Software Solutions GmbH. "WAGO", "e!COCKPIT", "TURCK", "EtherNet/IP", and other names appearing in parsed metadata are trademarks of their respective owners. This project is **not affiliated with, endorsed by, or sponsored by** any of them.

### 3. No warranty & industrial safety
This software is provided **as is, without warranty of any kind**. It is a read-only inspection tool for engineering, documentation, and archival purposes — **not a programming, commissioning, or safety-certification tool**. Always use the vendor IDE and qualified engineering processes for anything touching a live plant.

### 4. Sample data & third-party content
The git-ignored `Samples/` corpus contains third-party files retained locally for regression testing. They are **not distributed** with this repository and are not covered by this project's license. CI and unit tests use synthetic English-only fixtures exclusively.
