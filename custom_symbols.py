"""
Extended custom symbol (GOST/IEC UGO) loader and drawing helpers for schemdraw-mcp-server.

Allows custom JSON module libraries to pair with optional Python scripts that add
richer internal graphics (displays, rotary encoders, sensors, DC-DC converters, etc.)
to IC/module blocks using pure schemdraw segments in local [0, w] x [0, h] coordinates.

Extended symbols are enabled by default and can be disabled globally via
SCHEMDRAW_STRICT_SYMBOLS=1 or per-circuit / per-component via strict_symbols=True.
"""

from __future__ import annotations

import importlib.util
import inspect
import os
import sys
from pathlib import Path
from typing import Any, Callable

import schemdraw.elements as elm
import schemdraw.segments as seg

_MODULE_CACHE: dict[tuple[str, int], Any] = {}


def default_strict_symbols() -> bool:
    """Return True if extended custom symbols are disabled via environment variable."""
    return os.environ.get("SCHEMDRAW_STRICT_SYMBOLS", "").strip().lower() in ("1", "true", "yes")


class SymbolContext:
    """Drawing context passed to extended symbol `draw(ctx)` functions.

    All coordinates are in the IC body's local frame: bottom-left is (0, 0),
    top-right is (ctx.w, ctx.h). Pin lead anchors sit outside the body by `leadlen`.
    """

    def __init__(
        self,
        ic: elm.Ic,
        w: float,
        h: float,
        spec: dict[str, Any],
        pins: list[dict[str, Any]],
        label: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> None:
        self.ic = ic
        self.w = float(w)
        self.h = float(h)
        self.spec = spec
        self.pins = pins
        self.sides_used: set[str] = {str(p.get("side", "L")) for p in pins}
        self.label: str | None = label
        self.params: dict[str, Any] = dict(params or {})
        self._hide_default_label: bool = False

    def pin_pos(self, anchor_name: str) -> tuple[float, float] | None:
        """Return local (x, y) coordinates of an active pin anchor if present."""
        pt = self.ic.anchors.get(anchor_name)
        if pt is None:
            return None
        return (float(pt[0]), float(pt[1]))

    def pin_y(self, anchor_name: str) -> float | None:
        """Return local y coordinate of an active pin anchor if present."""
        pos = self.pin_pos(anchor_name)
        return pos[1] if pos is not None else None

    def pin_side_ys(self, side: str) -> list[tuple[str, float]]:
        """Return [(anchor_key, y), ...] sorted top-to-bottom for active pins on `side`."""
        side_up = str(side).upper()
        result: list[tuple[str, float]] = []
        for p in self.pins:
            if str(p.get("side", "L")).upper() != side_up:
                continue
            key = str(p.get("anchorname") or p.get("name") or "")
            if not key:
                continue
            y = self.pin_y(key)
            if y is not None:
                result.append((key, y))
        result.sort(key=lambda item: item[1], reverse=True)
        return result

    def safe_rect(self, pad: float = 0.15) -> tuple[float, float, float, float]:
        """Compute an inner (x1, y1, x2, y2) rectangle guaranteed clear of active pin labels."""
        def _side_pins(side: str) -> list[dict[str, Any]]:
            return [p for p in self.pins if str(p.get("side", "L")) == side]

        def _horiz_margin(side: str) -> float:
            sp = _side_pins(side)
            if not sp:
                return 0.18
            max_len = max(len(str(p.get("name", ""))) for p in sp)
            margin = min(self.w * 0.36, max(0.75, 0.25 + max_len * 0.14))
            if any(p.get("clk") for p in sp):
                margin += 0.20
            return margin

        def _vert_margin(side: str) -> float:
            sp = _side_pins(side)
            if not sp:
                return 0.18
            margin = 0.58
            if any(p.get("clk") for p in sp):
                margin += 0.15
            return margin

        x1 = _horiz_margin("L") + pad
        x2 = self.w - _horiz_margin("R") - pad
        y1 = _vert_margin("B") + pad
        y2 = self.h - _vert_margin("T") - pad

        if x1 >= x2:
            cx = self.w / 2.0
            half = max(0.05, self.w * 0.15)
            x1, x2 = cx - half, cx + half
        if y1 >= y2:
            cy = self.h / 2.0
            half = max(0.05, self.h * 0.15)
            y1, y2 = cy - half, cy + half
        return (x1, y1, x2, y2)

    def hide_default_label(self) -> None:
        """Suppress the default centered IC label because the script renders its own."""
        self._hide_default_label = True

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        lw: float = 1.2,
        ls: str = "-",
        fill: str | None = None,
        cornerradius: float = 0.0,
        color: str | None = None,
        zorder: int = 2,
    ) -> None:
        verts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        self.ic.segments.append(
            seg.SegmentPoly(
                verts,
                closed=True,
                cornerradius=cornerradius,
                color=color or "black",
                fill=fill,
                lw=lw,
                ls=ls,
                zorder=zorder,
            )
        )

    def line(
        self,
        points: list[tuple[float, float]],
        *,
        lw: float = 1.2,
        ls: str = "-",
        arrow: str | None = None,
        color: str | None = None,
        zorder: int = 2,
    ) -> None:
        self.ic.segments.append(
            seg.Segment(
                points,
                color=color or "black",
                lw=lw,
                ls=ls,
                arrow=arrow,
                zorder=zorder,
            )
        )

    def poly(
        self,
        verts: list[tuple[float, float]],
        *,
        closed: bool = True,
        lw: float = 1.2,
        ls: str = "-",
        fill: str | None = None,
        cornerradius: float = 0.0,
        color: str | None = None,
        zorder: int = 2,
    ) -> None:
        self.ic.segments.append(
            seg.SegmentPoly(
                verts,
                closed=closed,
                cornerradius=cornerradius,
                color=color or "black",
                fill=fill,
                lw=lw,
                ls=ls,
                zorder=zorder,
            )
        )

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        *,
        lw: float = 1.2,
        ls: str = "-",
        fill: str | bool | None = None,
        color: str | None = None,
        zorder: int = 3,
    ) -> None:
        self.ic.segments.append(
            seg.SegmentCircle(
                (cx, cy),
                r,
                color=color or "black",
                lw=lw,
                ls=ls,
                fill=fill,
                zorder=zorder,
            )
        )

    def arc(
        self,
        cx: float,
        cy: float,
        width: float,
        height: float,
        theta1: float,
        theta2: float,
        *,
        angle: float = 0.0,
        lw: float = 1.2,
        ls: str = "-",
        arrow: str | None = None,
        color: str | None = None,
        zorder: int = 3,
    ) -> None:
        self.ic.segments.append(
            seg.SegmentArc(
                (cx, cy),
                width=width,
                height=height,
                theta1=theta1,
                theta2=theta2,
                angle=angle,
                color=color or "black",
                lw=lw,
                ls=ls,
                arrow=arrow,
                zorder=zorder,
            )
        )

    def text(
        self,
        x: float,
        y: float,
        text: str,
        *,
        fontsize: float = 8.0,
        rotation: float = 0.0,
        align: tuple[str, str] = ("center", "center"),
        color: str | None = None,
        zorder: int = 4,
    ) -> None:
        self.ic.segments.append(
            seg.SegmentText(
                (x, y),
                text,
                align=align,
                rotation=rotation,
                color=color or "black",
                fontsize=fontsize,
                zorder=zorder,
            )
        )


class SmartIc(elm.Ic):
    """IC element with built-in local clock triangles and optional extended-symbol hook."""

    def __init__(
        self,
        *args: Any,
        clk_pins: list[tuple[str, str]] | None = None,
        leadlen_val: float = 0.5,
        draw_fn: Callable[[SymbolContext], None] | None = None,
        symbol_spec: dict[str, Any] | None = None,
        active_pins: list[dict[str, Any]] | None = None,
        resolved_label: str | None = None,
        explicit_label_loc: bool = False,
        resolved_params: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._clk_pins = clk_pins or []
        self._leadlen_val = float(leadlen_val)
        self._draw_fn = draw_fn
        self._symbol_spec = symbol_spec or {}
        self._active_pins = active_pins or []
        self._resolved_label = resolved_label
        self._explicit_label_loc = explicit_label_loc
        self._resolved_params = dict(resolved_params or {})

    def _draw_clk_triangles_local(self) -> None:
        """Append crisp edge-triggered clock triangles in local coordinates."""
        t_sz = 0.18
        leadlen = self._leadlen_val
        for pname, side in self._clk_pins:
            if pname not in self.anchors:
                continue
            pt = self.anchors[pname]
            px, py = float(pt[0]), float(pt[1])
            if side == "L":
                bx = px + leadlen
                pts = [(bx, py + t_sz), (bx + t_sz * 1.1, py), (bx, py - t_sz)]
            elif side == "R":
                bx = px - leadlen
                pts = [(bx, py + t_sz), (bx - t_sz * 1.1, py), (bx, py - t_sz)]
            elif side == "T":
                by = py - leadlen
                pts = [(px - t_sz, by), (px, by - t_sz * 1.1), (px + t_sz, by)]
            else:  # B
                by = py + leadlen
                pts = [(px - t_sz, by), (px, by + t_sz * 1.1), (px + t_sz, by)]
            self.segments.append(seg.Segment(pts, color="black", lw=1.2, zorder=3))

    def _place(self, dwgxy: Any, dwgtheta: float, **dwgparams: Any) -> tuple[Any, float]:
        self._icbox = self._drawbox()
        self._drawpins()
        if self._clk_pins:
            self._draw_clk_triangles_local()
        self.elmparams["lblloc"] = "center"
        self.anchors["center"] = (self._icbox.w / 2.0, self._icbox.h / 2.0)

        if self._draw_fn is not None:
            ctx = SymbolContext(
                ic=self,
                w=float(self._icbox.w),
                h=float(self._icbox.h),
                spec=self._symbol_spec,
                pins=self._active_pins,
                label=self._resolved_label,
                params=self._resolved_params,
            )
            try:
                self._draw_fn(ctx)
                if ctx._hide_default_label and not self._explicit_label_loc:
                    self._userlabels.clear()
            except Exception as exc:
                print(
                    f"[schemdraw-mcp] Error executing extended symbol script: {exc}",
                    file=sys.stderr,
                )

        return elm.Element._place(self, dwgxy, dwgtheta, **dwgparams)


def _load_python_module(path: Path) -> Any | None:
    """Load and cache a Python module file keyed by (resolved_path, mtime_ns)."""
    try:
        resolved = path.resolve()
        mtime_ns = resolved.stat().st_mtime_ns
    except OSError as exc:
        print(f"[schemdraw-mcp] Cannot stat symbol script '{path}': {exc}", file=sys.stderr)
        return None

    cache_key = (str(resolved), mtime_ns)
    if cache_key in _MODULE_CACHE:
        return _MODULE_CACHE[cache_key]

    mod_name = f"_schemdraw_custom_sym_{abs(hash(cache_key))}"
    try:
        spec = importlib.util.spec_from_file_location(mod_name, str(resolved))
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULE_CACHE[cache_key] = module
        return module
    except Exception as exc:
        print(f"[schemdraw-mcp] Failed to load symbol script '{resolved}': {exc}", file=sys.stderr)
        return None


def _lookup_renderer_in_module(
    module: Any,
    mod_name: str,
    allow_generic: bool,
) -> tuple[str, Callable[..., Any]] | None:
    """Find a builder or draw callable for `mod_name` inside a loaded Python module."""
    lower = mod_name.lower()

    builders = getattr(module, "BUILDERS", None)
    if isinstance(builders, dict):
        fn = builders.get(mod_name) or builders.get(lower)
        if callable(fn):
            return ("builder", fn)

    fn = getattr(module, f"build_{lower}", None) or getattr(module, f"build_{mod_name}", None)
    if callable(fn):
        return ("builder", fn)

    if allow_generic:
        fn = getattr(module, "build", None)
        if callable(fn):
            return ("builder", fn)

    symbols = getattr(module, "SYMBOLS", None)
    if isinstance(symbols, dict):
        fn = symbols.get(mod_name) or symbols.get(lower)
        if callable(fn):
            return ("draw", fn)

    fn = getattr(module, f"draw_{lower}", None) or getattr(module, f"draw_{mod_name}", None)
    if callable(fn):
        return ("draw", fn)

    if allow_generic:
        fn = getattr(module, "draw", None)
        if callable(fn):
            return ("draw", fn)

    return None


def _candidate_script_paths(
    mod_name: str,
    spec: dict[str, Any],
    lib_json_path: Path | None,
) -> list[tuple[Path, bool]]:
    """Return ordered (script_path, allow_generic) candidates for a custom module."""
    candidates: list[tuple[Path, bool]] = []
    lib_dir = lib_json_path.resolve().parent if lib_json_path else None
    lib_stem = lib_json_path.stem if lib_json_path else None

    explicit_script = spec.get("script")
    if isinstance(explicit_script, str) and explicit_script.strip():
        sp = Path(explicit_script.strip())
        if not sp.is_absolute() and lib_dir is not None:
            sp = lib_dir / sp
        candidates.append((sp, True))

    if lib_dir is not None and lib_stem:
        per_mod = lib_dir / lib_stem / f"{mod_name}.py"
        if per_mod.is_file():
            candidates.append((per_mod, True))
        companion = lib_dir / f"{lib_stem}.py"
        if companion.is_file():
            candidates.append((companion, False))

    return candidates


def discover_symbol_renderer(
    mod_name: str,
    spec: dict[str, Any],
    lib_json_path: Path | None,
) -> tuple[str, Callable[..., Any]] | None:
    """Discover an optional extended-symbol Python renderer for a custom library module.

    Priority order:
      1. Explicit `spec["script"]` path (relative to `lib_json_path.parent` if not absolute)
      2. Per-module script `<lib_dir>/<lib_stem>/<mod_name>.py`
      3. Companion library script `<lib_dir>/<lib_stem>.py`
    """
    for script_path, allow_generic in _candidate_script_paths(mod_name, spec, lib_json_path):
        if not script_path.is_file():
            continue
        module = _load_python_module(script_path)
        if module is None:
            continue
        found = _lookup_renderer_in_module(module, mod_name, allow_generic=allow_generic)
        if found is not None:
            return found

    return None


def _lookup_resolver_in_module(
    module: Any,
    mod_name: str,
    allow_generic: bool,
) -> Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None:
    """Find a parametric spec resolver callable for `mod_name` inside a Python module."""
    lower = mod_name.lower()

    resolvers = getattr(module, "RESOLVERS", None)
    if isinstance(resolvers, dict):
        fn = resolvers.get(mod_name) or resolvers.get(lower)
        if callable(fn):
            return fn

    fn = getattr(module, f"resolve_{lower}", None) or getattr(module, f"resolve_{mod_name}", None)
    if callable(fn):
        return fn

    if allow_generic:
        fn = getattr(module, "resolve", None)
        if callable(fn):
            return fn

    return None


def discover_symbol_resolver(
    mod_name: str,
    spec: dict[str, Any],
    lib_json_path: Path | None,
) -> Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None:
    """Discover an optional parametric resolver function for a custom library module."""
    for script_path, allow_generic in _candidate_script_paths(mod_name, spec, lib_json_path):
        if not script_path.is_file():
            continue
        module = _load_python_module(script_path)
        if module is None:
            continue
        found = _lookup_resolver_in_module(module, mod_name, allow_generic=allow_generic)
        if found is not None:
            return found

    return None


def resolve_custom_spec(
    spec: dict[str, Any],
    resolver: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None,
    params: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Merge module defaults with caller params and run optional parametric resolver.

    Returns (merged_spec, resolved_params). Resolvers run regardless of strict_symbols
    so plain rectangular blocks also adapt pin count and size dynamically.
    """
    defaults = spec.get("defaults")
    merged_params: dict[str, Any] = dict(defaults) if isinstance(defaults, dict) else {}
    if isinstance(params, dict):
        for k, v in params.items():
            if v is not None:
                merged_params[k] = v

    merged_spec = dict(spec)
    if resolver is not None:
        patch = resolver(spec, merged_params) or {}
        if isinstance(patch, dict):
            for key in ("pins", "size", "label", "leadlen"):
                if key in patch and patch[key] is not None:
                    merged_spec[key] = patch[key]
            extra_params = patch.get("params")
            if isinstance(extra_params, dict):
                merged_params.update(extra_params)

    return merged_spec, merged_params


def build_ic_kwargs(
    eff_pins: list[dict[str, Any]] | None,
    eff_size: list[float] | tuple[float, float] | None = None,
    eff_leadlen: float | None = None,
) -> tuple[dict[str, Any], list[tuple[str, str]], float]:
    """Build keyword arguments for elm.Ic / SmartIc plus extracted clock pins and leadlen."""
    init_kwargs: dict[str, Any] = {}
    ic_clk_pins: list[tuple[str, str]] = []
    raw_pins = eff_pins or []

    if raw_pins:
        ic_pins: list[elm.IcPin] = []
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
            if p.get("anchorname") is not None:
                pin_kwargs["anchorname"] = str(p["anchorname"])
            if p.get("lblsize") is not None:
                pin_kwargs["lblsize"] = float(p["lblsize"])
            if p.get("invertradius") is not None:
                pin_kwargs["invertradius"] = float(p["invertradius"])
            clk_key = p.get("anchorname") or p.get("name")
            if p.get("clk") and clk_key:
                ic_clk_pins.append((str(clk_key), side))
            ic_pins.append(elm.IcPin(**pin_kwargs))
        init_kwargs["pins"] = ic_pins

        sides_used = {p.get("side", "L") for p in raw_pins}
        if sides_used & {"L", "R"} and sides_used & {"T", "B"}:
            # Keep corner side pins cleanly separated from top/bottom power pins
            init_kwargs["edgepadH"] = 0.85
            init_kwargs["edgepadW"] = 0.85

    if eff_size and len(eff_size) >= 2:
        init_kwargs["size"] = (float(eff_size[0]), float(eff_size[1]))

    leadlen_val = float(eff_leadlen if eff_leadlen is not None else 0.5)
    init_kwargs["leadlen"] = leadlen_val
    return init_kwargs, ic_clk_pins, leadlen_val


def build_custom_element(
    spec: dict[str, Any],
    eff_pins: list[dict[str, Any]] | None,
    eff_size: list[float] | tuple[float, float] | None,
    eff_leadlen: float | None,
    resolved_label: str | None,
    explicit_label_loc: bool,
    renderer: tuple[str, Callable[..., Any]] | None,
    strict_symbols: bool = False,
    params: dict[str, Any] | None = None,
    resolver: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
) -> elm.Element:
    """Build either an extended custom element or a strict plain rectangular SmartIc."""
    effective_spec = spec
    resolved_params: dict[str, Any] = dict(params or {})

    if resolver is not None and (params is not None or isinstance(spec.get("defaults"), dict)):
        effective_spec, resolved_params = resolve_custom_spec(spec, resolver, params)
        if eff_pins is None:
            eff_pins = effective_spec.get("pins")
        if eff_size is None:
            eff_size = effective_spec.get("size")
        if eff_leadlen is None:
            eff_leadlen = effective_spec.get("leadlen")
        if resolved_label is None:
            resolved_label = effective_spec.get("label")

    init_kwargs, clk_pins, leadlen_val = build_ic_kwargs(eff_pins, eff_size, eff_leadlen)

    if renderer is not None and not strict_symbols and renderer[0] == "builder":
        try:
            builder_fn = renderer[1]
            sig = inspect.signature(builder_fn)
            if "params" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                elem = builder_fn(
                    effective_spec,
                    eff_pins or [],
                    eff_size,
                    resolved_label,
                    leadlen_val,
                    params=resolved_params,
                )
            elif len(sig.parameters) >= 6:
                elem = builder_fn(
                    effective_spec,
                    eff_pins or [],
                    eff_size,
                    resolved_label,
                    leadlen_val,
                    resolved_params,
                )
            else:
                elem = builder_fn(effective_spec, eff_pins or [], eff_size, resolved_label, leadlen_val)
            if elem is not None:
                return elem
        except Exception as exc:
            print(
                f"[schemdraw-mcp] Error in custom builder script: {exc}",
                file=sys.stderr,
            )

    draw_fn = renderer[1] if (renderer is not None and not strict_symbols and renderer[0] == "draw") else None
    return SmartIc(
        clk_pins=clk_pins,
        leadlen_val=leadlen_val,
        draw_fn=draw_fn,
        symbol_spec=effective_spec,
        active_pins=eff_pins or [],
        resolved_label=resolved_label,
        explicit_label_loc=explicit_label_loc,
        resolved_params=resolved_params,
        **init_kwargs,
    )
