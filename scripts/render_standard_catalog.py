"""
Render clean per-category visual catalog PNGs of all standard elements exposed by
schemdraw-mcp-server into Doc/ (default: style='iec', pure monochrome B&W).

Usage:
    python scripts/render_standard_catalog.py
    python scripts/render_standard_catalog.py --out-dir Doc --dpi 150 --style iec
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import schemdraw  # noqa: E402
import schemdraw.dsp as dsp  # noqa: E402
import schemdraw.elements as elm  # noqa: E402
import schemdraw.logic as logic  # noqa: E402
from extra_elements import EXTRA_ELEMENTS, WheatstoneIEC  # noqa: E402
import server  # noqa: E402

CIRCLE_TYPES = {
    "bjtnpn", "bjtpnp", "bjt", "bjt2", "bjtnpn2", "bjtpnp2",
    "jfetn", "jfetp", "jfet",
}
VERTICAL_KEEP = {"ground", "groundchassis", "groundsignal", "vdd", "vss"}
TWO_POINT_TYPES = {
    "arcn", "arcz", "arc3", "ortholines", "rightlines",
    "annotate", "line", "wire", "arrow",
}
NO_RIGHT_TYPES = {
    "ic", "ic555", "icdip", "dflipflop", "jkflipflop", "mux", "multiplexer",
    "transformer", "rectifier", "twoport", "optocoupler", "optotriac", "hallsensor",
    "relay", "voltageregulator", "sevensegment", "nixietube", "kmap", "opamp",
    "adc", "dac", "amp", "vga", "filter", "oscillator", "oscillatorbox", "mixer",
    "sum", "sumsigma", "demod", "circulator", "isolator", "box", "circle", "square",
    "meteranalog", "meterdigital", "metera", "meterv", "meterohm", "meteri",
    "meterarrow", "meterbox", "oscilloscope", "audiojack", "jack", "plug", "mic",
    "speaker", "motor", "header", "db9", "de9", "da15", "db25", "dc37", "dd50",
    "switchdip", "switchrotary", "switchdpdt", "switchdpst", "switchspdt",
    "switchspdt2", "currentmirror", "voltagemirror", "currenttransactor",
    "voltagetransactor", "transadmittancetransactor", "transimpedancetransactor",
    "nullor", "nullator", "norator", "wheatstone", "vmcmpair", "vacuumtube",
    "dualvacuumtube", "triode", "tetrode", "pentode", "tubediode",
    "and", "nand", "or", "nor", "xor", "xnor", "buf", "not", "notnot",
    "schmitt", "schmittand", "schmittnand", "schmittnot", "tgate", "tristate",
    "gostand", "gostnand", "gostor", "gostnor", "gostxor", "gostxnor", "gostnot",
    "coax", "triax", "coaxconnect", "busconnect", "busline", "databusline",
    "antenna", "antennaloop", "antennaloop2", "solar", "neon", "lamp", "lamp2",
}

CATEGORIES: list[dict[str, Any]] = [
    {
        "file": "01_passives_and_magnetics.png",
        "title": "Passives and Magnetics",
        "cols": 6,
    },
    {
        "file": "02_diodes_and_thyristors.png",
        "title": "Diodes, LEDs and Thyristors",
        "cols": 6,
    },
    {
        "file": "03_transistors_opto_and_tubes.png",
        "title": "Transistors, FETs, Opto, Sensors and Tubes",
        "cols": 6,
    },
    {
        "file": "04_opamps_analog_and_ics.png",
        "title": "Op-Amps, Analog, ICs and Two-Ports",
        "cols": 5,
    },
    {
        "file": "05_sources_power_and_ground.png",
        "title": "Sources, Batteries, Power and Ground",
        "cols": 6,
    },
    {
        "file": "06_switches_and_relays.png",
        "title": "Switches, Buttons and Relays",
        "cols": 6,
    },
    {
        "file": "07_meters_transducers_and_antennas.png",
        "title": "Meters, Transducers and Antennas",
        "cols": 6,
    },
    {
        "file": "08_connectors_and_outlets.png",
        "title": "Connectors, Headers and AC Outlets",
        "cols": 6,
    },
    {
        "file": "09_logic_and_gost_gates.png",
        "title": "Logic Gates (IEEE) and GOST 2.743-91 Gates",
        "cols": 5,
    },
    {
        "file": "10_dsp_and_rf_blocks.png",
        "title": "DSP and RF Blocks",
        "cols": 6,
    },
    {
        "file": "11_wires_and_annotations.png",
        "title": "Wires, Buses, Arrows and Annotations",
        "cols": 6,
    },
]

# Extra minimum cell width/height reserves for symbols whose labels/pins extend beyond body bbox
CELL_MIN_OVERRIDES: dict[str, tuple[float, float]] = {
    "ic555": (7.4, 6.4),
    "icdip": (5.8, 4.4),
    "dflipflop": (5.6, 4.0),
    "jkflipflop": (5.8, 4.2),
    "sevensegment": (6.2, 5.6),
    "kmap": (5.6, 4.8),
    "nixietube": (4.0, 4.2),
    "wheatstone": (4.8, 4.6),
    "rectifier": (4.4, 4.2),
    "twoport": (4.6, 3.6),
    "optocoupler": (4.8, 3.4),
    "optotriac": (4.8, 3.4),
    "hallsensor": (4.2, 3.8),
    "voltageregulator": (4.2, 3.6),
    "transformer": (4.2, 3.6),
    "header": (4.0, 3.8),
    "dd50": (4.6, 5.2),
    "dc37": (4.4, 4.6),
    "db25": (4.2, 4.2),
    "da15": (4.0, 3.6),
    "db9": (3.8, 3.4),
    "de9": (3.8, 3.4),
    "oscilloscope": (4.2, 3.8),
    "multiplexer": (4.2, 3.6),
    "switchdip": (4.4, 3.8),
    "switchrotary": (4.4, 4.0),
    "dualvacuumtube": (4.2, 3.8),
    "opamp": (4.2, 3.2),
    "relay": (4.4, 3.4),
    "gostand": (3.8, 3.0),
    "gostnand": (4.0, 3.0),
    "gostor": (3.8, 3.0),
    "gostnor": (4.0, 3.0),
    "gostxor": (3.8, 3.0),
    "gostxnor": (4.0, 3.0),
    "gostnot": (3.8, 3.0),
}


def categorize(elem_name: str, mod_name: str) -> str:
    n = elem_name.lower()
    if mod_name == "dsp":
        return "10_dsp_and_rf_blocks.png"
    if n.startswith("gost"):
        return "09_logic_and_gost_gates.png"
    if mod_name == "logic" and n not in ("line", "wire", "dot", "arrow", "arrowhead", "arc2", "arc3"):
        return "09_logic_and_gost_gates.png"
    if any(k in n for k in ("source", "battery", "ground", "vdd", "vss", "solar", "sparkgap", "neon", "lamp")):
        return "05_sources_power_and_ground.png"
    if any(k in n for k in (
        "potentiometer", "resistor", "rshunt", "thermistor", "varistor", "memristor",
        "capacitor", "cpe", "inductor", "crystal", "fuse", "breaker", "josephson", "transformer",
    )) or n in ("rbox", "rboxvar"):
        return "01_passives_and_magnetics.png"
    if any(k in n for k in ("meter", "oscilloscope", "speaker", "mic", "motor", "antenna", "buzzer")):
        return "07_meters_transducers_and_antennas.png"
    if any(k in n for k in ("switch", "button", "relay", "jumper")):
        return "06_switches_and_relays.png"
    if any(k in n for k in ("outlet", "header", "db9", "de9", "da15", "db25", "dc37", "dd50", "jack", "plug", "coax", "triax", "terminal")):
        return "08_connectors_and_outlets.png"
    if any(k in n for k in ("bjt", "npn", "pnp", "fet", "mos", "igbt", "hemt", "opto", "hall", "tube", "triode", "tetrode", "pentode", "nixie")):
        return "03_transistors_opto_and_tubes.png"
    if any(k in n for k in ("diode", "led", "zener", "schottky", "varactor", "diac", "triac", "scr", "rectifier", "photodiode")):
        return "02_diodes_and_thyristors.png"
    if any(k in n for k in (
        "opamp", "ic", "flipflop", "multiplexer", "voltageregulator", "twoport",
        "mirror", "transactor", "nullor", "nullator", "norator", "wheatstone",
        "vmcmpair", "sevensegment",
    )):
        return "04_opamps_analog_and_ics.png"
    return "11_wires_and_annotations.png"


def make_element(key: str, factory: Any, elem_name: str, style: str, tx: float = 0.0, ty: float = 0.0) -> elm.Element:
    """Instantiate an element using server.py's exact default arguments."""
    if key == "wheatstone" and style == "iec":
        return WheatstoneIEC()
    if key == "sevensegment":
        return factory(segcolor="black")
    if key == "opamp":
        return factory(leads=True)
    if key in CIRCLE_TYPES:
        return factory(circle=(style == "iec"))
    if key in TWO_POINT_TYPES:
        if key == "annotate":
            return factory().at((tx, ty)).to((tx + 2.2, ty + 1.0)).label(elem_name)
        if key == "arc3":
            return factory().at((tx, ty)).to((tx + 2.2, ty))
        if key in ("line", "wire", "arrow"):
            return factory().at((tx, ty)).to((tx + 2.2, ty))
        return factory().at((tx, ty)).to((tx + 2.2, ty + 1.0))

    el = factory()
    if key in ("label", "tag", "zlabel"):
        el = el.label(elem_name)
    elif key in ("currentlabel", "currentlabelinline"):
        el = el.label("I")
    elif key == "voltagelabelarc":
        el = el.label("V")
    if key not in VERTICAL_KEEP and key not in NO_RIGHT_TYPES and hasattr(el, "right"):
        try:
            el = el.right()
        except Exception:
            pass
    return el


def probe_bbox(key: str, factory: Any, elem_name: str, style: str) -> tuple[bool, tuple[float, float, float, float] | None, str | None]:
    """Compute union bbox of element geometry and all absanchors."""
    try:
        d = schemdraw.Drawing(show=False)
        d.config(fontsize=8.0)
        el = make_element(key, factory, elem_name, style, tx=0.0, ty=0.0)
        if key in TWO_POINT_TYPES:
            c = d.add(el)
        else:
            c = d.add(el.at((0.0, 0.0)).theta(0))
        bbox = c.get_bbox(transform=True)
        xs: list[float] = []
        ys: list[float] = []
        for x in (float(bbox.xmin), float(bbox.xmax)):
            if math.isfinite(x):
                xs.append(x)
        for y in (float(bbox.ymin), float(bbox.ymax)):
            if math.isfinite(y):
                ys.append(y)
        for pt in getattr(c, "absanchors", {}).values():
            px, py = float(pt[0]), float(pt[1])
            if math.isfinite(px) and math.isfinite(py):
                xs.append(px)
                ys.append(py)
        if not xs or not ys:
            return True, (-0.8, -0.5, 0.8, 0.5), None
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        if (xmax - xmin) < 0.05 and (ymax - ymin) < 0.05:
            return True, (-0.5, -0.5, 0.5, 0.5), None
        return True, (xmin, ymin, xmax, ymax), None
    except Exception as exc:
        return False, None, f"{type(exc).__name__}: {exc}"


SECONDARY_ALIASES = {
    "RBox",
    "RBoxVar",
    "PotBox",
    "PhotoresistorBox",
    "ResistorIEC",
    "ResistorVarIEC",
    "PotentiometerIEC",
    "PhotoresistorIEC",
    "FuseIEC",
    "DE9",
}


def collect_elements(style: str) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, str]]]:
    """Collect deduplicated renderable elements grouped into the 11 catalog files."""
    by_file: dict[str, list[dict[str, Any]]] = {c["file"]: [] for c in CATEGORIES}
    skipped: list[dict[str, str]] = []
    seen_ids: set[int] = set()

    # Check standard modules in priority order (elm > logic > dsp)
    for mod, mname in [(elm, "elm"), (logic, "logic"), (dsp, "dsp")]:
        names = [n for n in sorted(dir(mod)) if n[0].isupper()]
        # Prefer canonical names (e.g. Resistor, Potentiometer) over secondary aliases (RBox, PotBox, *IEC)
        names.sort(key=lambda n: (1 if n in SECONDARY_ALIASES else 0, n.lower()))
        for e_name in names:
            obj = getattr(mod, e_name)
            if not server._is_valid_element_factory(e_name, obj):
                continue
            if id(obj) in seen_ids:
                continue
            seen_ids.add(id(obj))
            key = e_name.lower()
            ok, bbox, err = probe_bbox(key, obj, e_name, style)
            if not ok or bbox is None:
                skipped.append({"name": f"{mname}.{e_name}", "error": err or "unknown"})
                continue
            cat_file = categorize(e_name, mname)
            display_name = e_name if mname == "elm" else f"{mname}.{e_name}"
            by_file[cat_file].append({
                "key": key,
                "mod": mname,
                "name": e_name,
                "display": display_name,
                "factory": obj,
                "bbox": bbox,
            })

    # Add extra IEC/GOST elements
    for e_name, cls in sorted(EXTRA_ELEMENTS.items()):
        key = e_name.lower()
        ok, bbox, err = probe_bbox(key, cls, e_name, style)
        if not ok or bbox is None:
            skipped.append({"name": f"extra.{e_name}", "error": err or "unknown"})
            continue
        cat_file = categorize(e_name, "extra")
        by_file[cat_file].append({
            "key": key,
            "mod": "extra",
            "name": e_name,
            "display": e_name,
            "factory": cls,
            "bbox": bbox,
        })

    # Sort items nicely within each category (GOST gates grouped together after IEEE gates)
    for cat_file in by_file:
        by_file[cat_file].sort(key=lambda it: (1 if it["name"].startswith("Gost") else 0, it["mod"] == "extra", it["name"].lower()))

    return by_file, skipped


def render_category(
    title: str,
    items: list[dict[str, Any]],
    out_path: Path,
    cols: int,
    dpi: int,
    style: str,
    fontsize: float = 7.6,
) -> None:
    """Render one category sheet with crisp monochrome framing and zero overlaps."""
    server._apply_style(style)
    pad_x = 1.45
    pad_y = 1.85
    base_min_w = 3.5
    base_min_h = 2.7

    # Compute row layout so every element has generous margins
    def item_size(it: dict[str, Any]) -> tuple[float, float]:
        xmin, ymin, xmax, ymax = it["bbox"]
        ov_w, ov_h = CELL_MIN_OVERRIDES.get(it["key"], (base_min_w, base_min_h))
        iw = max(ov_w, (xmax - xmin) + pad_x)
        ih = max(ov_h, (ymax - ymin) + pad_y)
        return iw, ih

    rows: list[list[tuple[dict[str, Any], float, float]]] = []
    cur_row: list[tuple[dict[str, Any], float, float]] = []
    for it in items:
        iw, ih = item_size(it)
        cur_row.append((it, iw, ih))
        if len(cur_row) >= cols:
            rows.append(cur_row)
            cur_row = []
    if cur_row:
        rows.append(cur_row)

    # Calculate per-column width (aligned grid) or row total width
    col_widths = [0.0] * cols
    for row in rows:
        for ci, (_it, iw, _ih) in enumerate(row):
            col_widths[ci] = max(col_widths[ci], iw)
    # Trim unused trailing columns if fewer items than cols
    used_cols = min(cols, len(items)) if items else 1
    col_widths = col_widths[:used_cols]
    total_w = sum(col_widths)

    with schemdraw.Drawing(show=False) as d:
        d.config(fontsize=fontsize)
        # Sheet title
        d.add(
            elm.Label()
            .at((total_w / 2.0, 0.95))
            .theta(0)
            .label(f"{title} ({len(items)} elements, style={style})", loc="top", fontsize=fontsize + 4.8, font="sans-serif")
        )
        d.add(elm.Line().at((0.0, 0.45)).to((total_w, 0.45)).color("#222222").linewidth(1.0))

        cur_y = 0.15
        for row in rows:
            row_h = max(ih for _it, _iw, ih in row)
            cap_band = 0.72
            sym_cy = cur_y - (row_h - cap_band) / 2.0
            cap_y = cur_y - row_h + cap_band - 0.12

            cursor_x = 0.0
            for ci, (it, _iw, _ih) in enumerate(row):
                cw = col_widths[ci]
                cell_cx = cursor_x + cw / 2.0
                xmin, ymin, xmax, ymax = it["bbox"]
                bx_c = (xmin + xmax) / 2.0
                by_c = (ymin + ymax) / 2.0

                # Draw subtle absolute-coordinate cell frame (never shifts Drawing cursor/theta)
                x0, y0 = cursor_x + 0.08, cur_y - row_h + 0.08
                x1, y1 = cursor_x + cw - 0.08, cur_y - 0.08
                for p1, p2 in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
                    d.add(elm.Line().at(p1).to(p2).color("#dddddd").linewidth(0.5))

                # Reset cursor state before every element so no element inherits previous theta/drop
                d.here = (0.0, 0.0)
                d.theta = 0
                try:
                    if it["key"] in TWO_POINT_TYPES:
                        el = make_element(it["key"], it["factory"], it["name"], style, tx=cell_cx - bx_c, ty=sym_cy - by_c)
                        d.add(el)
                    elif it["key"] == "dot":
                        el = make_element(it["key"], it["factory"], it["name"], style)
                        d.add(el.at((cell_cx, sym_cy)).theta(0))
                    else:
                        el = make_element(it["key"], it["factory"], it["name"], style)
                        d.add(el.at((cell_cx - bx_c, sym_cy - by_c)).theta(0))
                except Exception as exc:
                    d.add(elm.Label().at((cell_cx, sym_cy)).theta(0).label("ERR", loc="center", fontsize=6.5))
                    print(f"RENDER_ERR {it['display']}: {exc}", file=sys.stderr)

                caption = it["display"]
                if it["mod"] == "extra":
                    caption = f"{it['name']} *"
                d.add(
                    elm.Label()
                    .at((cell_cx, cap_y))
                    .theta(0)
                    .label(caption, loc="bottom", fontsize=max(6.2, fontsize - 0.5))
                )
                cursor_x += cw
            cur_y -= row_h

        out_path.parent.mkdir(parents=True, exist_ok=True)
        d.save(str(out_path), transparent=False, dpi=dpi)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render per-category standard element catalog PNGs into Doc/.")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "Doc", help="Output directory (default: Doc/)")
    parser.add_argument("--dpi", type=int, default=150, help="Output PNG DPI (default: 150)")
    parser.add_argument("--style", choices=["iec", "ieee"], default="iec", help="Symbol standard (default: iec)")
    args = parser.parse_args()

    out_dir: Path = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    server._apply_style(args.style)
    by_file, skipped = collect_elements(args.style)

    summary: list[dict[str, Any]] = []
    total = 0
    for cat in CATEGORIES:
        fname = cat["file"]
        items = by_file[fname]
        out_path = out_dir / fname
        render_category(cat["title"], items, out_path, cols=cat["cols"], dpi=args.dpi, style=args.style)
        summary.append({"file": fname, "title": cat["title"], "count": len(items), "items": [i["display"] for i in items]})
        total += len(items)

    print(json.dumps({"style": args.style, "out_dir": str(out_dir), "total": total, "categories": summary, "skipped": skipped}, indent=2))


if __name__ == "__main__":
    main()
