# AGENTS.md — open-codito / open-co3

Guidance for AI coding agents (and humans) working in this repository.

## What this is

`open-co3` is a **clean-room, pure-stdlib** offline inspector for CODESYS
industrial automation files:

- CODESYS **V3** PLCopen XML (TC6 v2.0/v2.01): ST, SFC, CFC, LD/FBD, GVLs,
  Tasks, Libraries, ProjectStructure.
- CODESYS **V3** unencrypted ZIP containers (`.project`, `.compiled-library`,
  `.package`): object tree, NWL (LD/FBD/IL), CFC, SFC, ST text blobs,
  string/schema tables (0x28092002).
- CODESYS **V2.3** binary `.pro` / `.exp` files.
- **Symbol configuration** XML and various fallback/archive formats,
  including UTF-16 `.opt` option files (classified with warnings, never hard
  failures).

Everything must keep working on **Python >= 3.11 with zero runtime
dependencies**.

## Hard rules

1. **Branch-only rule**: all code work happens on feature branches.
   Never commit code to, merge into, or tag `main`.
2. **400 LOC ceiling**: every file under `src/open_co3/**/*.py` must stay at
   or below **400 lines of code**. `tests/test_architecture.py` enforces
   this — run it before committing.
3. **One-way import DAG** (also enforced by tests):
   `cli`/`inspect` → `xml`/`v3`/`v23` → `detect`/`iec_decl` → `ir`.
   Lower layers must never import higher layers; same-layer imports are
   allowed but must stay acyclic (only leaf modules like `v3.guids`).
4. **Determinism**: `node_id`, `wire_id`, `tag` values produced by
   `open_co3.ir.graphs` must be stable across runs (no `id()`, no hashing of
   unordered data, no wall-clock in outputs). The JSON schema is
   **versioned `0.1`** — bump it only deliberately.
5. **Clean-room provenance**: never decompile vendor tooling or paste
   vendor-licensed code. `codesys_proto.py` (git-ignored) is the verified
   107/107 reference prototype the modules were extracted from.
6. **Samples/ are binary fixtures, git-ignored.** Never commit them. Tests
   that need binary data use synthetic English-only fixtures built in code
   (see `tests/`). The sample runner treats non-CODESYS side files (e.g.
   a `.dbc`) as explicit skips, never as inspector failures.
7. **Strict standards adherence**: never diverge from the governing
   standards (**IEC 61131-3:2013**, **ISA-101.01**, **ANSI/ISA-5.1**) in
   renderers or decoders without explicit confirmation first.
8. **Inspection visibility principle**: no block, variable, or transition
   may remain hidden behind another block (even when CODESYS IDE initially
   stores pin-attached variables behind a block).

## Workflow

```
pip install -e . --no-build-isolation --quiet
ruff check
pytest -q
python3 scripts/test_samples.py Samples/ | tail -n 20
```

`scripts/test_samples.py` runs the CLI over every real sample in parallel
(`ProcessPoolExecutor`) and expects **0 failures** (parsed or
classified-with-warning files count as PASS; non-CODESYS side files are
reported as skips).

- New CLI output features: update `src/open_co3/cli/formatters.py`,
  `--json` schema, and `tests/test_cli_json.py`.
- New format support: new module in `src/open_co3/v3/` or `v23/`, plus a
  test with a synthetic fixture.
- Keep `docs/TODO.md` (CD1.*–CD4.*) updated with roadmap progress.

## Documentation / Reference Guides

- Layer 1 formats: [`docs/codesys_format.md`](docs/codesys_format.md).
- Layer 2 graph IR and simulator seams:
  [`docs/CODESYS_LADDER_FBD_SPEC.md`](docs/CODESYS_LADDER_FBD_SPEC.md).
- Layer 3 ST and IL authoring:
  [`docs/CODESYS_ST_AGENT_GUIDE.md`](docs/CODESYS_ST_AGENT_GUIDE.md).
- Layer 3 LD/FBD/CFC/SFC authoring and rendering:
  [`docs/CODESYS_GRAPHICAL_SPEC.md`](docs/CODESYS_GRAPHICAL_SPEC.md).

## Reference document integrity

- `docs/design_guidelines.md` SHA-256:
  `075a9d40e53c84ef3db8ccea3377dd5795fdef2cea57978b3ea157804281c186`

## Style

- Ruff with `line-length = 120`, `target-version = py311`
  (see `pyproject.toml`). No `# noqa` without a comment explaining why.
- Type hints everywhere; `from __future__ import annotations` at the top.
- Public API: each package re-exports its main names in `__init__.py`.
