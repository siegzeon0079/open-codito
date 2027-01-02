"""Human-readable output formatters for the ``open-co3`` CLI."""

from __future__ import annotations

from typing import Any

from ..ir.models import PouInfo, ProjectSummary

XREF_LIST_LIMIT = 40


def print_nwl_details(pou: PouInfo) -> None:
    """Print the LD/NWL topology of one POU (used by ``--nwl``)."""
    if not pou.nwl:
        return
    print(f"       === LD/NWL Topology: {pou.name} ({pou.nwl['mode']}, {pou.nwl['networks']} nets) ===")
    for net in pou.nwl.get("network_details", []):
        title_line = " ".join(net["title"].splitlines()) if net["title"] else ""
        hdr = f"       Net {net['index']:02d}" + (f": {title_line}" if title_line else "")
        print(hdr)
        for rung in net["rungs"]:
            print(f"         Rung: {rung}")
        if net["contacts"]:
            cstr = ", ".join(f"{c['operand']}[{c['kind']}]" for c in net["contacts"])
            print(f"         Contacts ({len(net['contacts'])}): {cstr}")
        if net["coils"]:
            kstr = ", ".join(f"{c['operand']}[{c['kind']}]" for c in net["coils"])
            print(f"         Coils ({len(net['coils'])}): {kstr}")
        if net["parallel_branches"]:
            bstr = ", ".join(f"{b['mode']}({len(b['branches'])})" for b in net["parallel_branches"])
            print(f"         Branches: {bstr}")
        for fb in net["fb_calls"]:
            ins = ", ".join(f"{k}={v}" for k, v in fb["inputs"].items())
            outs = ", ".join(f"{k}->{v}" for k, v in fb["outputs"].items())
            print(f"         FB {fb['instance'] or '?'}:{fb['box_type']} IN({ins}) OUT({outs})")

def print_cfc_details(pou: PouInfo) -> None:
    """Print the CFC block/wire topology of one POU (used by ``--nwl``)."""
    if not pou.cfc:
        return
    blocks = pou.cfc.get("blocks") or []
    wires = pou.cfc.get("wires") or []
    in_vars = pou.cfc.get("inVariables") or []
    out_vars = pou.cfc.get("outVariables") or []
    comments = pou.cfc.get("comments") or []
    print(
        f"       === CFC Topology: {pou.name} "
        f"({len(blocks)} blocks, {len(wires)} wires, {len(in_vars)} in, {len(out_vars)} out) ==="
    )
    for b in blocks:
        inst = b.get("instanceName") or "?"
        btype = b.get("typeName") or "?"
        ins = ", ".join(b.get("inputs") or [])
        outs = ", ".join(b.get("outputs") or [])
        io_idx = set(b.get("inout_inputs") or [])
        io_tag = f" INOUT={sorted(io_idx)}" if io_idx else ""
        print(f"         Block [{b.get('localId')}] {inst}:{btype} IN({ins}) OUT({outs}){io_tag}")
    for w in wires:
        print(f"         Wire {w.get('from_id')}.{w.get('from_pin')} -> {w.get('to_id')}.{w.get('to_pin')}")
    for c in comments:
        first_line = " ".join(str(c).splitlines())[:96]
        if first_line:
            print(f"         Comment: {first_line}")


def print_sfc_details(pou: PouInfo) -> None:
    """Print the SFC step/transition/jump topology of one POU (used by ``--nwl``)."""
    if not pou.sfc:
        return
    steps = pou.sfc.get("steps") or []
    trans = pou.sfc.get("transitions") or []
    jumps = pou.sfc.get("jumps") or []
    print(
        f"       === SFC Topology: {pou.name} "
        f"({len(steps)} steps, {len(trans)} transitions, {len(jumps)} jumps) ==="
    )
    for st in steps:
        init = " [INIT]" if (st.get("initial") or st.get("init")) else ""
        acts = st.get("actions") or []
        astr = (
            ", ".join(f"{a.get('qualifier') or 'N'}:{a.get('target') or a.get('name')}" for a in acts)
            if acts
            else ""
        )
        tail = f" Actions({astr})" if astr else ""
        print(f"         Step {st.get('name')}{init}{tail}")
    for tr in trans:
        cond = " ".join(str(tr.get("condition") or "").splitlines())
        print(f"         Trans {tr.get('name') or '?'}: {cond}")
    for jmp in jumps:
        target = jmp.get("target") if isinstance(jmp, dict) else str(jmp)
        print(f"         Jump -> {target}")
    for name, rec in sorted((pou.sfc.get("action_bodies") or {}).items()):
        lang = rec.get("language") or "?"
        snippet = " ".join(str(rec.get("st_code") or "").splitlines())[:72]
        tail = f": {snippet}" if snippet else ""
        print(f"         ActionBody {name} [{lang}]{tail}")
    for name, rec in sorted((pou.sfc.get("transition_bodies") or {}).items()):
        lang = rec.get("language") or "?"
        snippet = " ".join(str(rec.get("st_code") or "").splitlines())[:72]
        tail = f": {snippet}" if snippet else ""
        print(f"         TransBody {name} [{lang}]{tail}")



def print_report(
    summaries: list[ProjectSummary],
    dump_nwl: bool = False,
    nwl_filter: str = "",
) -> None:
    """Print the default human-readable report for all parsed views."""
    for s in summaries:
        gvl_tags = sum(len(v) for v in s.gvls.values())
        print(
            f"[PASS] {s.source:62s} | {s.format_kind:20s} | "
            f"IDE={s.ide_version or '-':26s} | "
            f"POUs={len(s.pous):2d} DUTs={len(s.duts):1d} GVLs={len(s.gvls):1d}({gvl_tags:2d}) "
            f"Tasks={len(s.tasks):1d} Libs={len(s.libraries):2d}"
        )
        devices = s.meta.get("devices") or []
        if devices:
            names = [
                str(d.get("name") or "") if isinstance(d, dict) else str(d)
                for d in devices
            ]
            print(f"       Devices: {', '.join(n for n in names if n)}")
        if s.meta.get("oop_members"):
            okinds: dict[str, int] = {}
            for om in s.meta["oop_members"]:
                okinds[om["kind"]] = okinds.get(om["kind"], 0) + 1
            ostr = ", ".join(f"{k}:{v}" for k, v in sorted(okinds.items()))
            print(f"       OOP: {len(s.meta['oop_members'])} members ({ostr})")
        if s.meta.get("visualizations"):
            vnames = s.meta["visualizations"]
            gtl = s.meta.get("global_text_list_count")
            gtl_txt = f", GlobalTextList={gtl}" if gtl is not None else ""
            vhead = ", ".join(vnames[:5]) if isinstance(vnames, list) else str(vnames)
            print(f"       Visus: {len(vnames)} ({vhead}{'...' if len(vnames) > 5 else ''}){gtl_txt}")
        for t in s.tasks:
            if s.format_kind == "v3_zip_project":
                core = f" core={t.core}" if t.core else ""
                print(
                    f"       Task {t.name:24s} ({t.kind or '-':10s} {t.interval or '-':8s} "
                    f"prio={t.priority or '-'}{core}) calls={t.calls}"
                )
        if s.format_kind == "v3_zip_compiled_lib":
            pinfo = s.meta.get("project_info") or {}
            if pinfo:
                title = pinfo.get("title") or "-"
                ver = f" v{pinfo['version']}" if pinfo.get("version") else ""
                comp = f" by {pinfo['company']}" if pinfo.get("company") else ""
                ns = f" [ns={pinfo['defaultnamespace']}]" if pinfo.get("defaultnamespace") else ""
                print(f"       LibInfo: {title}{ver}{comp}{ns}")
            lm_b = s.meta.get("languagemodel_bytes", 0)
            langs: dict[str, int] = {}
            for p in s.pous:
                langs[p.language] = langs.get(p.language, 0) + 1
            lstr = ", ".join(f"{k}:{v}" for k, v in sorted(langs.items()))
            lmd_cnt = s.meta.get("lmd_docs_symbols", 0)
            lmd_txt = f", lmd_docs={lmd_cnt} symbols" if lmd_cnt else ""
            print(f"       CompiledLib: {len(s.pous)} POUs ({lstr}), languagemodel={lm_b:,} B (encrypted){lmd_txt}")
            if lmd_cnt:
                for p in s.pous[:8]:
                    print(
                        f"       POU {p.name:28s} ({p.pou_type:14s} / {p.language:3s}) "
                        f"vars={len(p.variables):2d} [from __lmd__]"
                    )
                if len(s.pous) > 8:
                    print(f"       ... +{len(s.pous) - 8} more POUs")
        else:
            for p in s.pous[:8]:
                extra = ""
                if p.language == "ST":
                    extra = f"{len(p.st_code.splitlines())} lines ST"
                elif p.nwl:
                    nc = f" ({p.nwl['nc_contacts']} NC)" if p.nwl["nc_contacts"] else ""
                    extra = (
                        f"{p.nwl['networks']} nets | "
                        f"{p.nwl['contacts']} contacts{nc}, {p.nwl['coils']} coils, "
                        f"{p.nwl['branches']} branches, {p.nwl['fb_calls']} FBs, "
                        f"{p.nwl['boxes']} boxes"
                    )
                elif p.language == "SFC" and p.sfc:
                    extra = (
                        f"{len(p.sfc['steps'])} steps, {len(p.sfc['transitions'])} trans, "
                        f"{len(p.sfc['jumps'])} jumps"
                    )
                elif p.language == "CFC" and p.cfc:
                    extra = (
                        f"{len(p.cfc['blocks'])} blocks, {len(p.cfc['wires'])} wires "
                        f"(collapsed {p.cfc['connectors_collapsed']} connectors)"
                    )
                print(
                    f"       POU {p.name:28s} ({p.pou_type:13s} / {p.language:3s}) "
                    f"vars={len(p.variables):2d} | {extra}"
                )
            if len(s.pous) > 8 and not dump_nwl:
                print(f"       ... +{len(s.pous) - 8} more POUs")
            if dump_nwl:
                for p in s.pous:
                    if nwl_filter and nwl_filter.lower() not in p.name.lower():
                        continue
                    if p.nwl:
                        print_nwl_details(p)
                    if p.cfc:
                        print_cfc_details(p)
                    if p.sfc:
                        print_sfc_details(p)
        for w in s.warnings:
            print(f"       WARN: {w}")

    print(f"\nSummary: {len(summaries)} project views parsed cleanly (0 failures).")


def print_xref(xref: dict[str, Any]) -> None:
    """Print the human-readable cross-reference report (``--xref``)."""
    stats = xref.get("stats", {})
    symbols: dict[str, Any] = xref.get("symbols", {})
    print(
        f"\nCross-Reference: {stats.get('symbols', 0)} symbols, "
        f"{stats.get('references', 0)} references, {stats.get('unused', 0)} unused "
        f"({stats.get('projects', 0)} projects)"
    )
    for name in sorted(symbols)[:XREF_LIST_LIMIT]:
        entry = symbols[name]
        counts: dict[str, int] = {}
        for ref in entry.get("refs", []):
            counts[ref["kind"]] = counts.get(ref["kind"], 0) + int(ref.get("count", 0))
        kinds = " ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "no refs"
        decl = ", ".join(entry.get("declared_in", [])) or "(undeclared)"
        flag = " [UNUSED]" if entry.get("unused") else ""
        print(f"  {name:32s} {kinds:18s} declared: {decl}{flag}")
    hidden = len(symbols) - XREF_LIST_LIMIT
    if hidden > 0:
        print(f"  ... +{hidden} more symbols")
    unused_names = [n for n in sorted(symbols) if symbols[n].get("unused")]
    if unused_names:
        print(f"  Unused declarations ({len(unused_names)}): {', '.join(unused_names)}")
