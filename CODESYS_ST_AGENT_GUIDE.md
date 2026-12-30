# Layer 3 — ST agent guide (IEC 61131-3 text bodies)

Working guide for AI agents (and humans) reading, cross-referencing or
writing about **Structured Text** through `open-co3`. Layer 1
(`docs/codesys_format.md`) covers the containers; Layer 2
(`CODESYS_LADDER_FBD_SPEC.md`) covers graphic bodies.

## What the inspector captures

For every POU (program / function block / function, plus FBS OOP
members), `PouInfo` carries:

- `raw_decl` / parsed `variables` — one `VarDecl(name, data_type,
  scope, initial, comment)` per declaration, with scopes `VAR`,
  `VAR_INPUT`, `VAR_OUTPUT`, `VAR_IN_OUT`, `VAR_GLOBAL`, `VAR_TEMP`,
  `VAR_EXTERNAL`;
- `st_code` — the body text for ST and IL POUs (PLCopen `<ST>`/`<IL>`
  bodies, `TextLines`/`TextBlobForSerialisation` blobs in V3 ZIPs, the
  `.exp` body after the `(* @END_DECLARATION := '0' *)` marker, FBS
  `.st` files);
- GVLs (`ProjectSummary.gvls`), DUTs (`duts`), task call lists
  (`tasks[].calls`) and libraries.

The xref vocabulary covers the IEC 61131-3 keyword set including OOP
(`EXTENDS`, `IMPLEMENTS`, `PUBLIC`, `PRIVATE`, `PROTECTED`, `FINAL`,
`ABSTRACT`, `SUPER`, `THIS`, `REF`, `REFERENCE`) and the elementary
types.

## How `--xref` classifies ST references

`open_co3.xref` (`open-co3 --xref`, or the `xref` key of `--json`)
indexes every symbol as `read` / `write` / `call`:

- Statements are split once on `:=`. A simple LHS (including `FOR
  i := …`) records a **write**; only the RHS is then scanned, so
  `x := x + 1` records `x` as **both write and read**, while
  `FOR i := 0 TO 10 DO` records `i` as **write only**.
- String literals (`'…'` with `''` escapes, `"…"` with `""` escapes)
  are stripped before tokenizing — message text never masquerades as
  identifiers. Comments (`(* … *)`, `// …`) are stripped first.
- Any identifier followed by `(` is a **call**; dotted paths
  (`fbIn.doMove`) index both the full path and the base segment.
- Task call lists classify their callees as `call` at `TASK:<name>`;
  NWL contacts/coils, CFC in/out variables, SFC transition conditions
  and action targets are classified from the graph dicts (Layer 2).
- Declared-but-unreferenced symbols are flagged `unused: true`.

Current limitation worth knowing when you author fixtures: the keyword
and type skip-sets are **uppercase**. ST is case-insensitive by
specification, but `if`/`then` in lowercase would be indexed as symbol
reads. Write keywords uppercase (conventional ST style anyway) and
classification is exact.

## OOP and SoftMotion surfaces

- FBS projects expose methods, actions, properties, interfaces and
  transitions as their own POU views; inheritance vocabulary
  (`EXTENDS`/`IMPLEMENTS`) is part of the keyword set, so member
  references classify normally.
- SoftMotion / device I/O **channel names** surface wherever they are
  already part of the IR — symbol-configuration GVLs and device paths.
  `SMC_*` function-block instances appear as `fb_calls` with the
  deterministic node ids of Layer 2. Address-level channel mappings are
  not extracted by the lower layers yet; do not invent them.

## Agent recipes

```bash
open-co3 --json --xref project.project > payload.json   # full index
open-co3 --xref Samples/v23/                            # per-dir report
open-co3 --recover-strings sp13_downgrade.project       # advisory notes
open-co3 --svg out_svg Samples/                         # ISA-101 SVGs
open-co3 --nwl FB_Lifter Samples/                       # LD topology dump
```

- **SP13 blanks**: when `st_code` is empty and `--recover-strings`
  prints advisory fragments, treat them as *hints about what existed*,
  never as recovered code. Do not fabricate bodies to fill the gaps.
- **Determinism**: `node_id`/`wire_id`/`tag` (Layer 2) and the JSON
  schema (`0.1`, documented key-by-key in
  `open_co3.ir.serialize.PAYLOAD_SCHEMA_V01`) are stable across runs —
  safe to cite in reports, diffs and tests.
- **Directory targets** recurse into subdirectories but stop at
  `.fbsproj` / `.fbslib` roots, so a mixed corpus inspects as intended.
- The **web viewer** (`web/`, deployed to GitHub Pages) runs the same
  engine in Pyodide: `applySimOverlay` is the seam a future simulator
  will drive (Layer 2).

## Authoring rules for fixtures and demos

All synthetic fixtures, demos and tag names must be **English-only
ASCII** (see `AGENTS.md`): identifiers, comments, string literals and
file names. Real `Samples/` stay git-ignored; unit tests build their
fixtures in code, never from vendor files.
