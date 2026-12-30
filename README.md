# open-codito / `open-co3`

**A clean-room, pure-stdlib offline inspector for CODESYS project, library and PLCopen XML files.**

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
- **Symbol Configuration XML** (``Symbolconfiguration.xsd``).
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
open-co3 <file_or_dir> [...]              # human-readable report
open-co3 --json <file_or_dir> [...]       # JSON payload (schema v0.1)
open-co3 --json -o out.json Samples/
open-co3 --nwl [POU_NAME] <file_or_dir>   # LD/NWL topology dump
open-co3 --version
```

Sample run over a real corpus (parallel, `ProcessPoolExecutor`):

```bash
python3 scripts/test_samples.py Samples/ | tail -n 20
```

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

## Architecture

One-way import DAG (enforced by `tests/test_architecture.py`):

```
cli ──▶ inspect ──▶ xml / v3 / v23 ──▶ iec_decl / detect ──▶ ir
```

| Package | Contents |
| --- | --- |
| `open_co3.ir` | `models` (VarDecl/TaskInfo/PouInfo/ProjectSummary), `graphs` (deterministic `node_id`/`wire_id`/`tag` simulator seams), `serialize` (JSON v0.1) |
| `open_co3.iec_decl` | shared IEC 61131-3 declaration parsing |
| `open_co3.detect` | magic-sniffing format & language detection |
| `open_co3.v3` | `guids`, `wire` (0x28092002), `nwl`, `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback` |
| `open_co3.v23` | `pro_header`, `pro_fbd`, `pro_parser`, `exp_parser` |
| `open_co3.xml` | `helpers`, `plcopen`, `native_export`, `symbol_config` |
| `open_co3.cli` | `main`, `formatters` |

Hard rules: every file under `src/open_co3/` stays **<= 400 LOC**, the
import graph is a strict one-way DAG, and all ids produced by
`ir.graphs` are deterministic across runs.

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

MIT — see `LICENSE`-style header in `pyproject.toml` (`license = "MIT"`).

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
