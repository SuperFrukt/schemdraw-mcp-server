"""
Library Catalog Renderer for schemdraw-mcp-server.

Developer utility that renders every module in a custom JSON library file into
a single visual reference sheet (no connecting wires, all pins shown) with
module names, auto-hide/extended flags, aliases, and descriptions.

Uses companion Python extended-symbol scripts by default; pass --strict to
render plain rectangular blocks instead.
"""

import argparse
import json
import sys
import textwrap
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import schemdraw
import schemdraw.elements as elm
from custom_symbols import (
    build_custom_element,
    discover_symbol_renderer,
    discover_symbol_resolver,
    resolve_custom_spec,
)


def render_catalog(
    lib_path: Path,
    out_png: Path,
    out_svg: Path | None = None,
    cols: int = 4,
    dpi: int = 150,
    fontsize: float = 8.0,
    strict: bool = False,
) -> tuple[int, Path, Path | None]:
    data = json.loads(lib_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"Library file '{lib_path}' must contain a non-empty JSON object")

    items = [(k, v) for k, v in data.items() if isinstance(v, dict)]
    n = len(items)
    cols = max(1, min(cols, n))
    rows = (n + cols - 1) // cols

    # Pre-resolve renderers, resolvers, and parametric dimensions before computing grid cells
    resolved_entries: list[tuple[str, dict[str, Any], dict[str, Any], Any, Any]] = []
    for mod_name, raw_spec in items:
        renderer = discover_symbol_renderer(mod_name, raw_spec, lib_path)
        resolver = discover_symbol_resolver(mod_name, raw_spec, lib_path)
        preview_params = raw_spec.get("preview_params") if isinstance(raw_spec.get("preview_params"), dict) else {}
        eff_spec, eff_params = resolve_custom_spec(raw_spec, resolver, preview_params)
        resolved_entries.append((mod_name, eff_spec, eff_params, renderer, resolver))

    # Compute per-column widths and per-row heights so no blocks or captions collide
    pad_x = 4.2
    pad_y = 4.8
    col_widths = [0.0] * cols
    row_heights = [0.0] * rows
    for idx, (_name, spec, _params, _renderer, _resolver) in enumerate(resolved_entries):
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
    mode_label = "strict mode" if strict else "extended symbols"
    with schemdraw.Drawing(show=False) as d:
        d.config(fontsize=fontsize)

        title = f"Library Catalog: {lib_path.name} ({n} modules, {mode_label})"
        d.add(
            elm.Label()
            .at((total_w / 2.0, 1.35))
            .label(title, loc="top", fontsize=fontsize + 5, font="sans-serif")
        )

        for idx, (mod_name, spec, eff_params, renderer, resolver) in enumerate(resolved_entries):
            r, c = divmod(idx, cols)
            cx = col_centers[c]
            cy = row_centers[r]
            sz = spec.get("size") or [3.6, 3.0]
            bw, bh = float(sz[0]), float(sz[1])
            bx = cx - bw / 2.0
            by = cy - bh / 2.0

            elem = build_custom_element(
                spec=spec,
                eff_pins=spec.get("pins") or [],
                eff_size=sz,
                eff_leadlen=spec.get("leadlen"),
                resolved_label=spec.get("label"),
                explicit_label_loc=False,
                renderer=renderer,
                strict_symbols=strict,
                params=eff_params,
                resolver=None,
            ).theta(0)
            is_builder = renderer is not None and not strict and renderer[0] == "builder"
            if spec.get("label") and not is_builder:
                elem = elem.label(str(spec["label"]), loc="center")
            d.add(elem.at((bx, by)))

            tags = []
            if spec.get("hide_unused_pins"):
                tags.append("auto-hide")
            if renderer is not None and not strict:
                tags.append("extended")
            if resolver is not None:
                tags.append("parametric")
            tag_suffix = f" [{', '.join(tags)}]" if tags else ""
            d.add(
                elm.Label()
                .at((cx, by + bh + 1.15))
                .theta(0)
                .label(
                    f"{mod_name}{tag_suffix}",
                    loc="top",
                    fontsize=fontsize + 0.8,
                )
            )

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
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Render plain strict rectangular blocks instead of extended Python symbol scripts",
    )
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
        strict=args.strict,
    )
    print(f"Rendered {count} modules ({'strict' if args.strict else 'extended'}) -> {saved_png}" + (f", {saved_svg}" if saved_svg else ""))


if __name__ == "__main__":
    main()
