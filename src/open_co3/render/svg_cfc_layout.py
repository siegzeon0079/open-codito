"""Layout, overlap resolution, and obstacle-aware wire routing for CFC SVGs."""

from __future__ import annotations

import itertools
import re
from typing import Any

ROW_H = 24.0
VAR_H = 20.0
VAR_GAP = 4.0
VAR_BLOCK_GAP = 36.0
HDR_H = ROW_H
PIN_H = ROW_H
PIN_TOP = HDR_H
STUB = 12.0
CHANNEL_STEP = 10.0
BACK_TRACK_STEP = 8.0
NEG_R = 3.5
GRID_SCALE_X = 24.0
GRID_SCALE_Y = ROW_H
GRID_THRESHOLD = 250.0
LEFT_OFFSET = 32.0
TOP_OFFSET = 58.0
MAX_SHEET_W = 3600.0
MAX_SHEET_H = 2600.0

_ANON_IN_RE = re.compile(r"^IN(\d+)$", re.IGNORECASE)
_ANON_OUT_RE = re.compile(r"^OUT(\d+)$", re.IGNORECASE)

WireItem = tuple[dict[str, Any], dict[str, Any], dict[str, Any], float, float, float, float]


def var_w(label: str) -> float:
    return max(84.0, min(156.0, len(label) * 7.2 + 18.0))


def block_w(type_name: str, inputs: list[Any], outputs: list[Any]) -> float:
    max_in = max((len(str(p).strip()) for p in inputs), default=0)
    max_out = max((len(str(p).strip()) for p in outputs), default=0)
    min_w = 68.0 if (max_in == 0 and max_out == 0) else 116.0
    needed = max(len(type_name) * 7.6 + 22.0, (max_in + max_out) * 6.4 + 28.0)
    return max(min_w, min(220.0, needed))


def block_h(inputs: list[Any], outputs: list[Any]) -> float:
    pins = max(len(inputs), len(outputs), 1)
    return HDR_H + PIN_H * pins + 2.0


def make_element(kind: str, rec: dict[str, Any], w: float, h: float) -> dict[str, Any]:
    pos = rec.get("pos") or (0, 0)
    return {
        "kind": kind,
        "pos": (float(pos[0]), float(pos[1])),
        "w": w,
        "h": h,
        "label": str(rec.get("expression") or rec.get("typeName") or ""),
        "sub": str(rec.get("instanceName") or ""),
        "call_type": str(rec.get("callType") or ""),
        "inputs": list(rec.get("inputs") or []),
        "outputs": list(rec.get("outputs") or []),
        "negated_inputs": {int(i) for i in (rec.get("negated_inputs") or [])},
        "negated_outputs": {int(i) for i in (rec.get("negated_outputs") or [])},
        "inout_inputs": {int(i) for i in (rec.get("inout_inputs") or [])},
        "negated": bool(rec.get("negated")),
        "sx": 0.0,
        "sy": 0.0,
    }


def is_operator_block(el: dict[str, Any]) -> bool:
    """True for anonymous operator blocks (AND/OR/ADD/...) with no instance-name row."""
    if el.get("call_type", "").lower() == "operator":
        return True
    ins = el.get("inputs") or []
    return not el.get("sub") and bool(ins) and all(not str(p).strip() for p in ins)


def pin_point(el: dict[str, Any], pin: Any, *, out: bool) -> tuple[float, float]:
    """Screen coordinate of an element pin (supports anonymous IN1/IN2/OUT1 pins)."""
    if el["kind"] == "block":
        names = el["outputs"] if out else el["inputs"]
        pin_s = str(pin or "")
        i = 0
        if pin_s and pin_s in names:
            i = names.index(pin_s)
        else:
            m = (_ANON_OUT_RE if out else _ANON_IN_RE).match(pin_s)
            if m:
                idx = int(m.group(1)) - 1
                i = max(0, min(idx, max(0, len(names) - 1)))
        py = el["sy"] + PIN_TOP + PIN_H / 2 + i * PIN_H
        return (el["sx"] + el["w"], py) if out else (el["sx"], py)
    if el["kind"] == "in" and out:
        return el["sx"] + el["w"], el["sy"] + el["h"] / 2
    if el["kind"] == "out" and not out:
        return el["sx"], el["sy"] + el["h"] / 2
    return el["sx"] + el["w"] / 2, el["sy"] + el["h"] / 2


def resolve_block_var_overlaps(els: dict[str, dict[str, Any]]) -> None:
    """Push in/out variable boxes out from behind overlapping CFC blocks."""
    blocks = sorted((e for e in els.values() if e["kind"] == "block"), key=lambda b: b["sx"])
    for e in els.values():
        if e["kind"] not in ("in", "out"):
            continue
        is_in = e["kind"] == "in"
        for b in reversed(blocks) if is_in else blocks:
            if not (e["sy"] < b["sy"] + b["h"] - 2.0 and e["sy"] + e["h"] > b["sy"] + 2.0):
                continue
            if is_in and e["sx"] < b["sx"] + b["w"] - 2.0 and e["sx"] + e["w"] + STUB > b["sx"]:
                e["sx"] = min(e["sx"], b["sx"] - e["w"] - VAR_BLOCK_GAP)
            elif not is_in and e["sx"] < b["sx"] + b["w"] + STUB and e["sx"] + e["w"] > b["sx"] + 2.0:
                e["sx"] = max(e["sx"], b["sx"] + b["w"] + VAR_BLOCK_GAP)
    shift = LEFT_OFFSET - min((e["sx"] for e in els.values()), default=LEFT_OFFSET)
    if shift > 0.0:
        for e in els.values():
            e["sx"] += shift


def resolve_var_overlaps(els: dict[str, dict[str, Any]]) -> None:
    """Prevent stacked in/out variable boxes from colliding vertically."""
    var_ids = [lid for lid, e in els.items() if e["kind"] in ("in", "out")]
    var_ids.sort(key=lambda lid: (els[lid]["sy"], els[lid]["sx"], lid))
    placed: list[dict[str, Any]] = []
    for lid in var_ids:
        cur = els[lid]
        for prev in placed:
            x_overlap = cur["sx"] < prev["sx"] + prev["w"] + 4.0 and prev["sx"] < cur["sx"] + cur["w"] + 4.0
            if x_overlap and cur["sy"] < prev["sy"] + prev["h"] + VAR_GAP:
                cur["sy"] = prev["sy"] + prev["h"] + VAR_GAP
        placed.append(cur)


def _clear_forward_mx(
    src: dict[str, Any],
    dst: dict[str, Any],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    els: dict[str, dict[str, Any]],
) -> float:
    """Choose a forward vertical channel ``mx`` that avoids intermediate boxes on ``y1``/``y2``."""
    mx = (x1 + x2) / 2.0
    lo, hi = x1 + STUB, x2 - STUB
    shifted_for_y2 = False
    for e in els.values():
        if e is src or e is dst:
            continue
        if e["sy"] - 2.0 <= y2 <= e["sy"] + e["h"] + 2.0 and e["sx"] < hi and mx < e["sx"] + e["w"] + STUB:
            mx = min(hi, e["sx"] + e["w"] + STUB)
            shifted_for_y2 = True
    if not shifted_for_y2:
        for e in els.values():
            if e is src or e is dst:
                continue
            if e["sy"] - 2.0 <= y1 <= e["sy"] + e["h"] + 2.0 and e["sx"] + e["w"] > lo and e["sx"] - STUB < mx:
                mx = max(lo, e["sx"] - STUB)
    y_lo, y_hi = min(y1, y2), max(y1, y2)
    mid_obs = [
        e
        for e in els.values()
        if e is not src and e is not dst and e["sy"] + e["h"] > y_lo + 2.0 and e["sy"] < y_hi - 2.0
    ]
    if any(e["sx"] - 4.0 <= mx <= e["sx"] + e["w"] + 4.0 for e in mid_obs):
        cands = [lo, hi]
        for e in mid_obs:
            if lo <= e["sx"] - STUB <= hi:
                cands.append(e["sx"] - STUB)
            if lo <= e["sx"] + e["w"] + STUB <= hi:
                cands.append(e["sx"] + e["w"] + STUB)
        clear = [c for c in cands if not any(e["sx"] - 4.0 <= c <= e["sx"] + e["w"] + 4.0 for e in mid_obs)]
        if clear:
            mx = min(clear, key=lambda c: abs(c - mx))
    return max(lo, min(hi, mx))


def assign_wire_channels(
    wire_items: list[WireItem],
    els: dict[str, dict[str, Any]],
) -> dict[int, float]:
    """Assign distinct obstacle-cleared vertical ``mx`` channels for forward wires."""
    candidates: list[tuple[int, float, float, float, float, float]] = []
    for idx, (_w, src, dst, x1, y1, x2, y2) in enumerate(wire_items):
        if x2 > x1 + 2 * STUB and abs(y2 - y1) > 1.0:
            mx = _clear_forward_mx(src, dst, x1, y1, x2, y2, els)
            candidates.append((idx, mx, x1, y1, x2, y2))

    channels: dict[int, float] = {}
    used: set[int] = set()
    for i, item in enumerate(candidates):
        if i in used:
            continue
        group = [item]
        used.add(i)
        mx0 = item[1]
        for j in range(i + 1, len(candidates)):
            if j in used:
                continue
            other = candidates[j]
            if abs(other[1] - mx0) <= CHANNEL_STEP:
                oy_lo, oy_hi = min(other[3], other[5]), max(other[3], other[5])
                overlaps = any(
                    not (oy_hi + 4.0 < min(g[3], g[5]) or oy_lo - 4.0 > max(g[3], g[5]))
                    for g in group
                )
                if overlaps:
                    group.append(other)
                    used.add(j)

        if len(group) == 1:
            channels[group[0][0]] = group[0][1]
            continue

        def _order_key(g: tuple[int, float, float, float, float, float]) -> tuple[int, float, int]:
            idx_g, _mx, _x1, y1_g, _x2, y2_g = g
            rising = 0 if y2_g < y1_g else 1
            return (rising, y1_g if rising == 0 else -y1_g, idx_g)

        group.sort(key=_order_key)
        center = sum(g[1] for g in group) / len(group)
        half = (len(group) - 1) / 2.0
        for rank, (idx_g, _mx, x1_g, _y1, x2_g, _y2) in enumerate(group):
            target = center + (rank - half) * CHANNEL_STEP
            channels[idx_g] = max(x1_g + STUB, min(x2_g - STUB, target))
    return channels


def assign_back_routes(wire_items: list[WireItem]) -> dict[int, tuple[float, float, float]]:
    """Assign staggered ``(x_out, y_mid, x_in)`` tracks for back-routing wires."""
    routes: dict[int, tuple[float, float, float]] = {}
    in_counts: dict[int, int] = {}
    out_counts: dict[int, int] = {}
    horiz_tracks: list[tuple[float, float, float]] = []

    for idx, (_w, src, dst, x1, _y1, x2, _y2) in enumerate(wire_items):
        if x2 > x1 + 2 * STUB:
            continue
        if src["sy"] + src["h"] + 16.0 < dst["sy"]:
            y_mid = (src["sy"] + src["h"] + dst["sy"]) / 2.0
        elif dst["sy"] + dst["h"] + 16.0 < src["sy"]:
            y_mid = (dst["sy"] + dst["h"] + src["sy"]) / 2.0
        else:
            y_mid = max(src["sy"] + src["h"], dst["sy"] + dst["h"]) + 16.0

        out_rank = out_counts.get(id(src), 0)
        out_counts[id(src)] = out_rank + 1
        in_rank = in_counts.get(id(dst), 0)
        in_counts[id(dst)] = in_rank + 1
        x_out = x1 + STUB + out_rank * BACK_TRACK_STEP
        x_in = x2 - STUB - in_rank * BACK_TRACK_STEP
        x_lo, x_hi = min(x_out, x_in), max(x_out, x_in)

        while any(
            abs(y_mid - ty) < CHANNEL_STEP - 1.0 and not (x_hi < tx1 or x_lo > tx2)
            for ty, tx1, tx2 in horiz_tracks
        ):
            y_mid += CHANNEL_STEP
        horiz_tracks.append((y_mid, x_lo, x_hi))
        routes[idx] = (x_out, y_mid, x_in)
    return routes


def wire_points(
    src: dict[str, Any],
    dst: dict[str, Any],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    mx_override: float | None = None,
    back_override: tuple[float, float, float] | None = None,
) -> list[tuple[float, float]]:
    if x2 > x1 + 2 * STUB:
        if abs(y2 - y1) <= 1.0:
            return [(x1, y1), (x2, y2)]
        mx = mx_override if mx_override is not None else (x1 + x2) / 2
        return [(x1, y1), (x1 + STUB, y1), (mx, y1), (mx, y2), (x2 - STUB, y2), (x2, y2)]
    if back_override is not None:
        x_out, y_mid, x_in = back_override
    else:
        x_out, x_in = x1 + STUB, x2 - STUB
        y_mid = max(src["sy"] + src["h"], dst["sy"] + dst["h"]) + 16.0
    return [(x1, y1), (x_out, y1), (x_out, y_mid), (x_in, y_mid), (x_in, y2), (x2, y2)]


def find_wire_crossings(
    routed: list[tuple[tuple[float, float], list[tuple[float, float]]]],
) -> list[tuple[float, float]]:
    """Return interior 90-degree crossings between distinct-net orthogonal wires."""
    horiz: list[tuple[float, float, float, tuple[float, float]]] = []
    vert: list[tuple[float, float, float, tuple[float, float]]] = []
    for net_key, pts in routed:
        for (ax, ay), (bx, by) in itertools.pairwise(pts):
            if abs(ay - by) <= 0.5 and abs(bx - ax) > 8.0:
                horiz.append((ay, min(ax, bx), max(ax, bx), net_key))
            elif abs(ax - bx) <= 0.5 and abs(by - ay) > 8.0:
                vert.append((ax, min(ay, by), max(ay, by), net_key))

    seen: set[tuple[float, float]] = set()
    crossings: list[tuple[float, float]] = []
    for hy, hx1, hx2, hnet in horiz:
        for vx, vy1, vy2, vnet in vert:
            if hnet == vnet:
                continue
            if hx1 + 4.0 < vx < hx2 - 4.0 and vy1 + 4.0 < hy < vy2 - 4.0:
                pt = (round(vx, 1), round(hy, 1))
                if pt not in seen:
                    seen.add(pt)
                    crossings.append((vx, hy))
    return crossings
