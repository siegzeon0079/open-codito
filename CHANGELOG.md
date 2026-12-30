# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased] — 0.2.0 — 2026-12-30

### Added — CD3 Phase 3A: SVG rendering & security hardening

- `open_co3.render` + `--svg <dir>`: modular ISA-101.01 SVG renderers
  (pure stdlib, deterministic) — ladder/FBD networks, CFC sheets, SFC
  charts and device/fieldbus trees, with Day-1 simulator seams
  (`data-sim-node-id` / `data-sim-wire-id` / `data-sim-tag`) on every
  node, wire and tag so CD4.* can animate energization without
  re-rendering; visual language defined in `docs/design_guidelines.md`.
- `open_co3.safe_io`: shared archive/XML security guards — bounded
  per-member and total decompressed sizes, compression-ratio zip-bomb
  cap, archive nesting-depth cap and path-traversal member-name
  rejection, applied across `v3.zip_project`, `v3.compiled_lib`,
  `v3.fallback`, `fbs` and `inspect`; XML parsing now rejects
  `<!DOCTYPE>`/`<!ENTITY>` and oversized documents with structured
  warnings instead of crashes (billion-laughs / XXE guard).
- Tests: `tests/test_svg_render.py` (valid XML, simulator seams, XSS
  escaping, traversal-safe output names, determinism) and
  `tests/test_security.py` (zip bomb, path traversal, nesting depth,
  XML entity/size rejection); the architecture DAG test now resolves
  relative imports and pins `render` → `ir` only.

### Added — CD2 deep parsers & cross-referencing

- `open_co3.fbs`: CODESYS File-Based Storage support — `.fbsproj` /
  `.fbslib` folder trees (and zipped trees / `.fbslibpack`) parse into
  standard project summaries; `.fbsws` workspaces are classified with
  warnings; directory targets now include FBS roots.
- `open_co3.v3.recover` + `--recover-strings`: opt-in SP13-downgrade
  recovery — blank-TextLine POUs get advisory notes listing identifiers
  and ST fragments that survived in the string table; parsed code is
  never fabricated or overwritten.
- `open_co3.xml.export_bodies`: native `.export` graphical bodies (NWL
  LD/FBD `25e509de-…`, CFC `32d3375e-…`, SFC `74f81948-…`) decode into
  the exact graph dicts of the binary decoders, giving node-for-node
  `.project` ↔ `.export` parity (`scripts/verify_graph_parity.py`).
- `open_co3.xref` + `--xref`: cross-reference engine (read / write /
  call, unused declarations) over GVLs, POU declarations, ST bodies,
  NWL/LD/FBD/CFC/SFC operands and task calls; human-readable report and
  an optional `xref` key in the `--json` payload (schema stays v0.1).
- `open_co3.v23.pro_fbd`: multi-network V2.3 `0x11` FBD/LD decoding with
  bounded signature scanning and deterministic `wire_id` seams, verified
  against the real Wago `DMX` bodies in `Samples/v23/`.
- `scripts/test_samples.py` now discovers all 133 sample files
  recursively across the sorted `Samples/` subfolders.

### Fixed

- SP13/SP14 binary NWL operands carry no `Boolean` marker; BOOL operands
  in contact context are now recognised as LD contacts, restoring
  `.project` ↔ `.export` graph parity.

### Changed

- CLI: new `--recover-strings` and `--xref` flags; version bumped to
  0.2.0.

## [0.1.0] — 2026-12-30

### Added — CD1 core scaffold

- Clean-room modular extraction of the verified `codesys_proto.py`
  reference prototype (107/107 PASS) into the `open_co3` package.
- `open_co3.ir`: unified data model, graph builder with deterministic
  `node_id`/`wire_id`/`tag` simulator seams, JSON schema v0.1 serializer.
- `open_co3.iec_decl` + `open_co3.detect`: IEC 61131-3 declaration parsing
  and format/language detection.
- `open_co3.v3`: CODESYS 3.x ZIP project parsing — GUIDs, wire container,
  NWL (LD/FBD/IL), CFC, SFC, compiled-library stubs, plus fallback handling
  for `.package` ZIPs and UTF-16 `.opt` files (warn-and-classify).
- `open_co3.v23`: CODESYS 2.3 binary formats — `.pro` header, FBD section,
  full `.pro` parser, `.exp` parser.
- `open_co3.xml`: PLCopen XML helpers, parser and native XML export.
- `open_co3.cli`: `open-co3` entry point with `--version`, `--nwl`,
  `--json`, `-o` and formatters.
- Architecture tests: <= 400 LOC per file and one-way import DAG.
- Parallel sample runner `scripts/test_samples.py`
  (`ProcessPoolExecutor`) over the git-ignored `Samples/` corpus.
