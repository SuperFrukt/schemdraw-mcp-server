# Schemdraw MCP Server

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![MCP](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

A Model Context Protocol (MCP) server for the [`schemdraw`](https://github.com/cdelker/schemdraw) circuit drawing library. Allows AI assistants to create, edit, wire, and export electrical and electronic circuit diagrams locally over stdio.

Forked from [`fukayatti/schemdraw-mcp-server`](https://github.com/fukayatti/schemdraw-mcp-server), translated to English, pinned for `mcp 1.x` compatibility, and enhanced with multi-pin anchor wiring, orthogonal routing, full labels, screen-space label placement, and common component aliases.

## Features

- **IEC / GOST Default Style**: Uses rectangular IEC resistors (`STYLE_IEC`, matching Russian GOST 2.728-74) and rectangular `Wheatstone` bridges by default, with an optional `style: "ieee"` parameter for zigzag resistors.
- **Extra IEC / GOST Symbols (`extra_elements.py`)**: Adds `CapacitorPolar` (electrolytic with `+`), `Varistor` (MOV/VDR), `Buzzer`, `OptoTriac`, `HallSensor`, and GOST 2.743-91 rectangular logic gates (`GostAnd`, `GostNand`, `GostOr`, `GostNor`, `GostXor`, `GostXnor`, `GostNot`) rendered with a pure vector `&` glyph for clean PNG and SVG export.
- **Full Schemdraw Element Support**: Dynamically exposes elements from `schemdraw.elements`, `schemdraw.logic` (including `functools.partial` gates: `Nand`, `Nor`, `Xor`, `Xnor`, `SchmittNand`), `schemdraw.dsp`, and `extra_elements`. Preserves `elm` > `logic` > `dsp` bare-name priority and supports module-qualified names (`elm.speaker`, `dsp.speaker`, `logic.nand`, `extra.buzzer`).
- **Batch Circuit Building & Automatic Checks**: Build an entire circuit in one `build_circuit` JSON call (with `append: true` batching for large 40+ element schematics, `auto_junction_dots` enabled by default, anchor-relative waypoints using `ref`/`ref_x`/`ref_y`/`dx`/`dy`, and optional `strict_symbols`), inspect it with `get_circuit_state`, and automatically catch `unconnected_pins`, `dangling_wires`, and `label_overlaps`.
- **Custom & Parametric Module Libraries**: Load reusable JSON block modules from `libraries/` (ships with `arduino_kit.json` — **27** hardware modules — and `digital_logic.json` — **38** GOST 2.743-91 digital logic modules) with optional companion Python extended UGO renderers and universal parametric resolvers (`bits`, `inputs`, `outputs`, `modulus`, `count_dir`, `mode`, `cascade`, `params`, etc.).
- **Forwarded Constructor Parameters**: Configure standard elements directly via JSON kwargs (`polar`, `core`, `loops`, `t1`/`t2`, `loop`, `sign`, `inputs`, `inputnots`, `rows`/`cols`/`pinsleft`/`pinsright`/`shownumber`/`header_style`, `pins`/`names`/`notch`, `demux`, `response`, `digit`/`decimal`/`segcolor`/`anode`/`cathode`, `vout`/`labels`).
- **Multi-Pin Anchor Wiring**: Connect op-amps (`in1`, `in2`, `out`), BJTs (`base`, `collector`, `emitter`), MOSFETs (`gate`, `drain`, `source`), and any other element by anchor name.
- **Orthogonal & Waypoint Routing**: Supports `straight`, `hv`, `vh`, `manhattan`, and custom `waypoints` routing with optional junction dots.
- **Screen-Space Label Placement**: `label_loc` (`top`, `bottom`, `left`, `right`, `center`) maps cleanly to screen coordinates even for vertical/reversed components, with no label truncation.
- **Component Aliases**: Friendly aliases such as `npn`, `pnp`, `nmos`, `pmos`, `gnd`, `vsource`, `isource`, `ac_source`, and logic gate names (`and_gate`, `or_gate`, etc.).
- **Multiple Export Formats**: Save circuits as **SVG**, **PNG**, or **PDF**.
- **100% Local**: Runs over STDIO with zero external network calls or API keys.

## Requirements

- Python 3.10+
- `pip` (or `uv`)

## Installation

```bash
git clone https://github.com/SuperFrukt/schemdraw-mcp-server.git
cd schemdraw-mcp-server
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Linux / macOS
./.venv/bin/python -m pip install -r requirements.txt
```

> **Note:** `requirements.txt` pins `mcp>=1.0.0,<2.0.0` because this server uses the MCP 1.x low-level `Server` decorator API.

## Usage

### Run as an MCP Server

```bash
python server.py
```

### MCP Client Configuration Example

```json
{
  "mcpServers": {
    "schemdraw": {
      "command": "/path/to/schemdraw-mcp-server/.venv/bin/python",
      "args": ["/path/to/schemdraw-mcp-server/server.py"]
    }
  }
}
```

## Visual Element Catalog

Browse all rendered standard elements by category (IEC/GOST default, pure black-and-white) in **[Doc/README.md](Doc/README.md)**, the starter hardware module library in **[libraries/arduino_kit_preview.png](libraries/arduino_kit_preview.png)** ([SVG](libraries/arduino_kit_preview.svg)), and the GOST 2.743-91 digital logic library in **[libraries/digital_logic_preview.png](libraries/digital_logic_preview.png)** ([SVG](libraries/digital_logic_preview.svg), [strict JSON](libraries/digital_logic_strict_preview.png), [parametric showcase](libraries/digital_logic_parametric_preview.png), [parametric SVG](libraries/digital_logic_parametric_preview.svg)).

To regenerate the standard element catalog PNGs in `Doc/`:
```bash
python scripts/render_standard_catalog.py --out-dir Doc --dpi 150 --style iec
```

## Available MCP Tools

| Tool | Description |
| :--- | :--- |
| `build_circuit` | Build an entire circuit in one batch call (`components`, `connections`, `wires`, `labels`, `save`, optional `style`, `strict_symbols`, `append`, `auto_junction_dots`) and return `warnings` (`unconnected_pins`, `dangling_wires`, `label_overlaps`). |
| `get_circuit_state` | Return the full JSON state of the active circuit (components, anchors, connections, wires, labels) plus `warnings` for inspection or targeted fixes. |
| `create_circuit` | Create a new circuit diagram with optional `title`, `fontsize`, `style`, and `strict_symbols`. |
| `add_component` | Add any `schemdraw`, `extra`, or custom library element (bare, alias, or module-qualified like `dsp.speaker`) with placement, orientation, labels, standard constructor kwargs (`polar`, `core`, `loops`, `t1`/`t2`, `loop`, `sign`, `inputs`, `inputnots`, `response`, `vout`, `labels`, `rows`/`cols`/`pinsleft`/`pinsright`/`shownumber`/`header_style`, `pins`/`names`/`notch`, `demux`, `digit`/`decimal`/`segcolor`/`anode`/`cathode`), custom controls (`show_pins`, `strict_symbols`), and parametric library kwargs (`bits`, `outputs`, `select_bits`, `modulus`, `count_dir`, `mode`, `reset`, `preset`, `enable`, `cascade`, `active_low`, `inverted_outputs`, `tristate`, `clk_edge`, `data_width`, `groups`, `open_collector`, `params`). |
| `connect_components` | Wire two components by `from_anchor` / `to_anchor` using `straight`, `hv`, `vh`, `manhattan`, or custom `waypoints` (supports anchor-relative dicts `{"ref": "U1.out", "dx": 0.9}` / `ref_x` / `ref_y`), with `wire`, `dot`, `dot_end`, or `dot_both` styles. |
| `get_component_anchors` | Return exact `[x, y]` coordinates of every anchor on a placed component. |
| `draw_wire` | Draw a polyline wire/bus through explicit `[x, y]` or anchor-relative points (optional `dot_start`, `dot_end`, `dashed`). |
| `add_label` | Place a text or net label at explicit coordinates or at a component anchor. |
| `create_loop_circuit` | Build a closed rectangular loop circuit from a list of components. |
| `add_spacer` | Add invisible spacing between components. |
| `optimize_layout` | Adjust font size to reduce label overlap. |
| `get_circuit_info` | Return component count, IDs, and title of the active circuit. |
| `list_available_components` | List all discovered `schemdraw`, `extra`, and custom library elements (custom modules annotated with `[extended symbol]` and/or `[parametric]`). |
| `save_circuit` | Save the active diagram to `svg`, `png`, or `pdf` (with optional `dpi`). |

## Custom Module Libraries

You can define optional, reusable block modules (Arduino boards, displays, sensors, mux ICs, etc.) in plain JSON with active-low bubbles (`invert: true`), edge-triggered clock triangles (`clk: true`), optional automatic hiding of unconnected pins (`hide_unused_pins: true`), and optional companion Python scripts for richer extended symbols (GOST/IEC UGO).

- **Default folder:** any `*.json` file placed in `libraries/` is loaded automatically:
  - `libraries/arduino_kit.json` (**27** modules: boards `arduino_nano`, `arduino_uno`, `esp32_devkit`; displays `nokia_5110_lcd`, `lcd1602_i2c`, `oled_ssd1306_i2c`, `tm1637_4digit`; controls `rotary_encoder`, `joystick_2axis`; sensors `hc_sr04`, `dht22`, `bme280_i2c`, `ds18b20_mod`, `mpu6050`; converters/power/RTC `ads1115`, `mcp4725`, `ds3231_rtc`, `buck_lm2596`, `level_shifter_4ch`; drivers/logic/comms `relay_1ch`, `l298n`, `a4988`, `servo_sg90`, `cd4051`, `74hc595`, `sd_card_spi`, `hc05_bt`).
  - `libraries/digital_logic.json` (**38** GOST 2.743-91 / IEC 60617 digital logic modules with standalone plain JSON definitions for strict rectangular mode, companion Python 3-field UGO renderers in `libraries/digital_logic.py`, and universal parametric resolvers): gates (`logic_gate`, `logic_and_or_not`, `logic_buf_3state`, `logic_schmitt_gost`), flip-flops (`ff_rs`, `ff_rs_sync`, `ff_d_latch`, `ff_d`, `ff_jk`, `ff_t`, `ff_ms_jk`, `ff_monostable`), counters (`counter`, `counter_bin`, `counter_bcd`, `counter_updown`, `counter_ring`), registers (`register`, `shift_register`), multiplexers (`mux`, `mux_2to1`, `mux_4to1`, `mux_8to1`), demultiplexers (`demux`, `demux_1to2`, `demux_1to4`, `demux_1to8`), encoders (`digital_encoder`, `encoder_4to2`, `encoder_8to3_prio`, `encoder_dec_bcd`), decoders (`decoder`, `decoder_2to4`, `decoder_3to8`, `decoder_bcd_dec`, `decoder_bcd_7seg`), and cascadable arithmetic (`adder`, `comparator`).
  Set `SCHEMDRAW_DISABLE_DEFAULT_LIBS=1` to skip default libraries.
- **Parametric universal modules (`RESOLVERS`):** companion Python scripts may also export `RESOLVERS = {"<mod>": resolve_fn}` / `resolve_<mod>(spec, params)` returning updated `pins`, `size`, `label`, `leadlen`, and `params`. Resolvers run even when `strict_symbols=True` so plain rectangular blocks also resize dynamically when parameters (`bits`, `inputs`, `outputs`, `select_bits`, `modulus`, `count_dir`, `mode`, `reset`, `preset`, `enable`, `cascade`, `active_low`, `inverted_outputs`, `tristate`, `clk_edge`, `data_width`, `groups`, `open_collector`, or arbitrary `params`) are passed to `build_circuit` / `add_component`.
- **Extra libraries:** pass file or directory paths via the `SCHEMDRAW_LIBS` environment variable (separated by `;` on Windows or `:` on Linux/macOS).
- **Per-module `hide_unused_pins`:** set `"hide_unused_pins": true` on high-pin-count boards/ICs (like `arduino_nano`, `arduino_uno`, `esp32_devkit`, `ads1115`, `l298n`, `a4988`, `74hc595`) so `build_circuit` renders and evenly spaces **only** the pins actually connected on the schematic. Small modules (`hide_unused_pins: false` or omitted) always display all of their pins.
- **Strict rectangular mode (`strict_symbols`):** extended symbols are used by default whenever a matching script is found. To fall back to plain strict rectangular blocks without extra graphics:
  - Pass `"strict_symbols": true` to `build_circuit`, `create_circuit`, or an individual `add_component` / component item.
  - Set `SCHEMDRAW_STRICT_SYMBOLS=1` in the server environment to default to strict mode globally.
- **Visual catalog previews:** see [libraries/arduino_kit_preview.png](libraries/arduino_kit_preview.png) ([SVG](libraries/arduino_kit_preview.svg)) and [libraries/digital_logic_preview.png](libraries/digital_logic_preview.png) ([SVG](libraries/digital_logic_preview.svg), [strict](libraries/digital_logic_strict_preview.png), [parametric](libraries/digital_logic_parametric_preview.png), [parametric SVG](libraries/digital_logic_parametric_preview.svg)). To generate a preview sheet for any custom library JSON:
  ```bash
  python scripts/render_library_catalog.py libraries/digital_logic.json --svg --cols 5 --dpi 150
  # Add --strict to preview plain rectangular blocks instead of extended symbols:
  python scripts/render_library_catalog.py libraries/digital_logic.json --strict --cols 5 --out libraries/digital_logic_strict_preview.png
  ```
- Custom modules appear under `--- Custom Libraries ---` in `list_available_components` (annotated with `[extended symbol]` and/or `[parametric]`) and can be placed directly by name or alias (e.g., `type: "arduino_nano"` or `"nano"`, `"counter"` or `"ct_n"`).

### Environment Variables

| Variable | Effect |
| :--- | :--- |
| `SCHEMDRAW_LIBS` | Extra JSON library files or directories, separated by `;` (Windows) or `:` (Linux/macOS). |
| `SCHEMDRAW_DISABLE_DEFAULT_LIBS` | Set to `1`/`true`/`yes` to skip auto-loading `libraries/*.json`. |
| `SCHEMDRAW_STRICT_SYMBOLS` | Set to `1`/`true`/`yes` to default to plain rectangular blocks (ignoring Python `draw`/`build` renderers; `RESOLVERS` still run). |

## Creating Your Own Custom Libraries

A custom library consists of a **JSON file** (required; works standalone as strict rectangular blocks) and an optional **Python script** (for richer monochrome UGO graphics and/or parametric pin/size generation).

### 1. JSON Library Schema (`<name>.json`)

Top-level structure is a JSON object mapping `<module_name>` keys (case-insensitive) to module specs. Custom module names and aliases are checked before built-in `schemdraw` elements.

```json
{
  "my_module": {
    "description": "Short description shown in list_available_components and catalog previews",
    "aliases": ["mymod", "mm"],
    "label": "MY\nMOD",
    "size": [4.0, 3.0],
    "leadlen": 0.5,
    "hide_unused_pins": false,
    "defaults": { "bits": 4 },
    "pins": [
      {"name": "EN", "side": "L", "pos": 0.85, "invert": true},
      {"name": "  C", "side": "L", "pos": 0.55, "anchorname": "C", "clk": true},
      {"name": "D0", "side": "L", "pos": 0.20},
      {"name": "Q0", "side": "R"}
    ]
  }
}
```

#### Module Fields

| Field | Required | Type | Description |
| :--- | :---: | :--- | :--- |
| `<module_name>` (JSON key) | Yes | `string` | Unique module identifier (stored lowercase). Avoid colliding with built-in elements or other libraries. |
| `pins` | Recommended* | `array<object>` | Pin definitions (see table below). \*May be omitted only if a Python `resolver` always returns `pins`. Always include static default `pins` so `--strict` mode stays self-contained. |
| `description` | No | `string` | Shown in `list_available_components` and under catalog preview cells. |
| `aliases` | No | `array<string>` | Alternate lookup names (case-insensitive). Must be unique across libraries. |
| `label` | No | `string` | Default centered box label (supports `\n` for multiline). Can be overridden per component or hidden via `ctx.hide_default_label()`. |
| `size` | No | `[width, height]` | Explicit body dimensions in `schemdraw` units. Defaults to `schemdraw.elements.Ic` auto-sizing if omitted. |
| `leadlen` | No | `number` | External pin lead length (default: `0.5`). |
| `hide_unused_pins` | No | `bool` | Default `false`. When `true`, `build_circuit` keeps and re-slots only pins actually referenced by connections, wires, labels, or `at_component`. Runs **after** any parametric resolver. |
| `script` | No | `string` | Explicit path to a Python extension script (absolute, or relative to the JSON file's directory). |
| `defaults` | No | `object` | Default parameter values passed to the module's Python `resolver` and merged with caller overrides. |
| `preview_params` | No | `object` | Optional parameter overrides used only by `scripts/render_library_catalog.py` when rendering the preview sheet. |

#### Pin Fields (`pins[]`)

| Field | Required | Type | Description |
| :--- | :---: | :--- | :--- |
| `name` | Yes** | `string` | Label drawn inside the box edge (and default anchor name). \*\*Only omit if `anchorname` is set. |
| `side` | No | `"L" \| "R" \| "T" \| "B"` | Body side (default: `"L"`). |
| `anchorname` | No | `string` | Explicit connection anchor name (overrides `name`). Essential for spaced clock labels (e.g. `name: "  C", anchorname: "C"`) and duplicate displayed names (e.g. complementary `Q` outputs with `anchorname: "Q"` and `"Qbar"`). |
| `slot` | No | `string` | Fraction like `"1/4"`..`"4/4"` assigning even spacing order along a side. |
| `pos` | No | `number` | Normalized position along the side in `(0.0, 1.0)` (overrides `slot`). |
| `pin` | No | `string` | Optional physical pin number drawn outside the box (also creates anchor `pin<N>`). |
| `invert` | No | `bool` | Default `false`. Draws an active-low inversion bubble on the lead. |
| `invertradius` | No | `number` | Radius of the inversion bubble (default in `schemdraw`: `0.15`; `digital_logic.py` uses `0.11`). |
| `clk` | No | `bool` | Default `false`. Draws an edge-triggered clock triangle inside the body edge at this pin. |
| `decoration` | No | `"underline" \| "overline"` | Optional text decoration forwarded to `elm.IcPin`. |
| `lblsize` | No | `number` | Optional per-pin label font size override. |

> **Important `schemdraw` `slot` / `pos` rules:**
> - On `side: "L"` and `"R"`, `slot: "1/N"` is the **bottom** and `"N/N"` is the **top**. On `"T"` and `"B"`, `"1/N"` is **left** and `"N/N"` is **right**.
> - When `size` is set explicitly, `schemdraw` computes spacing from the **actual count of pins on that side**, not the slot denominator — skipping a slot number pushes pins outside the box! To leave visual gaps between zones (e.g. control vs. data pins), use `pos` instead.
> - Keep `pos` **strictly inside `(0.0, 1.0)`** (e.g. `0.015`..`0.985`), because `schemdraw` checks `if pin.pos:` and treats `0.0` as falsy.
> - For `clk: true` pins on `side: "L"`, prefix `name` with spaces and set a clean `anchorname` (e.g. `{"name": "  C", "anchorname": "C", "clk": true}`) so the triangle sits left of the text while wiring still uses `"C"`.
> - Mixing `L`/`R` pins with `T`/`B` pins causes `build_ic_kwargs()` to set `edgepadH = edgepadW = 0.85` automatically; otherwise `edgepadH` defaults to `0.25`.

### 2. How the Server Discovers Python Scripts

For each module in `<lib_dir>/<lib_stem>.json`, `custom_symbols.py` checks script paths in this exact priority order:

1. **Explicit `spec["script"]`** (absolute, or relative to `<lib_dir>`) — generic names (`draw`, `build`, `resolve`) allowed.
2. **Per-module script `<lib_dir>/<lib_stem>/<module_name>.py`** — generic names (`draw`, `build`, `resolve`) allowed.
3. **Companion library script `<lib_dir>/<lib_stem>.py`** — module-specific names only (generic `draw`/`build`/`resolve` are **not** matched here).

Inside each candidate script, the **renderer** and **resolver** are discovered independently:

- **Renderer priority:** `BUILDERS[mod]` → `build_<mod>` → `build` (tiers 1–2 only) → `SYMBOLS[mod]` → `draw_<mod>` → `draw` (tiers 1–2 only). Lookup checks exact `mod_name` and `mod_name.lower()`.
- **Resolver priority:** `RESOLVERS[mod]` → `resolve_<mod>` → `resolve` (tiers 1–2 only).

**Reloading & caching:** Python scripts are cached by `(resolved_path, mtime_ns)`, so edits to `.py` files invalidate automatically when re-loaded; however, the server scans `libraries/*.json` and populates its registry once per startup (`_custom_libs_loaded`), so **restart the MCP server** after adding or editing `.json` library files.

### 3. Python Extension APIs

All three extension points live in `custom_symbols.py`. You can use any combination of them (`SYMBOLS` alone, `RESOLVERS` alone, `SYMBOLS` + `RESOLVERS`, or `BUILDERS`).

#### A. Overlay Drawer: `draw(ctx: SymbolContext) -> None`

Draws additional monochrome vector graphics inside the `SmartIc` box in **local coordinates**: bottom-left is `(0, 0)`, top-right is `(ctx.w, ctx.h)`. Pin lead anchors extend outside the body by `leadlen`. **Skipped when `strict_symbols=True`.**

| Attribute / Method | Description |
| :--- | :--- |
| `ctx.w`, `ctx.h` | Body width and height (`float`). |
| `ctx.ic` | Underlying `SmartIc` (`elm.Ic`) instance (direct access to `ctx.ic.segments` and `ctx.ic.anchors`). |
| `ctx.spec` | Effective resolved module spec dict. |
| `ctx.pins` | Active pin list **after** resolver and `hide_unused_pins`/`show_pins` filtering. |
| `ctx.sides_used` | `set[str]` of active sides (e.g. `{"L", "R"}`). |
| `ctx.label` | Resolved component label string (or `None`). |
| `ctx.params` | Merged parameter dict (defaults + caller overrides + extra keys returned by resolver `patch["params"]`). |
| `ctx.safe_rect(pad=0.15)` | Returns `(x1, y1, x2, y2)` guaranteed clear of active pin labels and clock triangles. |
| `ctx.pin_pos(anchor_name)` | Local `(x, y)` tuple of an active pin anchor, or `None`. |
| `ctx.pin_y(anchor_name)` | Local `y` coordinate of an active pin anchor, or `None`. |
| `ctx.pin_side_ys(side)` | `[(anchor_key, y), ...]` sorted **top-to-bottom** for active pins on `side` (uses `anchorname` or `name`). |
| `ctx.hide_default_label()` | Suppresses the default centered IC label when your drawer renders its own text (ignored if the caller explicitly passed `label_loc`). |
| `ctx.rect(x, y, w, h, *, lw=1.2, ls="-", fill=None, cornerradius=0.0, color=None, zorder=2)` | Draw rectangle. |
| `ctx.line(points, *, lw=1.2, ls="-", arrow=None, color=None, zorder=2)` | Draw polyline (`points`: list of `(x, y)`). |
| `ctx.poly(verts, *, closed=True, lw=1.2, ls="-", fill=None, cornerradius=0.0, color=None, zorder=2)` | Draw polygon. |
| `ctx.circle(cx, cy, r, *, lw=1.2, ls="-", fill=None, color=None, zorder=3)` | Draw circle (`fill` accepts color string or bool). |
| `ctx.arc(cx, cy, width, height, theta1, theta2, *, angle=0.0, lw=1.2, ls="-", arrow=None, color=None, zorder=3)` | Draw elliptical/circular arc (degrees). |
| `ctx.text(x, y, text, *, fontsize=8.0, rotation=0.0, align=("center", "center"), color=None, zorder=4)` | Draw text label (never pass raw `&` — see gotchas below). |

Exceptions inside `draw(ctx)` are caught and logged to `stderr`; the rectangular IC body still renders.

#### B. Parametric Resolver: `resolve(spec: dict, params: dict) -> dict`

Dynamically computes pins, dimensions, label, and metadata **before** `show_pins` / `hide_unused_pins` filtering and **even when `strict_symbols=True`** (so plain rectangular blocks also resize dynamically).

- `params` is `spec.get("defaults", {})` overlaid with non-`None` values passed by the caller via:
  - Top-level tool kwargs (`PARAMETRIC_CUSTOM_KEYS` in `server.py`): `bits`, `inputs`, `outputs`, `select_bits`, `modulus`, `count_dir`, `mode`, `reset`, `preset`, `enable`, `cascade`, `active_low`, `inverted_outputs`, `tristate`, `clk_edge`, `data_width`, `groups`, `open_collector`. *(Note: `count_dir` is used instead of `direction` so it never collides with component rotation `direction`.)*
  - Free-form `params: { ... }` dict for any custom module-specific parameter names.
- Return a patch dict (all keys optional):
  - `"pins"`: replacement pin list.
  - `"size"`: `[width, height]`.
  - `"label"`: replacement default label.
  - `"leadlen"`: replacement lead length.
  - `"params"`: extra dict merged into `ctx.params` (useful for passing precomputed zone split pairs, symbols, or normalized settings to `draw(ctx)`).

Caller-supplied `pins`, `size`, `leadlen`, or `label` on `add_component`/`build_circuit` always take priority over resolver output.

#### C. Custom Element Builder: `build(spec, pins, size, label, leadlen[, params]) -> elm.Element`

For symbols that should replace `SmartIc` entirely with a custom `schemdraw.elements.Element` subclass. If `inspect.signature` sees a `params` keyword parameter, `**kwargs`, or 6+ positional parameters, `build_custom_element()` passes the resolved `params` dict; otherwise it calls the legacy 5-argument signature. Return `None` to fall back to `SmartIc`. **Skipped when `strict_symbols=True`.**

### 4. Minimal Working Example

`libraries/my_lib.json`:
```json
{
  "my_reg": {
    "description": "Parametric N-bit register example",
    "aliases": ["mreg"],
    "defaults": { "bits": 4 },
    "size": [3.8, 3.0],
    "label": "REG 4-bit",
    "pins": [
      {"name": "  C", "side": "L", "anchorname": "C", "clk": true, "pos": 0.80},
      {"name": "D0", "side": "L", "pos": 0.60},
      {"name": "D1", "side": "L", "pos": 0.44},
      {"name": "D2", "side": "L", "pos": 0.28},
      {"name": "D3", "side": "L", "pos": 0.12},
      {"name": "Q0", "side": "R", "pos": 0.60},
      {"name": "Q1", "side": "R", "pos": 0.44},
      {"name": "Q2", "side": "R", "pos": 0.28},
      {"name": "Q3", "side": "R", "pos": 0.12}
    ]
  }
}
```

`libraries/my_lib.py`:
```python
def resolve_my_reg(spec, params):
    bits = max(1, min(16, int(params.get("bits", 4))))
    h = max(2.4, 0.52 * (bits + 1) + 0.8)
    ic_pad = 0.25
    usable = h - 2 * ic_pad

    def y_to_pos(y):
        return round(max(0.015, min(0.985, (y - ic_pad) / usable)), 4)

    y_clk = h - 0.50
    pins = [{"name": "  C", "side": "L", "anchorname": "C", "clk": True, "pos": y_to_pos(y_clk)}]
    y0 = y_clk - 0.85
    for i in range(bits):
        pos = y_to_pos(y0 - i * 0.52)
        pins.append({"name": f"D{i}", "side": "L", "pos": pos})
        pins.append({"name": f"Q{i}", "side": "R", "pos": pos})
    return {
        "pins": pins,
        "size": [3.8, round(h, 2)],
        "label": f"REG {bits}-bit",
        "params": {"bits": bits, "_split_y": y_clk - 0.425},
    }

def draw_my_reg(ctx):
    x1, _y1, x2, _y2 = ctx.safe_rect(pad=0.05)
    ctx.line([(x1, 0), (x1, ctx.h)], lw=0.95)
    ctx.line([(x2, 0), (x2, ctx.h)], lw=0.95)
    split_y = ctx.params.get("_split_y")
    if split_y is not None:
        ctx.line([(0, split_y), (x1, split_y)], lw=0.85)
    ctx.text((x1 + x2) / 2.0, ctx.h - 0.42, "RG", fontsize=10.5)
    ctx.text((x1 + x2) / 2.0, ctx.h - 0.84, f"{ctx.params.get('bits', 4)}-bit", fontsize=7.0)
    ctx.hide_default_label()

RESOLVERS = {"my_reg": resolve_my_reg}
SYMBOLS = {"my_reg": draw_my_reg}
```

Preview and validate your new library:
```bash
python scripts/render_library_catalog.py libraries/my_lib.json --svg --cols 4 --dpi 150
python scripts/render_library_catalog.py libraries/my_lib.json --strict --out libraries/my_lib_strict_preview.png
```

For full production examples, see [libraries/arduino_kit.py](libraries/arduino_kit.py) (27 hardware/sensor symbols using `safe_rect()`) and [libraries/digital_logic.py](libraries/digital_logic.py) (38 GOST 2.743-91 modules using `RESOLVERS` + 3-field dividers + vector `&`).

### 5. Important Gotchas & Best Practices

- **Never put raw `&` in `ctx.text()` or `label`:** `schemdraw`'s SVG backend does not XML-escape `&` in text labels, which produces invalid SVG. Draw `&` with vector segments (`ctx.line(...)`, see `_draw_vector_ampersand` in [libraries/digital_logic.py](libraries/digital_logic.py)) and always test generated SVGs with `xml.etree.ElementTree.fromstring(...)`.
- **Keep `digital_logic.json` / `arduino_kit.json` style defaults self-contained:** always populate static default `pins` and `size` in JSON so `strict_symbols=True` and non-Python tooling work out of the box.
- **Avoid alias collisions:** check new module names and `aliases` against `server._build_component_map()` and all other `libraries/*.json` files.
- **Zero-warning verification:** test your modules via `build_circuit` / `get_circuit_state` and inspect `warnings` (`unconnected_pins`, `dangling_wires`, `label_overlaps`) plus visually inspect the rendered PNG.

## Antigravity Plugin

This repository also includes a ready-to-use Google Antigravity plugin under `antigravity-plugin/schemdraw/` that bundles:
- `mcp_config.json` (template — update with your local `.venv` and `server.py` paths)
- `skills/schemdraw-inline/SKILL.md` (workflow for building, visually verifying, and embedding SVGs inline in chat via `<agent-embed>`)
- `rules/AGENTS.md` (auto-activates the skill for schematic requests)

### Install the Plugin
- **Global (all projects):** copy `antigravity-plugin/schemdraw` to `~/.gemini/config/plugins/schemdraw` (Windows: `%USERPROFILE%\.gemini\config\plugins\schemdraw`).
- **Workspace only:** copy `antigravity-plugin/schemdraw` to `<your-project>/.agents/plugins/schemdraw`.

Update `mcp_config.json` with your absolute paths (on Windows, use `.venv\\Scripts\\python.exe`).

## License

MIT License — see [LICENSE](LICENSE) if included, or the original upstream repository.
