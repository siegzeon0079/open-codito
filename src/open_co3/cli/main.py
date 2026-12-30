"""``open-co3`` command line entry point."""

from __future__ import annotations

import pathlib
import sys

from .. import __version__
from ..fbs import is_fbs_root
from ..inspect import inspect_path
from ..ir.models import ProjectSummary
from ..ir.serialize import dump_json, write_json
from ..xref import build_xref
from .formatters import print_report, print_xref

USAGE = (
    "open-co3 [--version] [--json] [-o OUT.json] [--nwl [POU_NAME]] "
    "[--recover-strings] [--xref] <file_or_dir> [...]"
)


def _parse_args(argv: list[str]) -> tuple[bool, bool, str, str, bool, bool, list[str]]:
    """Split manual-style CLI args.

    Returns ``(json_mode, dump_nwl, nwl_filter, out_path, recover_strings,
    xref_mode, targets)``.
    """
    dump_nwl = False
    nwl_filter = ""
    json_mode = False
    out_path = ""
    recover_strings = False
    xref_mode = False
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
        elif arg == "--recover-strings":
            recover_strings = True
        elif arg == "--xref":
            xref_mode = True
        else:
            raw_args.append(arg)
        i += 1
    return json_mode, dump_nwl, nwl_filter, out_path, recover_strings, xref_mode, raw_args


def _expand_dir(tp: pathlib.Path) -> list[pathlib.Path]:
    """Expand a directory target: plain files plus FBS project roots."""
    targets: list[pathlib.Path] = []
    for entry in sorted(tp.iterdir()):
        if entry.is_file() or (entry.is_dir() and is_fbs_root(entry)):
            targets.append(entry)
    return targets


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

    json_mode, dump_nwl, nwl_filter, out_path, recover_strings, xref_mode, raw_args = _parse_args(argv)

    targets: list[pathlib.Path] = []
    for arg in raw_args:
        tp = pathlib.Path(arg)
        if tp.is_dir():
            if is_fbs_root(tp):
                targets.append(tp)
            else:
                targets.extend(_expand_dir(tp))
        else:
            targets.append(tp)

    all_summaries: list[ProjectSummary] = []
    for fp in targets:
        try:
            all_summaries.extend(inspect_path(fp, recover_strings=recover_strings))
        except Exception as exc:
            print(f"[FAIL] {fp.name}: {exc}", file=sys.stderr)
            return 1

    xref = build_xref(all_summaries) if xref_mode else None

    if json_mode:
        if out_path:
            write_json(out_path, all_summaries, xref=xref)
        else:
            print(dump_json(all_summaries, xref=xref))
        return 0

    print_report(all_summaries, dump_nwl=dump_nwl, nwl_filter=nwl_filter)
    if xref is not None:
        print_xref(xref)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
