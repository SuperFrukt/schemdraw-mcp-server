---
name: schemdraw-inline
description: >-
  Generate electrical circuit schematics using the local schemdraw MCP server
  (including complex op-amp, transistor, filter, DAC, and multi-stage circuits)
  and embed them directly inline in the main chat response as an HTML/SVG
  artifact (<agent-embed>). Use whenever the user asks to draw, create, design,
  or show an example of an electrical schematic or circuit diagram.
---

# Schemdraw Inline Schematics

Use this skill whenever the user asks to create, draw, or illustrate an
electrical circuit schematic.

## Available MCP Tools (`schemdraw`)

- `build_circuit(title, fontsize, components, connections, wires, labels, save)` — **preferred for creating a new schematic**: builds the entire diagram in one batch call, saves outputs, and automatically returns `warnings` (`unconnected_pins`, `dangling_wires`).
- `get_circuit_state(include_anchors)` — returns the full JSON state of the active circuit (`components` with rounded `[x, y]` anchors, `connections`, `wires`, `labels`) plus `warnings`. Use when **inspecting or making targeted fixes** to an existing circuit (do not call unnecessarily on fresh builds).
- `create_circuit(title, fontsize)` — initialize a clean drawing.
- `add_component(component_type, component_id, label, value, label_loc, position, at_component, at_anchor, anchor, direction, flip, reverse, length)` — add any `schemdraw.elements`, `schemdraw.logic`, or `schemdraw.dsp` element. Full labels/values are preserved and screen-space `label_loc` maps properly for vertical/reversed elements. Returns available anchor names for multi-pin parts (`opamp`: `in1`, `in2`, `out`; `bjt_npn`: `base`, `collector`, `emitter`; `mosfet_n`: `gate`, `drain`, `source`).
- `get_component_anchors(component_id)` — inspect exact `[x, y]` coordinates of every anchor on a placed component.
- `connect_components(from_component, to_component, from_anchor, to_anchor, connection_type, route, waypoints, dashed)` — wire any two anchors cleanly using `straight`, `hv`, `vh`, `manhattan`, or explicit `waypoints` (supports `wire`, `dot`, `dot_end`, `dot_both`).
- `draw_wire(points, dot_start, dot_end, dashed)` — draw arbitrary polyline buses/rails.
- `add_label(text, position | component_id+anchor, loc)` — place net/node annotations.
- `save_circuit(filename, format, dpi)` — export SVG, PNG, or PDF.

## Workflow

1. **Build the circuit via `schemdraw` MCP:**
   - Prefer a **single `build_circuit` call** when creating a circuit from scratch (saves huge context/round-trips on 20–40 element circuits). Pass `save` entries for both `<artifact_dir>/<slug>.svg` and `<artifact_dir>/<slug>.png`.
   - For very large schematics (40+ elements), split into 2–3 smaller `build_circuit` calls (first call places components, optional `get_circuit_state` to inspect anchors, next calls pass `append: true` for connections/wires/labels/save) rather than one oversized payload.
   - For multi-pin elements (op-amps, BJTs, MOSFETs, logic gates), use `flip: true` if needed (e.g. `opamp` so `+` is on top) and wire by explicit `from_anchor` / `to_anchor`.
   - Use `at_component` + `at_anchor` or explicit `position` coordinates so branches never overlap.
   - Use `route: "hv"`, `"vh"`, `"manhattan"`, or `waypoints` for clean orthogonal wires and feedback loops.
   - For targeted edits to an already-built circuit, call `get_circuit_state` first instead of rebuilding blindly, then adjust or rebuild with the fix.
   - **External ports (`V_in`, `V_out`, `OUT+`, `OUT−`):** always draw a short wire stub (`draw_wire` with `dot_end: true`) and place `add_label` at the end of that stub — never leave port labels floating in midair.
   - **Power & ground symbols (`ground` / `gnd`, `vdd`, `vss`):** always vertical (the server keeps them upright automatically; never force horizontal orientation).
   - **IC / custom block modules (`ic`):** **never** place filled junction dots (`dot_start`/`dot_end`) on block/IC pins. Use `pins` with `invert: true` for active-low inputs/outputs (hollow inversion bubble) and `clk: true` for edge-triggered clock inputs (triangle). Custom modules from `libraries/` / `SCHEMDRAW_LIBS` (e.g. `arduino_uno`, `arduino_nano`, `nokia_5110_lcd`, `lcd1602_i2c`, `rotary_encoder`, `hc_sr04`, `dht22`, `relay_1ch`, `cd4051`) appear in `list_available_components` and carry their own preset pins (modules with `hide_unused_pins: true` automatically show only connected pins in `build_circuit`). Extended Python symbol graphics (`[extended symbol]`) are used **by default**; pass `strict_symbols: true` on `build_circuit`, `create_circuit`, or an individual component when the user requests plain strict rectangular blocks.
   - Prefer anchor-relative waypoints (`{"ref": "U1.out", "dx": 0.9}` or `{"ref_x": "U1.out", "ref_y": "C1.end", "dx": 0.9}`) instead of guessed coordinates so every wire stays strictly 90° orthogonal.

2. **Check automatic diagnostics (`warnings`):**
   - Inspect `warnings.unconnected_pins` and `warnings.dangling_wires` returned by `build_circuit` / `get_circuit_state`.
   - Fix any unexpected unconnected pin (e.g., forgetting `GND` on an op-amp input) or dangling wire endpoint before showing the schematic to the user. Intentional external ports should carry a label (`add_label`, e.g., `V_in`, `V_out`, `+12V`).

3. **Visually verify the PNG:**
   - Open `<artifact_dir>/<slug>.png` with `read_file`.
   - Verify **every** pin is connected, **junction dots** appear at every 3+/4-way branch, **external ports have visible stubs**, **no wire crosses a component body** (e.g., feedback `Rf` must branch from the node *before* `Rg`), and **labels never overlap wires or junction dots**.
   - Fix and re-save if anything looks wrong before showing it to the user.

4. **Embed inline in the main chat response:**
   - Read the generated `.svg` (or embed its clean vector paths inside a self-contained HTML artifact `<artifact_dir>/<slug>.html` with `UserFacing: true`, `RequestFeedback: false`, white schematic surface `bg-white` for crisp contrast in both light and dark themes).
   - Embed it directly in the reply on its own line:

     ```html
     <agent-embed src="file:///<artifact_dir>/<slug>.html"></agent-embed>
     ```

   - Include clickable `file://` links to the `.svg` and `.png` files below the embed.
