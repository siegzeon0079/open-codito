# Layer 3 - CODESYS graphical language agent guide

Authoring, rendering, and lowering reference for CODESYS Ladder Diagram
(LD), Function Block Diagram (FBD), Continuous Function Chart (CFC), and
Sequential Function Chart (SFC). Layer 2's graph contract is in
[`CODESYS_LADDER_FBD_SPEC.md`](../CODESYS_LADDER_FBD_SPEC.md); ST/IL
guidance is in [`CODESYS_ST_AGENT_GUIDE.md`](CODESYS_ST_AGENT_GUIDE.md).

This guide describes what the `open-co3` decoders and renderers preserve.
The SVG is a deterministic inspection view, not a compiler, electrical
schematic, or proof of PLC execution semantics. Verify every authored
program in the target CODESYS IDE and the site's approved test process.
Use English ASCII for synthetic identifiers, tags, comments, and demo
text.

## LD - Ladder Diagram

The renderer in [`svg_nwl.py`](../src/open_co3/render/svg_nwl.py) lays
out each network as a rung between a left and right power rail:

- Contacts are read left-to-right. `NO` is a normally-open contact;
  `NC` is a normally-closed contact with a diagonal slash. Table 49 edge
  contacts `P` and `N` denote rising- and falling-edge detection.
- Output coils use `()` for a normal assignment, `(S)` for set, `(R)`
  for reset, `(/)` for negated output, `(P)` for a rising-edge pulse,
  and `(N)` for a falling-edge pulse. Conditional jumps (IEC 61131-3
  Table 50) decode from V3 `NWL_TYPE_ASSIGN` `OutputItems` where
  `Boolean is False` and `Flags & 0x04` (preserving `Boolean is True`
  with `Flags & 0x04` or `(Flags & 0x03) == 0x03` as Reset coil `(R)`
  with `negated=False`), render as `.ld-jump`
  (`▶ Label`) with no wire to the right power rail, and lower as
  `IF <cond> THEN JMP <label>; END_IF;` in ST and `[JMP]` in FBD.
- Network jump labels (`NetworkList[i]["Label"]` in V3 NWL and
  `<label localId="..." label="..."/>` in PLCopen `<LD>`/`<FBD>`) render
  above the rung as `.ld-label` (`Label:`). Combined POU SVGs
  (`render_nwl_svg()`) align all networks in a POU to a single right
  power rail column.
- Function-block/operator boxes have a sharp `rx=0` outline and a shaded
  header. Declared `EN` / `ENO` pins are drawn when present, and inline
  `EXECUTE` ST boxes always display `EN` / `ENO` with tab-expanded,
  padded ST body lines. Declared output pin names (`OutputParam.Names`
  in V3 NWL, `Outputs[*].Pin.Name` in LD2, and non-`ENO`
  `<outputVariables>` in PLCopen `<LD>`/`<FBD>`, stored as
  `output_pins`) render alongside `ENO` even when unconnected (e.g.
  `BLINK.OUT`, `TON.Q`/`ET`, `MC_Power.Status`, `MEM.MemMove`); if no
  output pins are declared, the renderer supplies `Q`
  (timers/counters/edge FBs), `QU` (`CTUD`), or `Q1` (`SR` / `RS`).
- Post-box contacts and contact-free box chains preserve topological
  `order` from `v3/nwl.py` so boxes and downstream contacts interleave
  in exact left-to-right execution order (`EQ -> TON`,
  `TON -> BLINK -> [contact] -> (coil)`). Multi-output rungs stack
  coils/jumps in parallel vertical rows on the right rail.
- Contiguous parallel OR contact groups (such as seal-in branches
  `xStart || xPump`) render graphically as stacked parallel rows
  (`BRANCH_ROW_H = 44`) dropping from the left power rail or split bus
  into a vertical merge bar before downstream series contacts. Generalized
  fan-out branch trees in [`svg_nwl_fanout.py`](../src/open_co3/render/svg_nwl_fanout.py)
  (classic NWL `BranchVar` `kind: "branch"` nodes collapsed iteratively
  innermost-first in `v3/nwl_tree.py` while preserving bound `var_id`s,
  nested 2-root NWL fan-outs, rail-split box-to-coil multi-assigns, LD2
  shared-prefix multi-assigns, and single-root `assign`/`box` networks
  with IEC `>=1` OR-of-boxes) render a shared box/contact trunk splitting
  into stacked parallel arms (`ARM_GAP = 14`, `OR_GAP = 12`,
  `FANOUT_ROW_H = 48`), each with its own contacts, boxes, OR sub-branches,
  drop-down parallel taps for non-terminal mid-rung coils (`cy = ry + 34`,
  `52px` below-arm clearance), and right-aligned terminal coil/jump. Complex
  unmatched expression branches fall back to
  vertically stacked `parallel:` annotations.
- In PLCopen `<LD>` (`xml/plcopen_ld_fbd.py`), direct rail `<contact>`
  elements consumed only by non-`EN` input pins on non-gate blocks stay
  bound to those block input pins rather than duplicating onto top-level
  `contacts`, matching V3 NWL and `LD2`.

Keep contact operands short enough to remain legible (`TAG_CLIP = 34`),
and leave room between a contact label and the next contact, FB box, or
coil. For longer names, use a deliberate rung layout rather than relying
on automatic label clipping.

CODESYS SP19+/SP22's New Ladder Editor uses implementation type `LD2`
(`V3_IMPL_LD2 = f0fda5b8-8c48-4377-bbd5-c49444e4d26e`). It stores JSON
in `Implementation["ModelJson"]` with `"$type": "LadderDataModel"` and
networks under `Networks[*].Sequence.Elements`. The decoder
[`ld2.py`](../src/open_co3/v3/ld2.py) lowers this into the shared NWL IR,
keeping nested `Sequence` contacts on non-`EN` input pins (such as
`TON.IN` when `EN` is enabled) bound to that pin rather than leaking
them onto the main `EN` power rail, while preserving declared
`output_pins`.

## FBD - Function Block Diagram

[`svg_fbd.py`](../src/open_co3/render/svg_fbd.py) renders a rail-free,
left-to-right signal flow:

- A single contact connects directly to its target; do not insert a
  one-input `&` box.
- Two or more Boolean contacts feed a sharp `&` gate. A negated input
  uses a tangent `<circle>` inversion bubble at the target pin.
- Assignment outputs are rectangular boxes for `=`, `S`, `R`, `/=`,
  `P`, and `N`; FBD has no LD power rails or curved coil symbols.
- A later block is chained to the previous block only when its first
  input is a wire-through value (empty, `RAIL`, or the preceding output).
  An independent `IN1` operand such as `rLevel` must stay visibly
  independent; it must not be hidden or falsely drawn as a bus wire.
- Keep named inputs and outputs on their actual pins. Do not duplicate
  an operand as both an external label and the wired contact feeding
  input zero.
- Named primary or unconnected outputs (`OutputParam.Names` with
  `OutputFlags`) are preserved by `v3/nwl_tree.py`. Negated outputs
  render tangent `<circle>` bubbles (`r="3.5"`) on the output pin, and
  chained operators wire flush without floating stubs.

## CFC - Continuous Function Chart

CFC is a positioned graph. Keep object identities and wire endpoints
stable; do not use visual proximity as a substitute for a connection.

| Source encoding | Coordinates | Renderer behavior | Authoring spacing guidance |
| --- | --- | --- | --- |
| CODESYS V3 `.export` / project `Bounds` | Grid-unit `(x, y)` values | When the maximum x/y coordinate is at most 250, the renderer scales each grid unit by `24 x 24` (`ROW_H = 24`, `VAR_H = 20`). FB/Function blocks reserve `y+0` for the instance-name row (`y+1` header, `y+2+` pins); anonymous operator blocks (`AND`/`OR`/etc.) place pin 0 at `y+1` (`y_off = 0`). | Use at least `dx = 9`, `dy = 3` between neighboring blocks as a practical minimum; increase for pin count and long labels. |
| PLCopen XML `<position x="..." y="...">` | Pixel-like coordinates | Larger ranges use a bounded, normalized pixel scale rather than the V3 grid scale. | Use at least `dx = 170`, `dy = 70` between neighboring elements; increase for wide blocks or many pins. |

These are authoring recommendations, not schema limits. Check final
rendered bounds because block width and height depend on type and pin
count. In PLCopen XML, keep each `localId` unique and every connection's
source/destination local ID and pin name valid. Supply increasing
`executionOrderId` values for an intentional execution sequence; the
decoder orders CFC blocks and output variables by this field.

Fanout from one output is one source with multiple connections. The SVG
layout in [`svg_cfc_layout.py`](../src/open_co3/render/svg_cfc_layout.py)
enforces:

- **Zero hidden variables:** `_resolve_block_var_overlaps()` shifts
  colliding pin-attached `inVariables` left and `outVariables` right
  (`VAR_BLOCK_GAP = 36.0`) out from behind blocks, while leaving
  non-overlapping variables positioned below blocks untouched.
- **Bus-ordered forward & back-route channels:** Staggered vertical
  channels prevent parallel offset wires from fusing into a single trunk;
  `_clear_forward_mx()` shifts forward vertical legs clear of obstacles
  sitting strictly between `y1` and `y2`. Backward/feedback wires route
  through obstacle-free vertical corridors (`assign_back_routes`) with
  staggered dual tracks.
- **ANSI/ISA-5.1 wire crossings vs T-junctions:** Connected fanout splits
  draw a filled `.wire-junction` dot on the exact branch split `mx`;
  unconnected 90° wire crossings render a subtle vertical-line crossing
  gap (`.wire-crossing-gap` / `.wire-crossing-over`) rather than a dot.
- **Pin modifiers & anonymous operators:** Negated CFC pins render
  tangent `.pin-negation` circles (and lower as `NOT <expr>` in
  `cfc_to_st()`), both PLCopen `<inOutVariables>` and V3 binary `CFC_TYPE_INOUT_PIN` (`1570565e-...`) pins show a `↔` marker, multiline CFC comments split cleanly on `\r\n`/`\n` (`limit=120`), and
  anonymous operator pins (`IN1`/`IN2`/`OUT1`) resolve by 1-based index
  with compact operator width (`68.0px` when all pin names are blank vs.
  `116.0px` for named-pin blocks).

Page-Oriented CFC uses `CFC_Page` implementation type
`V3_IMPL_CFC_PAGE = 30124a67-851d-45eb-873a-0374fa1cfa68`; its items
are in `Items.InnerList`, like standard CFC
(`32d3375e-c010-41e2-9e43-b2fbf4f2b374`).

## SFC - Sequential Function Chart

[`svg_sfc.py`](../src/open_co3/render/svg_sfc.py),
[`svg_sfc_tree.py`](../src/open_co3/render/svg_sfc_tree.py), and
[`svg_sfc_jumps.py`](../src/open_co3/render/svg_sfc_jumps.py) implement
IEC 61131-3:2013 Clause 6.7 (Tables 40–44) alongside an explicit CODESYS
view mode (`render_sfc_svg(pou, style="iec" | "codesys")`, exposed in the
Web UI as `SFC (IEC)` | `SFC (CODESYS)` | `ST`):

- **Steps (Table 40):** Sharp `rx=0` rectangles; the initial step has a
  double border in `#2563EB`.
- **Transitions (Table 41):** `32 x 4` horizontal crossbars with the
  condition label beside the bar (`TRANS_LABEL_LIMIT = 96` chars,
  matching measured arm width so compound array/boolean conditions remain
  unclipped).
- **Action blocks (Table 42 & Table 43):** Split `[Qualifier | Action]`
  boxes stacked flush (`0px` gap) with a single horizontal connector
  hitting dead-center of the top action block (`top_y = link_y - ACT_H / 2`).
  In **`SFC (IEC)`** (default), CODESYS entry/exit qualifiers `E`/`X`
  normalize to IEC 61131-3 Table 43 `P1`/`P0`; **`SFC (CODESYS)`**
  preserves native `E`/`X`.
- **Branch trees (Table 44):** Both V3 binary SFC (`v3/sfc.py`,
  `SFC_ATTR_PARALLEL_PREFIX = "23bdaa98"`) and PLCopen XML `<SFC>`
  (`xml/plcopen_sfc.py`) emit recursive branch trees rendered as single
  horizontal bars (`.sfc-alt-bar`) for alternative selection and double
  bars (`.sfc-parallel-bar`) for simultaneous parallel branches. Continuing
  steps after a partial-jump branch clear all sibling jump arms. Because
  CODESYS PLCopen XML exports often emit `<position x="0" y="0"/>` on all
  SFC elements, `xml/plcopen_sfc.py` sorts branch arms by
  `(effective_x, effective_xml_order)` so nested divergences preserve
  exact left-to-right CODESYS arm order.
- **Jump routing (`SFC (IEC)` vs `SFC (CODESYS)`):**
  - **`SFC (CODESYS)`** renders detached `▷ TARGET` jump glyphs
    (`.sfc-jump`).
  - **`SFC (IEC)`** routes directed loop-back polylines (`.sfc-iec-jump`
    with `marker-end="url(#sfc-arrow)"`) in `svg_sfc_jumps.py` using
    strict lexicographic priority: (1) **zero** vertical spine crossings,
    (2) **zero** step/action/transition box overlaps, (3) fewest crossings
    with other loop-back lines, (4) direct nearest corridor before
    dropping straight down past enclosing horizontal convergence bars and
    existing return lines when trapped inside a nested converging branch,
    (5) fewest horizontal bar crossings, (6) shortest total route.

## Deterministic lowering

`nwl_to_st(pou)` lowers LD/FBD-style NWL networks to readable ST;
`cfc_to_st(pou)` emits block calls and output assignments from CFC graph
data. Their outputs are deterministic for the same graph and ordering,
but are explanatory lowerings, not proof of semantic equivalence or
compiler output. In particular, preserve execution order, instance
names, pin assignments, branch structure, and edge behavior when
reviewing a lowering. Use the actual graph as the source of truth.

## Clean-room `.export` and PLCopen XML authoring checklist

- Build only synthetic English-ASCII fixtures from public format
  descriptions and local test patterns. Never decompile vendor tooling
  or paste vendor project contents.
- SP22 native `.export` POU text can use `TextBlobForSerialisation`.
- For native `.export` fixtures, keep `MetaObject.TypeGuid`,
  `EmbeddedTypeGuids`, and the implementation object's type GUID
  consistent. The synthetic implementation GUIDs pinned in
  [`tests/test_xml_export_bodies.py`](../tests/test_xml_export_bodies.py)
  are:

  | Fixture type | GUID |
  | --- | --- |
  | POU `TypeGuid` | `6f9dac99-8de1-4efc-8465-68ac443b7d08` |
  | NWL implementation | `25e509de-33d4-4447-93f8-c9e4ea381c8b` |
  | CFC implementation | `32d3375e-c010-41e2-9e43-b2fbf4f2b374` |
  | SFC implementation | `74f81948-1328-492c-b6c1-a9ea72048b28` |

  Keep the matching GUIDs in `EmbeddedTypeGuids` and the implementation
  node. Use the fixture's complete object shape rather than inventing
  unrelated GUID references.
- For PLCopen XML, use the expected TC6 namespace, valid POU/body
  nesting, unique local IDs, valid connections, and positions that match
  the intended CFC coordinate system. Keep `executionOrderId` and
  coordinates explicit where the body uses them. Exporting top-level
  `Device` nodes without installed vendor devdescs can produce empty
  ~1 KB shells; target `Application` or its children instead, or use
  `tools/codesys_export/`.
- Review the synthetic examples in
  [`web/demos/`](../web/demos/), especially
  [`packaging_line.export`](../web/demos/packaging_line.export) and
  [`conveyor_demo.xml`](../web/demos/conveyor_demo.xml), for language
  coverage and coordinate conventions.
- Run `pytest tests/test_xml_export_bodies.py` while changing native
  export body structure. For rendered spacing and demo overlap, run
  `pytest tests/test_demos.py tests/test_fbd_layout.py`; the demo tests
  check CFC box overlap and reverse-detour wires.
- Confirm generated SVGs parse as XML, all node/wire/tag IDs remain
  deterministic, and no new overlaps or missing pin labels appear.

## NWL 3-Way View & 2D Signal-Flow Canvas (`CD3.24`)

For NWL POUs (`LD` / `FBD`), the web viewer exposes a 3-way view toggle
(`LAD` / `FBD` / `2D Flow`, alongside `ST`). The `2D Flow` view is built
by [`fbd_flow.py`](../src/open_co3/ir/fbd_flow.py) and rendered by
[`svg_fbd_canvas_layout.py`](../src/open_co3/render/svg_fbd_canvas_layout.py)
and [`svg_fbd_canvas.py`](../src/open_co3/render/svg_fbd_canvas.py):

- **Signal-flow graph rules:**
  - Single-producer forward wires (`writer_net < reader_net`) with
    `fanout <= max_wire_fanout` (`4` by default) become physical wires.
  - Multi-write, cross-network feedback (`reader_net < writer_net`), or
    `fanout > max_wire_fanout` signals promote to named flag pills with
    writer provenance (e.g. `Actual_PR [multi-write: N8, N11]`).
  - FB instance dot-member reads (`<instance>.<Pin>`) wire from the
    defining FB network for output pins (`Q`, `ET`, `CV`, `Done`, etc.),
    excluding input/preset pins (`IN`, `PT`, `CLK`, `PV`, `EN`).
  - Bit-slice reads (`<base>.<digits>`) link to known non-FB logic
    producers of `<base>`.
  - Strict plain pass-through alias networks (`varA -> varB`) collapse
    iteratively to their root signal and emit only the final output
    pill on the right rail.
  - Same-network boolean gate self-latches (`&`/`>=1`/`=1` + assign)
    are annotated on the card (`↺ var`); `EXECUTE` ST blocks render in
    a separate `EXECUTE (ST)` band with `<-`/`->` boundary badges.
- **Interactive highlighting & export parity:** Wires, pills, ports,
  and junction dots carry `data-net="<signal>"` (or `data-port-net`),
  allowing the web viewer to highlight all connected segments of a
  signal on hover. Full-POU SVG/PNG export respects the active view
  (`LAD`, `FBD`, or `2D Flow`).
- **3-band layout:** Connected components render in `Signal Flow`,
  isolated networks in `Standalone Networks` (2-column grid), and
  `EXECUTE` ST snippets in `EXECUTE (ST)`.

## ST POU 3-Way Visual Views (`CD3.25`)

For Structured Text (`ST`) POUs with non-empty `st_code`, the web viewer
exposes a 3-way view toggle in the viewer header bar (`ST` | `Control Flow`
| `2D Flow`; ES: `ST` | `Flujo de Control` | `Flujo 2D`):

- **`ST` (default):** Unchanged syntax-highlighted Structured Text view.
- **`Control Flow`:** Built by [`cfg.py`](../src/open_co3/st/cfg.py) and
  rendered by [`svg_st_cfg.py`](../src/open_co3/render/svg_st_cfg.py) as
  a `.st-cfg-svg` diagram inside the interactive pan/zoom canvas.
  `CASE` state machines draw rounded state cards, centered guard labels
  across wide horizontal gutters, and routed back-edge lanes; general ST
  bodies render as structured control-flow graphs (`IF`/`ELSIF`/`ELSE`,
  loops, `RETURN`/`EXIT`).
- **`2D Flow`:** Lowers ST AST statements to FBD expression trees via
  [`to_fbd_tree.py`](../src/open_co3/st/to_fbd_tree.py) and renders via
  [`svg_fbd_canvas.py`](../src/open_co3/render/svg_fbd_canvas.py) with
  `data-net` hover net-highlighting (falling back to `.fbd-svg` when a
  POU contains only simple direct assignments).
- **Export parity & prebaking:** Exporting `current.svg` or
  `current.png` exports the active rendered view (`Control Flow` or
  `2D Flow`). `scripts/build_pages.py` prebakes `:cfg` and `:flow` SVGs
  for built-in demo ST POUs.
