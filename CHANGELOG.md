# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to [Semantic Versioning](https://semver.org/).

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
