"""
Library Catalog Renderer for schemdraw-mcp-server.

Developer utility that renders every module in a custom JSON library file into
a single visual reference sheet (no connecting wires, all pins shown) with
module names, auto-hide flags, aliases, and descriptions.
"""

import argparse
import json
import textwrap
from pathlib import Path
from typing import Any

import schemdraw
import schemdraw.elements as elm


def build_ic_element(spec: dict[str, Any]) -> tuple[elm.Ic, list[tuple[str, str]], float]:
    """Construct a schemdraw Ic element matching server.py rendering rules."""
    raw_pins = spec.get("pins") or []
    ic_pins: list[elm.IcPin] = []
    clk_pins: list[tuple[str, str]] = []
    for p in raw_pins:
        side = p.get("side", "L")
        pin_kwargs: dict[str, Any] = {
            "name": p.get("name"),
            "side": side,
        }
        if p.get("pin") is not None:
            pin_kwargs["pin"] = str(p["pin"])
        if p.get("slot") is not None:
            pin_kwargs["slot"] = str(p["slot"])
        if p.get("pos") is not None:
            pin_kwargs["pos"] = float(p["pos"])
        if p.get("invert"):
            pin_kwargs["invert"] = True
        if p.get("decoration") in ("underline", "overline"):
            pin_kwargs["decoration"] = str(p["decoration"])
        if p.get("clk") and p.get("name"):
            clk_pins.append((str(p["name"]), side))
        ic_pins.append(elm.IcPin(**pin_kwargs))

    init_kwargs: dict[str, Any] = {"pins": ic_pins}
    size = spec.get("size")
    if size and len(size) >= 2:
        init_kwargs["size"] = (float(size[0]), float(size[1]))
    sides_used = {p.get("side", "L") for p in raw_pins}
    if sides_used & {"L", "R"} and sides_used & {"T", "B"}:
        # Keep corner side pins cleanly separated from top/bottom power pins
        init_kwargs["edgepadH"] = 0.85
        init_kwargs["edgepadW"] = 0.85
    leadlen = float(spec.get("leadlen", 0.5))
    init_kwargs["leadlen"] = leadlen

    elem = elm.Ic(**init_kwargs).theta(0)
    label = spec.get("label")
    if label:
        elem = elem.label(str(label), loc="center")
    return elem, clk_pins, leadlen


def draw_clk_triangles(
    drawing: schemdraw.Drawing,
    component: Any,
    clk_pins: list[tuple[str, str]],
    leadlen: float,
) -> None:
    """Draw edge-triggered clock triangles matching server.py."""
    t_sz = 0.18
    abs_anc = getattr(component, "absanchors", {})
    for pname, side in clk_pins:
        if pname not in abs_anc:
            continue
        px, py = float(abs_anc[pname][0]), float(abs_anc[pname][1])
        if side == "L":
            bx = px + leadlen
            pts = [(bx, py + t_sz), (bx + t_sz * 1.1, py), (bx, py - t_sz)]
        elif side == "R":
            bx = px - leadlen
            pts = [(bx, py + t_sz), (bx - t_sz * 1.1, py), (bx, py - t_sz)]
        elif side == "T":
            by = py - leadlen
            pts = [(px - t_sz, by), (px, by - t_sz * 1.1), (px + t_sz, by)]
        else:
            by = py + leadlen
            pts = [(px - t_sz, by), (px, by + t_sz * 1.1), (px + t_sz, by)]
        drawing.add(elm.Line().at(pts[0]).to(pts[1]))
        drawing.add(elm.Line().at(pts[1]).to(pts[2]))


def render_catalog(
    lib_path: Path,
    out_png: Path,
    out_svg: Path | None = None,
    cols: int = 4,
    dpi: int = 150,
    fontsize: float = 8.0,
) -> tuple[int, Path, Path | None]:
    data = json.loads(lib_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"Library file '{lib_path}' must contain a non-empty JSON object")

    items = [(k, v) for k, v in data.items() if isinstance(v, dict)]
    n = len(items)
    cols = max(1, min(cols, n))
    rows = (n + cols - 1) // cols

    # Compute per-column widths and per-row heights so no blocks or captions collide
    pad_x = 3.8
    pad_y = 4.4
    col_widths = [0.0] * cols
    row_heights = [0.0] * rows
    for idx, (_name, spec) in enumerate(items):
        r, c = divmod(idx, cols)
        sz = spec.get("size") or [3.6, 3.0]
        w, h = float(sz[0]), float(sz[1])
        col_widths[c] = max(col_widths[c], w)
        row_heights[r] = max(row_heights[r], h)

    # Precompute cell centers (row 0 at top)
    col_centers: list[float] = []
    cur_x = 0.0
    for c in range(cols):
        cell_w = col_widths[c] + pad_x
        col_centers.append(cur_x + cell_w / 2.0)
        cur_x += cell_w
    total_w = cur_x

    row_centers: list[float] = []
    cur_y = 0.0
    for r in range(rows):
        cell_h = row_heights[r] + pad_y
        row_centers.append(cur_y - cell_h / 2.0)
        cur_y -= cell_h

    elm.style(elm.STYLE_IEC)
    with schemdraw.Drawing(show=False) as d:
        d.config(fontsize=fontsize)

        # Sheet title
        title = f"Library Catalog: {lib_path.name} ({n} modules)"
        d.add(
            elm.Label()
            .at((total_w / 2.0, 1.35))
            .label(title, loc="top", fontsize=fontsize + 5, font="sans-serif")
        )

        for idx, (mod_name, spec) in enumerate(items):
            r, c = divmod(idx, cols)
            cx = col_centers[c]
            cy = row_centers[r]
            sz = spec.get("size") or [3.6, 3.0]
            bw, bh = float(sz[0]), float(sz[1])
            bx = cx - bw / 2.0
            by = cy - bh / 2.0

            elem, clk_pins, leadlen = build_ic_element(spec)
            comp = d.add(elem.at((bx, by)))
            # Draw clock triangles without leaving a diagonal drawing angle behind
            if clk_pins:
                draw_clk_triangles(d, comp, clk_pins, leadlen)
                d.add(elm.Label().at((cx, by + bh + 1.15)).theta(0).label(
                    f"{mod_name}{' [auto-hide]' if spec.get('hide_unused_pins') else ''}",
                    loc="top",
                    fontsize=fontsize + 0.8,
                ))
            else:
                d.add(elm.Label().at((cx, by + bh + 1.15)).theta(0).label(
                    f"{mod_name}{' [auto-hide]' if spec.get('hide_unused_pins') else ''}",
                    loc="top",
                    fontsize=fontsize + 0.8,
                ))

            # Bottom caption: wrapped description + aliases
            desc_parts = []
            if spec.get("description"):
                desc_parts.append(str(spec["description"]))
            aliases = spec.get("aliases") or []
            if aliases:
                desc_parts.append(f"aliases: {', '.join(str(a) for a in aliases)}")
            bottom_text = "\n".join(
                textwrap.fill(part, width=32) for part in desc_parts if part
            )
            if bottom_text:
                d.add(
                    elm.Label()
                    .at((cx, by - 1.1))
                    .theta(0)
                    .label(bottom_text, loc="bottom", fontsize=max(6.5, fontsize - 1.2))
                )

        out_png.parent.mkdir(parents=True, exist_ok=True)
        d.save(str(out_png), transparent=False, dpi=dpi)
        if out_svg is not None:
            out_svg.parent.mkdir(parents=True, exist_ok=True)
            d.save(str(out_svg), transparent=False)

    return n, out_png, out_svg


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render a visual catalog preview sheet of all modules in a JSON library."
    )
    parser.add_argument("library", help="Path to the custom module library .json file")
    parser.add_argument(
        "--out",
        default=None,
        help="Output PNG path (default: <library_dir>/<stem>_preview.png)",
    )
    parser.add_argument(
        "--svg",
        nargs="?",
        const="__AUTO__",
        default=None,
        help="Also save SVG preview (optional path; defaults to matching PNG stem)",
    )
    parser.add_argument("--cols", type=int, default=4, help="Grid columns (default: 4)")
    parser.add_argument("--dpi", type=int, default=150, help="PNG DPI (default: 150)")
    parser.add_argument("--fontsize", type=float, default=8.0, help="Base font size (default: 8.0)")
    args = parser.parse_args()

    lib_path = Path(args.library).resolve()
    out_png = (
        Path(args.out).resolve()
        if args.out
        else lib_path.parent / f"{lib_path.stem}_preview.png"
    )
    out_svg: Path | None = None
    if args.svg == "__AUTO__":
        out_svg = out_png.with_suffix(".svg")
    elif args.svg:
        out_svg = Path(args.svg).resolve()

    count, saved_png, saved_svg = render_catalog(
        lib_path=lib_path,
        out_png=out_png,
        out_svg=out_svg,
        cols=args.cols,
        dpi=args.dpi,
        fontsize=args.fontsize,
    )
    print(f"Rendered {count} modules -> {saved_png}" + (f", {saved_svg}" if saved_svg else ""))


if __name__ == "__main__":
    main()
