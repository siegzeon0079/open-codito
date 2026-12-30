"""``open-co3`` command line entry point."""

from __future__ import annotations

import pathlib
import sys

from .. import __version__
from ..inspect import inspect_path
from ..ir.models import ProjectSummary
from ..ir.serialize import dump_json, write_json
from .formatters import print_report

USAGE = "open-co3 [--version] [--json] [-o OUT.json] [--nwl [POU_NAME]] <file_or_dir> [...]"


def _parse_args(argv: list[str]) -> tuple[bool, bool, str, str, list[str]]:
    """Split manual-style CLI args into (json_mode, dump_nwl, nwl_filter, out_path, targets)."""
    dump_nwl = False
    nwl_filter = ""
    json_mode = False
    out_path = ""
    raw_args: list[str] = []
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--json":
            json_mode = True
        elif arg in ("-o", "--output") and i + 1 < len(argv):
            out_path = argv[i + 1]
            i += 2
            continue
        elif arg == "--nwl":
            dump_nwl = True
            if i + 1 < len(argv) and not pathlib.Path(argv[i + 1]).exists() and not argv[i + 1].startswith("-"):
                nwl_filter = argv[i + 1]
                i += 2
                continue
        else:
            raw_args.append(arg)
        i += 1
    return json_mode, dump_nwl, nwl_filter, out_path, raw_args


def main(argv: list[str] | None = None) -> int:
    """CLI entry point (``open-co3`` console script)."""
    if argv is None:
        argv = sys.argv
    if len(argv) < 2:
        print(USAGE, file=sys.stderr)
        return 1
    if "--version" in argv[1:]:
        print(f"open-co3 {__version__}")
        return 0

    json_mode, dump_nwl, nwl_filter, out_path, raw_args = _parse_args(argv)

    targets: list[pathlib.Path] = []
    for arg in raw_args:
        tp = pathlib.Path(arg)
        if tp.is_dir():
            targets.extend(sorted(f for f in tp.iterdir() if f.is_file()))
        else:
            targets.append(tp)

    all_summaries: list[ProjectSummary] = []
    for fp in targets:
        try:
            all_summaries.extend(inspect_path(fp))
        except Exception as exc:
            print(f"[FAIL] {fp.name}: {exc}", file=sys.stderr)
            return 1

    if json_mode:
        text = dump_json(all_summaries)
        if out_path:
            write_json(out_path, all_summaries)
        else:
            print(text)
        return 0

    print_report(all_summaries, dump_nwl=dump_nwl, nwl_filter=nwl_filter)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
