"""Pure-data FBD signal-flow graph builder (no SVG / UI concerns)."""

from __future__ import annotations

import re
from typing import Any

_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_TYPED_RE = re.compile(r"^(?:[A-Za-z_]\w*|\d+)#")
_BOOL_GATES = frozenset({"&", ">=1", "=1"})
_EXCLUDED_DOT_PINS = frozenset({"IN", "PT", "CLK", "PV", "EN"})
_STD_OUTPUT_PINS = ("Q", "ET", "CV", "Done", "Busy", "Active", "Error", "ErrorID", "Valid", "CommandAborted")
_ST_KEYWORDS = frozenset({
    "PROGRAM", "FUNCTION", "FUNCTION_BLOCK", "METHOD", "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT",
    "VAR_TEMP", "VAR_GLOBAL", "VAR_EXTERNAL", "END_VAR", "CONSTANT", "RETAIN", "PERSISTENT", "TYPE",
    "END_TYPE", "STRUCT", "END_STRUCT", "ENUM", "END_ENUM", "IF", "THEN", "ELSIF", "ELSE", "END_IF",
    "FOR", "TO", "BY", "DO", "END_FOR", "WHILE", "END_WHILE", "REPEAT", "UNTIL", "CASE", "OF", "END_CASE",
    "RETURN", "EXIT", "TRUE", "FALSE", "AND", "OR", "XOR", "NOT", "MOD", "BOOL", "BYTE", "WORD", "DWORD",
    "LWORD", "SINT", "INT", "DINT", "LINT", "USINT", "UINT", "UDINT", "ULINT", "REAL", "LREAL", "TIME",
    "DATE", "TOD", "DT", "STRING", "WSTRING", "ANY", "AT", "REF", "THIS", "SUPER", "ELSEIF",
    # IEC 61131-3 IL opcodes (excluded from EXECUTE / 2D Flow Reads/Writes summaries)
    "LD", "LDN", "ST", "STN", "ANDN", "ORN", "XORN", "ADD", "SUB", "MUL", "DIV",
    "EQ", "NE", "GT", "GE", "LT", "LE", "CAL", "CALC", "CALCN", "JMP", "JMPC", "JMPCN",
    "RET", "RETC", "RETCN",
})
_ST_IDENT_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*")
_ST_ASSIGN_RE = re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_]\w*(?:\.[A-Za-z0-9_]\w*)*)\s*:=")
_ST_TYPED_RE = re.compile(r"(?:[A-Za-z_]\w*\#|\d+\#)[^\s,;()]+")
_ST_STRING_RE = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
_BIT_SLICE_RE = re.compile(r"^(.+)\.\d+$")


def _norm(value: Any) -> str:
    return str(value or "").strip()


def _is_literal(name: str) -> bool:
    if not name or name[0] in ("'", '"') or name.upper() in ("TRUE", "FALSE"):
        return True
    return bool(_NUM_RE.match(name) or _TYPED_RE.match(name))


def _collect_operand_names(node: Any, out: set[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_operand_names(item, out)
    elif isinstance(node, dict):
        if node.get("kind") == "operand":
            name = _norm(node.get("name"))
            if name:
                out.add(name)
            return
        for value in node.values():
            _collect_operand_names(value, out)


def _walk_network(
    node: Any, reads: set[str], writes: set[str], synthetic: set[str], operand_refs: set[str]
) -> None:
    rest = (reads, writes, synthetic, operand_refs)
    if isinstance(node, list):
        for item in node:
            _walk_network(item, *rest)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("kind")
    if kind == "operand":
        name = _norm(node.get("name"))
        if name and not _is_literal(name):
            reads.add(name)
    elif kind == "gate":
        for child in node.get("inputs") or []:
            _walk_network(child, *rest)
    elif kind == "box":
        for item in node.get("inputs") or []:
            child = item.get("node") if isinstance(item, dict) and "node" in item else item
            _walk_network(child, *rest)
        items = [
            (_norm(i.get("pin")), _norm(i.get("target"))) if isinstance(i, dict) else (_norm(i), "")
            for i in (node.get("outputs") or [])
        ]
        for _, target in items:
            if target and not _is_literal(target):
                writes.add(target)
        listed, instance = {pin for pin, _ in items if pin}, _norm(node.get("instance"))
        if instance:
            for pin in set(listed) | set(_STD_OUTPUT_PINS):
                if not pin or pin.upper() in _EXCLUDED_DOT_PINS:
                    continue
                dotted = f"{instance}.{pin}"
                if pin in listed or dotted in operand_refs:
                    writes.add(dotted)
                    synthetic.add(dotted)
        for extra in node.get("eno_targets") or []:
            target = extra if isinstance(extra, str) else (
                _norm(extra.get("target") or extra.get("Operand")) if isinstance(extra, dict) else ""
            )
            if target and not _is_literal(target):
                writes.add(target)
    elif kind == "assign":
        target = _norm(node.get("target"))
        if target and not _is_literal(target):
            writes.add(target)
        _walk_network(node.get("input"), *rest)
    elif kind == "branch":
        _walk_network(node.get("input"), *rest)
        for target in node.get("targets") or []:
            _walk_network(target, *rest)


def _alias_candidate(tree: list[Any]) -> tuple[str, str] | None:
    if len(tree) != 1 or not isinstance(tree[0], dict):
        return None
    root, inp = tree[0], tree[0].get("input")
    if root.get("kind") != "assign" or _norm(root.get("op")) or root.get("negated") or _norm(root.get("edge")):
        return None
    if not isinstance(inp, dict) or inp.get("kind") != "operand" or inp.get("negated") or _norm(inp.get("edge")):
        return None
    source, target = _norm(inp.get("name")), _norm(root.get("target"))
    if not source or not target or source == target or _is_literal(source) or _is_literal(target):
        return None
    return source, target


def _execute_snippet(tree: list[Any]) -> str:
    for root in tree:
        if isinstance(root, dict) and root.get("kind") == "box" and _norm(root.get("name")).upper() == "EXECUTE":
            return _norm(root.get("st_snippet"))
    return ""


def _parse_st(snippet: str) -> tuple[list[str], list[str]]:
    cleaned = re.sub(r"\(\*.*?\*\)|//.*", " ", snippet, flags=re.DOTALL)
    cleaned = _ST_TYPED_RE.sub(" ", _ST_STRING_RE.sub(" ", cleaned))
    writes: set[str] = set()
    excluded: list[tuple[int, int]] = []
    for match in _ST_ASSIGN_RE.finditer(cleaned):
        name = match.group(1)
        excluded.append((match.start(1), match.end(1)))
        if name.upper() not in _ST_KEYWORDS and not cleaned[: match.start(1)].rstrip().endswith(("(", ",")):
            writes.add(name)
    reads = {
        m.group(0) for m in _ST_IDENT_RE.finditer(cleaned)
        if not any(a <= m.start() and m.end() <= b for a, b in excluded)
        and m.group(0).upper() not in _ST_KEYWORDS and not _is_literal(m.group(0))
    }
    return sorted(reads), sorted(writes)


def _self_latch_vars(tree: list[Any], alias_map: dict[str, str]) -> list[str]:
    found: set[str] = set()

    def expr_hits(node: Any, target: str, branch_expr: Any) -> bool:
        if not isinstance(node, dict):
            return False
        kind, resolved = node.get("kind"), alias_map.get(_norm(node.get("name")), _norm(node.get("name")))
        if kind == "operand":
            return resolved == target
        if kind == "gate":
            return _norm(node.get("op")) in _BOOL_GATES and any(
                expr_hits(ch, target, branch_expr) for ch in node.get("inputs") or []
            )
        if kind == "branch_ref" and branch_expr is not None:
            return expr_hits(branch_expr, target, None)
        return kind == "assign" and expr_hits(node.get("input"), target, branch_expr)

    def scan(node: Any, branch_expr: Any = None) -> None:
        if isinstance(node, list):
            for item in node:
                scan(item, branch_expr)
        elif isinstance(node, dict):
            kind = node.get("kind")
            if kind == "assign":
                target = alias_map.get(_norm(node.get("target")), _norm(node.get("target")))
                if target and expr_hits(node.get("input"), target, branch_expr):
                    found.add(target)
            elif kind == "branch":
                for child in node.get("targets") or []:
                    scan(child, node.get("input"))
            elif kind in ("gate", "box"):
                for item in node.get("inputs") or []:
                    child = item.get("node") if kind == "box" and isinstance(item, dict) and "node" in item else item
                    scan(child, branch_expr)

    scan(tree)
    return sorted(found)


def build_fbd_flow_graph(pou: dict[str, Any], *, max_wire_fanout: int = 4) -> dict[str, Any]:
    """Build a deterministic pure-data signal-flow graph for one FBD POU dict."""
    pou_name = _norm(pou.get("name") or pou.get("pou_name"))
    nwl = pou.get("nwl") if isinstance(pou.get("nwl"), dict) else pou
    nets = [n for n in ((nwl.get("network_details") if isinstance(nwl, dict) else None) or []) if isinstance(n, dict)]
    records: list[dict[str, Any]] = []
    exec_raw: list[dict[str, Any]] = []
    operand_refs: set[str] = set()
    for pos, net in enumerate(nets):
        tree = net.get("fbd_tree") or []
        if not isinstance(tree, list) or not tree:
            continue
        net_idx = net.get("index") if isinstance(net.get("index"), int) else pos + 1
        title = _norm(net.get("title"))
        snippet = _execute_snippet(tree)
        if snippet:
            exec_raw.append({"net_idx": net_idx, "scan": pos, "title": title, "st_snippet": snippet})
            continue
        _collect_operand_names(tree, operand_refs)
        records.append({"net_idx": net_idx, "scan": pos, "title": title, "tree": tree})
    for rec in records:
        reads, writes, synthetic = set(), set(), set()
        _walk_network(rec["tree"], reads, writes, synthetic, operand_refs)
        rec.update({"reads_raw": reads, "writes_raw": writes, "synthetic": synthetic,
                    "alias": _alias_candidate(rec["tree"])})
    writers_raw: dict[str, set[int]] = {}
    for rec in records:
        for var in rec["writes_raw"]:
            writers_raw.setdefault(var, set()).add(rec["net_idx"])
    direct_alias: dict[str, str] = {}
    candidates_by_target: dict[str, dict[str, Any]] = {}
    for rec in records:
        cand = rec["alias"]
        if cand and writers_raw.get(cand[1]) == {rec["net_idx"]}:
            direct_alias[cand[1]] = cand[0]
            candidates_by_target[cand[1]] = rec
    alias_map: dict[str, str] = {}
    collapsed_aliases: list[dict[str, Any]] = []
    collapsed_nets: set[int] = set()
    for rec in records:
        cand = rec["alias"]
        if not cand or candidates_by_target.get(cand[1]) is not rec:
            continue
        root, seen = cand[1], set()
        while root in direct_alias and root not in seen:
            seen.add(root)
            root = direct_alias[root]
        if root in direct_alias or root == cand[1]:
            continue
        alias_map[cand[1]] = root
        collapsed_nets.add(rec["net_idx"])
        collapsed_aliases.append({"net_idx": rec["net_idx"], "source": cand[0], "target": cand[1]})
    alias_sources = {_norm(a["source"]) for a in collapsed_aliases}
    alias_leaves: dict[str, set[str]] = {}
    for alias in collapsed_aliases:
        target = _norm(alias["target"])
        if target and target not in alias_sources:
            root = alias_map.get(target, _norm(alias["source"]))
            alias_leaves.setdefault(root, set()).add(target)
    bit_producers = {
        v for rec in records if rec["net_idx"] not in collapsed_nets
        for v in rec["writes_raw"] if "." not in v
    }
    for rec in records:
        rec["reads_raw"] = {
            m.group(1) if (m := _BIT_SLICE_RE.match(v)) and m.group(1) in bit_producers else v
            for v in rec["reads_raw"]
        }
    logic: list[dict[str, Any]] = []
    for rec in records:
        if rec["net_idx"] in collapsed_nets:
            continue
        latches = [{"net_idx": rec["net_idx"], "var": v} for v in _self_latch_vars(rec["tree"], alias_map)]
        logic.append({
            "net_idx": rec["net_idx"], "scan": rec["scan"], "title": rec["title"], "tree": rec["tree"],
            "reads": {alias_map.get(v, v) for v in rec["reads_raw"]},
            "writes": {alias_map.get(v, v) for v in rec["writes_raw"]},
            "synthetic": {alias_map.get(v, v) for v in rec["synthetic"]}, "self_latches": latches,
        })
    logic.sort(key=lambda r: r["scan"])
    by_idx = {r["net_idx"]: r for r in logic}
    writer_map: dict[str, set[int]] = {}
    reader_map: dict[str, set[int]] = {}
    for rec in logic:
        for var in rec["writes"]:
            writer_map.setdefault(var, set()).add(rec["net_idx"])
        for var in rec["reads"]:
            reader_map.setdefault(var, set()).add(rec["net_idx"])
    scan_of = {r["net_idx"]: r["scan"] for r in logic}
    edges: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []
    for var in sorted(set(writer_map) | set(reader_map)):
        writers = sorted(writer_map.get(var, set()), key=lambda n: scan_of[n])
        readers = sorted(reader_map.get(var, set()), key=lambda n: scan_of[n])
        if not writers:
            continue
        fanout = len({r for r in readers if r not in set(writers)})
        multi = len(writers) > 1
        feedback = any(r < w for r in readers for w in writers)
        if multi or feedback or fanout > max_wire_fanout:
            reason = "multi_write" if multi else ("cross_feedback" if feedback else "high_fanout")
            flags.append({"signal": var, "reason": reason, "writers": writers, "writer_nets": list(writers),
                          "readers": readers, "fanout": fanout})
            continue
        for reader in readers:
            if writers[0] < reader:
                edges.append({"signal": var, "writer_net": writers[0], "reader_net": reader, "fanout": fanout})
    edges.sort(key=lambda e: (scan_of[e["writer_net"]], scan_of[e["reader_net"]], e["signal"]))
    flags.sort(key=lambda f: (f["signal"], f["reason"]))
    adjacency: dict[int, set[int]] = {r["net_idx"]: set() for r in logic}
    for edge in edges:
        adjacency[edge["writer_net"]].add(edge["reader_net"])
        adjacency[edge["reader_net"]].add(edge["writer_net"])
    exec_blocks: list[dict[str, Any]] = []
    exec_resolved: list[tuple[int, set[str], set[str]]] = []
    for rec in sorted(exec_raw, key=lambda r: r["scan"]):
        reads, writes = _parse_st(rec["st_snippet"])
        exec_blocks.append({"net_idx": rec["net_idx"], "title": rec["title"],
                            "st_snippet": rec["st_snippet"], "reads": reads, "writes": writes})
        exec_resolved.append((rec["net_idx"], {alias_map.get(v, v) for v in reads},
                              {alias_map.get(v, v) for v in writes}))

    def make_badges(reads: set[str], writes: set[str]) -> list[dict[str, Any]]:
        badges = []
        for var in sorted(reads | writes):
            in_nets = [idx for idx, _, ew in exec_resolved if var in reads and var in ew]
            out_nets = [idx for idx, er, _ in exec_resolved if var in writes and var in er]
            if in_nets or out_nets:
                badges.append({"signal": var, "exec_in_nets": in_nets, "exec_out_nets": out_nets})
        return badges

    visited: set[int] = set()
    comps: list[list[int]] = []
    for rec in logic:
        idx = rec["net_idx"]
        if idx in visited:
            continue
        stack, comp = [idx], []
        visited.add(idx)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in adjacency[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        comp.sort(key=lambda n: scan_of[n])
        comps.append(comp)
    comps.sort(key=lambda c: scan_of[c[0]])
    wired_components: list[dict[str, Any]] = []
    standalone_networks: list[dict[str, Any]] = []
    for comp in comps:
        comp_set = set(comp)
        comp_reads = set().union(*(by_idx[i]["reads"] for i in comp))
        comp_writes = set().union(*(by_idx[i]["writes"] for i in comp))
        comp_synthetic = set().union(*(by_idx[i]["synthetic"] for i in comp))
        comp_edges = [e for e in edges if e["writer_net"] in comp_set and e["reader_net"] in comp_set]
        comp_flags = [f for f in flags if f["signal"] in (comp_reads | comp_writes)]
        comp_latches = [latch for i in comp for latch in by_idx[i]["self_latches"]]
        if len(comp) >= 2:
            physical = {e["signal"] for e in comp_edges}
            live_writes = comp_writes - {s for s in comp_synthetic if s not in reader_map}
            external_inputs = comp_reads - physical - set(writer_map)
            external_outputs = (live_writes - physical) - set(alias_leaves)
            external_outputs |= {t for root, targets in alias_leaves.items()
                                 if root in comp_writes for t in targets}
            wired_components.append({
                "id": f"wc-{comp[0]}", "net_indices": comp,
                "networks": [{"net_idx": i, "title": by_idx[i]["title"], "fbd_tree": by_idx[i]["tree"]} for i in comp],
                "edges": comp_edges, "self_latches": comp_latches,
                "external_inputs": sorted(external_inputs), "external_outputs": sorted(external_outputs),
                "signal_flags": comp_flags, "exec_badges": make_badges(comp_reads, comp_writes)})
        else:
            rec = by_idx[comp[0]]
            standalone_networks.append({"net_idx": rec["net_idx"], "title": rec["title"],
                "fbd_tree": rec["tree"], "self_latches": rec["self_latches"], "signal_flags": comp_flags,
                "exec_badges": make_badges(rec["reads"], rec["writes"])})
    stats = {
        "active_nets": len(logic), "physical_wires": len(edges), "signal_flags": len(flags),
        "collapsed_aliases": len(collapsed_aliases), "self_latches": sum(len(r["self_latches"]) for r in logic),
        "wired_components": len(wired_components), "standalone_networks": len(standalone_networks),
        "execute_blocks": len(exec_blocks)}
    return {"pou_name": pou_name, "max_wire_fanout": max_wire_fanout, "wired_components": wired_components,
            "standalone_networks": standalone_networks, "execute_blocks": exec_blocks,
            "collapsed_aliases": collapsed_aliases, "stats": stats}
