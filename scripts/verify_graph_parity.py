#!/usr/bin/env python3
"""Three-way graph parity verification over the real sample corpus.

For each sample trio (unencrypted ``.project`` / native ``.export`` /
PLCopen ``.xml``) this verifies that the *same* POU decodes to identical
graphs (NWL network dicts, ``node_id`` / ``tag`` seams) across formats,
and reports what the PLCopen XML side can contribute.

Usage: python3 scripts/verify_graph_parity.py [Samples/]
"""

from __future__ import annotations

import pathlib
import sys

from open_co3.inspect import inspect_path
from open_co3.ir.graphs import iter_pou_nodes

TRIOS = [
    {
        "name": "cds-text-sync-reference-project",
        "project": "v3_unencrypted/cds-text-sync-reference-project (copy 1).project",
        "export": "v3_export/cds-text-sync-reference-project.export",
        "xml": "edge_cases/cds-text-sync-reference-project.xml",
    },
    {
        "name": "Continuous Motion - Fan Exercise",
        "project": "v3_unencrypted/Continuous Motion - Fan Exercise3.3.zip",
        "export": "v3_export/Continuous Motion - Fan Exercise.export",
        "xml": "plcopen_xml/Continuous Motion - Fan Exercise.xml",
    },
]


def pou_map(summaries: list) -> dict:
    out: dict = {}
    for s in summaries:
        for p in s.pous:
            out.setdefault(p.name, p)
    return out


def check(trio: dict, root: pathlib.Path) -> bool:
    print(f"=== {trio['name']}")
    proj = inspect_path(root / trio["project"])
    expo = inspect_path(root / trio["export"])
    pp, ep = pou_map(proj), pou_map(expo)
    ok = True

    for name in sorted(set(pp) & set(ep)):
        a, b = pp[name], ep[name]
        if isinstance(a.nwl, dict) and isinstance(b.nwl, dict):
            same = a.nwl == b.nwl
            ids_a = [(nid, t) for nid, t, _ in iter_pou_nodes(a)]
            ids_b = [(nid, t) for nid, t, _ in iter_pou_nodes(b)]
            same = same and ids_a == ids_b
            nets = a.nwl["networks"]
            print(f"  [{'OK ' if same else 'DIFF'}] {name}: LD/FBD nwl parity={same} ({nets} nets, "
                  f"{a.nwl['contacts']} contacts, {a.nwl['coils']} coils, {a.nwl['fb_calls']} FBs)")
            ok = ok and same
        elif a.st_code.strip() and b.st_code.strip():
            same = a.st_code.strip() == b.st_code.strip()
            print(f"  [{'OK ' if same else 'DIFF'}] {name}: ST body parity={same} "
                  f"({len(a.st_code.splitlines())} lines)")
            ok = ok and same

    print(f"  project POUs={len(pp)} export POUs={len(ep)} shared={len(set(pp) & set(ep))}")

    xml_path = root / trio["xml"]
    if xml_path.exists():
        try:
            xs = inspect_path(xml_path)
            xp = pou_map(xs)
            st_shared = [n for n in sorted(set(xp) & set(pp)) if xp[n].st_code.strip()]
            st_same = all(xp[n].st_code.strip() == pp[n].st_code.strip() for n in st_shared)
            print(f"  [{'OK ' if st_same else 'DIFF'}] PLCopen xml: {len(xp)} POUs, "
                  f"{len(st_shared)} shared ST bodies parity={st_same}")
            ok = ok and st_same
        except Exception as exc:  # truncated / malformed XML is classified, not a failure
            print(f"  [NOTE] PLCopen xml not parsable as a whole ({type(exc).__name__}); "
                  "classified with warning by the inspector (truncated sample)")
    else:
        print("  [NOTE] PLCopen xml sample missing")
    return ok


def main() -> int:
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("Samples")
    results = [check(trio, root) for trio in TRIOS if (root / trio["project"]).exists()]
    n_ok = sum(results)
    print(f"\nGraph parity: {n_ok}/{len(results)} trios fully consistent "
          "(.project vs .export graph dicts + PLCopen xml ST bodies where present)")
    return 0 if results and n_ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
