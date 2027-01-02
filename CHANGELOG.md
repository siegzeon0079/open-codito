# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.6.0] - 2027-01-01

### Added — CD3.32 CI & Snapshot Lock and CD3.33 Deep Language Parity

- **Windows CI Matrix & Deterministic Golden Snapshots (`2ddd779`):** Expanded
  `.github/workflows/ci.yml` to `ubuntu-latest` + `windows-latest` across Python
  3.11–3.13, added explicit UTF-8 test reads, and locked 24 CRLF-normalized
  SHA-256 golden demo snapshots across all 4 built-in demos in
  `tests/test_golden_snapshots.py`.
- **CLI `--nwl` CFC & SFC Deep-Dive (`2ddd779`, `177724d`):** Extended
  `cli/formatters.py` with `print_cfc_details()` and `print_sfc_details()`
  (respecting `--nwl-pou`) showing CFC block/wire topology, SFC steps/actions,
  transitions, jumps, and linked `ActionBody`/`TransBody` summaries.
- **SFC Step/Action/Transition Body Linking & `.export` Branch-Tree Parity (`3318835`, `177724d`):**
  Added Layer-0 `ir/sfc_link.py` (`link_sfc_bodies()`) wired across V3 ZIP
  `.project`, native `.export`, PLCopen `.xml`, and FBS folder parsers (including
  sibling `parent_pou` lookup for nested SFC actions like `Main.MotionControl`
  and `.xml.v3^` parent resolution), extracted PLCopen `<transitions>` in
  `xml/plcopen_members.py`, inlined linked ST action/transition bodies in
  `render/sfc_st.py`, and verified alternative + parallel `SFC_TYPE_BRANCH`
  parity on native `.export` files.
- **Full IEC 61131-3:2013 IL Operand Semantics (`3c0d1ba`, `177724d`):** Added
  `v3/il_ops.py` covering full Table 52 operators, `N`/`C`/`CN`/`(` modifiers,
  multi-line `CAL` parameter lists, deferred parenthesis groups, typed/float
  literal masking, and `nwl["il_ops"]` extraction for `DefaultViewMode == "Il"`
  POUs; unified `xref._scan_il()` onto `parse_il_instructions()` and aligned
  `render/il_format.py` and `render/fbd_tree_st.py` for `EN`, `BranchVar`
  fan-out substitution, `JMP` coils (`JMPC`), and network labels.
- **V2.3 `.exp` Declaration/Body Round-Trip (`3c0d1ba`):** Added `dump_v23_exp()`
  and `format_v23_exp_bytes()` in `v23/exp_parser.py` (with `VAR_GLOBAL`
  qualifier sub-block merging, `END_VAR` fallback splitting, and initializer
  capture in `iec_decl.extract_exp_vars()`).

### Changed

- **Root Documentation Tidy (`619cabe`):** Moved `CODESYS_LADDER_FBD_SPEC.md`
  into `docs/CODESYS_LADDER_FBD_SPEC.md`, removed the legacy root
  `CODESYS_ST_AGENT_GUIDE.md` redirect stub, and synced all cross-references.

## [0.5.2] - 2027-01-01

### Fixed — CODESYS IDE Side-by-Side Visual & Parser Parity

- **PLCopen `<CFC>` `VAR_IN_OUT` pins (`d4284f0`):** Preserved `<inOutVariables>`,
  `<inOutVariable>`, and `<outputVariables>` in `xml/plcopen.py` `decode_cfc()`,
  recovering `18/18` SoftMotion/Robotics `VAR_IN_OUT` CFC blocks.
- **CFC Grid Alignment, Wire Channels & Pin Modifiers (`43f49ae`):** Aligned V3
  CFC grid rows 1-to-1 with CODESYS IDE (`ROW_H=24`, `VAR_H=20`, `+1*ROW_H` block
  header offset), added `_resolve_var_overlaps()` and bus-ordered staggered
  vertical wire channels (`_assign_wire_channels()`), extracted pin negation flags
  in `v3/cfc.py` and `xml/plcopen.py` (rendering `.pin-negation` bubbles and `NOT`
  in `cfc_to_st()`), and added `↔` indicators for PLCopen `VAR_IN_OUT` pins.
- **LAD Graphical Parallel OR Branches (`67e4305`):** Added
  `_group_parallel_contacts()` in `render/svg_nwl_helpers.py` and graphical
  stacked parallel contact rendering (`BRANCH_ROW_H=44`, rail/split-bus drop +
  vertical merge bar) in `render/svg_nwl.py`, keeping stacked `parallel:` text
  annotations only for complex unmatched expression branches.
- **CFC Anonymous Operator Pins & T-Junction Dots (`fc48f76`):** Resolved
  synthetic `IN1`/`IN2`/`OUT1` pin targets on anonymous operator boxes
  (`AND`/`OR`/`ADD`/etc.), kept operator blocks at `y_off=0` (no instance-name
  row) so pin 0 aligns straight with inputs/outputs, and placed `.wire-junction`
  dots on the exact branch split `mx` rather than a fixed `x1 + STUB` offset.
- **CFC Variable-Block Overlap & Wire Crossing Clarity (`3dba2f3`, `08a2e94`, `6242baa`):**
  Added `_resolve_block_var_overlaps()` to shift colliding pin-attached
  `inVariables`/`outVariables` out from behind blocks (`VAR_BLOCK_GAP = 36.0`)
  while leaving non-overlapping variables below blocks untouched; extracted
  `render/svg_cfc_layout.py` with corridor back-routing, staggered dual tracks,
  obstacle-aware forward `mx` (clearing obstacles strictly between `y1` and
  `y2`), and ANSI/ISA-5.1 subtle vertical-line crossing gaps
  (`.wire-crossing-gap` / `.wire-crossing-over`).
- **FBD Primary Output Chaining & Negation Bubbles (`f89ee63`):** Preserved
  named primary/unconnected outputs (`OutputParam.Names`, `OutputFlags`) in
  `v3/nwl_tree.py` and rendered tangent output-pin negation bubbles (`r="3.5"`)
  with flush operator chaining in `render/svg_fbd_layout.py`.
- **SFC Graphical Branch Trees, Table 42 Actions & Dual IEC/CODESYS Toggle (`464dca3`, `6e91ec7`, `9047e48`, `6be89eb`):**
  Decoded recursive V3 SFC alternative/parallel branch trees (`23bdaa98`),
  rendered IEC 61131-3 Table 42 flush-stacked (`0px` gap) `[Qualifier | Action]`
  blocks with dead-center links and sibling jump-arm vertical clearance,
  extracted `render/svg_sfc_tree.py`, and wired the `SFC (IEC)` (`P1`/`P0` +
  directed loop-back arrows) | `SFC (CODESYS)` (`E`/`X` + `▷ TARGET`) | `ST`
  segmented toggle across the Web UI and `scripts/build_pages.py`.
- **PLCopen XML SFC Branch Trees, Drop-Down IEC Jump Routing & Full Labels (`4435ffb`, `03588dc`):**
  Added `xml/plcopen_sfc.py` to reconstruct nested PLCopen `<SFC>` branch trees
  with `(effective_x, effective_xml_order)` left-to-right arm ordering for
  `x="0"` CODESYS exports; extracted `render/svg_sfc_jumps.py` with drop-down
  escape below enclosing convergence bars and placed return lines (0 vertical
  spine crossings, 0 loop-line crossings); and lifted SFC transition condition
  clipping to 96 characters (`TRANS_LABEL_LIMIT = 96`).
- **LD Conditional Jumps, Parallel Outputs, Post-Box Contacts & Labels (`045e0a4`):**
  Decoded V3 LD conditional jumps (`Boolean is False` + `Flags & 0x04` -> `"JMP"`,
  preserving Reset coils `(R)` when `Boolean is True`) in `v3/nwl.py` and
  `v3/nwl_tree.py`, lowered `JMP` to `IF ... THEN JMP <label>; END_IF;` in ST and
  `[JMP]` in FBD, rendered `.ld-jump` (`▶ Label`) without right-rail wiring,
  stacked parallel LD outputs, interleaved post-box contacts in topological
  `order`, preserved `OutputParam.Names` as `output_pins`, rendered network
  labels (`.ld-label`), and widened `TAG_CLIP = 34`.
- **LD2/NWL Fan-Out Parallel Arms, `EXECUTE` `EN`/`ENO` & Uniform Right Rails (`324ad2e`):**
  Added `_extract_fanout_plan()` and `_render_fanout_body()` (`FANOUT_ROW_H = 48`)
  in `render/svg_nwl_helpers.py` to render shared-trunk fan-out trees with
  per-arm contacts for both LD2 flat shared-prefix multi-assigns and classic NWL
  `BranchVar` branches; ensured `EXECUTE` boxes always render `EN`/`ENO` with
  tab-expanded, padded ST snippets; and aligned right power rails across all
  networks in `render_nwl_svg()`.
- **LD2 Non-`EN` Pin Sub-Rung Isolation & Declared `output_pins` (`e9b1dd2`):**
  Restricted `v3/ld2.py` main-rail `detail["contacts"]` recording to `EN` (or
  pin 0 when `en=False`) so nested `Sequence` contacts on non-`EN` pins (e.g.
  `TON.IN`) never duplicate onto the `EN` rail, and preserved declared LD2
  `output_pins` (`Q`, `ET`, function return pins) alongside `ENO` in `_box_pins()`.
- **Generalized LD Fan-Out, Box Order & OR-of-Boxes Stacking (`d7cf3d2`, `991eedb`):**
  Extracted `render/svg_nwl_fanout.py` (`extract_fanout_plan()`,
  `render_fanout_body()`, `ARM_GAP = 14`, `OR_GAP = 12`, `FANOUT_ROW_H = 48`)
  to render shared box/contact trunks, parallel box/contact/coil arms, IEC
  `>=1` OR sub-branches, rail-split box-to-coil multi-assigns, nested 2-root
  NWL fan-outs, and single-root `assign`/`box` networks containing an OR of
  boxes; fixed `_split_ordered_elements()` in `render/svg_nwl.py` to always
  sort `boxes` by topological `order` even when `contacts` is empty. Verified
  1-to-1 across all 283 networks of `3_APPN0061_RevA1_Ethernet IP` LD (`0`
  `parallel:` footnotes, `0` box overlaps).
- **PLCopen `<LD>` Output Pins, Pin-Only Contacts & Network Labels (`df9c338`):**
  Populated `output_pins` (all non-`ENO` `<outputVariables>` `formalParameter`
  names) in `xml/plcopen_ld_fbd.py` `eval_block()`, excluded direct rail
  `<contact>` elements consumed only by non-`EN` input pins on non-gate blocks
  from top-level `contacts`, and captured `<label localId="..." label="..."/>`
  into `network_details[i]["label"]` — achieving 10/10 exact `.xml` vs.
  `.project`/`.export` parity on `1_EtherCAT_Sample_single_axis.zip`.
- **CFC Compact Anonymous Operator Width (`a497a58`):** Narrowed `block_w()` in
  `render/svg_cfc_layout.py` to `68.0px` when all pin names are blank (vs.
  `116.0px` for named-pin blocks), eliminating all 3 CFC box overlaps across
  `EtherCAT_Cycle_Time_Monitoring.zip` (`ACT_Power_Grp`, `ACT_Reset_Grp`) and
  `OpenWeather Client SL Example.zip` (`CFC_PRG`).
- **V3 NWL Reset Coil `Flags=3` Decoding (`dde8c6e`):** Updated `coil_kind()`
  (`v3/nwl.py`) and `_coil_op()` (`v3/nwl_tree.py`) so `(flags & 0x03) == 0x03`
  decodes as Reset `(R)` with `negated=False` instead of Set+Negated, fixing
  all Reset coils across `EtherCAT_Cycle_Time_Monitoring.zip :: Main_prg`
  (`N6`–`N17`).
- **Nested `BranchVar` Grouping & Drop-Down Mid-Rung LD Coils (`df20a02`, `efbb668`):**
  Replaced single-pass `BranchVar` grouping in `v3/nwl_tree.py` `build_fbd_tree()`
  with iterative innermost-first grouping (preserving bound `var_id`s inside
  enclosing `branch` nodes) and rendered non-terminal mid-rung LD coils in
  `render/svg_nwl_fanout.py` as drop-down parallel taps (`cy = ry + 34px`,
  `52px` below-arm clearance) before downstream boxes — dropping `Main_prg`
  `parallel:` footnotes from `22 -> 0` with `0` overlaps across all 52 audited
  NWL POUs.
- **V3 CFC `VAR_IN_OUT` Pin GUID & Multiline Comments (`13a02f7`):** Added
  `CFC_TYPE_INOUT_PIN` (`1570565e-4cd5-490e-9211-f9985790d5db`) in
  `v3/guids.py` and populated `inout_inputs` in `v3/cfc.py` so V3 binary CFC
  blocks render `↔` indicators (9 pins in `OpenWeather Client SL Example.zip`,
  13 in `EtherCAT_Cycle_Time_Monitoring.zip`); split multiline CFC comments on
  `\r\n`/`\n` (`limit=120`) in `render/svg_cfc.py` with automatic sheet
  width/height expansion.

## [0.5.1] - 2026-12-31

### Fixed — Official Corpus Audit Gaps (`Part A` & `Part B`)

- **Part A — V3 Graphical, OOP & Device Coverage (`88aa1be`):**
  - Decoded V3 SFC step action (`700a583f`) and entry action (`a6b08bd8`)
    attributes on `SFC_TYPE_STEP` nodes alongside `f1db7f6f` child nodes.
  - Added standalone V3 `Transition` child POUs (`a10c6218-cb94-436f-91c6-e1652575253d`)
    to `V3_OOP_KIND_MAP` and `zip_members.py`.
  - Decoded 5 additional CFC element GUIDs in `v3/cfc.py` (with pin
    resolution and native `.export` parity).
  - Added NVL GVL GUID (`722bc402-...`) to `V3_GVL_TYPE_GUIDS`, populated
    V3 `meta["devices"]` (and updated `svg_device_tree.py`), and surfaced
    task `Core` metadata.
  - Silenced false-positive SP13-downgrade recovery warnings on blank-by-definition
    `InterfaceProperty` accessors (`28747452-...`).
- **Part B — Wire Deserialization, PLCopen XML, ST/Decl & FBD Contract (`089c5f0`):**
  - Fixed `0x28092002` wire type `0x0c` in `v3/wire.py` from 4-byte `<f`
    to 2-byte `<H`, eliminating all 5 V3 deserialization failures
    (`OPC UA PubSub SL Example` CFC POUs + `AWS IoT Core` `Library Manager`).
  - Extracted project-level PLCopen `<addData>` GVLs and DUTs via
    `xml/plcopen_project.py`.
  - Hardened ST lexer/parser (`st/lexer.py`, `st/parser.py`, `st/cfg.py`,
    `st/to_fbd_tree.py`) for compiler pragmas (`{attribute}`, `{IF ...}`,
    `{region}`, etc.), `REPEAT ... UNTIL`, `REF=`, postfix `^`, and
    leading-dot `.Ident` member access.
  - Hardened `iec_decl.py` for `AT %...` I/O addresses, `CONSTANT`/`RETAIN`/
    `PERSISTENT` qualifiers, `VAR_STAT`, and multi-line comments.
  - Unified `render_fbd_svg` / `render_fbd_flow_svg` to accept both
    `dict` and `PouInfo` inputs.

## [0.5.0] - 2026-12-31

### Added — OOP Child POUs, PLCopen LD/FBD, First-Class IL & LD2/SFC Parity (`CD3.27`–`CD3.30`)

- **OOP & Action Child POUs (`CD3.27`):** Full `Interface`, `Method`,
  `Property`, `Get`/`Set`, `InterfaceMethod`, `InterfaceProperty`, and
  `Action` (ST/NWL/LD2/CFC) child POU decoding across V3 `.project`/
  `.library`, V3 `.export`, PLCopen XML (`xml/plcopen_members.py`), and
  FBS (`fbs/folder.py`); `THIS^.`/`SUPER^.` `xref.py` resolution; and
  nested Block Explorer tree with kind badges and declaration-only guard.
- **PLCopen TC6 `<LD>` & `<FBD>` Graphical Bodies (`CD3.28`):** Added
  `src/open_co3/xml/plcopen_ld_fbd.py` (with `plcopen_ld_fbd_helpers.py`)
  emitting full `nwl` + `fbd_tree` IR across `LAD | FBD | 2D Flow | ST`
  (verified across 27 real bodies).
- **First-Class Instruction List (`IL`) Support (`CD3.29`):** Added
  `nwl_to_il()` (`render/il_format.py`), `fbd_tree`-backed `nwl_to_st()`
  (`render/fbd_tree_st.py`), IL-aware `xref.py`, native `IL` view
  (`IL | LAD | FBD | 2D Flow | ST`) with IL opcode highlighting,
  `Download .il`, and `il/<name>.il` export parity.
- **SP22 `LD2`, `sfc_to_st()` & FBS `.xml.v3` Fallback (`CD3.30`):** Added
  SP22 `LD2` pin wiring + `fbd_tree` (`2D Flow` parity across 9 real
  `LD2` POUs), `sfc_to_st()` (`render/sfc_st.py`, `SFC | ST` toggle +
  `All ST`/`export.zip` parity), and FBS `*.xml.v3` graphical fallback
  (`fbs/xml_v3.py`).

### Changed & Fixed

- **Compact View Sibling Parity & Mobile `430px` Layout:** Aligned
  Compact View 1-to-1 with sibling repos (`220px` sticky left sidebar +
  `1fr` viewer in `web/styles/compact.css`) and fixed `430px` mobile
  stacking (`docOverflow: 0`).
- **IL `2D Flow` Footer & V3 Binary Wire Decoding:** Filtered IEC 61131-3
  IL opcodes from `2D Flow` `Reads:`/`Writes:` summaries (`ir/fbd_flow.py`),
  and fixed V3 binary `v3/wire.py` IEEE-754 double (`0x06`) / float
  (`0x07`) and null schema-0 sentinel decoding (166/168 real samples PASS,
  0 FAIL across SoftMotion/CNC/Robotics/VisuDemo corpus).

## [0.4.0] - 2026-12-31

### Added — LOGO!Soft-style `2D Flow` view (`CD3.24`)

- Added pure-data FBD signal-flow graph builder
  (`src/open_co3/ir/fbd_flow.py`), deterministic 3-band layout
  (`src/open_co3/render/svg_fbd_canvas_layout.py`), and strict-XML SVG
  renderer (`src/open_co3/render/svg_fbd_canvas.py`) with spaced card
  ports, direct gutter routing, FB output dot-member wiring, bit-slice
  linking, boolean self-latch annotations, iterative pass-through alias
  collapse, `EXECUTE (ST)` boundary badges, and flag pill provenance.
- Wired the NWL 3-way view toggle (`FBD | 2D Flow | LAD`), `data-net`
  signal hover highlighting, pan/zoom canvas, and active-view SVG/PNG
  export parity in the web viewer.

### Added — ST parser, `Control Flow` & `2D Flow` views (`CD3.25`)

- Added pure-stdlib ST lexer/parser (`src/open_co3/st/parser.py`), ST
  AST-to-FBD-tree lowering (`src/open_co3/st/to_fbd_tree.py`), control-
  flow / `CASE` state-machine builder (`src/open_co3/st/cfg.py`), and
  `.st-cfg-svg` renderer (`src/open_co3/render/svg_st_cfg.py`).
- Wired the ST POU 3-way view toggle (`ST | Control Flow | 2D Flow`;
  ES: `ST | Flujo de Control | Flujo 2D`) via `web/js/ui_st_views.js`,
  Pyodide bridge `"cfg"`/`"flow"` modes, active-view `current.svg` /
  `current.png` export parity, and built-in demo prebaking in
  `scripts/build_pages.py`.
- Updated `build_st_cfg()` and `render_fbd_flow_svg()` to accept
  `PouInfo` instances in addition to dicts, and improved state-machine
  guard spacing and back-edge lane routing in `svg_st_cfg.py`.

### Fixed — `xref`, Dark/Light SVG theme & CFG/FBD polish (`CD3.26`)

- **Cross-reference completeness (`src/open_co3/xref.py`):** Scanned NWL
  `EXECUTE` ST snippets via `_scan_st()` and tokenized CFC/SFC compound
  expressions while ignoring IEC literals.
- **Dark/Light ISA-101 SVG theme parity:** Updated `svg_st_cfg.py`,
  `svg_fbd_canvas.py`, and `web/styles/tokens.css` so dark mode renders
  `#2D3540` SVG surfaces with WCAG AA accent contrast while preserving
  light mode and `resolveCssVars()` PNG/SVG export.
- **Viewer & diagram polish:** Clamped `Fit` auto-zoom `<= 1.0`, guarded
  `IL` POUs from empty views, applied IEC 61131-3 operator precedence in
  `_fmt_expr` (dropping redundant parentheses), widened `WIRE_GAP` to
  42px in `svg_fbd_layout.py` for inter-box literal clearance, and
  wrapped `.pane-header` / `.pane-actions` toolbars cleanly on narrower
  viewports.

## [0.3.8] - 2026-12-31

### Added & Fixed — FBD expression-tree rendering, export bundle parity & strict SVG XML

- **Export dropdown parity (`web/js/export_bundle.js`):** Added
  `dossier.html`, `current.png`, `all_svgs.zip`, `all_pngs.zip`, and
  `export.zip` with a pure-JS store-mode ZIP writer and CSP-safe 2x PNG
  rasterizer (`16000px` / `160M` px safety clamp).
- **FBD expression-tree IR & layout (`src/open_co3/v3/nwl_tree.py`,
  `src/open_co3/render/svg_fbd_layout.py`):** Added recursive FBD
  expression-tree decoding and SVG rendering with nested
  `&`/`>=1`/`=1` gates, tangent negation bubbles, end-to-end wired
  `EN`/`ENO` box chains, vertical fan-out buses, wire-to-label
  assignments, `[ S ]`/`[ R ]` boxes, full multi-line `EXECUTE` ST
  snippets, and view-aware full-POU SVG/PNG export.
- **Strict SVG XML validation:** Removed duplicate `font-family`
  attribute on `EXECUTE` snippet `<text>` elements and added
  `ET.fromstring()` strict-XML assertions across FBD/SVG tests.
- **Documentation:** Updated CODESYS V3.5 SP22 programming guides
  (`docs/CODESYS_ST_AGENT_GUIDE.md`, `docs/CODESYS_GRAPHICAL_SPEC.md`,
  `CODESYS_LADDER_FBD_SPEC.md`) and bumped the package and CLI version
  to `0.3.8`.

## [0.3.7] - 2026-12-31

### Added & Fixed — SP22 parser support, CFC pages, POU actions & export helper

- **CODESYS SP22 LD2 (`LadderDataModel`):** Added `open_co3.v3.ld2` to
  decode SP22 ladder data models and surface their networks.
- **Declarations & GVLs:** Added support for `PersistentVars` and
  `TaskLocalGVL` plus multi-variable and single-line `VAR_*`
  declarations in `iec_decl.py`.
- **SP22 `.export` & resource cap:** Added `TextBlobForSerialisation`
  handling in native `.export` bodies and raised the bounded export
  read cap to 96 MiB in `safe_io.py`.
- **CFC Pages & POU Actions:** Added `CFC_Page` detection/parsing and
  POU Action extraction across V3 ZIP projects and native `.export`
  files.
- **Optional export tool (`tools/codesys_export/`):** Added documented
  Windows-only IronPython batch exporter scripts (`run_codesys_export.bat`,
  `export_codesys_batch.py`, `plcopen_export.py`) and ignored `*.opt`.
- **Docs & release:** Slimmed `README.md` / `README.es.md` with details
  moved to `docs/architecture.md`, added `tools/README.md`, and bumped
  the package and CLI version to `0.3.7`.

## [0.3.6] - 2026-12-30

### Changed — CD3.21–CD3.22 and release preparation

- **CODESYS agent guides (`CD3.21`):** Added the Layer 3 ST/IL and
  graphical authoring guides, updated the related documentation links,
  and recorded roadmap progress.
- **Web viewer input and cleanup (`CD3.22`):** Added `.opt` and `.fbsws`
  to the file picker, guarded asynchronous demo loading against stale
  requests, and clean up per-inspection MEMFS directories even on errors.
- **Release documentation and version:** Documented `.fbsws` workspace
  JSON classification in both READMEs and synchronized the package
  metadata and CLI version to `0.3.6`.

## [0.3.5] — 2026-12-30

### Fixed — CD3.18–CD3.20: rendering parity, input hardening & release docs

- **FBD/LAD clearance (`CD3.18`):** Fixed FBD wire-through-text,
  false box chaining and LAD label clearance.
- **ISA-101.01 / IEC 61131-3 parity (`CD3.19`):** Kept LAD boxes sharp
  (`rx=0`), added `P`/`N` edge contacts, and supplied default `Q`/`QU`/`Q1`
  pins where output pins are absent.
- **Security and documentation sync (`CD3.20`):** Blocked FBS symlink
  escapes and oversized files, closed UTF-16 XML DTD/entity guard and
  `SafeZipFile.open()` policy bypasses, made Pages device-tree rendering
  failures visible, synchronized project docs and bilingual demo details,
  and prepared the `0.3.5` release.

## [0.3.4] — 2026-12-30

### Changed — CD3.16–CD3.17c: CFC diagram card, loading hardening & multi-language demos

- **CFC Diagram Card Toolbar & Exports (`CD3.16`):** Replaced
  `- | + | Reset` with `Fit | 100%`, `Copy PNG`, `Save PNG`, and
  `Download SVG` (`ui_canvas.js`, `ui_rungs.js`), switched the canvas
  to a solid card surface (`svg.css`), added `.wire-junction`
  T-junction dots on fanout wires and `cfc_to_st(pou)` lowering
  (`svg_cfc.py`), and added the `CFC | ST` view toggle in
  `#pou-view-seg`.
- **Loading Pipeline Hardening (`CD3.17a`):** Added loading race
  guards, full file-picker `accept` coverage, Pyodide `/work` cleanup,
  0-POU state reset with automatic Warnings navigation, and
  `current.svg` export support from Rung/SFC cards.
- **Multi-Language PLC Demos & CFC Demo Coordinates (`CD3.17b`–`CD3.17c`):**
  Added 4 pre-baked demos (`conveyor_demo.xml`, `motor_starter_ld.export`,
  `packaging_line.export`, `pump_station.exp`) covering LD, FBD, CFC,
  SFC, ST, IL, GVLs, DUTs, Tasks, and Hardware alongside multi-object
  `.exp` parsing; normalized CFC demo coordinates in
  `packaging_line.export` (`FlowSignalChain`, grid-unit) and
  `conveyor_demo.xml` (`CFC_Sorter`, pixel-unit) with automated overlap
  and reverse-detour wire checks in `tests/test_demos.py`.

## [0.3.3] — 2026-12-30

### Changed — CD3.14–CD3.15b: CFC grid parity, true FBD renderer & LAD/FBD/ST toggles

- **CFC Grid Layout Parity (`svg_cfc.py`):** Origin-normalized `22×22`
  grid scaling (with pixel-unit fallback capped at `3600×2600`), sharp
  `rx="0"` opaque IEC 61131-3 boxes with shaded headers and dynamic
  widths, orthogonal wire layering behind blocks with `12px` pin stubs,
  and bottom feedback-loop routing.
- **True IEC 61131-3 FBD Renderer & NWL-to-ST Lowering (`svg_fbd.py`,
  `svg_nwl.py`):** Dedicated FBD renderer (no power rails or curved
  coils, direct single-contact wiring, sharp `&` gates, tangent
  `<circle>` inversion bubbles, rectangular assignment boxes `=`, `S`,
  `R`, `/=`, `P`, `N`) plus `nwl_to_st(pou)` lowering and
  `view_mode="auto"|"lad"|"fbd"`.
- **Web Viewer Language Toggles & GVL Parity (`web/`,
  `scripts/build_pages.py`):** Bar 4 bulk toggle (`Default | All LAD |
  All FBD | All ST`), per-POU `#pane-header` toggle (`LAD | FBD | ST`)
  on NWL POUs, multi-view pre-baking in `*.prebuilt.json`, and
  consistent GVL counts between Bar 3 and Bar 4 (listing empty GVLs in
  the Globals table).

## [0.3.2] — 2026-12-30

### Changed — CD3.7–CD3.13b: `open-smc2` visual parity, instant demos & schematic upgrades

- **Elder-sibling 4-bar ISA-101.01 Web UI (`open-smc2` / `open-zap`):**
  Restructured Bar 4 into 7 project-level tabs (`POUs`, `Globals`,
  `Data Types`, `Cross-Reference`, `Hardware`, `Tasks`, `Warnings`)
  with a balanced 3-column dossier header, live filter bar, and
  pure-POU flush Block Explorer that auto-dispatches each POU to its
  native renderer (`NWL`, `SFC`, `CFC`, or `ST`).
- **ISA-101 typography, color & padding parity:** Updated
  `web/styles/tokens.css` and `web/styles/layout.css` to match the
  canonical palette and switched embedded SVGs (`svg_common.py`) to
  Dark/Light CSS custom properties (`--svg-*`) with Light hex
  fallbacks for standalone `.svg` exports.
- **Full-width IEC 61131-3 NWL Rung Cards:** Added
  `render_nwl_networks(pou)` (`svg_nwl.py`), dynamic FB box width,
  left-rail and inter-box operand clearance, `Copy PNG` (2× HiDPI
  canvas with resolved CSS variables), and collapsible
  `Local Variables (N)` disclosures.
- **IEC 61131-3 Table 40/42 SFC parity & SFC Card:** Sharp `rx=0`
  steps, `#2563EB` initial step double border, `32×4` transition
  crossbars, split `[Qualifier | Action]` blocks, solid upward
  loop-back jump arrows, and the `open-zap`-style SFC Card with dual
  `Steps & Transitions` tables.
- **ST Code Visualizer:** Added Section 3b Light/Dark syntax
  highlighting (zero `innerHTML`) inside a `.rung-card` with `Copy`
  and `#2563EB` `Download .st` buttons plus collapsible
  `Local Variables (N)`.
- **Instant pre-baked demos & faster lazy Pyodide:** `build_pages.py`
  pre-bakes `dist_pages/demos/*.prebuilt.json` (`<100 ms` load, zero
  Pyodide boot on initial load or demo switch), removes `micropip` in
  favor of stdlib `zipimport`, and hashes the wheel into `asset_hash`
  for automatic cache busting on Python renderer changes.
- **Docs:** Synced `docs/design_guidelines.md` to the canonical
  companion suite specification (plus Section 7 for `open-codito`
  simulator seams and architecture guardrails).

## [0.3.1] — 2026-12-30

### Added — CD3.5: deterministic Pages cache busting

- `scripts/build_pages.py` computes a deterministic 8-char SHA-256
  `asset_hash` over sorted `web/styles/` and `web/js/` assets, stamps
  `?v=<asset_hash>` onto local CSS/JS links in `dist_pages/index.html`
  and relative ES-module imports in `dist_pages/js/*.js`, and records
  `"asset_hash"` in `dist_pages/manifest.json` (source `web/` is never
  modified).
- `tests/test_pages_build.py` verifies cache-busted CSS, `js/app.js`
  and relative ES imports in the built output, plus the manifest wheel
  (valid PEP 427 name) and `asset_hash` fields.
- README Early Development (0.x) notes remain synced in English and
  Spanish.

## [0.3.0] — 2026-12-30

### Added — CD3.3: zero-bundler ES-module Web UI + GitHub Pages

- `web/`: pure ES-module viewer (no bundler, no build step for the UI
  itself) — drag-and-drop upload for `.project`, `.export`, `.xml`,
  `.pro`, `.lib`, `.exp`, `.zip` and `.compiled-library` files, two
  built-in English-only synthetic demos (`demos/conveyor_demo.xml`
  PLCopen XML with an SFC body and `demos/pump_station.exp` V2.3 EXP),
  project-tree sidebar and SVG / ST / Decl / Xref / Warnings inspector
  tabs with a zoom/pan canvas, styled with the ISA-101.01 token palette
  from `docs/design_guidelines.md`; `ui_canvas.js` exports the
  Day-1 simulator seam stub `applySimOverlay(svgEl, stateMap)`.
- `scripts/build_pages.py`: builds the wheel into `dist_pages/wheels/`,
  writes `dist_pages/manifest.json` and copies `web/` on top, producing
  the complete GitHub Pages artifact.
- `.github/workflows/pages.yml`: two-job Pages workflow (ruff + pytest +
  pages build, then `actions/deploy-pages@v4`).
- Architecture tests now also enforce `web/index.html` <= 200 LOC with
  zero inline `<script>`/`<style>` and <= 400 LOC for every `.js` /
  `.css` under `web/`.

### Added — CD3.4: 3-layer agent docs + bilingual README sync

- Layered agent documentation: `docs/codesys_format.md` (file formats),
  `CODESYS_LADDER_FBD_SPEC.md` (graph IR + simulator seams) and
  `CODESYS_ST_AGENT_GUIDE.md` (ST guidance for AI agents).
- `README.md` / `README.es.md`: Early Development status callout, new
  `--svg` / `--xref` / `--recover-strings` usage, live Pages link,
  architecture table extended with `fbs`, `safe_io`, `render`, `xref`
  and `web/`, and the 3-layer docs links (full bilingual parity).

### Fixed — CD3.0 audit (v0.2.0 review)

- CI installs `ruff`, `pytest`, `build` and `setuptools>=68` before
  lint/tests/wheel so fresh GitHub runners pass cleanly.
- `pyproject.toml`: `Homepage` corrected to
  `https://github.com/siegzeon0079/open-codito`; standard root MIT
  `LICENSE` file added.
- `open_co3.xref` (`_scan_st`): ST string literals (`'...'` / `"..."`)
  are stripped before tokenizing, and statements are split once on `:=`
  so `x := x + 1` records both the write (LHS) and the read (RHS) while
  `FOR i := 0 TO 10 DO` records `i` as a write only (regression tests
  in `tests/test_xref.py`).
- CLI `_expand_dir`: recurses into nested subdirectories while keeping
  `.fbsproj` / `.fbslib` roots whole (tests in
  `tests/test_cli_targets.py`).

## [0.2.0] — 2026-12-30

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
