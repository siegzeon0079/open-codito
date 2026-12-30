# TODO — open-codito roadmap

Status legend: [x] done · [~] in progress · [ ] not started

## CD1 — Core scaffold (this milestone)

- [x] CD1.1 `open_co3.ir`: unified data model, graph builder (deterministic
      `node_id`/`wire_id`/`tag`), JSON schema v0.1 serializer.
- [x] CD1.2 `open_co3.iec_decl` + `open_co3.detect`: IEC declaration parser
      and format/language detection.
- [x] CD1.3 `open_co3.v3`: `guids`, `wire` (0x28092002 container), `nwl`,
      `cfc`, `sfc`, `zip_project`, `compiled_lib`, `fallback` (`.package`
      ZIPs and UTF-16 `.opt` classified with warnings).
- [x] CD1.4 `open_co3.v23`: `pro_header`, `pro_fbd`, `pro_parser`,
      `exp_parser`.
- [x] CD1.5 `open_co3.xml`: `helpers`, `plcopen`, `native_export`.
- [x] CD1.6 `open_co3.cli`: `main` (`--version`, `--nwl`, `--json`, `-o`)
      + `formatters`.
- [x] CI (ruff + pytest + wheel), architecture tests (<= 400 LOC, one-way
      import DAG), parallel sample runner, docs.

## CD2 — Deep parsers & cross-referencing (this milestone)

- [x] CD2.0 Recursive sample runner: `scripts/test_samples.py` discovers
      all 133 files across the sorted `Samples/` subfolders via `rglob`,
      printing root-relative paths, still with `ProcessPoolExecutor`.
- [x] CD2.1 `open_co3.fbs`: CODESYS File-Based Storage projects
      (`.fbsproj` / `.fbslib` folder trees, zipped trees and `.fbslibpack`)
      — ST object files, GVL/DUT files, OOP members, devices, task
      config, `ProjectInfo.json`; wired through `detect` and `inspect`
      (`.fbsws` workspaces classified with warnings).
- [x] CD2.2 `open_co3.v3.recover` + `--recover-strings`: SP13-downgrade
      string-table fragment recovery as clearly labelled advisory notes
      (never fabricates or overwrites parsed code).
- [x] CD2.3 `open_co3.xml.export_bodies`: native `.export` NWL (LD/FBD),
      CFC and SFC implementations decode into the same deterministic
      graph dicts as `.project` parsing; 3-way parity verified by
      `scripts/verify_graph_parity.py` (also fixed SP13 binary operands
      carrying no `Boolean` marker, restoring LD contact parity).
- [x] CD2.4 `open_co3.xref` + `--xref`: cross-reference engine indexing
      GVLs, POU declarations, ST bodies, NWL/CFC/SFC operands and task
      calls; read/write/call classification, unused-declaration flags,
      human and `--json` output.
- [x] CD2.5 `open_co3.v23.pro_fbd`: multi-network V2.3 `0x11` FBD body
      decoding (bounded signature scan, deterministic `wire_id` seams),
      verified against the real Wago `DMX` bodies; targeted unit tests
      for CD2.1–CD2.5 on synthetic English-only fixtures.

## CD3 — Deeper language support

- [ ] CD3.1 Full IL (instruction list) operand semantics in `v3.nwl`.
- [ ] CD3.2 SFC step/action/transition body extraction.
- [ ] CD3.3 V2.3 `.exp` full round-trip (declaration + body split).
- [ ] CD3.4 Symbol configuration XSD-aware validation.
- [ ] CD3.5 Sequential-function-chart native XML export parity.

## CD4 — Tooling & ecosystem

- [ ] CD4.1 `open-co3 diff` subcommand (two projects, deterministic IDs).
- [ ] CD4.2 Library dependency graph report (`.compiled-library` refs).
- [ ] CD4.3 JSON schema published as a standalone artifact + JSON Schema
      draft-07 document.
- [ ] CD4.4 Optional rich console output plugin (still zero required deps).
- [ ] CD4.5 Packaging: signed wheels, release automation on tags.

## Backlog — robustness ideas (from the original CD2 sketch)

- [ ] Property-based round-trip tests for `ir.serialize` (JSON v0.1).
- [ ] Fuzz corpus for `v3.wire` and `v23.pro_header` (truncated,
      malformed, adversarial inputs).
- [ ] Cross-format golden snapshots for every `Samples/` file
      (hash-stable across runs).
- [ ] CI matrix on Windows (path & encoding edge cases).
- [ ] `--nwl` deep-dive output for CFC/SFC networks.
