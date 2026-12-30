#!/usr/bin/env python3
"""Parallel (ProcessPoolExecutor) sample runner over the binary corpus.

PASS  = inspected cleanly (parsed and/or classified with warnings)
SKIP  = not a CODESYS format at all (``UnsupportedFormatError``) — reported,
        never counted as a failure of the inspector itself
FAIL  = any unexpected exception (a real bug)

Discovers files recursively (``rglob``) so the sorted subfolders under
``Samples/`` (v23/, v3_unencrypted/, v3_export/, plcopen_xml/,
compiled_libs/, edge_cases/, v3_encrypted/) are all covered; paths are
printed relative to the root, e.g. ``v3_unencrypted/xxx.project``.

Usage: python3 scripts/test_samples.py [Samples/] [| tail -n N]
"""

from __future__ import annotations

import concurrent.futures
import pathlib
import sys
import time

from open_co3.detect import UnsupportedFormatError
from open_co3.inspect import inspect_path


def check_file(path_str: str) -> tuple[str, str]:
    """Worker: inspect one sample file (runs in a separate process).

    Returns ``(status, detail)`` — ``detail`` never contains the file name;
    the parent composes the deterministic root-relative display path.
    """
    path = pathlib.Path(path_str)
    try:
        summaries = inspect_path(path)
    except UnsupportedFormatError:
        return ("SKIP", "not a CODESYS format (classified, skipped)")
    except Exception as exc:
        return ("FAIL", f"{type(exc).__name__}: {exc}")
    detail = " + ".join(s.format_kind for s in summaries) or "?"
    warns = sum(len(s.warnings) for s in summaries)
    note = f" ({warns} warnings)" if warns else ""
    return ("PASS", f"{detail}{note}")


def main() -> int:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("Samples")
    files = sorted(f for f in root.rglob("*") if f.is_file())
    if not files:
        print(f"No sample files found under {root}", file=sys.stderr)
        return 1

    t0 = time.perf_counter()
    results: list[tuple[str, str]] = []
    with concurrent.futures.ProcessPoolExecutor() as executor:
        for fp, (status, detail) in zip(
            files, executor.map(check_file, (str(f) for f in files), chunksize=1), strict=True
        ):
            results.append((status, detail))
            print(f"[{status}] {fp.relative_to(root).as_posix()}: {detail}")
    runtime = time.perf_counter() - t0

    n_pass = sum(1 for s, _ in results if s == "PASS")
    n_skip = sum(1 for s, _ in results if s == "SKIP")
    n_fail = sum(1 for s, _ in results if s == "FAIL")

    print()
    print(f"Samples: {n_pass}/{len(results)} PASS, {n_skip} skipped, {n_fail} failed "
          f"({runtime:.1f}s, {len(files)} files, ProcessPoolExecutor)")
    return 1 if n_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
