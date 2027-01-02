# open-codito — agent instructions

You are working on `open-co3`, a clean-room, pure-stdlib (Python >= 3.11,
zero runtime dependencies) offline inspector for CODESYS V2.3 / V3 project,
library and PLCopen XML files.

## Ground rules

- **Branch-only rule**: do all work and commits on feature branches. Never
  commit code to, merge into, or tag `main`.
- **400 LOC ceiling** per file under `src/open_co3/`, enforced by
  `tests/test_architecture.py`.
- **One-way import DAG**: `cli` → `xml`/`v3`/`v23` → `detect`/`iec_decl` →
  `ir`. Never import upward.
- **Deterministic output**: stable `node_id`/`wire_id`/`tag`; JSON schema
  version `0.1`; no timestamps or `id()` in serialized data.
- **Clean-room**: no vendor code, no decompilation. The git-ignored
  `codesys_proto.py` is the verified reference prototype.
- `Samples/` is git-ignored binary fixtures; unit tests use synthetic
  English-only fixtures.

## Verification gate (must pass before any commit)

```bash
pip install -e . --no-build-isolation --quiet && ruff check --quiet && pytest -q && python3 scripts/test_samples.py Samples/ | tail -n 20
```

Expect ruff clean, all pytest suites green, and 107/107 samples PASS.

See `AGENTS.md`, `docs/TODO.md` (CD1.*–CD4.* roadmap) and `CHANGELOG.md` for
details.

## CODESYS reference guides

- File formats and detection:
  [`docs/codesys_format.md`](../docs/codesys_format.md).
- Structured Text and IL:
  [`docs/CODESYS_ST_AGENT_GUIDE.md`](../docs/CODESYS_ST_AGENT_GUIDE.md).
- LD, FBD, CFC and SFC authoring/rendering:
  [`docs/CODESYS_GRAPHICAL_SPEC.md`](../docs/CODESYS_GRAPHICAL_SPEC.md).
- Graph IR and simulator seams:
  [`docs/CODESYS_LADDER_FBD_SPEC.md`](../docs/CODESYS_LADDER_FBD_SPEC.md).
