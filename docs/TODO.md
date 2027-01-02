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

## CD3 — Phase 3: SVG rendering, hardening, Web UI & agent docs (this milestone)

- [x] CD3.1 Modular ISA-101.01 SVG renderers (`open_co3.render` +
      `--svg <dir>`): `svg_common` style/layout/simulator-seam helpers
      plus ladder/FBD networks (`svg_nwl`), CFC sheets (`svg_cfc`), SFC
      charts (`svg_sfc`) and device/fieldbus trees (`svg_device_tree`);
      design language in `docs/design_guidelines.md`; every node, wire
      and tag element carries deterministic `data-sim-node-id` /
      `data-sim-wire-id` / `data-sim-tag` seams from `ir.graphs` so
      CD4.* can animate energization without re-rendering the SVG.
- [x] CD3.2-sec Archive & XML security hardening: shared `open_co3.safe_io`
      guards (bounded member/total decompressed sizes, compression-ratio
      zip-bomb cap, archive nesting-depth cap, path-traversal member-name
      rejection) across `v3.zip_project`, `v3.compiled_lib`, `v3.fallback`,
      `fbs` and `inspect`; `xml/helpers.reject_unsafe_xml` rejects
      `<!DOCTYPE>`/`<!ENTITY>` (XXE / billion-laughs guard) and oversized
      documents with structured warnings instead of crashes.
- [x] CD3.3 Zero-bundler ES-module Web UI (`web/`) + dynamic Pages build:
      `web/index.html` (<= 200 LOC, zero inline `<script>`/`<style>`) with
      ISA-101.01 token/layout/svg stylesheets and pure ES-module JS
      (`app`, `pyodide_bridge`, `ui_tree`, `ui_canvas` with the Day-1
      `applySimOverlay(svgEl, stateMap)` simulator seam stub, `ui_panels`);
      drag-and-drop upload (`.project`, `.export`, `.xml`, `.pro`, `.lib`,
      `.exp`, `.zip`, `.compiled-library`), two built-in English-only
      synthetic demos (`demos/conveyor_demo.xml` PLCopen XML with an SFC
      body, `demos/pump_station.exp` V2.3 EXP), project-tree sidebar,
      SVG/ST/Decl/Xref/Warnings inspector tabs and a zoom/pan canvas;
      `scripts/build_pages.py` builds the wheel into `dist_pages/wheels/`,
      writes `manifest.json` and copies `web/` on top; architecture tests
      pin the web LOC ceilings.
- [x] CD3.4 3-layer agent documentation suite + bilingual README sync:
      `docs/codesys_format.md` (Layer 1 — file formats & detection),
      `docs/CODESYS_LADDER_FBD_SPEC.md` (Layer 2 — graph IR & simulator
      seams) and [`docs/CODESYS_ST_AGENT_GUIDE.md`](CODESYS_ST_AGENT_GUIDE.md)
      (Layer 3 — ST guidance for AI agents); `README.md` / `README.es.md`
      gained the Early
      Development callout, the live Pages link, the new CLI flags and
      full bilingual parity.
- [x] CD3.5 Deterministic Pages cache busting: `scripts/build_pages.py`
      computes an 8-char SHA-256 `asset_hash` over sorted `web/styles/`
      and `web/js/` assets, stamps `?v=<asset_hash>` on local CSS/JS
      links and relative ES-module imports in `dist_pages/`, and writes
      `"asset_hash"` into `manifest.json` without mutating `web/`.
- [x] CD3.7–CD3.13b Web viewer and multi-language demos: ISA-101.01
      project tabs, native POU rendering, LD/FBD/SFC/ST cards, instant
      pre-baked demos, lazy Pyodide loading, and parity across the four
      PLCopen, V3 export and V2.3 EXP demo formats.
- [x] CD3.14–CD3.15b CFC/FBD/LAD parity: grid-normalized CFC layout,
      true IEC 61131-3 FBD rendering, deterministic NWL-to-ST lowering,
      and bulk/per-POU LAD/FBD/ST view toggles.
- [x] CD3.16 CFC card toolbar and exports: `Fit | 100%`, `Copy PNG`,
      `Save PNG`, `Download SVG`, CFC-to-ST lowering, and CFC/ST views.
- [x] CD3.17a Loading-pipeline hardening (`web/`): file-picker `accept`
      covers every supported container/XML extension; `pyodide_bridge`
      clears previously staged `/work` files before each write (no MEMFS
      leak on repeated drops); `app.js` gains a monotonic `loadSeq` race
      guard so stale inspection results never overwrite a newer load, a
      0-POU reset that clears rungs/ST/canvas and jumps straight to the
      Warnings tab when errors/warnings explain the empty result, and
      `current.svg` export falls back to the rungs-view SVG so NWL and
      SFC cards export like CFC/Hardware.
- [x] CD3.17b Multi-language PLC demos (`web/demos/`): new default
      `packaging_line.export` (LD seal-in + TON, FBD level control, SFC
      batch cycle with N-actions and loop-back, CFC pulse chain with
      R_TRIG/CTU fanout T-junction, ST alarm CASE/IF latch, GVL, 2 DUTs,
      task and PLC/EtherCAT/IO device tree) and `motor_starter_ld.export`
      (star-delta LD, FBD interlocks, IL scaling helper); conveyor
      PLCopen XML demo gained a CFC POU + DUT and the V2.3 pump demo a
      GVL + DUT + lead/lag ST program via multi-section `.exp` parsing;
      all four are wired into Instant Demos (default: Packaging Line) and
      pinned by `tests/test_demos.py` (0 warnings, full language
      coverage, non-empty SVG/rung/ST rendering).
- [x] CD3.17c CFC demo coordinate normalization: `FlowSignalChain` in
      `packaging_line.export` uses grid units and `CFC_Sorter` in
      `conveyor_demo.xml` uses pixel units, with overlap and reverse-detour
      wire regressions in `tests/test_demos.py`.
- [x] CD3.18 FBD/LAD clearance fixes (`render/svg_fbd.py`,
      `render/svg_nwl.py`, `web/demos/packaging_line.export`): FBD boxes
      know when input 0 is wired (suppressing the duplicated contact
      operand, sizing the incoming wire on `inputs[1:]`), output taps on
      wired outputs render above the bus wire instead of through it, and
      a box whose input 0 carries an independent operand is never falsely
      chained to the previous box (generous gap instead); LAD stacks
      multiple `parallel:` annotations vertically and widens the contact
      pitch for 10+-char operands; `TankLevelCtrl` split into true
      signal-flow networks (GT -> xHigh, TON -> xHighOk, LT -> xRefillCmd);
      regressions pinned in `tests/test_fbd_layout.py`.
- [x] CD3.19 ISA-101.01 and IEC 61131-3 parity: sharp `rx=0` LAD boxes,
      `P`/`N` edge contacts, default `Q`/`QU`/`Q1` output pins, and
      renderer parity checks across LAD, FBD and CFC.
- [x] CD3.20 Release hardening and docs sync: FBS folder symlink/path
      containment and file-size caps, UTF-16 XML DTD/entity detection,
      `SafeZipFile.open()` policy enforcement, fail-loud Pages device-tree
      rendering, regression tests, bilingual README/docs updates, and
      v0.3.5 release preparation.
- [x] CD3.21 Layer 3 CODESYS agent guides:
      [`docs/CODESYS_ST_AGENT_GUIDE.md`](CODESYS_ST_AGENT_GUIDE.md) covers
      ST/IL scopes, verified Standard.library pins, V2.3/V3 differences
      and verification; [`docs/CODESYS_GRAPHICAL_SPEC.md`](CODESYS_GRAPHICAL_SPEC.md)
      covers LD/FBD/CFC/SFC authoring, renderer conventions, coordinate
      spacing and deterministic lowering. Linked from `AGENTS.md`,
      Copilot instructions, and both READMEs.
- [x] CD3.24a Pure-data FBD signal-flow graph builder (`ir/fbd_flow.py`):
      wired components, physical wires vs signal flags, pass-through alias
      collapse, boolean self-latches and `EXECUTE` boundary badges.
- [x] CD3.24b 2D signal-flow canvas layout and strict-XML SVG renderer
      (`render/svg_fbd_canvas_layout.py`, `render/svg_fbd_canvas.py`):
      three-band flow layout, orthogonal gutter wires, junction dots and
      `render_fbd_flow_svg` export.
- [x] CD3.24c Web UI 3-way FBD / 2D Flow / LAD toggle, pan/zoom canvas
      hosting for `.fbd-flow-svg`, hover net highlighting and active-view
      `current.svg` / `current.png` export parity.
- [x] CD3.24c.1 2D flow canvas visual polish: ghost external inputs and
      duplicate collapsed-alias outputs suppressed, bit-slice reads linked
      to producers, `writer_nets` flag provenance, spaced card port dots,
      direct adjacent-column gutter routing, and wrapped `EXECUTE` I/O.
- [x] CD3.25 ST 3-way visual views (`ST` | `Control Flow` | `2D Flow`):
      pure-stdlib ST lexer/parser (`st/parser.py`), ST-to-FBD-tree
      lowering (`st/to_fbd_tree.py`), control-flow / `CASE` state-machine
      builder (`st/cfg.py`), `.st-cfg-svg` renderer (`render/svg_st_cfg.py`),
      Pyodide `"cfg"`/`"flow"` bridge modes, `web/js/ui_st_views.js`,
      active-view `current.svg` / `current.png` export parity, and demo
      prebaking in `scripts/build_pages.py`.

## CD3.26–CD3.30 — IEC 61131-3 & CODESYS language integration roadmap

> Sequenced from the IEC language integration audit. Keep every
> `.py`/`.js`/`.css` file `<= 400` LOC (`web/index.html <= 200` LOC) and
> extract helper modules rather than growing near-ceiling files
> (`web/js/app.js`: 395, `web/js/export_bundle.js`: 392,
> `src/open_co3/v3/nwl.py`: 390, `src/open_co3/st/parser.py`: 380,
> `src/open_co3/render/svg_fbd_layout.py`: 377,
> `src/open_co3/xml/plcopen.py`: 370,
> `src/open_co3/render/svg_st_cfg.py`: 370,
> `src/open_co3/ir/fbd_flow.py`: 370).

- [x] CD3.26 Cross-reference (`xref`) expression & inline-ST completeness
      (P1): in `src/open_co3/xref.py`, pass NWL `EXECUTE` `op["st_snippet"]`
      into `_scan_st()`; tokenize CFC `inVariables`/`outVariables`
      expressions (ignoring IEC literals) instead of raw `_record()`;
      tokenize SFC transition `condition` expressions and scan step action
      qualifiers/targets. *(Completed — merged at `7a4a36a` + `0dc69e5`,
      including Dark/Light ISA-101 SVG theme parity, `Fit` auto-zoom clamp,
      `IL` UI guard, `_fmt_expr` precedence, `WIRE_GAP` 42px literal
      clearance, and responsive viewer toolbar wrapping.)*
- [x] CD3.27 Child POU bodies — OOP (`Method`/`Property`) & SFC
      (`Action`/`Transition`) (P1):
      - `CD3.27a` IR: add `parent_pou` and `member_kind` fields to `PouInfo`
        in `src/open_co3/ir/models.py` (qualified `Parent.Member` name).
      - `CD3.27b` Parsers: decode `.object` / XML / `.st` child bodies in
        `v3/zip_project.py`, `xml/native_export.py` + `xml/export_bodies.py`,
        `xml/plcopen.py` (delegating to new `xml/plcopen_members.py`), and
        `fbs/folder.py`; keep `summary.meta["oop_members"]` for compat.
      - `CD3.27c` Xref & Web tree: scope `Parent.Member` lookup in
        `xref.py` (`Member` locals -> `Parent` decls -> GVLs) and nest
        child members under parent POUs with kind badges in `web/js/ui_tree.js`.
      Gate: all 18 OOP members in
      `Samples/archives/cds-text-sync-reference-project.zip` and SFC actions
      in `packaging_line.export` / `conveyor_demo.xml` appear in
      `summary.pous`, render, and index in `xref`. *(Completed on
      `feat/cd327-oop-child-pous`.)*
- [x] CD3.28 PLCopen TC6 `<LD>` & `<FBD>` graphical body parser (P1): add
      `src/open_co3/xml/plcopen_ld_fbd.py` (`<= 380` LOC) dispatched from
      `xml/plcopen.py` to resolve `localId` / `refLocalId` /
      `formalParameter` wiring into `nwl` + `fbd_tree`, unlocking `LAD`,
      `FBD`, `2D Flow`, `nwl_to_st`, `xref`, and SVG/PNG exports. Gate:
      synthetic + round-trip `<LD>`/`<FBD>` tests with strict-XML SVGs and
      clean `nwl_to_st` lowering. *(Completed on
      `feat/cd328-plcopen-ld-fbd`; 27-body real-corpus SVG/ST render gate.)*
- [x] CD3.29 Instruction List (`IL`) first-class semantics & UI separation
      (P2):
      - `CD3.29a` Parsers: preserve `_IL_BODY` text in `v23/exp_parser.py`,
        scan IL opcode operands in `xref.py`, and add
        `src/open_co3/render/il_format.py` (`nwl_to_il(nwl)` +
        `fbd_tree_to_st(nwl)`) for V3 NWL POUs with `language == "IL"`
        (`DefaultViewMode="Il"`). *(Completed on
        `feat/cd329-il-first-class`; `il_code` serialized for IL POUs.)*
      - `CD3.29b` Web UI: require `(pou.language || "ST") === "ST"` in
        `web/js/ui_st_views.js`, show `"Instruction List Source"` with
        opcode highlighting in `web/js/ui_panels.js`, export `il/<name>.il`
        in `web/js/export_bundle.js`, and surface native `IL` view on
        V3 `IL` POUs (`ScaleSpeed_IL`). *(Completed on
        `feat/cd329-il-first-class`.)*
      Gate: `ScaleSpeed_IL`, PLCopen `<IL>`, and V2.3 `_IL_BODY` render
      clean IL mnemonics without ST mislabeling; `test_demos.py` + headless
      Chrome pass.
- [x] CD3.30 SP22 `LD2` pin wiring, FBS `.xml.v3` fallback & `sfc_to_st`
      parity (P2/P3):
      - `CD3.30a` Extract `ModelJson` parameter/pin bindings into
        `box["inputs"]`, `box["outputs"]`, and `fbd_tree` in `v3/ld2.py`;
        add `render/sfc_st.py` `sfc_to_st()` and FBS `*.xml.v3` POU
        graphical fallback. *(Completed on `feat/cd330-ld2-sfc-fbs`.)*
      - `CD3.30b` Add `SFC | ST` toggle (`ui_st_views.js`, `app.js`,
        `index.html`) and `export.zip` `st/<sfc>.st` + `dossier.html`
        parity, filter IEC 61131-3 IL opcodes from `2D Flow` `Reads:`/
        `Writes:` summaries (`ir/fbd_flow.py`), extract high-density
        `web/styles/compact.css`, and fix `<= 760px` mobile stacking.
        *(Completed on `feat/cd330-ld2-sfc-fbs`.)*
      Gate: all 133 `Samples/` pass `scripts/test_samples.py`, `LD2` POUs
      render `2D Flow`, `SFC` supports `SFC | ST` + `All ST`, all touched
      files `<= 400` LOC.

- [x] CD3.31 CODESYS IDE side-by-side visual fidelity audit (post-`v0.5.1`):
      - [x] `cds-text-sync-reference-project.zip` (`LD2`, `LD_FB`, `LD_Function`,
            `LD_PROGRAMM`, `CFC_FB`, `CFC_PROGRAMM`, `CFC_R_TRIG`) verified
            1-to-1 against CODESYS IDE (`d4284f0`, `43f49ae`, `67e4305`, `fc48f76`).
      - [x] `VisuDemoV3.projectarchive` (`CAMonline`, `CNCVars`, `RoboPrg`,
            `Kisten`, `Main.MotionControl`) verified 1-to-1 against CODESYS IDE
            (`3dba2f3`, `08a2e94`, `f89ee63`, `464dca3`, `6e91ec7`, `9047e48`,
            `6be89eb` — including `SFC (IEC)` / `SFC (CODESYS)` / `ST` toggle).
      - [x] `BoxesInOrder.xml` (`Counter (CFC)`, `Logic (SFC)`) verified
            against CODESYS IDE (`6242baa`, `4435ffb`, `03588dc` — CFC forward
            obstacle clearance, PLCopen XML SFC nested branch tree + `x="0"`
            order preservation, drop-down IEC jump routing, 96-char labels).
      - [x] `RefrigeratorControl (2).projectarchive` (`PLC_PRG (CFC)`,
            `Signals (LD)`) verified 1-to-1 against CODESYS IDE (`045e0a4` —
            V3 LD conditional jumps `▶ Label`, parallel outputs, post-box
            contact `order`, `output_pins`, `.ld-label`, `TAG_CLIP = 34`).
      - [x] `Turck_TBEN_Lx_PLC_1x_Tutorial01.zip` (`p.Port00`, `p.Port02`,
            `p.Unity`) verified 1-to-1 against CODESYS IDE (`324ad2e`,
            `e9b1dd2` — LD2/NWL fan-out parallel arm trees, `EXECUTE`
            `EN`/`ENO` + padded ST body, uniform right rails, non-`EN` pin
            sub-rung isolation, declared LD2 `output_pins`).
      - [x] `Continuous Motion - Fan Exercise.export` audited: confirmed
            empty student exercise template (`MainProgram` `Text=""`), 0
            parser bugs.
      - [x] `3_APPN0061_RevA1_Ethernet IP Function Blocks for Codesys.zip`
            (`AMP_EthernetIP_Sample_Program_LD_rev1_unlocked.project` 18 LD
            POUs / 283 nets + SP22 re-saved ST project) verified 1-to-1
            against CODESYS IDE (`d7cf3d2`, `991eedb` — generalized LD
            fan-out in `svg_nwl_fanout.py`, contact-free box `order`
            sorting, single-root OR-of-boxes stacking; 0 `parallel:`
            footnotes, 0 box overlaps).
      - [x] `1_EtherCAT_Sample_single_axis.zip` (`.project`, `.export`,
            `.xml` — `Main` ST + 10 SoftMotion LD Actions) verified 1-to-1
            across all 3 formats (`df9c338` — PLCopen `<LD>` `output_pins`,
            pin-only BOOL contact isolation, and `<label>` parity).
      - [x] Remaining golden suite checks audited (100% ST, 0 warnings,
            valid ST CFG + device-tree SVGs):
            `ObjectOrientedProgramming(Extended).project`,
            `Counter_ApplicationTest.project`, `Counter_IecUnitTest.zip`,
            `RPC_Example.project`.
      - [x] Additional graphical corpus samples verified 1-to-1 against
            CODESYS IDE (`EtherCAT_Cycle_Time_Monitoring.zip`,
            `OpenWeather Client SL Example.zip`,
            `DemoProject_Wago_JKTEK_Servo_FBD.zip`,
            `DemoProject1_project.zip`, `PLCopenMulti.project`,
            `wago_881.pro` — `a497a58` compact anonymous CFC operator
            width, `dde8c6e` V3 NWL Reset coil `Flags=3`, `df20a02`
            iterative nested `BranchVar` grouping, `efbb668` mid-rung
            drop-down parallel coil taps; 0 overlaps, 0 `parallel:`
            footnotes across all 52 audited NWL POUs).
- [x] CD3.32 CI & Snapshot Lock (`v0.5.3`):
      - Windows CI matrix (`ubuntu-latest` + `windows-latest` across Python
        3.11–3.13 in `.github/workflows/ci.yml`), explicit UTF-8 test reads,
        and CRLF-normalized deterministic SHA-256 golden snapshot lock over
        all 4 built-in demos (`tests/test_golden_snapshots.py`).
      - Extended `--nwl` CLI deep-dive in `cli/formatters.py` with
        `print_cfc_details()` and `print_sfc_details()` (filtered by
        `--nwl-pou`).
- [x] CD3.33 Deep Language Parity (`v0.6.0`):
      - [x] `CD3.33a` SFC step/action/transition body linking (`ir/sfc_link.py`,
            PLCopen `<transitions>` extraction in `xml/plcopen_members.py`,
            inlined ST action/transition lowering in `render/sfc_st.py`,
            `--nwl` body summary in `cli/formatters.py`) and native `.export`
            SFC branch-tree parity (`xml/export_bodies.py`).
      - [x] `CD3.33b` Full IL operand semantics (`v3/il_ops.py` + `v3/nwl.py` +
            `render/il_format.py`) and V2.3 `.exp` declaration/body
            round-trip (`dump_v23_exp` in `v23/exp_parser.py`).
- [ ] CD3.34 Diff & Dependency Tooling (`v0.7.0`):
      `open-co3 diff` (deterministic POU/GVL/graph diff over `ir.graphs`
      seams), `.compiled-library` dependency graph report, Symbol Config
      validation, and standalone JSON Schema draft-07 for `ir.serialize`.
- [ ] CD3.35 Parser Fuzz & Hardening (`v0.7.1`):
      Property-based round-trip tests for `ir.serialize` and bounded fuzz
      corpus for `v3/wire.py` and `v23/pro_header.py`.

## CD4 — Phase 4: 3-layer modular simulator (HELD)

> **HELD until `open-loguito` Wave 1 completes.** The simulator will be
> cloned from `open-loguito` and share its 3-layer architecture over
> the existing `ir.graphs` node/wire/tag seams and the rendered
> `data-sim-*` attributes; nothing under CD4 starts before the
> upstream Wave 1 lands.

- [ ] CD4.1 Model layer: deterministic energization state maps over
      `ir.graphs` node/wire/tag seams (no wall-clock, no unordered
      iteration).
- [ ] CD4.2 Engine layer: scan-cycle and SFC step/transition execution
      cloned from `open-loguito`'s engine.
- [ ] CD4.3 Overlay layer: drive `applySimOverlay(svgEl, stateMap)`
      from the web UI plus an `open-co3 sim` CLI face.

## Backlog — deeper language support & tooling

- [x] Full IL (instruction list) operand semantics in `v3.nwl` (`CD3.33b`).
- [x] SFC step/action/transition body extraction (`CD3.33a`).
- [x] V2.3 `.exp` full round-trip (declaration + body split) (`CD3.33b`).
- [ ] Symbol configuration XSD-aware validation.
- [x] Sequential-function-chart native XML export parity (`CD3.33a`).
- [ ] `open-co3 diff` subcommand (two projects, deterministic IDs).
- [ ] Library dependency graph report (`.compiled-library` refs).
- [ ] JSON schema published as a standalone artifact + JSON Schema
      draft-07 document.
- [ ] Optional rich console output plugin (still zero required deps).
- [ ] Packaging: signed wheels, release automation on tags.

## Backlog — robustness ideas (from the original CD2 sketch)

- [ ] Property-based round-trip tests for `ir.serialize` (JSON v0.1).
- [ ] Fuzz corpus for `v3.wire` and `v23.pro_header` (truncated,
      malformed, adversarial inputs).
- [ ] Cross-format golden snapshots for every `Samples/` file
      (hash-stable across runs).
