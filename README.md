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
- **Batch Circuit Building & Automatic Checks**: Build an entire circuit in one `build_circuit` JSON call, inspect it with `get_circuit_state`, and automatically catch `unconnected_pins` (across 2-terminal, 3-pin, op-amp, transistor, logic gate, flip-flop, transformer, regulator, optocoupler, opto-triac, Hall sensor, relay, switch, potentiometer, rectifier, and Wheatstone elements), `dangling_wires`, and `label_overlaps`.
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
git clone <your-fork-url>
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

Browse all rendered standard elements by category (IEC/GOST default, pure black-and-white) in **[Doc/README.md](Doc/README.md)**, and the starter custom module library in **[libraries/arduino_kit_preview.png](libraries/arduino_kit_preview.png)** ([SVG](libraries/arduino_kit_preview.svg)).

To regenerate the standard element catalog PNGs in `Doc/`:
```bash
python scripts/render_standard_catalog.py --out-dir Doc --dpi 150 --style iec
```

## Available MCP Tools

| Tool | Description |
| :--- | :--- |
| `build_circuit` | Build an entire circuit in one batch call (`components`, `connections`, `wires`, `labels`, `save`, optional `style` and `strict_symbols`) and return `warnings` (`unconnected_pins`, `dangling_wires`, `label_overlaps`). |
| `get_circuit_state` | Return the full JSON state of the active circuit (components, anchors, connections, wires, labels) plus `warnings` for inspection or targeted fixes. |
| `create_circuit` | Create a new circuit diagram with optional `title`, `fontsize`, `style`, and `strict_symbols`. |
| `add_component` | Add any `schemdraw` or `extra` element (bare or module-qualified like `dsp.speaker`) with placement, orientation, labels, and optional constructor kwargs (`polar`, `core`, `loops`, `t1`/`t2`, `inputs`, `inputnots`, `response`, `vout`, `rows`/`cols`/`header_style`, `pins`/`names`, `digit`, etc.). |
| `connect_components` | Wire two components by `from_anchor` / `to_anchor` using `straight`, `hv`, `vh`, `manhattan`, or custom `waypoints`, with `wire`, `dot`, `dot_end`, or `dot_both` styles. |
| `get_component_anchors` | Return exact `[x, y]` coordinates of every anchor on a placed component. |
| `draw_wire` | Draw a polyline wire/bus through explicit `[x, y]` points (optional `dot_start`, `dot_end`, `dashed`). |
| `add_label` | Place a text or net label at explicit coordinates or at a component anchor. |
| `create_loop_circuit` | Build a closed rectangular loop circuit from a list of components. |
| `add_spacer` | Add invisible spacing between components. |
| `optimize_layout` | Adjust font size to reduce label overlap. |
| `get_circuit_info` | Return component count, IDs, and title of the active circuit. |
| `list_available_components` | List all dynamically discovered `schemdraw` elements. |
| `save_circuit` | Save the active diagram to `svg`, `png`, or `pdf` (with optional `dpi`). |

## Custom Module Libraries

You can define optional, reusable block modules (Arduino boards, displays, sensors, mux ICs, etc.) in plain JSON with active-low bubbles (`invert: true`), edge-triggered clock triangles (`clk: true`), optional automatic hiding of unconnected pins (`hide_unused_pins: true`), and optional companion Python scripts for richer extended symbols (GOST/IEC UGO).

- **Default folder:** any `*.json` file placed in `libraries/` is loaded automatically (includes the starter pack `libraries/arduino_kit.json` with **27** modules: boards `arduino_nano`, `arduino_uno`, `esp32_devkit`; displays `nokia_5110_lcd`, `lcd1602_i2c`, `oled_ssd1306_i2c`, `tm1637_4digit`; controls `rotary_encoder`, `joystick_2axis`; sensors `hc_sr04`, `dht22`, `bme280_i2c`, `ds18b20_mod`, `mpu6050`; converters/power/RTC `ads1115`, `mcp4725`, `ds3231_rtc`, `buck_lm2596`, `level_shifter_4ch`; drivers/logic/comms `relay_1ch`, `l298n`, `a4988`, `servo_sg90`, `cd4051`, `74hc595`, `sd_card_spi`, `hc05_bt`). Set `SCHEMDRAW_DISABLE_DEFAULT_LIBS=1` to skip default libraries.
- **Extra libraries:** pass file or directory paths via the `SCHEMDRAW_LIBS` environment variable (separated by `;` on Windows or `:` on Linux/macOS).
- **Per-module `hide_unused_pins`:** set `"hide_unused_pins": true` on high-pin-count boards/ICs (like `arduino_nano`, `arduino_uno`, `esp32_devkit`, `ads1115`, `l298n`, `a4988`, `74hc595`) so `build_circuit` renders and evenly spaces **only** the pins actually connected on the schematic. Small modules (`hide_unused_pins: false` or omitted) always display all of their pins.
- **Extended Python symbol scripts (enabled by default):** pair a JSON library with Python drawing scripts discovered automatically in priority order:
  1. Explicit `"script": "relative/or/abs.py"` field on the module entry in JSON.
  2. Per-module script `<lib_dir>/<lib_stem>/<module_name>.py` exporting `draw(ctx)` (or `build(spec, pins, size, label, leadlen)`).
  3. Companion library script `<lib_dir>/<lib_stem>.py` exporting `SYMBOLS = {"<mod>": draw_fn}` / `draw_<mod>(ctx)` (or `BUILDERS` / `build_<mod>`).
  `ctx` exposes `ctx.safe_rect()`, `ctx.w`, `ctx.h`, `ctx.label`, `ctx.rect()`, `ctx.line()`, `ctx.poly()`, `ctx.circle()`, `ctx.arc()`, `ctx.text()`, and `ctx.hide_default_label()` in local `[0, w] x [0, h]` coordinates using pure `schemdraw.segments` (see `libraries/arduino_kit.py` for 27 monochrome examples).
- **Strict rectangular mode (`strict_symbols`):** extended symbols are used by default whenever a matching script is found. To fall back to plain strict rectangular blocks without extra graphics:
  - Pass `"strict_symbols": true` to `build_circuit`, `create_circuit`, or an individual `add_component` / component item.
  - Set `SCHEMDRAW_STRICT_SYMBOLS=1` in the server environment to default to strict mode globally.
- **Visual catalog preview:** see [libraries/arduino_kit_preview.png](libraries/arduino_kit_preview.png) ([SVG](libraries/arduino_kit_preview.svg)). To generate a preview sheet for any custom library JSON:
  ```bash
  python scripts/render_library_catalog.py libraries/arduino_kit.json --svg --cols 4 --dpi 150
  # Add --strict to preview plain rectangular blocks instead of extended symbols:
  python scripts/render_library_catalog.py libraries/arduino_kit.json --strict --out libraries/arduino_kit_strict_preview.png
  ```
- Custom modules appear under `--- Custom Libraries ---` in `list_available_components` (annotated with `[extended symbol]` when a Python renderer is attached) and can be placed directly by name or alias (e.g., `type: "arduino_nano"` or `"nano"`, `"nokia_5110_lcd"` or `"5110_lcd"`).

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
