# Layer 2 — Ladder/FBD/CFC/SFC graph IR and simulator seams

This is the contract document for anything that *consumes* the decoded
graphic languages: the SVG renderers (`open_co3.render`), the web
viewer (`web/`), and the planned CD4 simulator. Layer 1
(`docs/codesys_format.md`) explains where the data comes from; Layer 3
guides cover ST/IL in `docs/CODESYS_ST_AGENT_GUIDE.md` and graphical
authoring/rendering in `docs/CODESYS_GRAPHICAL_SPEC.md`.

Every graphic decoder — PLCopen XML, native `.export`, binary V3 or
V2.3 — emits the **same plain dict shapes** on `PouInfo`:
`pou.nwl` (LD/FBD/IL networks), `pou.cfc` (sheets), `pou.sfc` (charts).
Consumers never care which container the graph came from.

## NWL — ladder / FBD / IL networks

SP22's New Ladder Editor implementation (`LD2`,
`f0fda5b8-8c48-4377-bbd5-c49444e4d26e`) is decoded by
`src/open_co3/v3/ld2.py` into this same NWL shape.

```
pou.nwl = {
  "mode": "Ld" | "Fbd" | "Il",        # ladder / function block / IL
  "networks": <int>,                   # network count
  "network_details": [
    {
      "index": <int>,
      "contacts":  [{"operand": str, "kind": "NO" | "NC" | ...}],
      "coils":     [{"operand": str, "kind": "OUT" | "SET" | ...}],
      "fb_calls":  [{"instance": str, "box_type": str,
                     "inputs": {pin: expr}, "outputs": {pin: operand}}],
      "operations":[{"box_type": str, ...}],
    },
  ],
}
```

## CFC — continuous function chart sheets

```
pou.cfc = {
  "blocks":     [{"localId", "executionOrderId", "typeName", "instanceName",
                  "callType", "pos": (x, y), "inputs": [pin, ...]}],
  "inVariables":[{"localId", "expression", "pos"}],
  "outVariables":[{"localId", "executionOrderId", "expression", "pos"}],
  "wires":      [{"from_id", "from_pin", "to_id", "to_pin"}],
  "connectors_collapsed": <int>,
  "comments":   [str, ...],
}
```

Blocks are sorted by `executionOrderId`; connectors are collapsed into
direct wires before consumers see them.

Page-Oriented CFC uses implementation type `CFC_Page`
(`30124a67-851d-45eb-873a-0374fa1cfa68`) and shares this CFC IR.

## SFC — sequential function charts

```
pou.sfc = {
  "steps":      [{"localId", "name", "initial": bool,
                  "actions": [{"qualifier", "duration", "target"}]}],
  "transitions":[{"localId", "from": stepLocalId, "condition": str}],
  "jumps":      [{"localId", "from", "targetName"}],
  "divergences": <int>, "convergences": <int>,
}
```

## Deterministic identity seams (`open_co3.ir.graphs`)

Ids depend **only on the parsed structure** — never on wall-clock,
`id()`, hash order or random state — so the same input always produces
byte-identical output across runs:

- `node_id(scope, kind, index)` → `n:<scope>:<kind>:<0000-index>`
- `wire_id(scope, src, dst)` → `w:<scope>:<src>-><dst>`, sequenced as
  `...#<00n>` by `IdSequencer.next_wire_id`
- `tag(*parts)` → dotted, sanitized classification such as
  `nwl.contact.NO`, `sfc.step.Home`, `cfc.block.TON`
- `sanitize()` reduces untrusted labels to `[A-Za-z0-9_.-]`

`iter_pou_nodes(pou)` flattens any POU into
`(node_id, tag, record)` triples in fixed document order — the
single enumeration a simulator should drive from.

## The SVG / `data-sim-*` contract

`open_co3.render` (dispatched by `render_pou_svg(pou)`, written per
file by `export_svgs(summaries, dir)` / CLI `--svg DIR`) emits standalone
SVG documents following `docs/design_guidelines.md` (ISA-101.01 muted
palette; color reserved for state). Contract points:

1. **Every node, wire and tag element carries its seam attribute**:
   `data-sim-node-id`, `data-sim-wire-id`, `data-sim-tag` — values come
   verbatim from `ir.graphs`. Renderers never invent ids.
2. **All text is XML-escaped** (`&`, `<`, `>`, `"`, `'`): tags are
   untrusted input and must never break out of the document.
3. **Output is deterministic**: identical input → byte-identical SVG;
   output file names are sanitized (`<stem>_<pou>.svg`,
   `<stem>_devices.svg`) and can never traverse outside `--svg DIR`.

## The web overlay seam (`web/js/ui_canvas.js`)

The Day-1 simulator seam stub is `applySimOverlay(svgEl, stateMap)`:

- `stateMap` maps a seam identity (`"n:…"` / `"w:…"` / tag text) to a
  state: `"fault"` → fault color, any other truthy value → energized,
  falsy → clear;
- matching elements (found via the `data-sim-*` attributes) get the
  `sim-on` / `sim-fault` classes; the CSS in `web/styles/svg.css`
  paints them with the ISA-101 teal/red tokens;
- the SVG is **never re-rendered** — the CD4 simulator (see
  `docs/TODO.md`, HELD until `open-loguito` Wave 1) will call this each
  cycle with a fresh state map over the exact ids documented above.

## Where things live

| Concern | Module |
| --- | --- |
| Id/tag generation, enumeration | `src/open_co3/ir/graphs.py` |
| SVG documents | `src/open_co3/render/` (`svg_common`, `svg_nwl`, `svg_cfc`, `svg_sfc`, `svg_device_tree`) |
| Web canvas + overlay | `web/js/ui_canvas.js`, `web/styles/svg.css` |
| Graph decoders (per container) | `open_co3.v3.nwl/cfc/sfc/ld2`, `open_co3.xml.export_bodies`, `open_co3.v23.pro_fbd` |
| Export CLI | `open-co3 --svg <dir>` (per-POU files) or the web viewer's SVG tab |
