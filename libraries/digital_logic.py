"""
GOST 2.743-91 / IEC 60617 digital logic library renderers and parametric resolvers
for libraries/digital_logic.json.

All symbols are monochrome, use pure schemdraw segments in local [0, ctx.w] x [0, ctx.h]
coordinates, never emit raw '&' inside SegmentText (uses vector '&' helper for valid SVG XML),
and follow GOST 3-field layout (left input field | center function field | right output field)
with horizontal zone dividers aligned to actual pin positions.

Universal parametric resolvers run even in strict_symbols=True mode so plain rectangular
JSON blocks also dynamically resize and update their pins for `bits`, `inputs`, `outputs`,
`modulus`, `count_dir`, `mode`, `cascade`, etc.
"""

from __future__ import annotations

import math
from typing import Any

# ---------------------------------------------------------------------------
# Pin layout & geometry helpers
# ---------------------------------------------------------------------------

_DEFAULT_IC_PAD = 0.25
_BOX_PAD = 0.50
_PITCH = 0.52
_GAP_UNITS = 0.72


def _pin(
    name: str,
    side: str = "L",
    *,
    anchorname: str | None = None,
    invert: bool = False,
    clk: bool = False,
    lblsize: float | None = None,
    decoration: str | None = None,
) -> dict[str, Any]:
    p: dict[str, Any] = {"name": name, "side": side}
    if anchorname and anchorname != name:
        p["anchorname"] = anchorname
    if invert:
        p["invert"] = True
        p["invertradius"] = 0.11
    if clk:
        p["clk"] = True
    if lblsize is not None:
        p["lblsize"] = lblsize
    if decoration:
        p["decoration"] = decoration
    return p


def _clk_pin(
    label: str,
    anchor: str | None = None,
    side: str = "L",
    *,
    invert: bool = False,
) -> dict[str, Any]:
    """Create a clock pin whose displayed label has leading spaces clear of the edge triangle."""
    clean_anchor = anchor or label.strip()
    display = f"  {label.strip()}" if side == "L" else f"{label.strip()}  "
    return _pin(display, side=side, anchorname=clean_anchor, invert=invert, clk=True)


def _side_units(groups: list[list[dict[str, Any]]], gap_units: float = _GAP_UNITS) -> float:
    non_empty = [g for g in groups if g]
    if not non_empty:
        return 0.0
    n_pins = sum(len(g) for g in non_empty)
    return max(0.0, (n_pins - 1) + (len(non_empty) - 1) * gap_units)


def _side_required_height(
    groups: list[list[dict[str, Any]]],
    pitch: float = _PITCH,
    pad_box: float = _BOX_PAD,
    gap_units: float = _GAP_UNITS,
    min_h: float = 2.0,
) -> float:
    units = _side_units(groups, gap_units=gap_units)
    return max(min_h, units * pitch + 2.0 * pad_box)


def _place_side_pins(
    groups: list[list[dict[str, Any]]],
    h: float,
    pitch: float = _PITCH,
    gap_units: float = _GAP_UNITS,
    ic_pad: float = _DEFAULT_IC_PAD,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Assign exact `pos` values (strictly in (0, 1) so schemdraw always honors them)
    to groups ordered visually top-to-bottom.

    Returns (pins_list, split_pairs) where split_pairs lists (anchor_above, anchor_below)
    across each zone gap so horizontal GOST dividers land at the exact midpoint.
    """
    non_empty = [g for g in groups if g]
    if not non_empty:
        return [], []

    flat_count = sum(len(g) for g in non_empty)
    if flat_count == 1:
        p = dict(non_empty[0][0])
        p.pop("pos", None)
        p.pop("slot", None)
        return [p], []

    total_units = _side_units(non_empty, gap_units=gap_units)
    span = total_units * pitch
    # Clamp slightly if box was manually made shorter than needed
    avail = max(0.2, h - 2.0 * _BOX_PAD)
    eff_pitch = pitch if span <= avail + 1e-6 else pitch * (avail / span)
    eff_span = total_units * eff_pitch

    cy = h / 2.0
    cur_y = cy + eff_span / 2.0
    usable_h = max(0.1, h - 2.0 * ic_pad)

    out_pins: list[dict[str, Any]] = []
    splits: list[tuple[str, str]] = []
    prev_anchor: str | None = None

    for g_idx, group in enumerate(non_empty):
        for p_idx, raw_p in enumerate(group):
            p = dict(raw_p)
            p.pop("slot", None)
            pos_val = (cur_y - ic_pad) / usable_h
            # Keep strictly in (0.01, 0.99) because schemdraw checks `if pin.pos:`
            pos_val = max(0.015, min(0.985, pos_val))
            p["pos"] = round(pos_val, 4)
            out_pins.append(p)
            anc = str(p.get("anchorname") or p.get("name") or "")
            if g_idx > 0 and p_idx == 0 and prev_anchor and anc:
                splits.append((prev_anchor, anc))
            prev_anchor = anc
            if p_idx < len(group) - 1:
                cur_y -= eff_pitch
        if g_idx < len(non_empty) - 1:
            cur_y -= (1.0 + gap_units) * eff_pitch

    return out_pins, splits


def _build_box(
    left_groups: list[list[dict[str, Any]]],
    right_groups: list[list[dict[str, Any]]],
    *,
    width: float = 3.8,
    min_h: float = 2.0,
    pitch: float = _PITCH,
    gap_units: float = _GAP_UNITS,
) -> tuple[list[dict[str, Any]], list[float], dict[str, Any]]:
    h_l = _side_required_height(left_groups, pitch=pitch, gap_units=gap_units, min_h=min_h)
    h_r = _side_required_height(right_groups, pitch=pitch, gap_units=gap_units, min_h=min_h)
    h = round(max(h_l, h_r, min_h), 2)
    l_pins, l_splits = _place_side_pins(left_groups, h, pitch=pitch, gap_units=gap_units)
    r_pins, r_splits = _place_side_pins(right_groups, h, pitch=pitch, gap_units=gap_units)
    meta = {
        "_left_splits": l_splits,
        "_right_splits": r_splits,
    }
    return l_pins + r_pins, [round(width, 2), h], meta


def _ceil_log2(n: int) -> int:
    n = max(2, int(n))
    return int(math.ceil(math.log2(n)))


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        v = int(val)
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def _bool_param(val: Any, default: bool = False) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("false", "0", "no", "none", "off", ""):
            return False
        return True
    return bool(val)


def _auto_width(
    left_groups: list[list[dict[str, Any]]],
    right_groups: list[list[dict[str, Any]]],
    center_min: float = 1.65,
    min_w: float = 3.6,
) -> float:
    l_len = max((len(str(p.get("name", "")).strip()) for g in left_groups for p in g), default=0)
    r_len = max((len(str(p.get("name", "")).strip()) for g in right_groups for p in g), default=0)
    l_clk = any(p.get("clk") for g in left_groups for p in g)
    lf = max(0.84, 0.42 + l_len * 0.22 + (0.36 if l_clk else 0.0)) if l_len else 0.20
    rf = max(0.84, 0.42 + r_len * 0.22) if r_len else 0.20
    return round(max(min_w, lf + center_min + rf), 2)


# ---------------------------------------------------------------------------
# Vector glyphs & GOST 3-field drawing helpers
# ---------------------------------------------------------------------------


def _draw_vector_ampersand(ctx: Any, cx: float, cy: float, h: float = 0.44, lw: float = 1.25) -> None:
    """Draw a crisp vector '&' glyph without passing raw '&' to schemdraw's XML text parser."""
    s = h / 2.0
    pts = [
        (cx + s * 0.62, cy - s * 0.85),
        (cx - s * 0.42, cy + s * 0.35),
        (cx - s * 0.38, cy + s * 0.78),
        (cx - s * 0.05, cy + s * 0.96),
        (cx + s * 0.30, cy + s * 0.78),
        (cx + s * 0.25, cy + s * 0.35),
        (cx - s * 0.55, cy - s * 0.25),
        (cx - s * 0.58, cy - s * 0.72),
        (cx - s * 0.15, cy - s * 0.96),
        (cx + s * 0.35, cy - s * 0.68),
        (cx + s * 0.60, cy - s * 0.10),
    ]
    ctx.line(pts, lw=lw, zorder=4)


def _draw_tristate_triangle(ctx: Any, cx: float, cy: float, size: float = 0.17, lw: float = 0.95) -> None:
    """Draw IEC/GOST downward open triangle (▽) indicating 3-state outputs."""
    hs = size
    verts = [
        (cx - hs, cy + hs * 0.72),
        (cx + hs, cy + hs * 0.72),
        (cx, cy - hs * 0.92),
    ]
    ctx.poly(verts, closed=True, lw=lw, fill="white", zorder=4)


def _draw_open_collector_diamond(ctx: Any, cx: float, cy: float, size: float = 0.16, lw: float = 0.95) -> None:
    """Draw IEC/GOST open-collector diamond (◇) with bottom bar."""
    hs = size
    verts = [(cx, cy + hs), (cx + hs, cy), (cx, cy - hs), (cx - hs, cy)]
    ctx.poly(verts, closed=True, lw=lw, fill="white", zorder=4)
    ctx.line([(cx - hs, cy - hs), (cx + hs, cy - hs)], lw=lw, zorder=4)


def _draw_hysteresis(ctx: Any, cx: float, cy: float, w: float = 0.44, h: float = 0.28, lw: float = 1.0) -> None:
    """Draw GOST/IEC Schmitt trigger hysteresis loop icon."""
    hw, hh = w / 2.0, h / 2.0
    dx = hw * 0.42
    ctx.line([(cx - hw, cy - hh), (cx + dx, cy - hh), (cx + dx * 1.15, cy + hh)], lw=lw, zorder=4)
    ctx.line([(cx + hw, cy + hh), (cx - dx, cy + hh), (cx - dx * 1.15, cy - hh)], lw=lw, zorder=4)


def _draw_pulse(ctx: Any, cx: float, cy: float, w: float = 0.50, h: float = 0.24, lw: float = 1.05) -> None:
    """Draw a clean single-shot rectangular pulse waveform icon."""
    hw, hh = w / 2.0, h / 2.0
    x1, x2 = cx - hw * 0.40, cx + hw * 0.40
    ctx.line(
        [
            (cx - hw, cy - hh),
            (x1, cy - hh),
            (x1, cy + hh),
            (x2, cy + hh),
            (x2, cy - hh),
            (cx + hw, cy - hh),
        ],
        lw=lw,
        zorder=4,
    )


def _draw_ms_mark(ctx: Any, x_edge: float, y: float, side: str = "R", lw: float = 1.0) -> None:
    """Draw GOST/IEC Master-Slave postponed-output mark (┐) neatly clear of the pin label."""
    s = 0.13
    dx = -s if side == "R" else s
    x_pos = x_edge + dx * 0.55
    y_pos = y + 0.13
    ctx.line([(x_pos + dx * 1.15, y_pos + s * 0.45), (x_pos, y_pos + s * 0.45), (x_pos, y_pos - s * 0.45)], lw=lw, zorder=4)


def _draw_7seg_digit(ctx: Any, cx: float, cy: float, w: float = 0.50, h: float = 0.88, lw: float = 1.05) -> None:
    """Draw a crisp miniature 7-segment '8' outline centered at (cx, cy)."""
    x, y = cx - w / 2.0, cy - h / 2.0
    ym = cy
    g = min(w, h) * 0.10
    ctx.line([(x + g, y + h), (x + w - g, y + h)], lw=lw, zorder=4)
    ctx.line([(x + g, ym), (x + w - g, ym)], lw=lw, zorder=4)
    ctx.line([(x + g, y), (x + w - g, y)], lw=lw, zorder=4)
    ctx.line([(x, ym + g), (x, y + h - g)], lw=lw, zorder=4)
    ctx.line([(x, y + g), (x, ym - g)], lw=lw, zorder=4)
    ctx.line([(x + w, ym + g), (x + w, y + h - g)], lw=lw, zorder=4)
    ctx.line([(x + w, y + g), (x + w, ym - g)], lw=lw, zorder=4)


def _draw_trapezoid(
    ctx: Any,
    cx: float,
    cy: float,
    tw: float,
    h_left: float,
    h_right: float,
    *,
    lw: float = 1.0,
) -> None:
    x1, x2 = cx - tw / 2.0, cx + tw / 2.0
    verts = [
        (x1, cy - h_left / 2.0),
        (x2, cy - h_right / 2.0),
        (x2, cy + h_right / 2.0),
        (x1, cy + h_left / 2.0),
    ]
    ctx.poly(verts, closed=True, lw=lw, fill="white", zorder=3)


def _field_bounds(ctx: Any, *, force_left: bool = False, force_right: bool = False) -> tuple[float, float]:
    """Compute (x_l, x_r) vertical GOST field divider x-coordinates clear of all pin labels."""
    def _side_width(side: str, force: bool) -> float:
        sp = [p for p in ctx.pins if str(p.get("side", "L")).upper() == side]
        if not sp:
            return 0.0 if not force else 0.78
        max_len = max(len(str(p.get("name", "")).strip()) for p in sp)
        w = max(0.80, 0.38 + max_len * 0.22)
        if side == "L" and any(p.get("clk") for p in sp):
            w += 0.36
        return min(ctx.w * 0.40, w)

    xl = _side_width("L", force_left)
    xr = ctx.w - _side_width("R", force_right)
    if xr - xl < 0.90:
        mid = ctx.w / 2.0
        half = max(0.40, min(0.75, ctx.w * 0.22))
        xl, xr = mid - half, mid + half
    return xl, xr


def _split_ys_for_side(ctx: Any, side: str, split_key: str) -> list[float]:
    """Find exact y coordinates for horizontal zone dividers on `side`."""
    explicit = ctx.params.get(split_key)
    if isinstance(explicit, list) and explicit:
        ys: list[float] = []
        for pair in explicit:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                y1 = ctx.pin_y(str(pair[0]))
                y2 = ctx.pin_y(str(pair[1]))
                if y1 is not None and y2 is not None:
                    ys.append((y1 + y2) / 2.0)
        if ys:
            return ys

    side_ys = ctx.pin_side_ys(side)
    if len(side_ys) < 2:
        return []
    gaps = [side_ys[i][1] - side_ys[i + 1][1] for i in range(len(side_ys) - 1)]
    min_gap = min(gaps)
    if min_gap <= 1e-4:
        return []
    return [
        (side_ys[i][1] + side_ys[i + 1][1]) / 2.0
        for i, g in enumerate(gaps)
        if g > min_gap * 1.28
    ]


def _draw_gost_frame(
    ctx: Any,
    symbol: str,
    *,
    sublabel: str | None = None,
    use_amp: bool = False,
    center_fn: Any = None,
    lw_div: float = 0.95,
    sym_size: float = 10.2,
    draw_vertical: bool = True,
    force_left_div: bool = False,
    force_right_div: bool = False,
) -> tuple[float, float, float, float]:
    """Draw GOST 2.743-91 3-field vertical dividers, zone horizontal dividers, and center symbol.

    Returns (xl, xr, cx, top_y) of the central functional field.
    """
    xl, xr = _field_bounds(ctx, force_left=force_left_div, force_right=force_right_div)
    cx = (xl + xr) / 2.0

    if draw_vertical:
        if xl > 0.05:
            ctx.line([(xl, 0.0), (xl, ctx.h)], lw=lw_div, zorder=2)
        if xr < ctx.w - 0.05:
            ctx.line([(xr, 0.0), (xr, ctx.h)], lw=lw_div, zorder=2)

    for y in _split_ys_for_side(ctx, "L", "_left_splits"):
        ctx.line([(0.0, y), (xl if xl > 0.05 else ctx.w * 0.4, y)], lw=0.85, zorder=2)
    for y in _split_ys_for_side(ctx, "R", "_right_splits"):
        ctx.line([(xr if xr < ctx.w - 0.05 else ctx.w * 0.6, y), (ctx.w, y)], lw=0.85, zorder=2)

    top_y = ctx.h - 0.42 if ctx.h >= 2.6 else ctx.h * 0.62 if sublabel else ctx.h / 2.0
    if center_fn is not None:
        center_fn(xl, xr, cx, top_y)
    else:
        if use_amp:
            _draw_vector_ampersand(ctx, cx, top_y, h=0.42)
        elif symbol:
            ctx.text(cx, top_y, symbol, fontsize=sym_size, zorder=4)
        if sublabel:
            sub_y = top_y - 0.42 if ctx.h >= 2.6 else ctx.h * 0.30
            ctx.text(cx, sub_y, sublabel, fontsize=7.0, zorder=4)

    ctx.hide_default_label()
    return xl, xr, cx, top_y


# ---------------------------------------------------------------------------
# 1. Logic Gates (4)
# ---------------------------------------------------------------------------


def resolve_logic_gate(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("mode", "nand")).strip().lower()
    if mode in ("not", "buf"):
        n_in = 1
    else:
        n_in = _clamp_int(params.get("inputs", 4), 4, 1, 16)

    default_inv = mode in ("nand", "nor", "xnor", "not")
    inv_out = _bool_param(params.get("inverted_outputs"), default_inv)
    tristate = _bool_param(params.get("tristate"), False)
    oc = _bool_param(params.get("open_collector"), False)

    left_groups: list[list[dict[str, Any]]] = []
    if tristate:
        left_groups.append([_pin("EN", "L", invert=_bool_param(params.get("active_low"), True))])
    left_groups.append([_pin(f"X{i + 1}", "L") for i in range(n_in)])
    right_groups = [[_pin("Y", "R", invert=inv_out)]]

    w = _auto_width(left_groups, right_groups, center_min=1.30, min_w=3.0)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=max(1.8, 0.50 * n_in + 0.8))
    sym_map = {
        "and": "AND",
        "nand": "NAND",
        "or": "OR",
        "nor": "NOR",
        "xor": "XOR",
        "xnor": "XNOR",
        "not": "NOT",
        "buf": "BUF",
        "majority": "MAJ",
    }
    lbl = f"{n_in}-{sym_map.get(mode, mode.upper())}" if n_in > 1 else sym_map.get(mode, mode.upper())
    return {
        "pins": pins,
        "size": size,
        "label": lbl,
        "params": {**meta, "mode": mode, "inputs": n_in, "inverted_outputs": inv_out, "tristate": tristate, "open_collector": oc},
    }


def draw_logic_gate(ctx: Any) -> None:
    mode = str(ctx.params.get("mode", "nand")).strip().lower()
    n_in = _clamp_int(ctx.params.get("inputs", 4), 4, 1, 16)
    tristate = _bool_param(ctx.params.get("tristate"), False)
    oc = _bool_param(ctx.params.get("open_collector"), False)

    use_amp = mode in ("and", "nand")
    sym_map = {
        "or": "1",
        "nor": "1",
        "not": "1",
        "buf": "1",
        "xor": "=1",
        "xnor": "=1",
        "majority": f"≥{n_in // 2 + 1}",
    }
    sym = sym_map.get(mode, "1")
    xl, xr, cx, top_y = _draw_gost_frame(ctx, sym, use_amp=use_amp, sym_size=11.0)
    if tristate:
        _draw_tristate_triangle(ctx, cx, max(0.55, top_y - 0.56), size=0.16)
    elif oc:
        _draw_open_collector_diamond(ctx, cx, max(0.55, top_y - 0.56), size=0.15)


def resolve_logic_and_or_not(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    raw_groups = params.get("groups", [2, 2])
    if not isinstance(raw_groups, (list, tuple)) or not raw_groups:
        groups = [2, 2]
    else:
        groups = [_clamp_int(g, 2, 1, 8) for g in raw_groups[:6]]
    inv_out = _bool_param(params.get("inverted_outputs"), True)

    left_groups: list[list[dict[str, Any]]] = []
    idx = 1
    for g_sz in groups:
        left_groups.append([_pin(f"X{idx + j}", "L") for j in range(g_sz)])
        idx += g_sz
    right_groups = [[_pin("Y", "R", invert=inv_out)]]

    w = _auto_width(left_groups, right_groups, center_min=2.05, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.4, gap_units=0.65)
    lbl = "-".join(str(g) for g in groups) + (" AOI" if inv_out else " AO")
    return {
        "pins": pins,
        "size": size,
        "label": lbl,
        "params": {**meta, "groups": groups, "inverted_outputs": inv_out},
    }


def draw_logic_and_or_not(ctx: Any) -> None:
    xl, xr, cx, _top_y = _draw_gost_frame(ctx, "", draw_vertical=True)
    mid_x = xl + (xr - xl) * 0.52
    ctx.line([(mid_x, 0.0), (mid_x, ctx.h)], lw=0.9, zorder=2)

    split_ys = _split_ys_for_side(ctx, "L", "_left_splits")
    bounds = [ctx.h] + split_ys + [0.0]
    for i in range(len(bounds) - 1):
        y_hi, y_lo = bounds[i], bounds[i + 1]
        if i > 0:
            ctx.line([(xl, y_hi), (mid_x, y_hi)], lw=0.85, zorder=2)
        _draw_vector_ampersand(ctx, (xl + mid_x) / 2.0, (y_hi + y_lo) / 2.0, h=min(0.40, (y_hi - y_lo) * 0.50))

    or_cx = (mid_x + xr) / 2.0
    ctx.text(or_cx, ctx.h - 0.48 if ctx.h >= 2.2 else ctx.h / 2.0, "1", fontsize=11.0, zorder=4)


def resolve_logic_buf_3state(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    bits = _clamp_int(params.get("bits", 4), 4, 1, 16)
    active_low = _bool_param(params.get("active_low"), True)
    inv_out = _bool_param(params.get("inverted_outputs"), False)

    left_groups = [
        [_pin("OE", "L", invert=active_low)],
        [_pin(f"D{i}", "L") for i in range(bits)],
    ]
    right_groups = [[_pin(f"Y{i}", "R", invert=inv_out) for i in range(bits)]]
    w = _auto_width(left_groups, right_groups, center_min=1.35, min_w=3.2)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.4)
    return {
        "pins": pins,
        "size": size,
        "label": f"BUF {bits}-bit",
        "params": {**meta, "bits": bits, "active_low": active_low, "inverted_outputs": inv_out},
    }


def draw_logic_buf_3state(ctx: Any) -> None:
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "1", sym_size=11.0)
    _draw_tristate_triangle(ctx, cx, max(0.55, top_y - 0.58), size=0.18)


def resolve_logic_schmitt_gost(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    n_in = _clamp_int(params.get("inputs", 2), 2, 1, 8)
    inv_out = _bool_param(params.get("inverted_outputs"), True)
    left_groups = [[_pin(f"X{i + 1}", "L") for i in range(n_in)]]
    right_groups = [[_pin("Y", "R", invert=inv_out)]]
    w = _auto_width(left_groups, right_groups, center_min=1.35, min_w=3.0)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.0)
    return {
        "pins": pins,
        "size": size,
        "label": "Schmitt",
        "params": {**meta, "inputs": n_in, "inverted_outputs": inv_out},
    }


def draw_logic_schmitt_gost(ctx: Any) -> None:
    n_in = _clamp_int(ctx.params.get("inputs", 2), 2, 1, 8)
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "1" if n_in == 1 else "", use_amp=(n_in > 1), sym_size=10.5)
    _draw_hysteresis(ctx, cx, max(0.48, top_y - 0.56), w=0.46, h=0.28)


# ---------------------------------------------------------------------------
# 2. Flip-Flops / Triggers (8)
# ---------------------------------------------------------------------------


def _ff_outputs() -> list[dict[str, Any]]:
    return [_pin("Q", "R", anchorname="Q"), _pin("Q", "R", anchorname="Qbar", invert=True)]


def resolve_ff_rs(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    al = _bool_param(params.get("active_low"), False)
    lg = [[_pin("S", "L", invert=al), _pin("R", "L", invert=al)]]
    rg = [_ff_outputs()]
    pins, size, meta = _build_box(lg, rg, width=3.8, min_h=2.0)
    return {"pins": pins, "size": size, "label": "RS", "params": {**meta, "active_low": al}}


def draw_ff_rs(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sublabel="RS", sym_size=11.0)


def resolve_ff_rs_sync(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    al = _bool_param(params.get("active_low"), False)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"
    lg = [[_pin("S", "L", invert=al), _clk_pin("C", "C", invert=falling), _pin("R", "L", invert=al)]]
    rg = [_ff_outputs()]
    pins, size, meta = _build_box(lg, rg, width=4.0, min_h=2.2)
    return {"pins": pins, "size": size, "label": "RSC", "params": {**meta, "active_low": al}}


def draw_ff_rs_sync(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sublabel="RS", sym_size=11.0)


def resolve_ff_d_latch(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), False)
    preset = _bool_param(params.get("preset"), False)
    al = _bool_param(params.get("active_low"), True)
    l_pins = []
    if preset:
        l_pins.append(_pin("S", "L", invert=al))
    l_pins.extend([_pin("D", "L"), _pin("E", "L")])
    if reset:
        l_pins.append(_pin("R", "L", invert=al))
    pins, size, meta = _build_box([l_pins], [_ff_outputs()], width=3.9, min_h=2.2)
    return {"pins": pins, "size": size, "label": "D-Latch", "params": {**meta, "reset": reset, "preset": preset}}


def draw_ff_d_latch(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sublabel="DL", sym_size=11.0)


def resolve_ff_d(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), True)
    preset = _bool_param(params.get("preset"), True)
    al = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"
    l_pins = []
    if preset:
        l_pins.append(_pin("S", "L", invert=al))
    l_pins.extend([_pin("D", "L"), _clk_pin("C", "C", invert=falling)])
    if reset:
        l_pins.append(_pin("R", "L", invert=al))
    pins, size, meta = _build_box([l_pins], [_ff_outputs()], width=4.0, min_h=2.5)
    return {"pins": pins, "size": size, "label": "D-FF", "params": {**meta}}


def draw_ff_d(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sublabel="D", sym_size=11.0)


def resolve_ff_jk(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), True)
    preset = _bool_param(params.get("preset"), True)
    al = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"
    l_pins = []
    if preset:
        l_pins.append(_pin("S", "L", invert=al))
    l_pins.extend([_pin("J", "L"), _clk_pin("C", "C", invert=falling), _pin("K", "L")])
    if reset:
        l_pins.append(_pin("R", "L", invert=al))
    pins, size, meta = _build_box([l_pins], [_ff_outputs()], width=4.0, min_h=2.9)
    return {"pins": pins, "size": size, "label": "JK-FF", "params": {**meta}}


def draw_ff_jk(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sublabel="JK", sym_size=11.0)


def resolve_ff_t(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), True)
    preset = _bool_param(params.get("preset"), False)
    al = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"
    l_pins = []
    if preset:
        l_pins.append(_pin("S", "L", invert=al))
    l_pins.append(_clk_pin("T", "T", invert=falling))
    if reset:
        l_pins.append(_pin("R", "L", invert=al))
    pins, size, meta = _build_box([l_pins], [_ff_outputs()], width=3.9, min_h=2.2)
    return {"pins": pins, "size": size, "label": "T-FF", "params": {**meta}}


def draw_ff_t(ctx: Any) -> None:
    _draw_gost_frame(ctx, "T", sym_size=12.0)


def resolve_ff_ms_jk(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), True)
    preset = _bool_param(params.get("preset"), True)
    al = _bool_param(params.get("active_low"), True)
    l_pins = []
    if preset:
        l_pins.append(_pin("S", "L", invert=al))
    l_pins.extend([_pin("J", "L"), _clk_pin("C", "C", invert=True), _pin("K", "L")])
    if reset:
        l_pins.append(_pin("R", "L", invert=al))
    pins, size, meta = _build_box([l_pins], [_ff_outputs()], width=4.1, min_h=2.9)
    return {"pins": pins, "size": size, "label": "MS-JK", "params": {**meta}}


def draw_ff_ms_jk(ctx: Any) -> None:
    _draw_gost_frame(ctx, "TT", sublabel="JK", sym_size=10.8)
    for anc, y in ctx.pin_side_ys("R"):
        _draw_ms_mark(ctx, ctx.w, y, side="R", lw=0.95)


def resolve_ff_monostable(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    reset = _bool_param(params.get("reset"), True)
    al = _bool_param(params.get("active_low"), True)
    ctrl = [_clk_pin("T", "T")]
    if reset:
        ctrl.append(_pin("R", "L", invert=al))
    rc = [_pin("RX", "L"), _pin("CX", "L")]
    pins, size, meta = _build_box([rc, ctrl], [_ff_outputs()], width=4.0, min_h=2.6, gap_units=0.65)
    return {"pins": pins, "size": size, "label": "AG", "params": {**meta}}


def draw_ff_monostable(ctx: Any) -> None:
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "AG", sym_size=10.2)
    _draw_pulse(ctx, cx, max(0.50, top_y - 0.56), w=0.52, h=0.26)


# ---------------------------------------------------------------------------
# 3. Counters (5) — Universal cascadable + presets
# ---------------------------------------------------------------------------


def resolve_counter(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    modulus_raw = params.get("modulus")
    bits_raw = params.get("bits")
    if modulus_raw is not None:
        modulus = _clamp_int(modulus_raw, 10, 2, 65536)
        min_bits = _ceil_log2(modulus)
        bits = _clamp_int(bits_raw, min_bits, min_bits, 16) if bits_raw is not None else min_bits
    else:
        bits = _clamp_int(bits_raw, 4, 1, 16)
        modulus = 2 ** bits

    count_dir = str(params.get("count_dir", "up")).strip().lower()
    if count_dir not in ("up", "down", "updown"):
        count_dir = "up"

    preset = _bool_param(params.get("preset"), True)
    reset = _bool_param(params.get("reset"), True)
    enable = _bool_param(params.get("enable"), True)
    cascade = _bool_param(params.get("cascade"), True)
    active_low = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"

    ctrl: list[dict[str, Any]] = []
    if reset:
        ctrl.append(_pin("R", "L", invert=active_low))
    if preset:
        ctrl.append(_pin("PE", "L", invert=active_low))
    if enable:
        ctrl.append(_pin("V", "L", anchorname="EN"))
    if count_dir == "up":
        ctrl.append(_clk_pin("+1", "+1", invert=falling))
    elif count_dir == "down":
        ctrl.append(_clk_pin("-1", "-1", invert=falling))
    else:
        ctrl.append(_pin("U/D", "L", anchorname="UD"))
        ctrl.append(_clk_pin("C", "C", invert=falling))

    left_groups: list[list[dict[str, Any]]] = [ctrl]
    if preset:
        left_groups.append([_pin(f"D{i}", "L") for i in range(bits)])

    q_group = [_pin(f"Q{i}", "R") for i in range(bits)]
    right_groups: list[list[dict[str, Any]]] = [q_group]
    if cascade:
        if count_dir == "up":
            right_groups.append([_pin("CO", "R")])
        elif count_dir == "down":
            right_groups.append([_pin("BR", "R")])
        else:
            right_groups.append([_pin("CO", "R"), _pin("BR", "R")])

    w = _auto_width(left_groups, right_groups, center_min=1.55, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.8)

    if modulus == 2 ** bits:
        sym = "CT2"
        lbl = f"CT2 ({bits}-bit)"
    elif modulus == 10:
        sym = "CT10"
        lbl = "CT10 (BCD)"
    else:
        sym = f"CT{modulus}"
        lbl = f"CT{modulus}"
    if count_dir == "updown":
        sym += "±"

    return {
        "pins": pins,
        "size": size,
        "label": lbl,
        "params": {
            **meta,
            "bits": bits,
            "modulus": modulus,
            "count_dir": count_dir,
            "_gost_sym": sym,
            "_gost_sub": f"÷{modulus}",
        },
    }


def draw_counter(ctx: Any) -> None:
    sym = str(ctx.params.get("_gost_sym", "CT2"))
    sub = str(ctx.params.get("_gost_sub", ""))
    _draw_gost_frame(ctx, sym, sublabel=sub or None, sym_size=10.0)


def resolve_counter_bin(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    merged = {"bits": 4, "count_dir": "up", "preset": False, "reset": True, "enable": False, "cascade": True}
    merged.update({k: v for k, v in params.items() if v is not None})
    return resolve_counter(spec, merged)


def resolve_counter_bcd(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    merged = {"modulus": 10, "bits": 4, "count_dir": "up", "preset": False, "reset": True, "enable": True, "cascade": True}
    merged.update({k: v for k, v in params.items() if v is not None})
    return resolve_counter(spec, merged)


def resolve_counter_updown(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    merged = {"bits": 4, "count_dir": "updown", "preset": True, "reset": True, "enable": True, "cascade": True}
    merged.update({k: v for k, v in params.items() if v is not None})
    return resolve_counter(spec, merged)


def resolve_counter_ring(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    outputs = _clamp_int(params.get("outputs", 5), 5, 2, 16)
    mode = str(params.get("mode", "johnson")).strip().lower()
    if mode not in ("johnson", "ring"):
        mode = "johnson"
    reset = _bool_param(params.get("reset"), True)
    enable = _bool_param(params.get("enable"), True)
    cascade = _bool_param(params.get("cascade"), True)

    ctrl: list[dict[str, Any]] = []
    if reset:
        ctrl.append(_pin("R", "L"))
    if enable:
        ctrl.append(_pin("EN", "L", invert=True))
    ctrl.append(_clk_pin("C", "C"))

    right_groups: list[list[dict[str, Any]]] = [[_pin(f"Q{i}", "R") for i in range(outputs)]]
    if cascade:
        right_groups.append([_pin("CO", "R")])

    w = _auto_width([ctrl], right_groups, center_min=1.55, min_w=3.6)
    pins, size, meta = _build_box([ctrl], right_groups, width=w, min_h=2.8)
    sub = f"J-CT/{outputs}" if mode == "johnson" else f"Ring/{outputs}"
    return {
        "pins": pins,
        "size": size,
        "label": sub,
        "params": {**meta, "outputs": outputs, "mode": mode, "_gost_sub": sub},
    }


def draw_counter_ring(ctx: Any) -> None:
    sub = str(ctx.params.get("_gost_sub", "J-CT"))
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "CT", sublabel=sub, sym_size=10.2)
    ay = max(0.55, top_y - 0.85)
    if ctx.h >= 2.8:
        ctx.line([(cx - 0.36, ay), (cx + 0.36, ay)], lw=0.95, arrow="->", zorder=4)


# ---------------------------------------------------------------------------
# 4. Registers (2)
# ---------------------------------------------------------------------------


def resolve_register(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    bits = _clamp_int(params.get("bits", 4), 4, 1, 16)
    reset = _bool_param(params.get("reset"), True)
    enable = _bool_param(params.get("enable"), True)
    tristate = _bool_param(params.get("tristate"), False)
    active_low = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"

    ctrl: list[dict[str, Any]] = []
    if reset:
        ctrl.append(_pin("R", "L", invert=active_low))
    if enable:
        ctrl.append(_pin("EN", "L", invert=active_low))
    ctrl.append(_clk_pin("C", "C", invert=falling))
    data = [_pin(f"D{i}", "L") for i in range(bits)]
    right = [[_pin(f"Q{i}", "R") for i in range(bits)]]

    w = _auto_width([ctrl, data], right, center_min=1.45, min_w=3.6)
    pins, size, meta = _build_box([ctrl, data], right, width=w, min_h=2.8)
    return {
        "pins": pins,
        "size": size,
        "label": f"RG ({bits}-bit)",
        "params": {**meta, "bits": bits, "tristate": tristate},
    }


def draw_register(ctx: Any) -> None:
    bits = _clamp_int(ctx.params.get("bits", 4), 4, 1, 16)
    tristate = _bool_param(ctx.params.get("tristate"), False)
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "RG", sublabel=f"{bits}-bit", sym_size=10.5)
    if tristate and ctx.h >= 2.6:
        _draw_tristate_triangle(ctx, cx, max(0.55, top_y - 0.86), size=0.16)


def resolve_shift_register(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    bits = _clamp_int(params.get("bits", 4), 4, 1, 16)
    mode = str(params.get("mode", "universal")).strip().lower()
    if mode not in ("sipo", "siso", "piso", "pipo", "universal"):
        mode = "universal"
    reset = _bool_param(params.get("reset"), True)
    cascade = _bool_param(params.get("cascade"), True)
    active_low = _bool_param(params.get("active_low"), True)
    falling = str(params.get("clk_edge", "rising")).lower() == "falling"

    ctrl: list[dict[str, Any]] = []
    data: list[dict[str, Any]] = []
    q_out: list[dict[str, Any]] = []
    cas_out: list[dict[str, Any]] = []

    if reset:
        ctrl.append(_pin("R", "L", invert=active_low))

    if mode == "sipo":
        ctrl.append(_clk_pin("C", "C", invert=falling))
        data.append(_pin("DS", "L"))
        q_out = [_pin(f"Q{i}", "R") for i in range(bits)]
        if cascade:
            cas_out.append(_pin("QSO", "R"))
    elif mode == "siso":
        ctrl.append(_clk_pin("C", "C", invert=falling))
        data.append(_pin("DS", "L"))
        q_out = [_pin("QSO", "R")]
    elif mode == "piso":
        ctrl.append(_pin("PE", "L", invert=active_low))
        ctrl.append(_clk_pin("C", "C", invert=falling))
        data.append(_pin("DS", "L"))
        data.extend(_pin(f"D{i}", "L") for i in range(bits))
        q_out = [_pin("QSO", "R")]
    elif mode == "pipo":
        ctrl.append(_pin("PE", "L", invert=active_low))
        ctrl.append(_clk_pin("C", "C", invert=falling))
        data = [_pin(f"D{i}", "L") for i in range(bits)]
        q_out = [_pin(f"Q{i}", "R") for i in range(bits)]
    else:  # universal
        ctrl.extend([_pin("S1", "L"), _pin("S0", "L"), _clk_pin("C", "C", invert=falling)])
        data.extend([_pin("SR", "L"), _pin("SL", "L")])
        data.extend(_pin(f"D{i}", "L") for i in range(bits))
        q_out = [_pin(f"Q{i}", "R") for i in range(bits)]
        if cascade:
            cas_out.append(_pin("QSO", "R"))

    lg = [ctrl, data] if data else [ctrl]
    rg = [q_out, cas_out] if cas_out else [q_out]
    w = _auto_width(lg, rg, center_min=1.55, min_w=3.8)
    pins, size, meta = _build_box(lg, rg, width=w, min_h=2.8)
    return {
        "pins": pins,
        "size": size,
        "label": f"SRG {bits} ({mode.upper()})",
        "params": {**meta, "bits": bits, "mode": mode},
    }


def draw_shift_register(ctx: Any) -> None:
    mode = str(ctx.params.get("mode", "universal")).strip().lower()
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "RG", sublabel=mode.upper(), sym_size=10.5)
    ay = max(0.55, top_y - 0.86)
    if ctx.h >= 2.6:
        arr = "<->" if mode == "universal" else "->"
        ctx.line([(cx - 0.40, ay), (cx + 0.40, ay)], lw=1.0, arrow=arr, zorder=4)


# ---------------------------------------------------------------------------
# 5. Multiplexers (4)
# ---------------------------------------------------------------------------


def resolve_mux(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    inputs = _clamp_int(params.get("inputs", 4), 4, 2, 16)
    sel_bits = _clamp_int(params.get("select_bits"), _ceil_log2(inputs), 1, 5)
    enable = _bool_param(params.get("enable"), True)
    active_low = _bool_param(params.get("active_low"), True)
    inv_out = _bool_param(params.get("inverted_outputs"), False)
    data_width = _clamp_int(params.get("data_width", 1), 1, 1, 4)

    ctrl: list[dict[str, Any]] = []
    if enable:
        ctrl.append(_pin("EN", "L", invert=active_low))
    ctrl.extend(_pin(f"S{i}", "L") for i in range(sel_bits))

    left_groups: list[list[dict[str, Any]]] = [ctrl]
    if data_width == 1:
        left_groups.append([_pin(f"D{i}", "L") for i in range(inputs)])
        right_groups = [[_pin("Y", "R", invert=inv_out)]]
    else:
        for ch in range(data_width):
            prefix = chr(ord("A") + ch)
            left_groups.append([_pin(f"{prefix}{i}", "L") for i in range(inputs)])
        right_groups = [[_pin(f"Y{ch}", "R", invert=inv_out) for ch in range(data_width)]]

    w = _auto_width(left_groups, right_groups, center_min=1.55, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.8)
    return {
        "pins": pins,
        "size": size,
        "label": f"MUX {inputs}:1",
        "params": {**meta, "inputs": inputs, "select_bits": sel_bits, "data_width": data_width},
    }


def draw_mux(ctx: Any) -> None:
    inputs = _clamp_int(ctx.params.get("inputs", 4), 4, 2, 16)
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "MS", sublabel=f"{inputs}:1", sym_size=10.5)
    if ctx.h >= 2.8:
        tw = min(0.84, (_xr - _xl) * 0.60)
        _draw_trapezoid(ctx, cx, max(0.75, top_y - 1.05), tw=tw, h_left=0.72, h_right=0.38, lw=0.95)


def resolve_mux_2to1(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_mux(spec, {**params, "inputs": 2, "select_bits": 1})


def resolve_mux_4to1(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_mux(spec, {**params, "inputs": 4, "select_bits": 2})


def resolve_mux_8to1(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_mux(spec, {**params, "inputs": 8, "select_bits": 3})


# ---------------------------------------------------------------------------
# 6. Demultiplexers (4)
# ---------------------------------------------------------------------------


def resolve_demux(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    outputs = _clamp_int(params.get("outputs", 4), 4, 2, 16)
    sel_bits = _clamp_int(params.get("select_bits"), _ceil_log2(outputs), 1, 5)
    enable = _bool_param(params.get("enable"), True)
    active_low = _bool_param(params.get("active_low"), True)
    inv_out = _bool_param(params.get("inverted_outputs"), False)

    ctrl: list[dict[str, Any]] = []
    if enable:
        ctrl.append(_pin("EN", "L", invert=active_low))
    ctrl.extend(_pin(f"S{i}", "L") for i in range(sel_bits))
    data = [_pin("D", "L")]
    right = [[_pin(f"Y{i}", "R", invert=inv_out) for i in range(outputs)]]

    w = _auto_width([ctrl, data], right, center_min=1.60, min_w=3.8)
    pins, size, meta = _build_box([ctrl, data], right, width=w, min_h=2.8)
    return {
        "pins": pins,
        "size": size,
        "label": f"DEMUX 1:{outputs}",
        "params": {**meta, "outputs": outputs, "select_bits": sel_bits},
    }


def draw_demux(ctx: Any) -> None:
    outputs = _clamp_int(ctx.params.get("outputs", 4), 4, 2, 16)
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "DMS", sublabel=f"1:{outputs}", sym_size=9.8)
    if ctx.h >= 2.8:
        tw = min(0.84, (_xr - _xl) * 0.60)
        _draw_trapezoid(ctx, cx, max(0.75, top_y - 1.05), tw=tw, h_left=0.38, h_right=0.72, lw=0.95)


def resolve_demux_1to2(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_demux(spec, {**params, "outputs": 2, "select_bits": 1})


def resolve_demux_1to4(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_demux(spec, {**params, "outputs": 4, "select_bits": 2})


def resolve_demux_1to8(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_demux(spec, {**params, "outputs": 8, "select_bits": 3})


# ---------------------------------------------------------------------------
# 7. Encoders (4)
# ---------------------------------------------------------------------------


def resolve_digital_encoder(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("mode", "binary")).strip().lower()
    if mode not in ("binary", "priority", "bcd"):
        mode = "binary"

    default_in = 10 if mode == "bcd" else 8
    inputs = _clamp_int(params.get("inputs", default_in), default_in, 2, 16)
    default_out = 4 if mode == "bcd" else _ceil_log2(inputs)
    outputs = _clamp_int(params.get("outputs", default_out), default_out, 1, 5)
    cascade = _bool_param(params.get("cascade"), mode == "priority")
    active_low = _bool_param(params.get("active_low"), mode in ("priority", "bcd"))

    left_groups: list[list[dict[str, Any]]] = []
    if cascade:
        left_groups.append([_pin("EI", "L", invert=active_low)])
    left_groups.append([_pin(f"I{i}", "L", invert=active_low) for i in range(inputs)])

    right_groups: list[list[dict[str, Any]]] = [[_pin(f"Y{i}", "R", invert=active_low) for i in range(outputs)]]
    if cascade:
        right_groups.append([_pin("GS", "R", invert=active_low), _pin("EO", "R", invert=active_low)])

    w = _auto_width(left_groups, right_groups, center_min=1.50, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.8)
    sub = "10→BCD" if mode == "bcd" else ("PR" if mode == "priority" else f"{inputs}→{outputs}")
    return {
        "pins": pins,
        "size": size,
        "label": f"CD {inputs}:{outputs}",
        "params": {**meta, "inputs": inputs, "outputs": outputs, "mode": mode, "_gost_sub": sub},
    }


def draw_digital_encoder(ctx: Any) -> None:
    sub = str(ctx.params.get("_gost_sub", ""))
    _draw_gost_frame(ctx, "CD", sublabel=sub or None, sym_size=10.5)


def resolve_encoder_4to2(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_digital_encoder(spec, {"inputs": 4, "outputs": 2, "mode": "binary", "cascade": False, "active_low": False, **params})


def resolve_encoder_8to3_prio(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_digital_encoder(spec, {"inputs": 8, "outputs": 3, "mode": "priority", "cascade": True, "active_low": True, **params})


def resolve_encoder_dec_bcd(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_digital_encoder(spec, {"inputs": 10, "outputs": 4, "mode": "bcd", "cascade": False, "active_low": True, **params})


# ---------------------------------------------------------------------------
# 8. Decoders (5)
# ---------------------------------------------------------------------------


def resolve_decoder(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    mode = str(params.get("mode", "binary")).strip().lower()
    if mode not in ("binary", "bcd_dec", "7seg"):
        mode = "binary"

    if mode == "bcd_dec":
        inputs = _clamp_int(params.get("inputs", 4), 4, 2, 5)
        outputs = _clamp_int(params.get("outputs", 10), 10, 2, 16)
    elif mode == "7seg":
        inputs = 4
        outputs = 7
    else:
        inputs = _clamp_int(params.get("inputs", 3), 3, 1, 5)
        outputs = _clamp_int(params.get("outputs", 2 ** inputs), 2 ** inputs, 2, 16)

    enable = _bool_param(params.get("enable"), True)
    active_low = _bool_param(params.get("active_low"), True)
    inv_out = _bool_param(params.get("inverted_outputs"), False)

    left_groups: list[list[dict[str, Any]]] = []
    ctrl: list[dict[str, Any]] = []
    if mode == "7seg":
        ctrl.extend([_pin("LT", "L", invert=active_low), _pin("BI", "L", invert=active_low)])
    elif enable:
        ctrl.append(_pin("EN", "L", invert=active_low))
    if ctrl:
        left_groups.append(ctrl)
    left_groups.append([_pin(f"A{i}", "L") for i in range(inputs)])

    if mode == "7seg":
        seg_names = ["a", "b", "c", "d", "e", "f", "g"]
        right_groups = [[_pin(s, "R", invert=inv_out) for s in seg_names]]
        sub = "7-seg"
        lbl = "DC 7-seg"
    else:
        right_groups = [[_pin(f"Y{i}", "R", invert=inv_out) for i in range(outputs)]]
        sub = "BCD→10" if mode == "bcd_dec" else f"{inputs}→{outputs}"
        lbl = f"DC {inputs}:{outputs}"

    w = _auto_width(left_groups, right_groups, center_min=1.50, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.8)
    return {
        "pins": pins,
        "size": size,
        "label": lbl,
        "params": {**meta, "inputs": inputs, "outputs": outputs, "mode": mode, "_gost_sub": sub},
    }


def draw_decoder(ctx: Any) -> None:
    mode = str(ctx.params.get("mode", "binary")).strip().lower()
    sub = str(ctx.params.get("_gost_sub", ""))
    _xl, _xr, cx, top_y = _draw_gost_frame(ctx, "DC", sublabel=sub or None, sym_size=10.5)
    if mode == "7seg" and ctx.h >= 3.0:
        _draw_7seg_digit(ctx, cx, max(0.95, top_y - 1.35), w=0.52, h=0.92, lw=1.05)


def resolve_decoder_2to4(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_decoder(spec, {"inputs": 2, "outputs": 4, "mode": "binary", "enable": True, "active_low": True, "inverted_outputs": True, **params})


def resolve_decoder_3to8(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_decoder(spec, {"inputs": 3, "outputs": 8, "mode": "binary", "enable": True, "active_low": True, "inverted_outputs": True, **params})


def resolve_decoder_bcd_dec(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_decoder(spec, {"inputs": 4, "outputs": 10, "mode": "bcd_dec", "enable": False, "inverted_outputs": True, **params})


def resolve_decoder_bcd_7seg(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return resolve_decoder(spec, {"inputs": 4, "outputs": 7, "mode": "7seg", "active_low": True, "inverted_outputs": False, **params})


# ---------------------------------------------------------------------------
# 9. Cascadable Arithmetic & Comparison (2)
# ---------------------------------------------------------------------------


def resolve_adder(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    bits = _clamp_int(params.get("bits", 4), 4, 1, 16)
    cascade = _bool_param(params.get("cascade"), True)

    left_groups: list[list[dict[str, Any]]] = []
    if cascade:
        left_groups.append([_pin("CI", "L")])
    left_groups.append([_pin(f"A{i}", "L") for i in range(bits)])
    left_groups.append([_pin(f"B{i}", "L") for i in range(bits)])

    right_groups: list[list[dict[str, Any]]] = [[_pin(f"S{i}", "R") for i in range(bits)]]
    if cascade:
        right_groups.append([_pin("CO", "R")])

    w = _auto_width(left_groups, right_groups, center_min=1.45, min_w=3.6)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=2.8, gap_units=0.60)
    return {
        "pins": pins,
        "size": size,
        "label": f"SM ({bits}-bit)",
        "params": {**meta, "bits": bits},
    }


def draw_adder(ctx: Any) -> None:
    bits = _clamp_int(ctx.params.get("bits", 4), 4, 1, 16)
    _draw_gost_frame(ctx, "SM", sublabel=f"Σ {bits}b", sym_size=10.8)


def resolve_comparator(spec: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    bits = _clamp_int(params.get("bits", 4), 4, 1, 16)
    cascade = _bool_param(params.get("cascade"), True)

    left_groups: list[list[dict[str, Any]]] = []
    if cascade:
        left_groups.append([
            _pin("I<", "L", anchorname="ILT"),
            _pin("I=", "L", anchorname="IEQ"),
            _pin("I>", "L", anchorname="IGT"),
        ])
    left_groups.append([_pin(f"A{i}", "L") for i in range(bits)])
    left_groups.append([_pin(f"B{i}", "L") for i in range(bits)])

    right_groups = [[
        _pin("A<B", "R", anchorname="LT"),
        _pin("A=B", "R", anchorname="EQ"),
        _pin("A>B", "R", anchorname="GT"),
    ]]

    w = _auto_width(left_groups, right_groups, center_min=1.55, min_w=3.8)
    pins, size, meta = _build_box(left_groups, right_groups, width=w, min_h=3.0, gap_units=0.60)
    return {
        "pins": pins,
        "size": size,
        "label": f"COMP ({bits}-bit)",
        "params": {**meta, "bits": bits},
    }


def draw_comparator(ctx: Any) -> None:
    bits = _clamp_int(ctx.params.get("bits", 4), 4, 1, 16)
    _draw_gost_frame(ctx, "COMP", sublabel=f"{bits}-bit", sym_size=9.6)


# ---------------------------------------------------------------------------
# Registries discovered by custom_symbols.py
# ---------------------------------------------------------------------------

RESOLVERS = {
    "logic_gate": resolve_logic_gate,
    "logic_and_or_not": resolve_logic_and_or_not,
    "logic_buf_3state": resolve_logic_buf_3state,
    "logic_schmitt_gost": resolve_logic_schmitt_gost,
    "ff_rs": resolve_ff_rs,
    "ff_rs_sync": resolve_ff_rs_sync,
    "ff_d_latch": resolve_ff_d_latch,
    "ff_d": resolve_ff_d,
    "ff_jk": resolve_ff_jk,
    "ff_t": resolve_ff_t,
    "ff_ms_jk": resolve_ff_ms_jk,
    "ff_monostable": resolve_ff_monostable,
    "counter": resolve_counter,
    "counter_bin": resolve_counter_bin,
    "counter_bcd": resolve_counter_bcd,
    "counter_updown": resolve_counter_updown,
    "counter_ring": resolve_counter_ring,
    "register": resolve_register,
    "shift_register": resolve_shift_register,
    "mux": resolve_mux,
    "mux_2to1": resolve_mux_2to1,
    "mux_4to1": resolve_mux_4to1,
    "mux_8to1": resolve_mux_8to1,
    "demux": resolve_demux,
    "demux_1to2": resolve_demux_1to2,
    "demux_1to4": resolve_demux_1to4,
    "demux_1to8": resolve_demux_1to8,
    "digital_encoder": resolve_digital_encoder,
    "encoder_4to2": resolve_encoder_4to2,
    "encoder_8to3_prio": resolve_encoder_8to3_prio,
    "encoder_dec_bcd": resolve_encoder_dec_bcd,
    "decoder": resolve_decoder,
    "decoder_2to4": resolve_decoder_2to4,
    "decoder_3to8": resolve_decoder_3to8,
    "decoder_bcd_dec": resolve_decoder_bcd_dec,
    "decoder_bcd_7seg": resolve_decoder_bcd_7seg,
    "adder": resolve_adder,
    "comparator": resolve_comparator,
}

SYMBOLS = {
    "logic_gate": draw_logic_gate,
    "logic_and_or_not": draw_logic_and_or_not,
    "logic_buf_3state": draw_logic_buf_3state,
    "logic_schmitt_gost": draw_logic_schmitt_gost,
    "ff_rs": draw_ff_rs,
    "ff_rs_sync": draw_ff_rs_sync,
    "ff_d_latch": draw_ff_d_latch,
    "ff_d": draw_ff_d,
    "ff_jk": draw_ff_jk,
    "ff_t": draw_ff_t,
    "ff_ms_jk": draw_ff_ms_jk,
    "ff_monostable": draw_ff_monostable,
    "counter": draw_counter,
    "counter_bin": draw_counter,
    "counter_bcd": draw_counter,
    "counter_updown": draw_counter,
    "counter_ring": draw_counter_ring,
    "register": draw_register,
    "shift_register": draw_shift_register,
    "mux": draw_mux,
    "mux_2to1": draw_mux,
    "mux_4to1": draw_mux,
    "mux_8to1": draw_mux,
    "demux": draw_demux,
    "demux_1to2": draw_demux,
    "demux_1to4": draw_demux,
    "demux_1to8": draw_demux,
    "digital_encoder": draw_digital_encoder,
    "encoder_4to2": draw_digital_encoder,
    "encoder_8to3_prio": draw_digital_encoder,
    "encoder_dec_bcd": draw_digital_encoder,
    "decoder": draw_decoder,
    "decoder_2to4": draw_decoder,
    "decoder_3to8": draw_decoder,
    "decoder_bcd_dec": draw_decoder,
    "decoder_bcd_7seg": draw_decoder,
    "adder": draw_adder,
    "comparator": draw_comparator,
}
