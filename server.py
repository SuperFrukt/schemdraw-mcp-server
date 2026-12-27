"""
Schemdraw MCP Server

Electronic circuit diagram drawing server using the Model Context Protocol (MCP).
Provides tools for creating, editing, inspecting, validating, and exporting
circuit diagrams using schemdraw.
"""

import functools
import json
import math
import os
import re
import asyncio
import base64
from io import BytesIO
from pathlib import Path
from typing import Any

import schemdraw.elements as elm
import schemdraw.logic as logic
import schemdraw.dsp as dsp
from schemdraw import Drawing
from custom_symbols import (
    SmartIc,
    build_custom_element,
    build_ic_kwargs,
    default_strict_symbols,
    discover_symbol_renderer,
    discover_symbol_resolver,
    resolve_custom_spec,
)
from extra_elements import EXTRA_ELEMENTS, WheatstoneIEC
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
)

# Global state: current drawing, placed components, geometry tracking, and circuit spec
current_drawing = None
components: dict[str, Any] = {}
component_types: dict[str, str] = {}
circuit_state: dict[str, Any] = {
    "title": "",
    "fontsize": 9,
    "style": "iec",
    "strict_symbols": default_strict_symbols(),
    "components": [],
    "connections": [],
    "wires": [],
    "labels": [],
}
wire_segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
label_points: list[tuple[float, float]] = []
dot_points: list[tuple[float, float]] = []
custom_modules: dict[str, dict[str, Any]] = {}
custom_aliases: dict[str, str] = {}
custom_renderers: dict[str, tuple[str, Any]] = {}
custom_resolvers: dict[str, Any] = {}
_custom_libs_loaded: bool = False
_component_map_cache = None

PARAMETRIC_CUSTOM_KEYS: tuple[str, ...] = (
    "bits",
    "inputs",
    "outputs",
    "select_bits",
    "modulus",
    "count_dir",
    "mode",
    "reset",
    "preset",
    "enable",
    "cascade",
    "active_low",
    "inverted_outputs",
    "tristate",
    "clk_edge",
    "data_width",
    "groups",
    "open_collector",
    "params",
)

NON_TERMINAL_TYPES = {
    "ground",
    "gnd",
    "groundchassis",
    "groundsignal",
    "vdd",
    "vss",
    "dot",
    "label",
    "line",
    "wire",
    "gap",
    "arrow",
    "arrowhead",
    "currentlabel",
    "currentlabelinline",
    "voltagelabelarc",
    "annotate",
    "tag",
    "zlabel",
    "arc2",
    "arc3",
    "arcn",
    "arcz",
    "ortholines",
    "rightlines",
    "busconnect",
    "busline",
    "databusline",
}

EXCLUDED_RAW_ELEMENTS = {
    "Element",
    "Element2Term",
    "ElementCompound",
    "ElementDrawing",
    "IcPin",
    "ArcLoop",
    "BitField",
    "Container",
    "ElementImage",
    "ElementTwoport",
    "Encircle",
    "EncircleBox",
    "LoopCurrent",
    "Table",
    "TimingDiagram",
}

COMPONENT_ALIASES = {
    "npn": "bjtnpn",
    "bjt_npn": "bjtnpn",
    "pnp": "bjtpnp",
    "bjt_pnp": "bjtpnp",
    "nmos": "nfet",
    "mosfet_n": "nfet",
    "pmos": "pfet",
    "mosfet_p": "pfet",
    "voltage_source": "sourcev",
    "vsource": "sourcev",
    "current_source": "sourcei",
    "isource": "sourcei",
    "ac_source": "sourcesin",
    "and_gate": "and",
    "or_gate": "or",
    "not_gate": "not",
    "nand_gate": "nand",
    "nor_gate": "nor",
    "xor_gate": "xor",
    "xnor_gate": "xnor",
    "schmitt_nand": "schmittnand",
    "gnd": "ground",
    "electrolytic": "capacitorpolar",
    "cap_polar": "capacitorpolar",
    "elcap": "capacitorpolar",
    "capacitor_polar": "capacitorpolar",
    "mov": "varistor",
    "vdr": "varistor",
    "piezo": "buzzer",
    "sounder": "buzzer",
    "opto_triac": "optotriac",
    "moc3021": "optotriac",
    "hall": "hallsensor",
    "hall_sensor": "hallsensor",
    "gost_and": "gostand",
    "gost_nand": "gostnand",
    "gost_or": "gostor",
    "gost_nor": "gostnor",
    "gost_xor": "gostxor",
    "gost_xnor": "gostxnor",
    "gost_not": "gostnot",
}

LABEL_LOC_MAP = {
    "right": {"top": "top", "bottom": "bottom", "left": "left", "right": "right", "center": "center"},
    "left": {"top": "bottom", "bottom": "top", "left": "right", "right": "left", "center": "center"},
    "up": {"left": "top", "right": "bottom", "top": "right", "bottom": "left", "center": "center"},
    "down": {"left": "top", "right": "bottom", "top": "left", "bottom": "right", "center": "center"},
}


def _apply_style(style: str = "iec") -> str:
    """Apply schemdraw element style ('iec'/'gost' -> STYLE_IEC, 'ieee' -> STYLE_IEEE)."""
    global _component_map_cache
    norm = (style or "iec").lower()
    if norm in ("ieee", "ansi", "us"):
        elm.style(elm.STYLE_IEEE)
        applied = "ieee"
    else:
        # Default: IEC (rectangular resistors, matching Russian GOST 2.728-74)
        elm.style(elm.STYLE_IEC)
        applied = "iec"
    _component_map_cache = None
    return applied


def reset_drawing(
    title: str = "",
    fontsize: float = 9,
    style: str = "iec",
    strict_symbols: bool | None = None,
):
    """Reset the active circuit drawing and all tracked state."""
    global current_drawing, components, component_types, circuit_state, wire_segments, label_points, dot_points
    applied_style = _apply_style(style)
    eff_strict = default_strict_symbols() if strict_symbols is None else bool(strict_symbols)
    current_drawing = Drawing(show=False)
    current_drawing.config(fontsize=fontsize)
    if title:
        current_drawing.title = title
    components = {}
    component_types = {}
    circuit_state = {
        "title": title,
        "fontsize": fontsize,
        "style": applied_style,
        "strict_symbols": eff_strict,
        "components": [],
        "connections": [],
        "wires": [],
        "labels": [],
    }
    wire_segments = []
    label_points = []
    dot_points = []


def _is_valid_element_factory(name: str, obj: Any) -> bool:
    """Return True if obj is a concrete schemdraw.elements.Element class or functools.partial."""
    if name in EXCLUDED_RAW_ELEMENTS:
        return False
    target = obj.func if isinstance(obj, functools.partial) else obj
    return isinstance(target, type) and issubclass(target, elm.Element)


def _build_component_map():
    """Dynamically build a lowercase component name -> factory map from schemdraw and extra_elements."""
    modules_to_inspect = [
        (elm, "elm"),
        (logic, "logic"),
        (dsp, "dsp"),
    ]
    component_map = {}
    for module, mod_name in modules_to_inspect:
        element_list = [e_name for e_name in dir(module) if e_name[0].isupper()]
        for element_name in element_list:
            element_obj = getattr(module, element_name)
            if not _is_valid_element_factory(element_name, element_obj):
                continue
            key = element_name.lower()
            component_map[f"{mod_name}.{key}"] = element_obj
            # Preserve elm > logic > dsp priority for bare names so dsp.Speaker never shadows elm.Speaker
            if key not in component_map:
                component_map[key] = element_obj
    for element_name, element_cls in EXTRA_ELEMENTS.items():
        key = element_name.lower()
        component_map[f"extra.{key}"] = element_cls
        if key not in component_map:
            component_map[key] = element_cls
    return component_map


def _load_custom_libraries(force: bool = False):
    """Load optional custom module definitions from JSON libraries (libraries/*.json and SCHEMDRAW_LIBS)."""
    global custom_modules, custom_aliases, custom_renderers, custom_resolvers, _custom_libs_loaded
    if _custom_libs_loaded and not force:
        return
    custom_modules = {}
    custom_aliases = {}
    custom_renderers = {}
    custom_resolvers = {}
    _custom_libs_loaded = True

    json_files: list[Path] = []
    disable_default = os.environ.get("SCHEMDRAW_DISABLE_DEFAULT_LIBS", "").lower() in ("1", "true", "yes")
    if not disable_default:
        default_dir = Path(__file__).resolve().parent / "libraries"
        if default_dir.is_dir():
            json_files.extend(sorted(default_dir.glob("*.json")))

    env_libs = os.environ.get("SCHEMDRAW_LIBS", "")
    if env_libs:
        for raw_entry in env_libs.split(os.pathsep):
            entry = raw_entry.strip()
            if not entry:
                continue
            p = Path(entry)
            if p.is_file() and p.suffix.lower() == ".json":
                json_files.append(p)
            elif p.is_dir():
                json_files.extend(sorted(p.glob("*.json")))

    seen: set[Path] = set()
    for jf in json_files:
        resolved = jf.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        try:
            data = json.loads(resolved.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for mod_name, spec in data.items():
            if not isinstance(spec, dict):
                continue
            key = str(mod_name).lower()
            custom_modules[key] = spec
            renderer = discover_symbol_renderer(str(mod_name), spec, resolved)
            if renderer is not None:
                custom_renderers[key] = renderer
            resolver = discover_symbol_resolver(str(mod_name), spec, resolved)
            if resolver is not None:
                custom_resolvers[key] = resolver
            for alias in spec.get("aliases", []) or []:
                if isinstance(alias, str) and alias.strip():
                    custom_aliases[alias.lower()] = key


def _get_custom_module(component_type: str) -> dict[str, Any] | None:
    """Look up a custom JSON module definition by name or alias."""
    _load_custom_libraries()
    key = component_type.lower()
    key = custom_aliases.get(key, key)
    return custom_modules.get(key)


def _get_custom_renderer(component_type: str) -> tuple[str, Any] | None:
    """Look up an optional extended-symbol Python renderer by module name or alias."""
    _load_custom_libraries()
    key = component_type.lower()
    key = custom_aliases.get(key, key)
    return custom_renderers.get(key)


def _get_custom_resolver(component_type: str) -> Any | None:
    """Look up an optional parametric spec resolver by module name or alias."""
    _load_custom_libraries()
    key = component_type.lower()
    key = custom_aliases.get(key, key)
    return custom_resolvers.get(key)


def get_component_class(component_type: str):
    """Return the schemdraw element class matching component_type (with common aliases)."""
    global _component_map_cache
    if _component_map_cache is None:
        _component_map_cache = _build_component_map()
    key = COMPONENT_ALIASES.get(component_type.lower(), component_type.lower())
    return _component_map_cache.get(key)


def _point_dist(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def _point_on_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    tol: float = 0.08,
) -> bool:
    """Return True if point (px, py) lies within tol of segment (x1, y1)-(x2, y2)."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq < 1e-12:
        return math.hypot(px - x1, py - y1) <= tol
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg_len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y) <= tol


def _get_terminal_anchors(comp: Any, ctype: str) -> list[str]:
    """Select electrical terminal anchors to check for a component."""
    bare_ctype = COMPONENT_ALIASES.get(ctype.lower(), ctype.lower()).split(".", 1)[-1]
    if bare_ctype in NON_TERMINAL_TYPES:
        return []
    anchors_dict = getattr(comp, "absanchors", {})
    keys = set(anchors_dict.keys())
    if "out" in keys:
        in_keys = sorted(
            [k for k in keys if re.fullmatch(r"in\d+", k)],
            key=lambda s: int(s[2:]),
        )
        if in_keys:
            return in_keys + ["out"]
    if {"anode", "cathode", "collector", "emitter"} <= keys:
        return ["anode", "cathode", "collector", "emitter"]
    if {"anode", "cathode", "mt1", "mt2"} <= keys:
        return ["anode", "cathode", "mt1", "mt2"]
    if {"base", "collector", "emitter"} <= keys:
        return ["base", "collector", "emitter"]
    if {"gate", "drain", "source"} <= keys:
        return ["gate", "drain", "source"]
    if {"D", "CLK", "Q", "Qbar"} <= keys:
        return ["D", "CLK", "Q", "Qbar"]
    if {"J", "K", "CLK", "Q", "Qbar"} <= keys:
        return ["J", "K", "CLK", "Q", "Qbar"]
    if {"p1", "p2", "s1", "s2"} <= keys:
        return ["p1", "p2", "s1", "s2"]
    if {"in", "out", "gnd"} <= keys:
        return ["in", "out", "gnd"]
    if {"vcc", "gnd", "out"} <= keys:
        return ["vcc", "gnd", "out"]
    if {"in1", "in2", "a", "b"} <= keys:
        return ["in1", "in2", "a", "b"]
    if {"a", "b", "c"} <= keys:
        return ["a", "b", "c"]
    if {"start", "end", "tap"} <= keys:
        return ["start", "end", "tap"]
    if {"N", "S", "E", "W"} <= keys:
        return ["N", "S", "E", "W"]
    if {"in1", "in2"} <= keys:
        return ["in1", "in2"]
    if {"start", "end"} <= keys:
        return ["start", "end"]
    return []


def _check_unconnected_pins(tol: float = 0.08) -> dict[str, list]:
    """Detect unconnected component terminal pins and dangling wire endpoints."""
    all_anchors: list[tuple[str, str, tuple[float, float]]] = []
    for cid, comp in components.items():
        for anc, pt in getattr(comp, "absanchors", {}).items():
            all_anchors.append((cid, anc, (float(pt[0]), float(pt[1]))))

    unconnected_pins: list[str] = []
    for cid, comp in components.items():
        ctype = component_types.get(cid, "")
        term_anchors = _get_terminal_anchors(comp, ctype)
        abs_anchors = getattr(comp, "absanchors", {})
        for anc in term_anchors:
            raw_pt = abs_anchors[anc]
            pt = (float(raw_pt[0]), float(raw_pt[1]))
            connected = False

            # Connected to any anchor on another component
            for other_cid, _other_anc, other_pt in all_anchors:
                if other_cid != cid and _point_dist(pt, other_pt) <= tol:
                    connected = True
                    break

            # Connected to any wire segment
            if not connected:
                for (x1, y1), (x2, y2) in wire_segments:
                    if _point_on_segment(pt[0], pt[1], x1, y1, x2, y2, tol):
                        connected = True
                        break

            # Connected to an explicit port/net label
            if not connected:
                for lp in label_points:
                    if _point_dist(pt, lp) <= tol:
                        connected = True
                        break

            if not connected:
                unconnected_pins.append(f"{cid}.{anc}")

    # Check dangling endpoints on non-zero-length drawn wires
    dangling_wires: list[list[float]] = []
    seen_dangling: set[tuple[float, float]] = set()
    for wire in circuit_state.get("wires", []):
        raw_pts = wire.get("points", [])
        if len(raw_pts) < 2:
            continue
        pts = [_resolve_point_spec(p) for p in raw_pts]
        # Skip zero-length dot markers such as [[x, y], [x, y]]
        if all(_point_dist(pts[0], p) < 1e-6 for p in pts[1:]):
            continue
        for ep in (pts[0], pts[-1]):
            anchored = False
            for _cid, _anc, apt in all_anchors:
                if _point_dist(ep, apt) <= tol:
                    anchored = True
                    break
            if not anchored:
                for lp in label_points:
                    if _point_dist(ep, lp) <= tol:
                        anchored = True
                        break
            if not anchored:
                touch_count = 0
                for (x1, y1), (x2, y2) in wire_segments:
                    if _point_on_segment(ep[0], ep[1], x1, y1, x2, y2, tol):
                        touch_count += 1
                        if touch_count >= 2:
                            anchored = True
                            break
            if not anchored:
                rounded = (round(ep[0], 2), round(ep[1], 2))
                if rounded not in seen_dangling:
                    seen_dangling.add(rounded)
                    dangling_wires.append([rounded[0], rounded[1]])

    # Check label-to-wire and label-to-label overlaps
    label_overlaps: list[str] = []
    label_boxes: list[tuple[str, float, float, float, float]] = []
    for lbl in circuit_state.get("labels", []):
        text = str(lbl.get("text", ""))
        cx, cy = lbl.get("box_center", lbl.get("position", [0.0, 0.0]))
        half_w = max(0.25, len(text) * 0.08)
        half_h = 0.14
        label_boxes.append((text, cx - half_w, cx + half_w, cy - half_h, cy + half_h))

    for i, (text, x_min, x_max, y_min, y_max) in enumerate(label_boxes):
        # Check against wire segments (simple center-distance / box hit check)
        for (x1, y1), (x2, y2) in wire_segments:
            # Skip very short zero-length segments
            if _point_dist((x1, y1), (x2, y2)) < 1e-6:
                continue
            # Sample 5 points along segment to check intersection with label box
            hit = False
            for k in range(5):
                t = k / 4.0
                sx = x1 + t * (x2 - x1)
                sy = y1 + t * (y2 - y1)
                if x_min <= sx <= x_max and y_min <= sy <= y_max:
                    hit = True
                    break
            if hit:
                msg = f"label '{text}' overlaps wire"
                if msg not in label_overlaps:
                    label_overlaps.append(msg)
                break
        # Check against other labels
        for j in range(i + 1, len(label_boxes)):
            o_text, ox_min, ox_max, oy_min, oy_max = label_boxes[j]
            if x_min < ox_max and x_max > ox_min and y_min < oy_max and y_max > oy_min:
                label_overlaps.append(f"label '{text}' overlaps label '{o_text}'")

    return {
        "unconnected_pins": sorted(set(unconnected_pins)),
        "dangling_wires": dangling_wires,
        "label_overlaps": label_overlaps,
    }


def _ensure_drawing():
    if current_drawing is None:
        reset_drawing()


def _do_create_circuit(
    title: str = "",
    fontsize: float = 9,
    style: str = "iec",
    strict_symbols: bool | None = None,
) -> str:
    reset_drawing(title=title, fontsize=fontsize, style=style, strict_symbols=strict_symbols)
    return (
        f"Created new circuit{f': {title}' if title else ''} "
        f"(fontsize={fontsize}, style={circuit_state['style']}, strict_symbols={circuit_state['strict_symbols']})"
    )


def _collect_used_pins(
    comp_list: list[dict[str, Any]],
    conn_list: list[dict[str, Any]],
    wire_list: list[dict[str, Any]],
    lbl_list: list[dict[str, Any]],
) -> dict[str, set[str]]:
    """Collect component_id -> set of referenced pin/anchor names from a build_circuit spec."""
    used: dict[str, set[str]] = {}

    def mark(cid: str | None, anc: str | None):
        if cid and anc:
            used.setdefault(str(cid), set()).add(str(anc))

    def mark_ref_spec(spec: Any):
        if isinstance(spec, dict):
            for key in ("ref", "ref_x", "ref_y"):
                val = spec.get(key)
                if isinstance(val, str) and "." in val:
                    cid, anc = val.split(".", 1)
                    mark(cid, anc)
            if spec.get("component") and spec.get("anchor"):
                mark(spec["component"], spec["anchor"])

    for c in comp_list:
        if c.get("at_component") and c.get("at_anchor"):
            mark(c["at_component"], c["at_anchor"])
    for conn in conn_list:
        mark(conn.get("from_component") or conn.get("from"), conn.get("from_anchor"))
        mark(conn.get("to_component") or conn.get("to"), conn.get("to_anchor"))
        for wp in conn.get("waypoints") or []:
            mark_ref_spec(wp)
    for w in wire_list:
        for pt in w.get("points") or []:
            mark_ref_spec(pt)
    for lbl in lbl_list:
        if lbl.get("component_id") and lbl.get("anchor"):
            mark(lbl["component_id"], lbl["anchor"])
        mark_ref_spec(lbl.get("position"))
    return used


def _filter_and_reslot_pins(pins: list[dict[str, Any]], keep_names: set[str]) -> list[dict[str, Any]]:
    """Keep only pins whose name is in keep_names and re-space slots cleanly per side."""
    filtered = [dict(p) for p in pins if str(p.get("name", "")) in keep_names]
    if not filtered:
        return pins
    by_side: dict[str, list[dict[str, Any]]] = {}
    for p in filtered:
        side = p.get("side", "L")
        by_side.setdefault(side, []).append(p)
    for _side, side_pins in by_side.items():
        n = len(side_pins)
        if n == 1:
            side_pins[0].pop("slot", None)
        else:
            for idx, p in enumerate(side_pins, start=1):
                p["slot"] = f"{idx}/{n}"
    return filtered


def _do_add_component(arguments: dict[str, Any], used_pins: set[str] | None = None) -> str:
    _ensure_drawing()

    component_type = arguments.get("component_type") or arguments.get("type")
    component_id = arguments.get("component_id") or arguments.get("id")
    if not component_type or not component_id:
        raise ValueError("add_component requires component_type (or type) and component_id (or id)")

    custom_spec = _get_custom_module(component_type)
    custom_renderer = _get_custom_renderer(component_type) if custom_spec is not None else None
    custom_resolver = _get_custom_resolver(component_type) if custom_spec is not None else None
    resolved_spec = custom_spec
    resolved_params: dict[str, Any] = {}
    if custom_spec is not None:
        user_params: dict[str, Any] = {}
        raw_params = arguments.get("params")
        if isinstance(raw_params, dict):
            user_params.update(raw_params)
        for pkey in PARAMETRIC_CUSTOM_KEYS:
            if pkey == "params":
                continue
            if arguments.get(pkey) is not None:
                user_params[pkey] = arguments[pkey]
        resolved_spec, resolved_params = resolve_custom_spec(custom_spec, custom_resolver, user_params)
        ComponentClass = SmartIc
        ctype_lower = "ic"
    else:
        ComponentClass = get_component_class(component_type)
        if ComponentClass is None:
            raise ValueError(f"Unknown component type: {component_type}")
        ctype_lower = COMPONENT_ALIASES.get(component_type.lower(), component_type.lower())

    eff_strict = (
        bool(arguments["strict_symbols"])
        if arguments.get("strict_symbols") is not None
        else bool(circuit_state.get("strict_symbols", default_strict_symbols()))
    )
    label = arguments.get("label") if arguments.get("label") is not None else (resolved_spec.get("label") if resolved_spec else None)
    value = arguments.get("value")
    label_loc = arguments.get("label_loc")
    explicit_label_loc = bool(label_loc)
    combined_label: str | None = None
    if label and value:
        combined_label = f"{label}\n{value}"
    elif label:
        combined_label = str(label)
    elif value:
        combined_label = str(value)

    init_kwargs: dict[str, Any] = {}
    eff_pins = arguments.get("pins") if arguments.get("pins") is not None else (resolved_spec.get("pins") if resolved_spec else None)
    eff_size = arguments.get("size") if arguments.get("size") is not None else (resolved_spec.get("size") if resolved_spec else None)
    eff_leadlen = arguments.get("leadlen") if arguments.get("leadlen") is not None else (resolved_spec.get("leadlen") if resolved_spec else None)

    # Filter unused pins ONLY when enabled in the module library definition (hide_unused_pins: true)
    # or explicitly requested via show_pins.
    if resolved_spec is not None and eff_pins:
        if arguments.get("show_pins"):
            eff_pins = _filter_and_reslot_pins(eff_pins, {str(x) for x in arguments["show_pins"]})
        elif resolved_spec.get("hide_unused_pins") and used_pins:
            eff_pins = _filter_and_reslot_pins(eff_pins, used_pins)

    bare_type = ctype_lower.split(".", 1)[-1]
    forwarded_spec_keys: tuple[str, ...] = (
        "polar",
        "core",
        "loops",
        "t1",
        "t2",
        "loop",
        "sign",
        "inputs",
        "inputnots",
        "rows",
        "cols",
        "pinsleft",
        "pinsright",
        "shownumber",
        "header_style",
        "names",
        "notch",
        "demux",
        "response",
        "digit",
        "decimal",
        "segcolor",
        "anode",
        "cathode",
        "vout",
        "labels",
    ) + PARAMETRIC_CUSTOM_KEYS

    used_builder = False
    if resolved_spec is not None:
        elem = build_custom_element(
            spec=resolved_spec,
            eff_pins=eff_pins,
            eff_size=eff_size,
            eff_leadlen=eff_leadlen,
            resolved_label=combined_label,
            explicit_label_loc=explicit_label_loc,
            renderer=custom_renderer,
            strict_symbols=eff_strict,
            params=resolved_params,
            resolver=None,
        )
        used_builder = (
            custom_renderer is not None
            and not eff_strict
            and custom_renderer[0] == "builder"
            and not isinstance(elem, SmartIc)
        )
    elif bare_type == "wheatstone":
        if arguments.get("vout") is not None:
            init_kwargs["vout"] = bool(arguments["vout"])
        if arguments.get("labels") is not None:
            init_kwargs["labels"] = list(arguments["labels"])
        if circuit_state.get("style", "iec") == "iec":
            elem = WheatstoneIEC(**init_kwargs)
        else:
            elem = ComponentClass(**init_kwargs)
    elif bare_type == "opamp":
        # Default leads=True so op-amp pins have clean horizontal stubs and
        # vertical wires never hug the triangle edge.
        init_kwargs["leads"] = bool(arguments.get("leads", True))
        if arguments.get("sign") is not None:
            init_kwargs["sign"] = bool(arguments["sign"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type in ("bjtnpn", "bjtpnp", "bjt", "bjt2", "bjtnpn2", "bjtpnp2", "jfetn", "jfetp", "jfet"):
        # Default circle=True in IEC/GOST style to match Russian schematics
        default_circle = circuit_state.get("style", "iec") == "iec"
        init_kwargs["circle"] = bool(arguments.get("circle", default_circle))
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "ic" and isinstance(eff_pins, list) and eff_pins:
        ic_kwargs, ic_clk_pins, leadlen_val = build_ic_kwargs(eff_pins, eff_size, eff_leadlen)
        elem = SmartIc(
            clk_pins=ic_clk_pins,
            leadlen_val=leadlen_val,
            active_pins=eff_pins,
            resolved_label=combined_label,
            explicit_label_loc=explicit_label_loc,
            **ic_kwargs,
        )
    elif bare_type in ("capacitor", "capacitor2"):
        if arguments.get("polar") is not None:
            init_kwargs["polar"] = bool(arguments["polar"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "inductor":
        if arguments.get("core") is not None:
            init_kwargs["core"] = int(arguments["core"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "inductor2":
        if arguments.get("loops") is not None:
            init_kwargs["loops"] = int(arguments["loops"])
        if arguments.get("core") is not None:
            init_kwargs["core"] = int(arguments["core"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "transformer":
        for k in ("t1", "t2"):
            if arguments.get(k) is not None:
                init_kwargs[k] = int(arguments[k])
        for k in ("core", "loop"):
            if arguments.get(k) is not None:
                init_kwargs[k] = bool(arguments[k])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "header":
        for k in ("rows", "cols"):
            if arguments.get(k) is not None:
                init_kwargs[k] = int(arguments[k])
        for k in ("pinsleft", "pinsright"):
            if arguments.get(k) is not None:
                init_kwargs[k] = list(arguments[k])
        if arguments.get("shownumber") is not None:
            init_kwargs["shownumber"] = bool(arguments["shownumber"])
        if arguments.get("header_style") is not None:
            init_kwargs["style"] = str(arguments["header_style"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "icdip":
        if arguments.get("pins") is not None and not isinstance(arguments["pins"], list):
            init_kwargs["pins"] = int(arguments["pins"])
        if arguments.get("names") is not None:
            init_kwargs["names"] = list(arguments["names"])
        if arguments.get("notch") is not None:
            init_kwargs["notch"] = bool(arguments["notch"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "multiplexer":
        if arguments.get("demux") is not None:
            init_kwargs["demux"] = bool(arguments["demux"])
        if arguments.get("size") is not None:
            init_kwargs["size"] = tuple(arguments["size"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type in ("and", "nand", "or", "nor", "xor", "xnor", "schmittand", "schmittnand"):
        if arguments.get("inputs") is not None:
            init_kwargs["inputs"] = int(arguments["inputs"])
        if arguments.get("inputnots") is not None:
            init_kwargs["inputnots"] = [int(x) for x in arguments["inputnots"]]
        elem = ComponentClass(**init_kwargs)
    elif bare_type in ("gostand", "gostnand", "gostor", "gostnor", "gostxor", "gostxnor"):
        if arguments.get("inputs") is not None:
            init_kwargs["inputs"] = int(arguments["inputs"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "filter":
        if arguments.get("response") is not None:
            init_kwargs["response"] = str(arguments["response"])
        elem = ComponentClass(**init_kwargs)
    elif bare_type == "sevensegment":
        if arguments.get("digit") is not None:
            init_kwargs["digit"] = arguments["digit"]
        for k in ("decimal", "anode", "cathode"):
            if arguments.get(k) is not None:
                init_kwargs[k] = bool(arguments[k])
        if arguments.get("segcolor") is not None:
            init_kwargs["segcolor"] = str(arguments["segcolor"])
        elem = ComponentClass(**init_kwargs)
    else:
        elem = ComponentClass(**init_kwargs)

    direction = arguments.get("direction", "right")
    direction_map = {"right": "right", "left": "left", "up": "up", "down": "down"}
    length = arguments.get("length")
    if bare_type in ("ground", "gnd", "groundchassis", "groundsignal", "vdd", "vss"):
        # In schemdraw, elm.Ground(), elm.Vdd(), and elm.Vss() are already vertical
        # by default; calling .up()/.down() rotates them sideways!
        if length is not None and hasattr(elem, "length"):
            elem = elem.length(length)
    else:
        dir_fn = getattr(elem, direction_map.get(direction, "right"), None)
        if callable(dir_fn):
            elem = dir_fn(length) if length is not None else dir_fn()
        elif length is not None and hasattr(elem, "length"):
            elem = elem.length(length)

    if arguments.get("flip") and hasattr(elem, "flip"):
        elem = elem.flip()
    if arguments.get("reverse") and hasattr(elem, "reverse"):
        elem = elem.reverse()

    self_anchor = arguments.get("anchor")
    if self_anchor and hasattr(elem, "anchor"):
        elem = elem.anchor(self_anchor)

    at_comp_id = arguments.get("at_component")
    at_anchor = arguments.get("at_anchor")
    position = arguments.get("position")
    resolved_pos: list[float] | None = None
    if at_comp_id and at_comp_id in components:
        ref_comp = components[at_comp_id]
        if at_anchor and at_anchor in ref_comp.absanchors:
            pt = ref_comp.absanchors[at_anchor]
        elif hasattr(ref_comp, "end"):
            pt = ref_comp.end
        elif hasattr(ref_comp, "center"):
            pt = ref_comp.center
        else:
            pt = (0.0, 0.0)
        elem = elem.at(pt)
        resolved_pos = [round(float(pt[0]), 3), round(float(pt[1]), 3)]
    elif position and len(position) >= 2:
        pt = (float(position[0]), float(position[1]))
        elem = elem.at(pt)
        resolved_pos = [round(pt[0], 3), round(pt[1], 3)]
    elif len(components) == 0:
        elem = elem.at((0.0, 0.0))
        resolved_pos = [0.0, 0.0]
    else:
        last_component = list(components.values())[-1]
        if "end" in getattr(last_component, "absanchors", {}):
            pt = last_component.absanchors["end"]
            elem = elem.at(pt)
            resolved_pos = [round(float(pt[0]), 3), round(float(pt[1]), 3)]
        elif hasattr(last_component, "end"):
            pt = last_component.end
            elem = elem.at(pt)
            resolved_pos = [round(float(pt[0]), 3), round(float(pt[1]), 3)]

    if label_loc:
        mapped_loc = LABEL_LOC_MAP.get(direction, {}).get(label_loc, label_loc)
        lbl_kwargs = {"loc": mapped_loc}
    elif custom_spec is not None and combined_label:
        lbl_kwargs = {"loc": "center"}
    else:
        lbl_kwargs = {}
    if combined_label and (not used_builder or explicit_label_loc):
        elem = elem.label(combined_label, **lbl_kwargs)

    component = current_drawing.add(elem)
    components[component_id] = component
    component_types[component_id] = "ic" if custom_spec is not None else component_type

    spec: dict[str, Any] = {
        "id": component_id,
        "type": component_type,
        "direction": direction,
        "position": resolved_pos,
    }
    for opt_key in ("label", "value", "label_loc", "anchor", "at_component", "at_anchor", "flip", "reverse", "length", "strict_symbols") + forwarded_spec_keys:
        if arguments.get(opt_key) is not None:
            spec[opt_key] = arguments[opt_key]
    circuit_state["components"].append(spec)

    anchor_names = sorted(list(getattr(component, "absanchors", {}).keys()))[:12]
    return f"Added '{component_id}' ({component_type}); anchors={anchor_names}"


def _resolve_anchor_point(
    anchors_dict: dict[str, Any],
    req: str | None,
    fallbacks: list[str],
) -> tuple[tuple[float, float], str]:
    if req:
        if req in anchors_dict:
            pt = anchors_dict[req]
            return (float(pt[0]), float(pt[1])), req
        raise KeyError(f"Anchor '{req}' not found. Available: {sorted(anchors_dict.keys())}")
    for fb in fallbacks:
        if fb in anchors_dict:
            pt = anchors_dict[fb]
            return (float(pt[0]), float(pt[1])), fb
    if anchors_dict:
        first = next(iter(anchors_dict))
        pt = anchors_dict[first]
        return (float(pt[0]), float(pt[1])), first
    raise KeyError("Component has no anchors")


def _resolve_point_spec(pt_spec: Any) -> tuple[float, float]:
    """Resolve [x, y], {'ref': 'Id.anchor', 'dx': 0, 'dy': 0}, or {'ref_x': 'Id.a', 'ref_y': 'Id.b', 'dx': 0, 'dy': 0}."""
    if isinstance(pt_spec, dict):
        dx = float(pt_spec.get("dx", 0.0))
        dy = float(pt_spec.get("dy", 0.0))

        def lookup(ref_str: str) -> tuple[float, float]:
            if "." not in ref_str:
                raise ValueError(f"Invalid ref '{ref_str}'; expected 'ComponentId.anchor'")
            cid, anc = ref_str.split(".", 1)
            if cid not in components:
                raise ValueError(f"Point ref component '{cid}' not found")
            anchors = getattr(components[cid], "absanchors", {})
            if anc not in anchors:
                raise KeyError(f"Anchor '{anc}' not found on '{cid}'. Available: {sorted(anchors.keys())}")
            b = anchors[anc]
            return (float(b[0]), float(b[1]))

        if "ref_x" in pt_spec or "ref_y" in pt_spec:
            px = lookup(pt_spec["ref_x"])[0] if "ref_x" in pt_spec else float(pt_spec.get("x", 0.0))
            py = lookup(pt_spec["ref_y"])[1] if "ref_y" in pt_spec else float(pt_spec.get("y", 0.0))
            return (px + dx, py + dy)

        ref = pt_spec.get("ref", "")
        if ref:
            bx, by = lookup(ref)
            return (bx + dx, by + dy)
        cid = pt_spec.get("component", "")
        anc = pt_spec.get("anchor", "")
        bx, by = lookup(f"{cid}.{anc}")
        return (bx + dx, by + dy)
    return (float(pt_spec[0]), float(pt_spec[1]))


def _do_connect_components(arguments: dict[str, Any]) -> str:
    if current_drawing is None:
        raise ValueError("No circuit created")

    from_id = arguments.get("from_component") or arguments.get("from")
    to_id = arguments.get("to_component") or arguments.get("to")
    if not from_id or not to_id:
        raise ValueError("connect_components requires from_component (or from) and to_component (or to)")

    connection_type = arguments.get("connection_type") or arguments.get("type") or "wire"
    route = arguments.get("route", "straight")
    waypoints = arguments.get("waypoints") or []
    dashed = bool(arguments.get("dashed", False))

    if from_id not in components:
        raise ValueError(f"Component '{from_id}' not found")
    if to_id not in components:
        raise ValueError(f"Component '{to_id}' not found")

    from_anchors = getattr(components[from_id], "absanchors", {})
    to_anchors = getattr(components[to_id], "absanchors", {})

    p_from, used_from = _resolve_anchor_point(
        from_anchors,
        arguments.get("from_anchor"),
        ["end", "out", "collector", "drain", "center", "start"],
    )
    p_to, used_to = _resolve_anchor_point(
        to_anchors,
        arguments.get("to_anchor"),
        ["start", "in2", "in1", "base", "gate", "center", "end"],
    )

    pts = [p_from]
    if waypoints:
        for wp in waypoints:
            pts.append(_resolve_point_spec(wp))
    elif route == "hv":
        pts.append((p_to[0], p_from[1]))
    elif route == "vh":
        pts.append((p_from[0], p_to[1]))
    elif route == "manhattan":
        if abs(p_from[0] - p_to[0]) > 1e-6 and abs(p_from[1] - p_to[1]) > 1e-6:
            mid_x = (p_from[0] + p_to[0]) / 2.0
            pts.append((mid_x, p_from[1]))
            pts.append((mid_x, p_to[1]))
    pts.append(p_to)

    ls = "--" if dashed else "-"
    seg_count = 0
    for i in range(len(pts) - 1):
        if abs(pts[i][0] - pts[i + 1][0]) > 1e-6 or abs(pts[i][1] - pts[i + 1][1]) > 1e-6:
            current_drawing.add(elm.Line(ls=ls).at(pts[i]).to(pts[i + 1]))
            wire_segments.append((pts[i], pts[i + 1]))
            seg_count += 1

    if connection_type in ("dot", "dot_both"):
        current_drawing.add(elm.Dot().at(p_from))
        dot_points.append(p_from)
    if connection_type in ("dot_end", "dot_both"):
        current_drawing.add(elm.Dot().at(p_to))
        dot_points.append(p_to)

    conn_spec: dict[str, Any] = {
        "from": from_id,
        "from_anchor": used_from,
        "to": to_id,
        "to_anchor": used_to,
        "connection_type": connection_type,
        "route": route,
    }
    if waypoints:
        conn_spec["waypoints"] = waypoints
    if dashed:
        conn_spec["dashed"] = True
    circuit_state["connections"].append(conn_spec)

    return f"Connected '{from_id}.{used_from}' -> '{to_id}.{used_to}' ({seg_count} segments)"


def _do_draw_wire(arguments: dict[str, Any]) -> str:
    _ensure_drawing()
    raw_pts = arguments["points"]
    if len(raw_pts) < 2:
        raise ValueError("Need at least 2 points")
    dashed = bool(arguments.get("dashed", False))
    ls = "--" if dashed else "-"
    pts = [_resolve_point_spec(p) for p in raw_pts]
    seg_count = 0
    for i in range(len(pts) - 1):
        current_drawing.add(elm.Line(ls=ls).at(pts[i]).to(pts[i + 1]))
        if _point_dist(pts[i], pts[i + 1]) > 1e-6:
            wire_segments.append((pts[i], pts[i + 1]))
            seg_count += 1
    if arguments.get("dot_start"):
        current_drawing.add(elm.Dot().at(pts[0]))
        dot_points.append(pts[0])
    if arguments.get("dot_end"):
        current_drawing.add(elm.Dot().at(pts[-1]))
        dot_points.append(pts[-1])

    wire_spec: dict[str, Any] = {
        "points": [[round(p[0], 3), round(p[1], 3)] for p in pts],
    }
    for opt_key in ("dot_start", "dot_end", "dashed"):
        if arguments.get(opt_key):
            wire_spec[opt_key] = True
    circuit_state["wires"].append(wire_spec)

    return f"Drew wire with {seg_count} segments"


def _do_add_label(arguments: dict[str, Any]) -> str:
    _ensure_drawing()
    text = arguments["text"]
    loc = arguments.get("loc", "top")
    pos = arguments.get("position")
    comp_id = arguments.get("component_id")
    anc = arguments.get("anchor")
    if comp_id and comp_id in components:
        anchors = getattr(components[comp_id], "absanchors", {})
        if anc and anc in anchors:
            raw_pt = anchors[anc]
        else:
            raw_pt = next(iter(anchors.values()))
        pt = (float(raw_pt[0]), float(raw_pt[1]))
    elif pos is not None:
        pt = _resolve_point_spec(pos)
    else:
        pt = (0.0, 0.0)
    # Apply clean default offset so label text never sits directly on the wire/node
    ofst_map = {
        "top": (0.0, 0.32),
        "bottom": (0.0, -0.32),
        "left": (-0.18, 0.0),
        "right": (0.18, 0.0),
        "center": (0.0, 0.0),
    }
    ofst = ofst_map.get(loc, (0.0, 0.0))
    current_drawing.add(elm.Label().at((pt[0] + ofst[0], pt[1] + ofst[1])).label(text, loc=loc))
    label_points.append(pt)

    half_w = max(0.25, len(text) * 0.08)
    box_cx = pt[0] + ofst[0] + (half_w if loc == "right" else (-half_w if loc == "left" else 0.0))
    box_cy = pt[1] + ofst[1]
    lbl_spec: dict[str, Any] = {
        "text": text,
        "position": [round(pt[0], 3), round(pt[1], 3)],
        "box_center": [round(box_cx, 3), round(box_cy, 3)],
        "loc": loc,
    }
    if comp_id:
        lbl_spec["component_id"] = comp_id
    if anc:
        lbl_spec["anchor"] = anc
    circuit_state["labels"].append(lbl_spec)

    return f"Added label '{text}' at {pt}"


def _add_auto_junction_dots(tol: float = 0.05) -> int:
    """Automatically add junction dots wherever 3+ wire/terminal branches meet."""
    if current_drawing is None:
        return 0
    candidates: list[tuple[float, float]] = []
    for p1, p2 in wire_segments:
        candidates.append(p1)
        candidates.append(p2)
    term_pts: list[tuple[float, float]] = []
    for cid, comp in components.items():
        ctype = component_types.get(cid, "")
        abs_anchors = getattr(comp, "absanchors", {})
        for anc in _get_terminal_anchors(comp, ctype):
            raw = abs_anchors[anc]
            pt = (float(raw[0]), float(raw[1]))
            term_pts.append(pt)
            candidates.append(pt)

    unique_pts: list[tuple[float, float]] = []
    for c in candidates:
        if not any(_point_dist(c, u) <= tol for u in unique_pts):
            unique_pts.append(c)

    # Skip placing dots directly on an op-amp triangle output tip or on IC/block module pins
    skip_dot_pts: list[tuple[float, float]] = []
    block_types = {"ic", "icdip", "ic555", "box", "multiplexer", "adc", "dac"}
    for cid, comp in components.items():
        ct = component_types.get(cid, "").lower()
        abs_anchors = getattr(comp, "absanchors", {})
        if ct == "opamp":
            out_pt = abs_anchors.get("out")
            if out_pt is not None:
                skip_dot_pts.append((float(out_pt[0]), float(out_pt[1])))
        elif ct in block_types:
            for pt in abs_anchors.values():
                skip_dot_pts.append((float(pt[0]), float(pt[1])))

    added = 0
    for v in unique_pts:
        if any(_point_dist(v, d) <= tol for d in dot_points):
            continue
        if any(_point_dist(v, t) <= tol for t in skip_dot_pts):
            continue
        branches = 0
        for tp in term_pts:
            if _point_dist(v, tp) <= tol:
                branches += 1
        for p1, p2 in wire_segments:
            at_p1 = _point_dist(v, p1) <= tol
            at_p2 = _point_dist(v, p2) <= tol
            if at_p1 or at_p2:
                branches += 1
            elif _point_on_segment(v[0], v[1], p1[0], p1[1], p2[0], p2[1], tol):
                branches += 2
        if branches >= 3:
            current_drawing.add(elm.Dot().at(v))
            dot_points.append(v)
            added += 1
    return added


def _do_save_circuit(arguments: dict[str, Any]) -> Path:
    if current_drawing is None:
        raise ValueError("No circuit created")

    filename = arguments["filename"]
    format_type = arguments.get("format", "svg")
    dpi = arguments.get("dpi", 150)

    if not filename.endswith(f".{format_type}"):
        filename = f"{filename}.{format_type}"

    filepath = Path(filename).resolve()
    filepath.parent.mkdir(parents=True, exist_ok=True)

    if len(components) == 0:
        current_drawing.add(elm.Dot().at((0, 0)))

    save_args: dict[str, Any] = {"transparent": False}
    if format_type in ["png", "pdf"]:
        save_args["dpi"] = dpi

    current_drawing.save(str(filepath), **save_args)
    return filepath


# Initialize MCP server
server = Server("schemdraw-mcp-server")


@server.list_resources()
async def handle_list_resources() -> list[Resource]:
    """List available MCP resources."""
    return [
        Resource(
            uri="circuit://current",
            name="Current Circuit",
            description="Circuit diagram currently being edited",
            mimeType="image/png",
        )
    ]


@server.read_resource()
async def handle_read_resource(uri: str) -> str:
    """Read an MCP resource."""
    if uri == "circuit://current":
        if current_drawing is None:
            return "No circuit available"
        buf = BytesIO()
        current_drawing.save(buf, transparent=False, dpi=150)
        buf.seek(0)
        img_data = base64.b64encode(buf.getvalue()).decode()
        return f"data:image/png;base64,{img_data}"
    raise ValueError(f"Unknown resource: {uri}")


@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """List available MCP tools."""
    return [
        Tool(
            name="build_circuit",
            description="Build an entire circuit in one batch call (components, connections, wires, labels, optional save) and automatically report unconnected_pins and dangling_wires",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Optional circuit title"},
                    "fontsize": {"type": "number", "description": "Optional base font size (default: 9)"},
                    "style": {
                        "type": "string",
                        "enum": ["iec", "gost", "ieee"],
                        "description": "Symbol standard: 'iec'/'gost' (rectangular resistors, default) or 'ieee' (zigzag resistors)",
                    },
                    "strict_symbols": {
                        "type": "boolean",
                        "description": "If true, render custom library modules as plain strict rectangles ignoring companion Python extended-symbol scripts (default: false, or SCHEMDRAW_STRICT_SYMBOLS env var)",
                    },
                    "append": {
                        "type": "boolean",
                        "description": "If true, append to the existing circuit instead of resetting it (useful for splitting large 40+ element schematics into 2-3 batches)",
                    },
                    "auto_junction_dots": {
                        "type": "boolean",
                        "description": "Automatically add junction dots at 3+ branch nodes (default: true)",
                    },
                    "components": {
                        "type": "array",
                        "description": "List of component specs (same fields as add_component; accepts type/id aliases)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "type": {"type": "string"},
                                "component_type": {"type": "string"},
                                "id": {"type": "string"},
                                "component_id": {"type": "string"},
                                "label": {"type": "string"},
                                "value": {"type": "string"},
                                "label_loc": {"type": "string"},
                                "position": {"type": "array", "items": {"type": "number"}},
                                "at_component": {"type": "string"},
                                "at_anchor": {"type": "string"},
                                "anchor": {"type": "string"},
                                "direction": {"type": "string", "enum": ["right", "left", "up", "down"]},
                                "flip": {"type": "boolean"},
                                "reverse": {"type": "boolean"},
                                "leads": {"type": "boolean"},
                                "circle": {"type": "boolean"},
                                "pins": {
                                    "type": ["array", "integer"],
                                    "description": "Custom pin list for type='ic' ({name, pin, side, slot, pos, invert, clk, decoration}) or integer pin count for type='icdip'",
                                    "items": {"type": "object"},
                                },
                                "size": {"type": "array", "items": {"type": "number"}},
                                "leadlen": {"type": "number"},
                                "show_pins": {"type": "array", "items": {"type": "string"}},
                                "strict_symbols": {"type": "boolean"},
                                "length": {"type": "number"},
                                "polar": {"type": "boolean"},
                                "core": {"type": ["integer", "boolean"]},
                                "loops": {"type": "integer"},
                                "t1": {"type": "integer"},
                                "t2": {"type": "integer"},
                                "loop": {"type": "boolean"},
                                "sign": {"type": "boolean"},
                                "inputs": {"type": "integer"},
                                "inputnots": {"type": "array", "items": {"type": "integer"}},
                                "rows": {"type": "integer"},
                                "cols": {"type": "integer"},
                                "pinsleft": {"type": "array", "items": {"type": "string"}},
                                "pinsright": {"type": "array", "items": {"type": "string"}},
                                "shownumber": {"type": "boolean"},
                                "header_style": {"type": "string"},
                                "names": {"type": "array", "items": {"type": "string"}},
                                "notch": {"type": "boolean"},
                                "demux": {"type": "boolean"},
                                "response": {"type": "string"},
                                "digit": {"type": ["integer", "string"]},
                                "decimal": {"type": "boolean"},
                                "segcolor": {"type": "string"},
                                "anode": {"type": "boolean"},
                                "cathode": {"type": "boolean"},
                                "vout": {"type": "boolean"},
                                "labels": {"type": "array", "items": {"type": "string"}},
                                "bits": {"type": "integer", "description": "Bit width for parametric counters, registers, adders, comparators, buffers"},
                                "outputs": {"type": "integer", "description": "Output count for parametric demultiplexers, encoders, decoders, ring counters"},
                                "select_bits": {"type": "integer", "description": "Address/select bit count for MUX/DEMUX"},
                                "modulus": {"type": "integer", "description": "Counting modulus (e.g. 10 for BCD) for parametric counters"},
                                "count_dir": {"type": "string", "enum": ["up", "down", "updown"], "description": "Count direction for parametric counters"},
                                "mode": {"type": "string", "description": "Operating mode for parametric gates, shift registers, encoders, decoders, counters"},
                                "reset": {"type": ["boolean", "string"], "description": "Include reset input (true/false/'sync'/'async')"},
                                "preset": {"type": ["boolean", "string"], "description": "Include preset/load input"},
                                "enable": {"type": "boolean", "description": "Include enable input"},
                                "cascade": {"type": "boolean", "description": "Include cascade carry/borrow/expansion pins"},
                                "active_low": {"type": "boolean", "description": "Use active-low control inputs"},
                                "inverted_outputs": {"type": "boolean", "description": "Invert outputs with bubbles"},
                                "tristate": {"type": "boolean", "description": "Show 3-state output capability"},
                                "clk_edge": {"type": "string", "enum": ["rising", "falling"], "description": "Clock active edge"},
                                "data_width": {"type": "integer", "description": "Data word width per channel (e.g. multi-bit MUX)"},
                                "groups": {"type": "array", "items": {"type": "integer"}, "description": "AND-group input widths for AOI gates (e.g. [2, 2])"},
                                "open_collector": {"type": "boolean", "description": "Mark open-collector/open-drain output"},
                                "params": {"type": "object", "description": "Arbitrary parametric kwargs dict forwarded to custom module resolvers"},
                            },
                        },
                    },
                    "connections": {
                        "type": "array",
                        "description": "List of connection specs (same fields as connect_components; accepts from/to/type aliases)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "from": {"type": "string"},
                                "from_component": {"type": "string"},
                                "to": {"type": "string"},
                                "to_component": {"type": "string"},
                                "from_anchor": {"type": "string"},
                                "to_anchor": {"type": "string"},
                                "type": {"type": "string", "enum": ["wire", "dot", "dot_end", "dot_both"]},
                                "connection_type": {"type": "string", "enum": ["wire", "dot", "dot_end", "dot_both"]},
                                "route": {"type": "string", "enum": ["straight", "hv", "vh", "manhattan"]},
                                "waypoints": {"type": "array", "items": {"type": ["array", "object"]}},
                                "dashed": {"type": "boolean"},
                            },
                        },
                    },
                    "wires": {
                        "type": "array",
                        "description": "List of wire specs (same fields as draw_wire)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "points": {"type": "array", "items": {"type": ["array", "object"]}},
                                "dot_start": {"type": "boolean"},
                                "dot_end": {"type": "boolean"},
                                "dashed": {"type": "boolean"},
                            },
                            "required": ["points"],
                        },
                    },
                    "labels": {
                        "type": "array",
                        "description": "List of label specs (same fields as add_label)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "position": {"type": ["array", "object"]},
                                "component_id": {"type": "string"},
                                "anchor": {"type": "string"},
                                "loc": {"type": "string"},
                            },
                            "required": ["text"],
                        },
                    },
                    "save": {
                        "type": "array",
                        "description": "Optional list of output files [{filename, format, dpi}]",
                        "items": {
                            "type": "object",
                            "properties": {
                                "filename": {"type": "string"},
                                "format": {"type": "string", "enum": ["png", "svg", "pdf"]},
                                "dpi": {"type": "number"},
                            },
                            "required": ["filename"],
                        },
                    },
                },
            },
        ),
        Tool(
            name="get_circuit_state",
            description="Return the full JSON state of the active circuit (components, anchors, connections, wires, labels) plus warnings for unconnected_pins and dangling_wires for inspection or targeted fixes",
            inputSchema={
                "type": "object",
                "properties": {
                    "include_anchors": {
                        "type": "boolean",
                        "description": "Include rounded [x, y] anchor coordinates for every component (default: true)",
                    }
                },
            },
        ),
        Tool(
            name="create_circuit",
            description="Create a new empty circuit diagram",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Optional circuit title"},
                    "fontsize": {"type": "number", "description": "Optional base font size (default: 9)"},
                    "style": {
                        "type": "string",
                        "enum": ["iec", "gost", "ieee"],
                        "description": "Symbol standard: 'iec'/'gost' (rectangular resistors, default) or 'ieee' (zigzag resistors)",
                    },
                    "strict_symbols": {
                        "type": "boolean",
                        "description": "If true, render custom library modules as plain strict rectangles ignoring Python extended-symbol scripts (default: false, or SCHEMDRAW_STRICT_SYMBOLS env var)",
                    },
                    "size": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Optional circuit size [width, height]",
                    },
                },
            },
        ),
        Tool(
            name="add_component",
            description="Add an electronic component to the circuit diagram",
            inputSchema={
                "type": "object",
                "properties": {
                    "component_type": {
                        "type": "string",
                        "description": "Component type from schemdraw (e.g. resistor, capacitor, inductor, opamp, bjt_npn, mosfet_n, diode, led, sourcev, ground, vdd, dot, line)",
                    },
                    "component_id": {"type": "string", "description": "Unique identifier for the component"},
                    "label": {"type": "string", "description": "Component label (optional, no length limit)"},
                    "value": {"type": "string", "description": "Component value (optional, shown alongside label)"},
                    "label_loc": {
                        "type": "string",
                        "description": "Screen-space label placement: top, bottom, left, right, center (optional)",
                    },
                    "position": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Absolute position [x, y] (optional)",
                    },
                    "at_component": {
                        "type": "string",
                        "description": "Place relative to an existing component ID (optional)",
                    },
                    "at_anchor": {
                        "type": "string",
                        "description": "Anchor on at_component to attach to (e.g. end, out, collector, emitter, in1, in2)",
                    },
                    "anchor": {
                        "type": "string",
                        "description": "Anchor on THIS component to align to position/at_component (e.g. in2, base, start)",
                    },
                    "direction": {
                        "type": "string",
                        "enum": ["right", "left", "up", "down"],
                        "description": "Component orientation (default: right)",
                    },
                    "flip": {"type": "boolean", "description": "Flip component (e.g. opamp so '+' is on top)"},
                    "reverse": {"type": "boolean", "description": "Reverse component polarity/orientation"},
                    "leads": {"type": "boolean", "description": "Include horizontal pin leads on op-amp (default: true)"},
                    "circle": {"type": "boolean", "description": "Draw transistor circle enclosure (default: true in iec/gost style)"},
                    "pins": {
                        "type": ["array", "integer"],
                        "description": "Custom pin list for type='ic' ({name, pin, side, slot, pos, invert, clk, decoration}) or integer pin count for type='icdip'",
                        "items": {"type": "object"},
                    },
                    "size": {"type": "array", "items": {"type": "number"}, "description": "Explicit [width, height] for type='ic' or 'multiplexer'"},
                    "leadlen": {"type": "number", "description": "Pin lead length for type='ic'"},
                    "show_pins": {"type": "array", "items": {"type": "string"}, "description": "Optional pin name subset to display for custom library modules"},
                    "strict_symbols": {"type": "boolean", "description": "If true, force plain strict rectangular rendering for this custom module even if an extended Python symbol script exists"},
                    "length": {"type": "number", "description": "Optional explicit length (e.g. for lines/resistors)"},
                    "polar": {"type": "boolean", "description": "Polarized flag for Capacitor/Capacitor2"},
                    "core": {"type": ["integer", "boolean"], "description": "Core bar count (Inductor/Inductor2) or core flag (Transformer)"},
                    "loops": {"type": "integer", "description": "Number of coils for Inductor2"},
                    "t1": {"type": "integer", "description": "Primary coil turns for Transformer"},
                    "t2": {"type": "integer", "description": "Secondary coil turns for Transformer"},
                    "loop": {"type": "boolean", "description": "Loop style flag for Transformer"},
                    "sign": {"type": "boolean", "description": "Show +/- signs on Opamp"},
                    "inputs": {"type": "integer", "description": "Input count for multi-input logic and GOST gates"},
                    "inputnots": {"type": "array", "items": {"type": "integer"}, "description": "1-based input indices to invert on logic gates"},
                    "rows": {"type": "integer", "description": "Row count for Header"},
                    "cols": {"type": "integer", "description": "Column count for Header"},
                    "pinsleft": {"type": "array", "items": {"type": "string"}, "description": "Left pin labels for Header"},
                    "pinsright": {"type": "array", "items": {"type": "string"}, "description": "Right pin labels for Header"},
                    "shownumber": {"type": "boolean", "description": "Show pin numbers on Header"},
                    "header_style": {"type": "string", "description": "Pin style for Header (mapped to schemdraw style)"},
                    "names": {"type": "array", "items": {"type": "string"}, "description": "Pin names for IcDIP"},
                    "notch": {"type": "boolean", "description": "Show orientation notch on IcDIP"},
                    "demux": {"type": "boolean", "description": "Render Multiplexer as demultiplexer"},
                    "response": {"type": "string", "description": "Filter response ('lp', 'hp', 'bp', 'notch')"},
                    "digit": {"type": ["integer", "string"], "description": "Displayed digit for SevenSegment"},
                    "decimal": {"type": "boolean", "description": "Show decimal point on SevenSegment"},
                    "segcolor": {"type": "string", "description": "Active segment color for SevenSegment"},
                    "anode": {"type": "boolean", "description": "Common anode label flag for SevenSegment"},
                    "cathode": {"type": "boolean", "description": "Common cathode label flag for SevenSegment"},
                    "vout": {"type": "boolean", "description": "Add vo1/vo2 output terminals on Wheatstone bridge"},
                    "labels": {"type": "array", "items": {"type": "string"}, "description": "Optional arm labels for Wheatstone bridge"},
                    "bits": {"type": "integer", "description": "Bit width for parametric counters, registers, adders, comparators, buffers"},
                    "outputs": {"type": "integer", "description": "Output count for parametric demultiplexers, encoders, decoders, ring counters"},
                    "select_bits": {"type": "integer", "description": "Address/select bit count for MUX/DEMUX"},
                    "modulus": {"type": "integer", "description": "Counting modulus (e.g. 10 for BCD) for parametric counters"},
                    "count_dir": {"type": "string", "enum": ["up", "down", "updown"], "description": "Count direction for parametric counters"},
                    "mode": {"type": "string", "description": "Operating mode for parametric gates, shift registers, encoders, decoders, counters"},
                    "reset": {"type": ["boolean", "string"], "description": "Include reset input (true/false/'sync'/'async')"},
                    "preset": {"type": ["boolean", "string"], "description": "Include preset/load input"},
                    "enable": {"type": "boolean", "description": "Include enable input"},
                    "cascade": {"type": "boolean", "description": "Include cascade carry/borrow/expansion pins"},
                    "active_low": {"type": "boolean", "description": "Use active-low control inputs"},
                    "inverted_outputs": {"type": "boolean", "description": "Invert outputs with bubbles"},
                    "tristate": {"type": "boolean", "description": "Show 3-state output capability"},
                    "clk_edge": {"type": "string", "enum": ["rising", "falling"], "description": "Clock active edge"},
                    "data_width": {"type": "integer", "description": "Data word width per channel (e.g. multi-bit MUX)"},
                    "groups": {"type": "array", "items": {"type": "integer"}, "description": "AND-group input widths for AOI gates (e.g. [2, 2])"},
                    "open_collector": {"type": "boolean", "description": "Mark open-collector/open-drain output"},
                    "params": {"type": "object", "description": "Arbitrary parametric kwargs dict forwarded to custom module resolvers"},
                },
                "required": ["component_type", "component_id"],
            },
        ),
        Tool(
            name="connect_components",
            description="Connect two components by anchor names with straight, orthogonal, or waypoint routing",
            inputSchema={
                "type": "object",
                "properties": {
                    "from_component": {"type": "string", "description": "Source component ID"},
                    "to_component": {"type": "string", "description": "Target component ID"},
                    "from_anchor": {
                        "type": "string",
                        "description": "Anchor on source component (e.g. end, out, collector, in1, in2, center). Auto-selected if omitted.",
                    },
                    "to_anchor": {
                        "type": "string",
                        "description": "Anchor on target component (e.g. start, in1, in2, base, gate, center). Auto-selected if omitted.",
                    },
                    "connection_type": {
                        "type": "string",
                        "enum": ["wire", "dot", "dot_end", "dot_both"],
                        "description": "Connection style (default: wire)",
                    },
                    "route": {
                        "type": "string",
                        "enum": ["straight", "hv", "vh", "manhattan"],
                        "description": "Wire routing mode: straight, hv (horiz-then-vert), vh (vert-then-horiz), manhattan (default: straight)",
                    },
                    "waypoints": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "number"}},
                        "description": "Optional intermediate [x, y] points for clean routing around components",
                    },
                    "dashed": {"type": "boolean", "description": "Draw dashed wire (optional)"},
                },
                "required": ["from_component", "to_component"],
            },
        ),
        Tool(
            name="get_component_anchors",
            description="Get exact [x, y] coordinates of all anchors on a placed component",
            inputSchema={
                "type": "object",
                "properties": {"component_id": {"type": "string", "description": "Component ID to inspect"}},
                "required": ["component_id"],
            },
        ),
        Tool(
            name="draw_wire",
            description="Draw a polyline wire through explicit [x, y] points",
            inputSchema={
                "type": "object",
                "properties": {
                    "points": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "number"}},
                        "description": "List of [x, y] points",
                    },
                    "dot_start": {"type": "boolean"},
                    "dot_end": {"type": "boolean"},
                    "dashed": {"type": "boolean"},
                },
                "required": ["points"],
            },
        ),
        Tool(
            name="add_label",
            description="Place a text/net label at explicit coordinates or at a component anchor",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "position": {"type": "array", "items": {"type": "number"}},
                    "component_id": {"type": "string"},
                    "anchor": {"type": "string"},
                    "loc": {"type": "string", "description": "top, bottom, left, right, center"},
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="save_circuit",
            description="Save the circuit diagram to an image file",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Output file path"},
                    "format": {
                        "type": "string",
                        "enum": ["png", "svg", "pdf"],
                        "description": "Output format (default: svg)",
                    },
                    "dpi": {"type": "number", "description": "DPI setting for PNG/PDF output (default: 150)"},
                },
                "required": ["filename"],
            },
        ),
        Tool(
            name="get_circuit_info",
            description="Get summary information about the current circuit diagram",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="list_available_components",
            description="List all available component types from schemdraw",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="add_spacer",
            description="Add invisible spacing between components to avoid label overlap",
            inputSchema={
                "type": "object",
                "properties": {
                    "length": {"type": "number", "description": "Spacer length (default: 1.0)"},
                    "direction": {
                        "type": "string",
                        "enum": ["right", "left", "up", "down"],
                        "description": "Spacer direction (default: right)",
                    },
                },
            },
        ),
        Tool(
            name="optimize_layout",
            description="Optimize font sizing to reduce label overlap",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="create_loop_circuit",
            description="Create a closed rectangular loop circuit from a list of components",
            inputSchema={
                "type": "object",
                "properties": {
                    "components": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "type": {"type": "string"},
                                "id": {"type": "string"},
                                "label": {"type": "string"},
                                "value": {"type": "string"},
                            },
                            "required": ["type", "id"],
                        },
                        "description": "List of components to place in the loop",
                    },
                    "size": {
                        "type": "number",
                        "description": "Side length of the rectangular loop (default: 3)",
                    },
                },
                "required": ["components"],
            },
        ),
    ]


@server.call_tool()
async def handle_call_tool(
    name: str,
    arguments: dict[str, Any] | None,
) -> list[TextContent | ImageContent | EmbeddedResource]:
    """Handle incoming MCP tool calls."""
    if arguments is None:
        arguments = {}

    try:
        if name == "build_circuit":
            append = bool(arguments.get("append", False))
            comp_list = arguments.get("components") or []
            conn_list = arguments.get("connections") or []
            wire_list = arguments.get("wires") or []
            lbl_list = arguments.get("labels") or []
            save_list = arguments.get("save") or []

            if not (comp_list or conn_list or wire_list or lbl_list or save_list):
                return [TextContent(type="text", text=json.dumps({
                    "status": "error",
                    "error": "Empty build_circuit payload (0 components/connections/wires/labels). If the circuit is very large, split it into smaller batches using append=true.",
                }, ensure_ascii=False))]

            if not append or current_drawing is None:
                _do_create_circuit(
                    title=arguments.get("title", ""),
                    fontsize=arguments.get("fontsize", 9),
                    style=arguments.get("style", "iec"),
                    strict_symbols=arguments.get("strict_symbols"),
                )

            used_pins_map = _collect_used_pins(comp_list, conn_list, wire_list, lbl_list)
            for c in comp_list:
                cid = c.get("component_id") or c.get("id")
                _do_add_component(c, used_pins=used_pins_map.get(str(cid)) if cid else None)
            for conn in conn_list:
                _do_connect_components(conn)
            for w in wire_list:
                _do_draw_wire(w)
            for lbl in lbl_list:
                _do_add_label(lbl)

            auto_dots = 0
            if arguments.get("auto_junction_dots", True):
                auto_dots = _add_auto_junction_dots()

            saved_files: list[str] = []
            for s in save_list:
                saved_files.append(str(_do_save_circuit(s)))

            warnings = _check_unconnected_pins()
            result = {
                "status": "ok",
                "style": circuit_state.get("style", "iec"),
                "strict_symbols": circuit_state.get("strict_symbols", False),
                "components_count": len(components),
                "connections_count": len(conn_list),
                "wires_count": len(wire_list),
                "labels_count": len(lbl_list),
                "auto_dots_added": auto_dots,
                "saved_files": saved_files,
                "warnings": warnings,
            }
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]

        elif name == "get_circuit_state":
            if current_drawing is None:
                return [TextContent(type="text", text=json.dumps({"status": "empty", "warnings": {"unconnected_pins": [], "dangling_wires": []}}))]

            include_anchors = arguments.get("include_anchors", True)
            comp_entries = []
            for spec in circuit_state["components"]:
                entry = dict(spec)
                if include_anchors and spec["id"] in components:
                    raw_anchors = getattr(components[spec["id"]], "absanchors", {})
                    entry["anchors"] = {
                        k: [round(float(v[0]), 3), round(float(v[1]), 3)]
                        for k, v in raw_anchors.items()
                    }
                comp_entries.append(entry)

            state = {
                "title": circuit_state["title"],
                "fontsize": circuit_state["fontsize"],
                "style": circuit_state.get("style", "iec"),
                "strict_symbols": circuit_state.get("strict_symbols", False),
                "components": comp_entries,
                "connections": circuit_state["connections"],
                "wires": circuit_state["wires"],
                "labels": circuit_state["labels"],
                "warnings": _check_unconnected_pins(),
            }
            return [TextContent(type="text", text=json.dumps(state, ensure_ascii=False))]

        elif name == "create_circuit":
            msg = _do_create_circuit(
                title=arguments.get("title", ""),
                fontsize=arguments.get("fontsize", 9),
                style=arguments.get("style", "iec"),
                strict_symbols=arguments.get("strict_symbols"),
            )
            return [TextContent(type="text", text=msg)]

        elif name == "add_component":
            return [TextContent(type="text", text=_do_add_component(arguments))]

        elif name == "connect_components":
            return [TextContent(type="text", text=_do_connect_components(arguments))]

        elif name == "get_component_anchors":
            comp_id = arguments["component_id"]
            if comp_id not in components:
                return [TextContent(type="text", text=f"Component '{comp_id}' not found")]
            anchors = getattr(components[comp_id], "absanchors", {})
            formatted = {k: [round(float(v[0]), 3), round(float(v[1]), 3)] for k, v in anchors.items()}
            return [TextContent(type="text", text=json.dumps(formatted, ensure_ascii=False))]

        elif name == "draw_wire":
            return [TextContent(type="text", text=_do_draw_wire(arguments))]

        elif name == "add_label":
            return [TextContent(type="text", text=_do_add_label(arguments))]

        elif name == "save_circuit":
            filepath = _do_save_circuit(arguments)
            return [TextContent(type="text", text=f"Saved circuit to '{filepath}'")]

        elif name == "get_circuit_info":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            info_text = (
                "Current circuit info:\n"
                f"- Components count: {len(components)}\n"
                f"- Component IDs: {', '.join(components.keys()) if components else 'none'}\n"
                f"- Title: {getattr(current_drawing, 'title', 'unset')}"
            )
            return [TextContent(type="text", text=info_text)]

        elif name == "list_available_components":
            modules_to_inspect = [
                (elm, "elm"),
                (logic, "logic"),
                (dsp, "dsp"),
            ]
            components_list = ["--- Schemdraw Available Elements ---"]
            total_elements = 0
            for module, mod_name in modules_to_inspect:
                components_list.append(f"\n--- {mod_name} ({module.__name__}) ---")
                element_list = [e_name for e_name in dir(module) if e_name[0].isupper()]
                if not element_list:
                    components_list.append("(no public elements in this module)")
                    continue
                valid_elements = [e for e in element_list if _is_valid_element_factory(e, getattr(module, e))]
                for element_name in valid_elements:
                    components_list.append(f"  - {mod_name}.{element_name}")
                total_elements += len(valid_elements)
            if EXTRA_ELEMENTS:
                components_list.append("\n--- extra (IEC/GOST Extra Elements) ---")
                for element_name in sorted(EXTRA_ELEMENTS.keys()):
                    components_list.append(f"  - extra.{element_name}")
                total_elements += len(EXTRA_ELEMENTS)
            _load_custom_libraries()
            if custom_modules:
                components_list.append("\n--- Custom Libraries ---")
                for mod_name in sorted(custom_modules.keys()):
                    spec = custom_modules[mod_name]
                    desc = spec.get("description", "")
                    aliases = spec.get("aliases", [])
                    suffix = f" (aliases: {', '.join(aliases)})" if aliases else ""
                    tags = []
                    if mod_name in custom_renderers:
                        tags.append("extended symbol")
                    if mod_name in custom_resolvers:
                        tags.append("parametric")
                    ext_tag = f" [{', '.join(tags)}]" if tags else ""
                    desc_part = f": {desc}" if desc else ""
                    components_list.append(f"  - custom.{mod_name}{desc_part}{suffix}{ext_tag}")
                total_elements += len(custom_modules)
            components_list.append("\n--- Total ---")
            components_list.append(f"Total elements across all modules: {total_elements}")
            return [TextContent(type="text", text="\n".join(components_list))]

        elif name == "add_spacer":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            length = arguments.get("length", 1.0)
            direction = arguments.get("direction", "right")
            direction_map = {"right": "right", "left": "left", "up": "up", "down": "down"}
            spacer_direction = direction_map.get(direction, "right")
            current_drawing.add(elm.Line(length=length, d=spacer_direction, color="white", lw=0))
            return [TextContent(type="text", text=f"Added spacer (length={length}, direction={direction})")]

        elif name == "optimize_layout":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            current_drawing.config(fontsize=8)
            circuit_state["fontsize"] = 8
            return [TextContent(type="text", text="Optimized circuit layout (adjusted font size to 8)")]

        elif name == "create_loop_circuit":
            reset_drawing(fontsize=8)
            component_list = arguments["components"]
            circuit_size = arguments.get("size", 3)
            if len(component_list) < 2:
                return [TextContent(type="text", text="A loop circuit requires at least 2 components")]

            positions = [
                (0, 0, "right"),
                (circuit_size, 0, "down"),
                (circuit_size, -circuit_size, "left"),
                (0, -circuit_size, "up"),
            ]
            for i, comp_info in enumerate(component_list):
                if i >= len(positions):
                    break
                x, y, direction = positions[i]
                add_args: dict[str, Any] = {
                    "component_type": comp_info["type"],
                    "component_id": comp_info["id"],
                    "direction": direction,
                    "position": [x, y],
                }
                if comp_info.get("label"):
                    add_args["label"] = comp_info["label"]
                if comp_info.get("value"):
                    add_args["value"] = comp_info["value"]
                _do_add_component(add_args)

            comp_ids = [comp["id"] for comp in component_list]
            for i in range(len(comp_ids)):
                from_id = comp_ids[i]
                to_id = comp_ids[(i + 1) % len(comp_ids)]
                if from_id in components and to_id in components:
                    try:
                        _do_connect_components(
                            {
                                "from_component": from_id,
                                "to_component": to_id,
                                "route": "straight",
                            }
                        )
                    except Exception:
                        pass

            return [TextContent(type="text", text=f"Created rectangular loop circuit ({len(component_list)} components)")]

        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]

    except Exception as e:
        return [TextContent(type="text", text=f"Error: {str(e)}")]


async def main():
    """Main entry point."""
    reset_drawing()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="schemdraw-mcp-server",
                server_version="0.2.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    asyncio.run(main())
