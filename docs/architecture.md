# Architecture, Schema & Web Viewer

This document holds the detailed architecture, JSON schema, web viewer, and
development notes moved out of `README.md` so the top-level READMEs stay concise.

## Package Architecture

One-way import DAG (enforced by `tests/test_architecture.py`):

```text
cli ──▶ inspect ──▶ xml / v3 / v23 / fbs ──▶ iec_decl / detect ──▶ ir
                          render ────────────────────▶ ir
```

| Package | Contents |
| --- | --- |
| `open_co3.ir` | `models` (`VarDecl`/`TaskInfo`/`PouInfo`/`ProjectSummary`), `graphs` (deterministic `node_id`/`wire_id`/`tag` simulator seams), `serialize` (JSON v0.1) |
| `open_co3.iec_decl` | Shared IEC 61131-3 declaration parsing |
| `open_co3.detect` | Magic-sniffing format & language detection |
| `open_co3.safe_io` | Shared archive/XML security guards (zip bombs, traversal, XXE) |
| `open_co3.v3` | `guids`, `wire` (`0x28092002`), `nwl`, `ld2` (`LadderDataModel`), `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback`, `recover` |
| `open_co3.v23` | `pro_header`, `pro_fbd`, `pro_parser`, `exp_parser` |
| `open_co3.xml` | `helpers`, `plcopen`, `native_export`, `export_bodies`, `symbol_config` |
| `open_co3.fbs` | File-Based Storage `.fbsproj` / `.fbslib` trees and bundles |
| `open_co3.render` | ISA-101.01 SVG renderers with `data-sim-*` seams (`svg_common`, `svg_nwl`, `svg_fbd`, `svg_cfc`, `svg_sfc`, `svg_device_tree`) |
| `open_co3.xref` | Cross-reference engine (read/write/call, unused flags) |
| `open_co3.cli` | `main`, `formatters` |
| `web/` | Zero-bundler ES-module viewer (Pyodide bridge, tree, canvas, panels) |

### Hard Rules

- Every file under `src/open_co3/` and `tools/codesys_export/` stays **<= 400 LOC**.
- `web/index.html` stays **<= 200 LOC with zero inline script/style**.
- Every `.js`/`.css` under `web/` stays **<= 400 LOC**.
- Strict one-way import DAG (`render` depends only on `ir`).
- All IDs produced by `ir.graphs` are deterministic across runs.
- Pure-stdlib Python **>= 3.11** with zero runtime dependencies.

## JSON Schema (v0.1)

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

The schema is versioned; `open_co3.ir.serialize.PAYLOAD_SCHEMA_V01` documents
every key. DUTs serialize as `{name, declaration}` objects. With `--xref`, the
payload additionally embeds the cross-reference index under `xref`.

## Web Viewer (Zero-Bundler)

`web/` is a pure ES-module viewer — no bundler and no build step for the UI
itself. Four demos are pre-baked for instant load (`<100 ms`, zero Pyodide
boot):

- `packaging_line.export` (default; LD/FBD/CFC/SFC/ST)
- `motor_starter_ld.export` (LD/FBD/IL)
- `conveyor_demo.xml` (PLCopen XML)
- `pump_station.exp` (V2.3 EXP, including multi-object `.exp` support)

Pyodide loads lazily via stdlib `zipimport` only when you drop local files
(`.project`, `.export`, `.xml`, `.pro`, `.lib`, `.exp`, `.zip`,
`.compiled-library`, `.opt`, `.fbsws`) entirely in your browser. The
ISA-101.01 4-bar shell mirrors `open-smc2` with 7 project tabs (`POUs`,
`Globals`, `Data Types`, `Cross-Reference`, `Hardware`, `Tasks`, `Warnings`),
a flush Block Explorer with auto-dispatch body rendering, and
`LAD | FBD | CFC | ST` view toggles.

The canvas toolbar provides `Fit | 100%`, `Copy PNG`, `Save PNG`, and
`Download SVG`; LD/FBD cards include `P`/`N` edge contacts. Also included:
an SFC card with `Steps & Transitions` tables, an ST syntax-highlighted source
card (`Copy` / `Download .st`), Light/Dark CSS-variable SVGs, and the Day-1
simulator seam stub `applySimOverlay(svgEl, stateMap)` for the planned CD4
simulator.

`scripts/build_pages.py` builds the wheel + `manifest.json` +
`demos/*.prebuilt.json` + `web/` into `dist_pages/`, stamps local CSS/JS links
and ES-module imports with a deterministic wheel-aware `?v=<asset_hash>`
cache-buster (recorded in `manifest.json`), and `.github/workflows/pages.yml`
publishes it.

## Development

```bash
pip install -e . --no-build-isolation --quiet
ruff check .
pytest -q
python3 scripts/test_samples.py Samples/ | tail -n 20
```

Directory targets recurse into subdirectories and stop at `.fbsproj` / `.fbslib`
roots (FBS projects are inspected as one unit). Unit tests use synthetic
English-only fixtures only; the git-ignored `Samples/` corpus drives the
parallel integration runner (`ProcessPoolExecutor`).

Roadmap: [`docs/TODO.md`](TODO.md) (CD1–CD4). Agent conventions:
[`AGENTS.md`](../AGENTS.md).
