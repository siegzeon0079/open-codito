# Layer 1 — CODESYS file formats (what `open-co3` reads)

This is the ground-floor agent document: what each supported input
*is*, how it is *detected*, and which module *parses* it. Layers 2 and
3 build on this: `docs/CODESYS_LADDER_FBD_SPEC.md` (graph IR + simulator
seams), `CODESYS_ST_AGENT_GUIDE.md` (ST/IL), and
`CODESYS_GRAPHICAL_SPEC.md` (LD/FBD/CFC/SFC authoring and rendering).

Everything here is derived from the observable structure of files and
public documentation — see the clean-room boundaries at the end.

## Detection at a glance

`open_co3.detect` sniffs magic bytes and structure before any parser
runs; `open_co3.inspect` then dispatches to the right module and
produces one `ProjectSummary` per container. Unknown or ambiguous files
are **classified with warnings, never hard-failed** (see Fallbacks).

Agent-facing Layer 3 guides:
[`CODESYS_ST_AGENT_GUIDE.md`](CODESYS_ST_AGENT_GUIDE.md) for ST/IL and
[`CODESYS_GRAPHICAL_SPEC.md`](CODESYS_GRAPHICAL_SPEC.md) for LD/FBD/CFC/SFC.

| Format | Signature | Parser |
| --- | --- | --- |
| PLCopen XML (TC6 v2.0/v2.01) | root `<project>` in `http://www.plcopen.org/xml/tc6_0201` | `open_co3.xml.plcopen` |
| Native V3 `.export` XML | root `<ExportFile>` with `List Name="EntryList"` | `open_co3.xml.native_export` |
| Symbol configuration XML | root `<Symbolconfiguration>` in `urn:CODESYS symbol configuration` | `open_co3.xml.symbol_config` |
| V3 ZIP container (`.project`, `.compiled-library`, `.package`) | ZIP magic + `.meta` object tree | `open_co3.v3.zip_project` / `compiled_lib` |
| FBS tree (`.fbsproj`, `.fbslib`, zipped trees, `.fbslibpack`) | folder or ZIP layout with `ProjectInfo.json` / `.st` objects | `open_co3.fbs` |
| V2.3 binary (`.pro`, `.lib`) | ASCII magic `CoDeSys+` | `open_co3.v23.pro_parser` |
| V2.3 `.exp` export | latin-1 plaintext starting with a POU/GVL/DUT header | `open_co3.v23.exp_parser` |

## CODESYS V3 PLCopen XML

Namespace `http://www.plcopen.org/xml/tc6_0201`. The parser extracts:

- `<pou>` elements (programs, function blocks, functions) with their
  `<interface>` variable lists (all scopes: `localVars`, `inputVars`,
  `outputVars`, `inOutVars`, `tempVars`, `externalVars`);
- bodies: `<ST>` text, `<SFC>` steps/transitions/action blocks, and
  CFC sheets carried in the CODESYS addData namespace
  (`http://www.3s-software.com/plcopenxml/cfc`) with connector
  collapsing and `executionOrderId` sorting. `<LD>`/`<FBD>` bodies are
  labelled by language; full graphic decoding for those comes from the
  native `.export` and binary containers;
- `<instances>` configurations: tasks (name, interval, priority, task
  kind, called POUs), resource-level GVLs, DUTs and library references;
  nested configurations become device paths in `meta.devices`.

## CODESYS V3 unencrypted ZIP containers

`.project`, `.compiled-library` and `.package` files are plain ZIP
archives. `open_co3.v3` decodes them from the stored object graph:

- the `.meta` object tree (object names, parent GUIDs, type GUIDs
  resolved through `open_co3.v3.guids`);
- the `__shared_data_storage_*` string and schema tables;
- object payloads via the `0x28092002` wire deserializer
  (`open_co3.v3.wire`): ST POUs (SP14 `TextLines` and SP19+
  `TextBlobForSerialisation`), NWL (LD/FBD/IL) networks, SP22 LD2
  `LadderDataModel` JSON, CFC sheets (including Page-oriented `CFC_Page`),
  SFC charts, and GVL variants
  (`PersistentVars` and `TaskLocalGVL`);
- compiled libraries: stub POUs with `__lmd__.auxiliary` public
  signatures.

### The SP13 downgrade quirk

Projects saved by a *downgraded* (SP14 → SP13-compatible) export can
carry **blank `TextLines`** even though the code text survived in the
string table. `open_co3.v3.recover` (CLI: `--recover-strings`) scans
those fragments and emits clearly-labelled advisory notes listing the
identifiers and ST fragments it found. It never fabricates or
overwrites parsed code — blanks stay blank, with a warning.

## Native `.export` XML

CODESYS V3 "export" files are XML: an `<ExportFile>` with
`List Name="EntryList"` entries, each a `Single Name="MetaObject"` +
`Single Name="Object"` pair holding the declaration and implementation
text. `open_co3.xml.export_bodies` additionally decodes the graphical
implementation GUIDs (`25e509de-…` NWL LD/FBD, `32d3375e-…` CFC,
`30124a67-…` Page-oriented CFC, `74f81948-…` SFC, `f0fda5b8-…` LD2)
into the **same deterministic graph dicts** as the binary decoders, giving
node-for-node `.project` ↔ `.export` parity
(`scripts/verify_graph_parity.py`).

## Symbol configuration XML

`Symbolconfiguration` documents (per `Symbolconfiguration.xsd`) map to
a GVL per `<Node>`: type names resolve through the `<TypeList>`
`iecname` mapping. `format_kind = "symbol_config_xml"`.

## CODESYS V2.3 binary (`.pro` / `.lib`) and `.exp`

- `.pro` / `.lib`: magic `CoDeSys+`. `open_co3.v23.pro_header` reads
  the header, `pro_parser` the embedded library cache, task
  configuration, GVLs, `VAR_CONFIG`, DUTs and ST POUs; `pro_fbd`
  decodes the multi-network `0x11` FBD/LD section with a bounded
  signature scan.
- `.exp`: latin-1 plaintext export. The declaration/body split is the
  `(* @END_DECLARATION := '0' *)` marker; body language is detected
  from FBD/LD/SFC/CFC/IL section markers, defaulting to ST. Multi-object
  files split at `VAR_GLOBAL`, `TYPE` and POU declarations; a preceding
  `(* @OBJECT := '...' *)` pragma names the associated object, including
  embedded GVLs.

NWL and CFC graph views also have deterministic ST-style lowering through
`nwl_to_st(pou)` and `cfc_to_st(pou)`, respectively.

## File-Based Storage (FBS)

CODESYS 3.5 SP16+ can store projects as folder trees: a `*.fbsproj` (or
`*.fbslib`) directory containing `ProjectInfo.json`, `.st` object
files, GVL/DUT files, OOP members (`.meth`, `.act`, `.prop`, `.itf`,
`.trans`), device and task configuration. `open_co3.fbs` parses folder
trees, zipped trees and `.fbslibpack` bundles; `.fbsws` workspaces are
classified with a warning. **Directory targets recurse into
subdirectories but stop at `.fbsproj` / `.fbslib` roots** so an FBS
project is always inspected as one unit.

## Fallbacks and security

`open_co3.v3.fallback` classifies `.projectarchive` bundles, Git LFS
pointer stubs, 7z/Rar archives, `.compileinfo` string tables and UTF-16
`.opt` option files — with warnings, never crashes.

All archive and XML entry points share the `open_co3.safe_io` guards:
bounded per-member and total decompressed sizes, compression-ratio
(zip-bomb) caps, nesting-depth caps, path-traversal member rejection,
and `reject_unsafe_xml` (no `<!DOCTYPE>`/`<!ENTITY>`, bounded document
size) against XXE and billion-laughs attacks.

## Clean-room boundaries

`open-codito` was written from scratch against the observable structure
of user-provided sample files and public documentation. No vendor tool
was decompiled, disassembled or copied; no vendor binaries are shipped.
`Samples/` (git-ignored, third-party) and `codesys_proto.py` (the
verified local reference prototype) never enter the public repository,
and all unit-test fixtures are synthetic, English-only ASCII built in
code.
