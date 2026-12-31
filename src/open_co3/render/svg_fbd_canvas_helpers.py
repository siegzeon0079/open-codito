"""Text and port-geometry helpers for the 2D FBD signal-flow canvas."""
from __future__ import annotations

from typing import Any

CARD_HDR = 22.0


def _norm(value: Any) -> str:
    return str(value or "").strip()


def _clip(text: str, limit: int = 30) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def flag_label(flag: dict[str, Any], *, compact: bool = False) -> str:
    sig = _clip(_norm(flag.get("signal")), 28)
    reason = _norm(flag.get("reason")).replace("_", "-")
    refs = "" if compact else ", ".join(
        f"N{n}" for n in (flag.get("writer_nets") or flag.get("writers") or [])
    )
    return f"{sig} [{reason}: {refs}]" if refs else f"{sig} [{reason}]"


def wrap_items(prefix: str, items: list[str], limit: int) -> list[str]:
    limit = max(8, limit)
    text = ", ".join(items)
    if not text:
        return [prefix]
    out: list[str] = []
    line = prefix + " "
    for token in text.split(", "):
        sep = "" if line.endswith(" ") else ", "
        if len(line) + len(sep) + len(token) <= limit:
            line += sep + token
            continue
        if line.rstrip() != prefix:
            out.append(line)
            line = "  "
        if len(line) + len(token) > limit:
            token = _clip(token, max(2, limit - len(line)))
        line = (line + token)[:limit]
        if len(line) >= limit:
            out.append(line)
            line = "  "
    if line.strip() or not out:
        out.append(line[:limit])
    return out


def execute_item(block: dict[str, Any]) -> dict[str, Any]:
    raw = _norm(block.get("st_snippet"))
    shown = [_clip(line, 96) for line in (raw.replace("\t", "  ").splitlines() or [""])]
    w = max(300.0, min(660.0, max((len(s) for s in shown), default=0) * 6.3 + 32.0))
    limit = max(12, int((w - 20.0) / 5.5))
    reads = [str(x) for x in block.get("reads") or []]
    writes = [str(x) for x in block.get("writes") or []]
    foot_lines = wrap_items("Reads:", reads, limit) + wrap_items("Writes:", writes, limit)
    return {
        "kind": "execute", "net_idx": int(block.get("net_idx") or 0),
        "title": _norm(block.get("title")) or "EXECUTE", "st_lines": shown,
        "st_snippet": raw, "reads": reads, "writes": writes,
        "footer": "  ".join(foot_lines), "footer_lines": foot_lines, "w": w,
        "h": CARD_HDR + 12.0 + len(shown) * 15.0 + len(foot_lines) * 13.0 + 8.0,
    }


def assign_ports(
    nodes: dict[int, dict[str, Any]],
    wires: list[dict[str, Any]],
    in_pills: list[dict[str, Any]],
    out_pills: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[int, float], dict[int, float]]:
    """Return evenly spaced card port dots and wire endpoint Y coordinates."""
    def src_y(wire: dict[str, Any]) -> float:
        if wire["kind"] == "input":
            pill = next(p for p in in_pills if p["signal"] == wire["signal"])
            return float(pill["y"]) + float(pill["h"]) / 2.0
        node = nodes[wire["src_net"]]
        return float(node["y"]) + float(node["h"]) / 2.0

    def dst_y(wire: dict[str, Any]) -> float:
        if wire["kind"] == "output":
            pill = next(p for p in out_pills if p["signal"] == wire["signal"])
            return float(pill["y"]) + float(pill["h"]) / 2.0
        node = nodes[wire["dst_net"]]
        return float(node["y"]) + float(node["h"]) / 2.0

    in_by: dict[int, list[int]] = {}
    out_by: dict[int, list[int]] = {}
    for wi, wire in enumerate(wires):
        if wire["kind"] in ("wire", "input") and wire.get("dst_net") in nodes:
            in_by.setdefault(wire["dst_net"], []).append(wi)
        if wire["kind"] in ("wire", "output") and wire.get("src_net") in nodes:
            out_by.setdefault(wire["src_net"], []).append(wi)
    ports: list[dict[str, Any]] = []
    src_port: dict[int, float] = {}
    dst_port: dict[int, float] = {}

    def place(index: int, wis: list[int], side: str, store: dict[int, float], sort_y: Any) -> None:
        node = nodes[index]
        ordered = sorted(wis, key=lambda wi: (sort_y(wires[wi]), wires[wi]["signal"], wi))
        top = float(node["y"]) + CARD_HDR
        body_h = float(node["h"]) - CARD_HDR
        x = float(node["x"]) if side == "in" else float(node["x"]) + float(node["w"])
        for i, wi in enumerate(ordered):
            y = top + (i + 1) * body_h / (len(ordered) + 1)
            store[wi] = y
            ports.append({"x": round(x, 1), "y": round(y, 1), "net_idx": index,
                          "signal": wires[wi]["signal"], "side": side})

    for idx, wis in sorted(in_by.items()):
        place(idx, wis, "in", dst_port, src_y)
    for idx, wis in sorted(out_by.items()):
        place(idx, wis, "out", src_port, dst_y)
    return ports, src_port, dst_port
