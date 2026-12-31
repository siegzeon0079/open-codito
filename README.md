# open-codito / `open-co3`

**A clean-room, pure-stdlib offline inspector for CODESYS project, library and PLCopen XML files.**

> **Early development (0.x).** `open-codito` is still in early `0.x`
> development and is considerably younger than its sibling inspector
> projects (`open-smc2`, `open-ab`, `open-awl`, `open-zap`,
> `open-loguito`, `open-cimu`). Formats and the JSON schema may still
> change between minor versions — trust the CLI reports for anything
> you need today, and expect edges.

Try it in the browser — **live web viewer** (zero-bundler, Pyodide,
files never leave your browser):
<https://siegzeon0079.github.io/open-codito/>

`open-co3` reads industrial automation files produced by CODESYS V2.3 and
CODESYS V3 (and archives bundling them) without the vendor IDE, without any
runtime dependency, and without ever executing project code:

- **CODESYS V3 PLCopen XML** (TC6 v2.0/v2.01): ST, SFC, CFC (with connector
  wire collapsing & `executionOrderId`), LD/FBD, GVLs, Tasks, Libraries,
  ProjectStructure.
- **CODESYS V3 unencrypted ZIP containers** (`.project`, `.compiled-library`,
  `.package`): the `__shared_data_storage_*` string/schema tables, the
  `0x28092002` deserializer, the `.meta` object tree, ST POUs (SP14
  `TextLines` and SP19+ `TextBlobForSerialisation`), NWL (LD/FBD/IL) POUs,
  CFC and SFC implementations, and compiled-library stubs with
  `__lmd__.auxiliary` public signatures.
- **CODESYS V2.3 binary** (`.pro` / `.lib`, magic `CoDeSys+`): header,
  embedded library cache, task configuration, GVLs, `VAR_CONFIG`, DUTs and
  ST/FBD POUs; plus the plaintext `.exp` export format.
- **CODESYS File-Based Storage** (`.fbsproj` / `.fbslib` folder trees,
  zipped trees, `.fbslibpack`): ST objects, GVL/DUT files, OOP members,
  devices and task configuration. `.fbsws` workspace JSON files are
  classified with a warning; inspect their member `.fbsproj` / `.fbslib`
  folders directly.
- **Symbol Configuration XML** (``Symbolconfiguration.xsd``).
- **Cross-referencing** (`--xref`): every symbol indexed as read /
  write / call across GVLs, declarations, ST bodies, NWL/CFC/SFC
  operands and task calls, with unused-declaration flags.
- **ISA-101.01 SVG rendering** (`--svg <dir>`): deterministic,
  simulator-ready ladder, true IEC 61131-3 FBD (with NWL-to-ST
  lowering), grid-normalized CFC, SFC and device-tree drawings with
  `data-sim-*` energization seams.
- **Fallbacks that never hard-fail**: `.projectarchive` bundles, Git LFS
  pointer stubs, 7z/Rar notices, `.compileinfo` string tables, `.package`
  ZIPs and UTF-16 `.opt` options files (classified with warnings).

Python **>= 3.11**, **zero runtime dependencies**.

## Install

```bash
pip install -e . --no-build-isolation
```

## Usage

```bash
open-co3 <file_or_dir> [...]                    # human-readable report
open-co3 --json <file_or_dir> [...]             # JSON payload (schema v0.1)
open-co3 --json -o out.json Samples/
open-co3 --nwl [POU_NAME] <file_or_dir>          # LD/NWL topology dump
open-co3 --xref <file_or_dir> [...]              # cross-reference report
open-co3 --recover-strings sp13_downgrade.project
open-co3 --svg out_svg <file_or_dir> [...]       # ISA-101.01 SVG export
open-co3 --version
```

Directory targets recurse into subdirectories and stop at `.fbsproj` /
`.fbslib` roots (FBS projects are inspected as one unit).

Sample run over a real corpus (parallel, `ProcessPoolExecutor`):

```bash
python3 scripts/test_samples.py Samples/ | tail -n 20
```

## Web viewer (zero-bundler)

`web/` is a pure ES-module viewer — no bundler, no build step for the
UI itself. Four demos are pre-baked for instant load (`<100 ms`, zero
Pyodide boot): `packaging_line.export` (the default, with LD/FBD/CFC/SFC/ST),
`motor_starter_ld.export` (LD/FBD/IL), `conveyor_demo.xml` (PLCopen XML),
and `pump_station.exp` (V2.3 EXP, including multi-object `.exp` support).
Pyodide loads lazily via stdlib `zipimport` only when you drop local files
(`.project`, `.export`, `.xml`, `.pro`, `.lib`, `.exp`, `.zip`,
`.compiled-library`) entirely in your browser. The ISA-101.01 4-bar shell
mirrors `open-smc2` with 7 project tabs (`POUs`, `Globals`, `Data Types`,
`Cross-Reference`, `Hardware`, `Tasks`, `Warnings`), a flush Block
Explorer with auto-dispatch body rendering, and `LAD | FBD | CFC | ST`
view toggles. The canvas toolbar provides `Fit | 100%`, `Copy PNG`,
`Save PNG`, and `Download SVG`; LD/FBD cards include `P`/`N` edge
contacts. It also includes an SFC Card with `Steps & Transitions` tables,
an ST syntax-highlighted source card (`Copy` / `Download .st`), Light/Dark
CSS-variable SVGs, and the Day-1 simulator seam stub
`applySimOverlay(svgEl, stateMap)` for the planned CD4 simulator.

`scripts/build_pages.py` builds the wheel + `manifest.json` +
`demos/*.prebuilt.json` + `web/` into `dist_pages/`, stamps local
CSS/JS links and ES-module imports with a deterministic wheel-aware
`?v=<asset_hash>` cache-buster (recorded in `manifest.json`), and
`.github/workflows/pages.yml` publishes it.

## JSON schema (v0.1)

```json
{
  "schema_version": "0.1",
  "count": 1,
  "projects": [
    {
      "source": "PLC_PRG.project",
      "format_kind": "v3_zip_project",
      "ide_version": "CODESYS V3.5 SP14",
      "tasks": [], "gvls": {}, "duts": [], "pous": [ ... ],
      "libraries": [], "warnings": [], "meta": { ... }
    }
  ]
}
```

The schema is versioned; `open_co3.ir.serialize.PAYLOAD_SCHEMA_V01`
documents every key. DUTs serialize as `{name, declaration}` objects.
With `--xref` the payload additionally embeds the cross-reference
index under `xref`.

## Documentation

Three agent-facing layers, grounded in this codebase:

| Layer | Document | Contents |
| --- | --- | --- |
| 1 | [`docs/codesys_format.md`](docs/codesys_format.md) | File formats: V3 ZIP `0x28092002`, `.export`, PLCopen XML, V2.3 `.pro`/`.lib`/`.exp`, FBS, SP13 downgrade quirk, clean-room boundaries |
| 2 | [`CODESYS_LADDER_FBD_SPEC.md`](CODESYS_LADDER_FBD_SPEC.md) | NWL/CFC/SFC graph IR, deterministic `node_id`/`wire_id`/`tag` seams, SVG `data-sim-*` contract |
| 3 | [`docs/CODESYS_ST_AGENT_GUIDE.md`](docs/CODESYS_ST_AGENT_GUIDE.md) | ST/IL scopes, standard FB pins, V2.3/V3 differences, pitfalls and agent verification |
| 3 | [`docs/CODESYS_GRAPHICAL_SPEC.md`](docs/CODESYS_GRAPHICAL_SPEC.md) | LD/FBD/CFC/SFC authoring, renderer rules, coordinate guidance and deterministic lowering |

Also: visual language in
[`docs/design_guidelines.md`](docs/design_guidelines.md) and the
roadmap in [`docs/TODO.md`](docs/TODO.md) (CD1–CD4).

## Architecture

One-way import DAG (enforced by `tests/test_architecture.py`):

```
cli ──▶ inspect ──▶ xml / v3 / v23 / fbs ──▶ iec_decl / detect ──▶ ir
                          render ────────────────────▶ ir
```

| Package | Contents |
| --- | --- |
| `open_co3.ir` | `models` (VarDecl/TaskInfo/PouInfo/ProjectSummary), `graphs` (deterministic `node_id`/`wire_id`/`tag` simulator seams), `serialize` (JSON v0.1) |
| `open_co3.iec_decl` | shared IEC 61131-3 declaration parsing |
| `open_co3.detect` | magic-sniffing format & language detection |
| `open_co3.safe_io` | shared archive/XML security guards (zip bombs, traversal, XXE) |
| `open_co3.v3` | `guids`, `wire` (0x28092002), `nwl`, `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback`, `recover` |
| `open_co3.v23` | `pro_header`, `pro_fbd`, `pro_parser`, `exp_parser` |
| `open_co3.xml` | `helpers`, `plcopen`, `native_export`, `export_bodies`, `symbol_config` |
| `open_co3.fbs` | File-Based Storage `.fbsproj` / `.fbslib` trees and bundles |
| `open_co3.render` | ISA-101.01 SVG renderers with `data-sim-*` seams (`svg_common`, `svg_nwl`, `svg_cfc`, `svg_sfc`, `svg_device_tree`) |
| `open_co3.xref` | cross-reference engine (read/write/call, unused flags) |
| `open_co3.cli` | `main`, `formatters` |
| `web/` | zero-bundler ES-module viewer (Pyodide bridge, tree, canvas, panels) |

Hard rules: every file under `src/open_co3/` stays **<= 400 LOC**,
`web/index.html` stays **<= 200 LOC with zero inline script/style**,
every `.js`/`.css` under `web/` stays **<= 400 LOC**, the import graph
is a strict one-way DAG (`render` depends only on `ir`), and all ids
produced by `ir.graphs` are deterministic across runs.

## Development

```bash
pip install -e . --no-build-isolation --quiet
ruff check
pytest -q
python3 scripts/test_samples.py Samples/ | tail -n 20
```

Unit tests use synthetic English-only fixtures only; the git-ignored
`Samples/` corpus drives the parallel integration runner. Roadmap:
`docs/TODO.md` (CD1–CD4). Agent conventions: `AGENTS.md`.

## License

MIT — see [`LICENSE`](LICENSE).

## Disclaimers & Notices

### 1. Clean-room provenance

`open-co3` is a **clean-room** implementation: it was written from scratch
based solely on the observable structure of files and on public
documentation. No vendor source code, binaries, or licensed material was
decompiled, disassembled, copied, or embedded. The format knowledge
underlying this project was developed against user-provided sample files.

### 2. Trademarks & attribution

"CODESYS" is a registered trademark of 3S-Smart Software Solutions GmbH.
"WAGO", "e!COCKPIT", "TURCK", "EtherNet/IP" and other names appearing in
parsed metadata or sample names are trademarks of their respective owners.
This project is **not affiliated with, endorsed by, or sponsored by** any
of them.

### 3. No warranty & industrial safety

This software is provided **as is, without warranty of any kind**. It is a
read-only inspection tool for engineering, documentation and archival
purposes. It is **not a programming, commissioning, or verification
tool** and must never be used as the basis for operating, modifying, or
safety-certifying industrial control systems. Always use the vendor IDE
and your site's qualified engineering process for anything that touches a
running plant.

### 4. Sample data & third-party content

The git-ignored `Samples/` corpus contains third-party files retained
locally for regression testing. They are **not distributed with this
repository**, are not covered by this project's license, and remain the
property of their respective authors. CI and unit tests use only
synthetic, English-only fixtures generated in code, so the public
repository ships no vendor or third-party content.
