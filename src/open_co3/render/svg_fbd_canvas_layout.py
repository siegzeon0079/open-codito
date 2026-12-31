"""Deterministic pure-geometry layout for the FBD signal-flow canvas."""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from .svg_fbd_layout import _measure

MARGIN, BAND_HEADER, CARD_HDR, ROW_H = 24.0, 38.0, 22.0, 18.0
NODE_GAP, COL_GAP_MIN, COMP_GAP, PILL_H, PILL_GAP, FLAG_GAP = 24.0, 36.0, 26.0, 24.0, 10.0, 6.0
_LIT_NUM = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_LIT_TYPE = re.compile(r"^(?:[A-Za-z_]\w*|\d+)#")
_OUT_PINS = ("Q", "ET", "CV", "Done", "Busy", "Active", "Error", "ErrorID", "Valid", "CommandAborted")
def _norm(value: Any) -> str:
    return str(value or "").strip()
def _literal(name: str) -> bool:
    return not name or name[0] in ("'", '"') or name.upper() in ("TRUE", "FALSE") or bool(
        _LIT_NUM.match(name) or _LIT_TYPE.match(name))
def _clip(text: str, limit: int = 30) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."
def _tree_size(tree: list[Any]) -> tuple[float, float]:
    dims = [_measure(r) for r in tree if isinstance(r, dict)]
    max_w = max((d[0] for d in dims), default=0.0)
    cur_y = 20.0 + sum(max(d[1], 36.0) + 22.0 for d in dims)
    if not dims:
        return 320.0, 80.0
    return max(360.0, float(math.ceil(20.0 + max_w + 42.0))), max(92.0, float(math.ceil(cur_y)))
def _tree_io(tree: list[Any], alias_map: dict[str, str]) -> tuple[set[str], set[str]]:
    reads, writes = set(), set()
    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        kind = node.get("kind")
        if kind == "operand":
            name = _norm(node.get("name"))
            if name and not _literal(name):
                reads.add(alias_map.get(name, name))
        elif kind == "assign":
            target = _norm(node.get("target"))
            if target and not _literal(target):
                writes.add(alias_map.get(target, target))
        elif kind == "box":
            pins = {_norm(i.get("pin")) for i in node.get("outputs") or [] if isinstance(i, dict)}
            for item in node.get("outputs") or []:
                target = _norm(item.get("target")) if isinstance(item, dict) else ""
                if target and not _literal(target):
                    writes.add(alias_map.get(target, target))
            instance = _norm(node.get("instance"))
            for pin in (pins | set(_OUT_PINS)) if instance else set():
                if pin and pin.upper() not in {"IN", "PT", "CLK", "PV", "EN"}:
                    writes.add(alias_map.get(f"{instance}.{pin}", f"{instance}.{pin}"))
        if kind in ("gate", "box"):
            for item in node.get("inputs") or []:
                walk(item.get("node") if isinstance(item, dict) and "node" in item else item)
        if kind in ("assign", "branch"):
            walk(node.get("input"))
        if kind == "branch":
            for item in node.get("targets") or []:
                walk(item)
    walk(tree)
    return reads, writes
def _badge_text(prefix: str, nets: list[int]) -> str:
    return f"{prefix} " + ",".join(f"N{n}" for n in nets) if nets else ""
def _alias_map(graph: dict[str, Any]) -> dict[str, str]:
    direct = {a["target"]: a["source"] for a in graph.get("collapsed_aliases") or []}
    resolved: dict[str, str] = {}
    for target in direct:
        cur, seen = target, set()
        while cur in direct and cur not in seen:
            seen.add(cur)
            cur = direct[cur]
        resolved[target] = cur
    return resolved
def _make_rows(latches, flags, badges):
    rows = [{"kind": "latch", "signal": _norm(la.get("var")), "text": f"\u21ba {_norm(la.get('var'))}"}
            for la in latches]
    for badge in badges:
        sig = _norm(badge.get("signal"))
        if badge.get("exec_in_nets"):
            rows.append({"kind": "exec", "signal": sig, "text": f"{sig} {_badge_text('<-', badge['exec_in_nets'])}"})
        if badge.get("exec_out_nets"):
            rows.append({"kind": "exec", "signal": sig, "text": f"{sig} {_badge_text('->', badge['exec_out_nets'])}"})
    rows += [{"kind": "flag", "signal": _norm(f.get("signal")), "reason": _norm(f.get("reason")),
              "text": f"{_norm(f.get('signal'))} [{_norm(f.get('reason'))}]"} for f in flags]
    return rows
def _node_base(net_idx: int, title: str, tree: list[Any], rows: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    iw, ih = _tree_size(tree)
    w = max([iw, *(min(520.0, len(r["text"]) * 6.4 + 28.0) for r in rows)])
    return {"kind": kind, "net_idx": net_idx, "title": title, "fbd_tree": tree, "w": w,
            "h": CARD_HDR + ih + len(rows) * ROW_H, "inner_w": iw, "inner_h": ih, "rows": rows}
def _pill(signal: str, kind: str, badge: str, x: float, y: float) -> dict[str, Any]:
    label = _clip(signal, 28)
    w = max(108.0, len(label) * 6.4 + 24.0 + (len(badge) * 5.8 + 12.0 if badge else 0.0))
    return {"kind": kind, "signal": signal, "label": label, "badge": badge, "x": x, "y": y, "w": w, "h": PILL_H}
def _clean_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, y in points:
        pt = (round(x, 1), round(y, 1))
        if not out or out[-1] != pt:
            out.append(pt)
    return out + out[-1:] if len(out) == 1 else out
def _layout_component(
    comp: dict[str, Any], graph: dict[str, Any], alias_map: dict[str, str], comp_x: float, comp_top: float
) -> tuple[dict[str, Any], float]:
    networks = [n for n in comp.get("networks") or [] if isinstance(n, dict)]
    nodes: dict[int, dict[str, Any]] = {}
    io: dict[int, tuple[set[str], set[str]]] = {}
    for net in networks:
        idx = int(net.get("net_idx") or 0)
        tree = net.get("fbd_tree") or []
        io[idx] = _tree_io(tree, alias_map)
        latches = [la for la in comp.get("self_latches") or [] if la.get("net_idx") == idx]
        nodes[idx] = _node_base(idx, _norm(net.get("title")), tree, _make_rows(latches, [], []), "wired")
    edges = [e for e in comp.get("edges") or [] if e.get("writer_net") in nodes and e.get("reader_net") in nodes]
    ranks = {idx: 1 for idx in nodes}
    for edge in sorted(edges, key=lambda e: (e["writer_net"], e["reader_net"], e["signal"])):
        ranks[edge["reader_net"]] = max(ranks[edge["reader_net"]], ranks[edge["writer_net"]] + 1)
    max_rank = max(ranks.values(), default=1)
    groups: dict[int, list[int]] = {r: [] for r in range(1, max_rank + 1)}
    for idx in sorted(nodes):
        groups[ranks[idx]].append(idx)
    ordered: dict[int, list[int]] = {}
    centers: dict[int, float] = {}
    for rank in range(1, max_rank + 1):
        def bary(idx: int, rk: int = rank) -> tuple[float, int]:
            preds = [e for e in edges if e["reader_net"] == idx and ranks[e["writer_net"]] < rk]
            return sum(centers.get(e["writer_net"], 0.0) for e in preds) / len(preds) if preds else 0.0, idx
        ordered[rank] = sorted(groups[rank], key=bary)
        cur = 0.0
        for idx in ordered[rank]:
            nodes[idx]["_rel_y"] = cur
            centers[idx] = cur + nodes[idx]["h"] / 2.0
            cur += nodes[idx]["h"] + NODE_GAP
    exec_map = {_norm(b.get("signal")): b for b in comp.get("exec_badges") or []}
    inputs = [str(s) for s in comp.get("external_inputs") or []]
    outputs = [str(s) for s in comp.get("external_outputs") or []]
    comp_writes = set().union(*(v[1] for v in io.values())) if io else set()
    alias_outputs: list[tuple[str, str]] = []
    seen_out = set(outputs)
    for alias in graph.get("collapsed_aliases") or []:
        source = alias_map.get(alias.get("target"), _norm(alias.get("source")))
        target = _norm(alias.get("target"))
        if target and target not in seen_out and (source in comp_writes or source in outputs):
            alias_outputs.append((target, source))
            seen_out.add(target)
    outputs += [t for t, _ in alias_outputs]
    wires: list[dict[str, Any]] = []
    for edge in edges:
        wires.append({"kind": "wire", "signal": _norm(edge["signal"]), "src_net": edge["writer_net"],
                      "dst_net": edge["reader_net"], "src_col": ranks[edge["writer_net"]],
                      "dst_col": ranks[edge["reader_net"]]})
    for sig in inputs:
        targets = [idx for idx in sorted(nodes) if sig in io[idx][0]] or ([ordered[1][0]] if ordered.get(1) else [])
        wires.extend({"kind": "input", "signal": sig, "src_col": 0, "dst_col": ranks[idx], "dst_net": idx}
                     for idx in targets)
    for sig in outputs:
        source = next((src for tgt, src in alias_outputs if tgt == sig), sig)
        srcs = [idx for idx in sorted(nodes) if source in io[idx][1]]
        if not srcs and ordered.get(max_rank):
            srcs = [ordered[max_rank][-1]]
        wires.extend({"kind": "output", "signal": sig, "source_signal": source, "src_col": ranks[idx],
                      "dst_col": max_rank + 1, "src_net": idx} for idx in srcs)
    wires.sort(key=lambda w: (w["src_col"], w["dst_col"], w["kind"], w["signal"],
                              w.get("src_net", 0), w.get("dst_net", 0)))
    n_gutters = max_rank + 1
    gutter_wires: list[list[int]] = [[] for _ in range(n_gutters)]
    for wi, wire in enumerate(wires):
        wire["_gutters"] = ([wire["src_col"]] if wire["dst_col"] == wire["src_col"] + 1
                            else [wire["src_col"], wire["dst_col"] - 1])
        for g in wire["_gutters"]:
            gutter_wires[g].append(wi)
    gutter_w = [max(COL_GAP_MIN, 16.0 + 12.0 * len(gw)) for gw in gutter_wires]
    in_pills = [_pill(sig, "input", _badge_text("<-", (exec_map.get(sig) or {}).get("exec_in_nets") or []), 0, 0)
                for sig in inputs]
    out_pills = []
    for sig in outputs:
        source = next((src for tgt, src in alias_outputs if tgt == sig), sig)
        badge = _badge_text("->", (exec_map.get(source) or {}).get("exec_out_nets") or [])
        out_pills.append(_pill(sig, "output", badge, 0, 0))
    col_w = [max((p["w"] for p in in_pills), default=0.0)]
    col_w += [max((nodes[i]["w"] for i in ordered[r]), default=0.0) for r in range(1, max_rank + 1)]
    col_w += [max((p["w"] for p in out_pills), default=0.0)]
    col_left, gutter_left = [0.0] * (max_rank + 2), [0.0] * n_gutters
    cursor = comp_x
    col_left[0] = cursor
    cursor += col_w[0]
    for g in range(n_gutters):
        gutter_left[g] = cursor
        cursor += gutter_w[g]
        col_left[g + 1] = cursor
        cursor += col_w[g + 1]
    content_w = cursor - comp_x
    for r in range(1, max_rank + 1):
        for idx in ordered[r]:
            nodes[idx]["x"] = col_left[r] + (col_w[r] - nodes[idx]["w"]) / 2.0
    flag_pills: list[dict[str, Any]] = []
    fx, fy = comp_x, comp_top
    wrap_w = max(content_w, 360.0)
    for flag in comp.get("signal_flags") or []:
        sig, reason = _norm(flag.get("signal")), _norm(flag.get("reason"))
        label = f"{_clip(sig, 28)} [{reason}]"
        w = len(label) * 6.2 + 26.0
        if fx > comp_x and fx + w > comp_x + wrap_w:
            fx, fy = comp_x, fy + PILL_H + FLAG_GAP
        flag_pills.append({"kind": "flag", "signal": sig, "reason": reason, "label": label, "badge": "",
                           "x": fx, "y": fy, "w": w, "h": PILL_H})
        fx += w + FLAG_GAP
    flags_h = (fy - comp_top + PILL_H + 8.0) if flag_pills else 0.0
    long_wires = [wi for wi, w in enumerate(wires) if len(w["_gutters"]) == 2]
    corridor_h = 18.0 + 10.0 * len(long_wires) if long_wires else 0.0
    inner_top = comp_top + flags_h + corridor_h + (8.0 if flags_h else 0.0)
    for r in range(1, max_rank + 1):
        for idx in ordered[r]:
            nodes[idx]["y"] = inner_top + nodes[idx]["_rel_y"]
            nodes[idx]["anchor_y"] = nodes[idx]["y"] + CARD_HDR + nodes[idx]["inner_h"] / 2.0
    for i, pill in enumerate(in_pills):
        pill["x"], pill["y"] = col_left[0], inner_top + i * (PILL_H + PILL_GAP)
    for i, pill in enumerate(out_pills):
        pill["x"], pill["y"] = col_left[max_rank + 1], inner_top + i * (PILL_H + PILL_GAP)
    channel_x = {(wi, g): gutter_left[g] + gutter_w[g] * (pos + 1) / (len(gw) + 1)
                 for g, gw in enumerate(gutter_wires) for pos, wi in enumerate(gw)}
    lane_y = {wi: inner_top - 12.0 - pos * 10.0 for pos, wi in enumerate(long_wires)}
    routed: list[dict[str, Any]] = []
    for wi, wire in enumerate(wires):
        if wire["kind"] == "input":
            pill = next(p for p in in_pills if p["signal"] == wire["signal"])
            dst = nodes[wire["dst_net"]]
            x1, y1, x2, y2 = pill["x"] + pill["w"], pill["y"] + pill["h"] / 2.0, dst["x"], dst["anchor_y"]
        elif wire["kind"] == "output":
            pill = next(p for p in out_pills if p["signal"] == wire["signal"])
            src = nodes[wire["src_net"]]
            x1, y1, x2, y2 = src["x"] + src["w"], src["anchor_y"], pill["x"], pill["y"] + pill["h"] / 2.0
        else:
            src, dst = nodes[wire["src_net"]], nodes[wire["dst_net"]]
            x1, y1, x2, y2 = src["x"] + src["w"], src["anchor_y"], dst["x"], dst["anchor_y"]
        if len(wire["_gutters"]) == 1:
            ch = channel_x[(wi, wire["src_col"])]
            pts = [(x1, y1), (ch, y1), (ch, y2), (x2, y2)]
        else:
            ch1, ch2 = channel_x[(wi, wire["src_col"])], channel_x[(wi, wire["dst_col"] - 1)]
            ly = lane_y[wi]
            pts = [(x1, y1), (ch1, y1), (ch1, ly), (ch2, ly), (ch2, y2), (x2, y2)]
        routed.append({"kind": wire["kind"], "signal": wire["signal"], "points": _clean_points(pts),
                       "src_net": wire.get("src_net"), "dst_net": wire.get("dst_net"),
                       "channel_x": channel_x[(wi, wire["_gutters"][0])]})
    junctions: list[dict[str, Any]] = []
    fan = Counter((w["src_net"], w["signal"]) for w in routed if w["kind"] == "wire")
    for (src_idx, sig), count in sorted(fan.items()):
        if count > 1:
            node = nodes[src_idx]
            junctions.append({"x": round(node["x"] + node["w"], 1), "y": round(node["anchor_y"], 1), "signal": sig})
    in_counts = Counter(w["signal"] for w in wires if w["kind"] == "input")
    for sig, count in sorted(in_counts.items()):
        if count > 1:
            pill = next(p for p in in_pills if p["signal"] == sig)
            junctions.append({"x": round(pill["x"] + pill["w"], 1),
                              "y": round(pill["y"] + pill["h"] / 2.0, 1), "signal": sig})
    positioned = [nodes[idx] for idx in sorted(nodes)]
    for node in positioned:
        node.pop("_rel_y", None)
    pills = in_pills + out_pills
    bottom = max([*(n["y"] + n["h"] for n in positioned), *(p["y"] + p["h"] for p in pills + flag_pills)],
                 default=inner_top) + 14.0
    badges = [{"kind": "exec", "signal": p["signal"], "text": p["badge"], "x": p["x"], "y": p["y"],
               "w": p["w"], "h": p["h"]} for p in pills if p["badge"]]
    return {"nodes": positioned, "wires": routed, "junctions": junctions, "terminals": pills,
            "flags": flag_pills, "badges": badges, "content_w": content_w, "bottom": bottom}, bottom
def _place_grid(items: list[dict[str, Any]], cursor_y: float, *, gap_y: float = 22.0) -> float:
    cell_w, row_y = max(n["w"] for n in items), cursor_y
    for start in range(0, len(items), 2):
        row = items[start:start + 2]
        row_h = max(n["h"] for n in row)
        for col, node in enumerate(row):
            node["x"], node["y"] = MARGIN + 12.0 + col * (cell_w + 32.0), row_y
        row_y += row_h + gap_y
    return row_y - gap_y + 14.0
def layout_fbd_flow_canvas(graph: dict[str, Any]) -> dict[str, Any]:
    """Compute deterministic 2D placement for the wired, standalone and EXECUTE bands."""
    alias_map = _alias_map(graph)
    bands, wires, junctions, terminals, flags, badges = [], [], [], [], [], []
    nodes: list[dict[str, Any]] = []
    cursor_y, right_max = MARGIN, MARGIN + 320.0
    if graph.get("wired_components"):
        band_top, cursor_y = cursor_y, cursor_y + BAND_HEADER
        comp_x = MARGIN + 12.0
        for comp in graph["wired_components"]:
            result, bottom = _layout_component(comp, graph, alias_map, comp_x, cursor_y)
            nodes += result["nodes"]
            wires += result["wires"]
            junctions += result["junctions"]
            terminals += result["terminals"]
            flags += result["flags"]
            badges += result["badges"]
            right_max = max([right_max, comp_x + result["content_w"] + 12.0,
                             *(p["x"] + p["w"] for p in result["flags"] + result["terminals"])])
            cursor_y = bottom + COMP_GAP
        bands.append({"kind": "wired", "title": "Signal Flow", "x": MARGIN, "y": band_top,
                      "w": max(360.0, right_max - MARGIN), "h": cursor_y - band_top - COMP_GAP + 10.0})
    if graph.get("standalone_networks"):
        band_top, cursor_y = cursor_y, cursor_y + BAND_HEADER
        items = []
        for entry in graph["standalone_networks"]:
            rows = _make_rows(entry.get("self_latches") or [], entry.get("signal_flags") or [],
                              entry.get("exec_badges") or [])
            items.append(_node_base(int(entry.get("net_idx") or 0), _norm(entry.get("title")),
                                    entry.get("fbd_tree") or [], rows, "standalone"))
        cursor_y = _place_grid(items, cursor_y)
        nodes += items
        right_max = max(right_max, max(n["x"] + n["w"] for n in items))
        bands.append({"kind": "standalone", "title": "Standalone Networks", "x": MARGIN, "y": band_top,
                      "w": max(360.0, right_max - MARGIN), "h": cursor_y - band_top})
    if graph.get("execute_blocks"):
        band_top, cursor_y = cursor_y, cursor_y + BAND_HEADER
        items = []
        for block in graph["execute_blocks"]:
            raw = _norm(block.get("st_snippet"))
            shown = [_clip(line, 84) for line in (raw.replace("\t", "  ").splitlines() or [""])]
            foot = f"reads: {_clip(', '.join(map(str, block.get('reads') or [])), 56)}  "
            foot += f"writes: {_clip(', '.join(map(str, block.get('writes') or [])), 56)}"
            w = max(300.0, min(640.0, max((len(s) for s in shown), default=0) * 6.3 + 32.0,
                               len(foot) * 6.0 + 32.0))
            items.append({"kind": "execute", "net_idx": int(block.get("net_idx") or 0),
                          "title": _norm(block.get("title")) or "EXECUTE", "st_lines": shown,
                          "st_snippet": raw, "reads": block.get("reads") or [],
                          "writes": block.get("writes") or [], "footer": foot, "w": w,
                          "h": CARD_HDR + 12.0 + len(shown) * 15.0 + 22.0})
        cursor_y = _place_grid(items, cursor_y)
        nodes += items
        right_max = max(right_max, max(n["x"] + n["w"] for n in items))
        bands.append({"kind": "execute", "title": "EXECUTE (ST)", "x": MARGIN, "y": band_top,
                      "w": max(360.0, right_max - MARGIN), "h": cursor_y - band_top})
    width = float(math.ceil(max(320.0, right_max + MARGIN)))
    height = float(math.ceil(max(160.0, cursor_y + MARGIN)))
    for band in bands:
        band["w"] = max(band["w"], width - 2.0 * MARGIN)
    return {"width": width, "height": height, "bands": bands, "nodes": nodes, "wires": wires,
            "junctions": junctions, "junction_dots": junctions, "terminals": terminals,
            "signal_flags": flags, "badges": badges}
layout_fbd_canvas = layout_fbd_flow_canvas
