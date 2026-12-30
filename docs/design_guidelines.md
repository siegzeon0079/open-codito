# Design Guidelines — ISA-101.01 High-Performance HMI SVG Rendering

This document defines the visual language used by the `open_co3.render`
package when exporting project POUs and device trees to SVG
(`--svg <dir>`). The goal is **legibility, determinism, and simulator
readiness**, following the ISA-101.01 "High Performance HMI" philosophy:
muted backgrounds, color reserved exclusively for state, and generous
contrast for text.

## 1. Palette (ISA-101.01 muted scheme)

| Role                  | Token name        | Hex       | Usage |
|-----------------------|-------------------|-----------|-------|
| Canvas / background   | `CANVAS`          | `#F4F5F7` | Page background for every SVG |
| Structure (dark)      | `STRUCTURE`       | `#1F2937` | Boxes, rails, wires, step outlines, tree lines |
| Structure (light)     | `STRUCTURE_LIGHT` | `#D1D5DB` | Grid dots, inactive pin fills, secondary lines |
| Energized / active    | `ACTIVE_TEAL`     | `#0F766E` | Energized contacts/wires, active SFC step, running axis |
| Commanded / secondary  | `ACTIVE_BLUE`     | `#1D4ED8` | Coils, outputs, commanded motion |
| Fault / alarm         | `FAULT_RED`       | `#B91C1C` | Faulted elements, error coils, forced/override |
| Tag typography        | `TEXT_DARK`       | `#111827` | Primary tag/label text on canvas |
| Tag typography (muted)| `TEXT_MUTED`      | `#6B7280` | Addresses, pin numbers, secondary annotations |

Rules:

- **Color = state.** Shape and text carry identity; color carries
  condition. Static (non-energized) elements use only the grayscale
  structure tokens. Teal/blue/red appear solely where an energization
  state can later be applied by the simulator (CD4.*).
- **Contrast.** All text meets WCAG AA against the canvas: `TEXT_DARK`
  on `CANVAS` ≈ 15.9:1, `TEXT_MUTED` on `CANVAS` ≈ 4.8:1, white on
  `ACTIVE_TEAL` ≈ 4.6:1, white on `FAULT_RED` ≈ 5.9:1.

## 2. Typography

- Tags, addresses, and ST expressions render in a clean monospace stack:
  `font-family="ui-monospace, 'Cascadia Mono', Consolas, monospace"`.
- Sizes: 13px labels, 11px pin/secondary text, 15px block titles.
- No text smaller than 11px — readability over density.

## 3. Layout conventions per network type

- **NWL (LD/FBD):** Left power rail as a vertical dark bar; contacts and
  coils as fixed-size cells on a column grid; FB instances as titled
  boxes with named pins left/right; wires as orthogonal dark polylines.
- **CFC:** Elements placed at their stored coordinates (scaled from the
  sheet grid); wires routed orthogonally between pin anchor points.
- **SFC:** Steps as rounded rectangles; the **initial step carries a
  double border**; transitions as horizontal short bars; action blocks
  attached to the right of steps; branch/divergence lines drawn with
  orthogonal connectors.
- **Device tree:** Indented hierarchy with `└`/`├`-style connectors and
  per-node type badges (PLC, fieldbus, axis).

## 4. Simulator seams (mandatory)

Every rendered element that maps to an IR object carries deterministic
attributes so the Day-1 simulator (CD4.*) can animate energization
**without re-rendering** the SVG:

- Nodes (contacts, coils, blocks, steps, …): `data-sim-node-id`
- Wires/pins: `data-sim-wire-id`
- Tags / variables / actions: `data-sim-tag`

IDs and tags come verbatim from `open_co3.ir.graphs` and are stable
across runs (deterministic `node_id` / `wire_id` / `tag` values, schema
version `0.1`). Renderers must not invent IDs.

## 5. Hard technical requirements

1. **Pure stdlib** — SVG is emitted as escaped XML text; no third-party
   libraries, Pyodide-ready.
2. **Every file ≤ 400 LOC** under `src/open_co3/render/` (enforced by
   `tests/test_architecture.py`).
3. **One-way DAG:** `render/` imports ONLY from `ir/` (plus stdlib).
4. **All text XML-escaped** (`&`, `<`, `>`, `"`, `'`) — tags are
   untrusted input data and must never break out of the SVG document
   (XSS guard, verified by `tests/test_svg_render.py`).
5. **Deterministic output:** byte-identical SVG for identical input
   project; no timestamps, no `id()`, no unordered iteration in output.
6. **ASCII-only synthetic fixtures** in tests; real `Samples/` stay
   gitignored.
