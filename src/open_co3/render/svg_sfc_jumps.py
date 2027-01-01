"""IEC 61131-3 SFC loop-back jump routing with spine, box, and loop-crossing avoidance."""

from __future__ import annotations

from itertools import pairwise

from .svg_common import BOX_BG, MARGIN, STRUCTURE, line, polyline, sim_attrs, text

LANE_STEP = 14.0
STEP_W = 160.0


def jump_glyph(cx: float, y: float, target: str) -> list[str]:
    """CODESYS / PLCopen detached jump arrow (``▷ TARGET``)."""
    pts = f"{cx + 2:.1f},{y - 4.5:.1f} {cx + 11:.1f},{y:.1f} {cx + 2:.1f},{y + 4.5:.1f}"
    return [
        f'<polygon points="{pts}" fill="{BOX_BG}" stroke="{STRUCTURE}" stroke-width="1.4" class="sfc-jump"/>',
        text(cx + 16.0, y + 4.0, target, size=10.5, extra=f' font-weight="600"{sim_attrs(tag=target)}'),
    ]


def _merge_x_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for x0, x1 in ordered[1:]:
        if x0 <= merged[-1][1] + 2.0:
            merged[-1] = (merged[-1][0], max(merged[-1][1], x1))
        else:
            merged.append((x0, x1))
    return merged


def _h_crosses_box(y: float, x0: float, x1: float, boxes: list[tuple[float, float, float, float]]) -> int:
    lo, hi = min(x0, x1), max(x0, x1)
    return sum(1 for bx0, by0, bx1, by1 in boxes if by0 - 2 <= y <= by1 + 2 and bx1 > lo + 2 and bx0 < hi - 2)


def _v_crosses_box(x: float, y0: float, y1: float, boxes: list[tuple[float, float, float, float]]) -> int:
    lo, hi = min(y0, y1), max(y0, y1)
    return sum(1 for bx0, by0, bx1, by1 in boxes if bx0 - 2 <= x <= bx1 + 2 and by1 > lo + 2 and by0 < hi - 2)


def _h_crosses_spine(y: float, x0: float, x1: float, spines: list[tuple[float, float, float]]) -> int:
    lo, hi = min(x0, x1), max(x0, x1)
    return sum(1 for sx, sy0, sy1 in spines if sy0 + 2 < y < sy1 - 2 and lo + 2 < sx < hi - 2)


def _lane_candidates(
    merged: list[tuple[float, float]],
    used_xs: list[float],
    jx: float,
    tx: float,
) -> list[float]:
    cands: list[float] = []
    if merged:
        lx = merged[0][0] - 18.0
        while any(abs(lx - ux) < 10.0 for ux in used_xs):
            lx -= LANE_STEP
        if lx >= 10.0:
            cands.append(lx)
        rx = merged[-1][1] + 18.0
        while any(abs(rx - ux) < 10.0 for ux in used_xs):
            rx += LANE_STEP
        cands.append(rx)
        for (_, gx0), (gx1, _) in pairwise(merged):
            if gx1 - gx0 >= 22.0:
                mid = gx1 - 14.0
                while any(abs(mid - ux) < 10.0 for ux in used_xs) and mid > gx0 + 10.0:
                    mid -= LANE_STEP
                if gx0 + 8.0 <= mid <= gx1 - 8.0:
                    cands.append(mid)
    if not cands:
        cands = [max(10.0, min(jx, tx) - STEP_W / 2 - 18.0)]
    return cands


def route_iec_jumps(
    deferred: list[tuple[float, float, str]],
    step_pos: dict[str, tuple[float, float]],
    boxes: list[tuple[float, float, float, float]],
    bars: list[tuple[float, float, float, float]],
    spines: list[tuple[float, float, float]],
    bounds: list[float],
) -> list[str]:
    """Route IEC 61131-3 loop-back arrows in nearest obstacle-free corridors.

    Priority: (1) zero vertical spine crossings, (2) zero step/action/transition
    overlaps, (3) fewest crossings with other loop-back lines, (4) fewest
    horizontal branch-bar crossings (dropping straight down past enclosing
    convergence bars when trapped inside a nested branch), (5) shortest route.
    """
    out: list[str] = []
    placed_v: list[tuple[float, float, float]] = []
    placed_h: list[tuple[float, float, float]] = []
    used_xs: list[float] = []
    seen_drop_ys: dict[int, int] = {}
    all_obs = boxes + bars
    obs_bottom = max((y1 for _, _, _, y1 in all_obs), default=0.0)

    def _span_key(item: tuple[float, float, str]) -> float:
        _, jy, tgt = item
        return abs(step_pos[tgt][1] - jy) if tgt in step_pos else 1e9

    for jx, jy, target in sorted(deferred, key=_span_key):
        if target not in step_pos:
            out.append(line(jx, jy, jx + 2.0, jy, stroke=STRUCTURE, sw=1.5))
            out.extend(jump_glyph(jx, jy, target))
            bounds[0] = max(bounds[0], jx + 28.0 + len(target) * 6.5)
            continue

        tx, ty = step_pos[target]
        entry_y = ty - 14.0
        yk = round(jy)
        dup = seen_drop_ys.get(yk, 0)
        seen_drop_ys[yk] = dup + 1
        drop_near = jy + 4.0 + dup * 8.0
        floor_y = max(obs_bottom, bounds[1], max((hy for _, _, hy in placed_h), default=0.0))
        drop_low = max(drop_near, floor_y + 14.0)
        drop_cands = [drop_near] if abs(drop_low - drop_near) < 2.0 else [drop_near, drop_low]

        best: tuple[tuple[int, int, int, int, int, float], float, float] | None = None
        for is_low, drop_y in enumerate(drop_cands):
            y_lo, y_hi = min(entry_y, drop_y), max(entry_y, drop_y)
            span_obs = [(x0, x1) for x0, y0, x1, y1 in all_obs if y1 >= y_lo - 4 and y0 <= y_hi + 4]
            cands = _lane_candidates(_merge_x_intervals(span_obs), used_xs, jx, tx)
            v_box = _v_crosses_box(jx, jy, drop_y, boxes)
            v_bar = _v_crosses_box(jx, jy, drop_y, bars)
            v_drop_lc = sum(
                1 for hx0, hx1, hy in placed_h if jy + 2 < hy < drop_y - 2 and min(hx0, hx1) < jx < max(hx0, hx1)
            )
            for lx in cands:
                sp = _h_crosses_spine(drop_y, jx, lx, spines) + _h_crosses_spine(entry_y, lx, tx, spines)
                bx = v_box + _h_crosses_box(drop_y, jx, lx, boxes) + _h_crosses_box(entry_y, lx, tx, boxes)
                h_bar = _h_crosses_box(drop_y, jx, lx, bars) + _h_crosses_box(entry_y, lx, tx, bars)
                vc = sum(1 for hx0, hx1, hy in placed_h if y_lo < hy < y_hi and min(hx0, hx1) < lx < max(hx0, hx1))
                hc = sum(
                    1
                    for vx, vy0, vy1 in placed_v
                    if (vy0 < drop_y < vy1 and min(jx, lx) < vx < max(jx, lx))
                    or (vy0 < entry_y < vy1 and min(lx, tx) < vx < max(lx, tx))
                )
                dist = abs(jx - lx) + abs(tx - lx) + abs(drop_y - jy)
                score = (sp, bx, vc + hc + v_drop_lc, is_low, v_bar + h_bar, dist)
                if best is None or score < best[0]:
                    best = (score, drop_y, lx)

        assert best is not None
        _, drop_y, lane_x = best
        y_lo, y_hi = min(entry_y, drop_y), max(entry_y, drop_y)
        used_xs.append(lane_x)
        placed_v.append((lane_x, y_lo, y_hi))
        if drop_y > jy + 2.0:
            placed_v.append((jx, jy, drop_y))
        placed_h.extend([(jx, lane_x, drop_y), (lane_x, tx, entry_y)])
        end_x = tx - 2.0 if lane_x < tx else tx + 2.0
        out.append(line(tx, entry_y, tx, ty, stroke=STRUCTURE, sw=1.5))
        out.append(
            polyline(
                [(jx, jy), (jx, drop_y), (lane_x, drop_y), (lane_x, entry_y), (end_x, entry_y)],
                stroke=STRUCTURE,
                sw=1.5,
                extra=f' marker-end="url(#sfc-arrow)" class="sfc-iec-jump"{sim_attrs(tag=target)}',
            )
        )
        bounds[0] = max(bounds[0], lane_x + MARGIN)
        bounds[1] = max(bounds[1], drop_y + 12.0)
    return out
