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

- `create_circuit(title, fontsize)` — initialize a clean drawing.
- `add_component(component_type, component_id, label, value, label_loc, position, at_component, at_anchor, anchor, direction, flip, reverse, length)` — add any `schemdraw.elements`, `schemdraw.logic`, or `schemdraw.dsp` element. Full labels/values are preserved. Returns available anchor names for multi-pin parts (`opamp`: `in1`, `in2`, `out`; `bjt_npn`: `base`, `collector`, `emitter`; `mosfet_n`: `gate`, `drain`, `source`).
- `get_component_anchors(component_id)` — inspect exact `[x, y]` coordinates of every anchor on a placed component.
- `connect_components(from_component, to_component, from_anchor, to_anchor, connection_type, route, waypoints, dashed)` — wire any two anchors cleanly using `straight`, `hv`, `vh`, `manhattan`, or explicit `waypoints` (supports `wire`, `dot`, `dot_end`, `dot_both`).
- `draw_wire(points, dot_start, dot_end, dashed)` — draw arbitrary polyline buses/rails.
- `add_label(text, position | component_id+anchor, loc)` — place net/node annotations.
- `save_circuit(filename, format, dpi)` — export SVG, PNG, or PDF.

## Workflow

1. **Build the circuit directly through `schemdraw` MCP tools:**
   - Use `create_circuit` first (use `fontsize: 8`–`9` for dense circuits).
   - For multi-pin elements (op-amps, BJTs, MOSFETs, logic gates), use `flip: true` if needed (e.g. `opamp` so `+` is on top) and wire by explicit `from_anchor` / `to_anchor`.
   - Use `at_component` + `at_anchor` or explicit `position` coordinates so branches never overlap.
   - Use `route: "hv"`, `"vh"`, `"manhattan"`, or `waypoints` for clean orthogonal wires and feedback loops.
   - For large schematics (20–100+ elements), group stages neatly left-to-right or in horizontal rows with shared power/ground rails (`draw_wire`).

2. **Save into the conversation artifact directory:**
   - Save both `<artifact_dir>/<slug>.svg` and `<artifact_dir>/<slug>.png` via `save_circuit`.

3. **Visually verify the PNG:**
   - Open `<artifact_dir>/<slug>.png` with `read_file`.
   - Verify **every** pin is connected (no floating op-amp inputs — attach `GND` explicitly where needed), **no wire crosses a component body** (e.g., feedback `Rf` must branch from the node *before* `Rg`), and **labels never overlap wires or junction dots**.
   - Fix and re-save if anything looks wrong before showing it to the user.

4. **Embed inline in the main chat response:**
   - Read the generated `.svg` (or embed its clean vector paths inside a self-contained HTML artifact `<artifact_dir>/<slug>.html` with `UserFacing: true`, `RequestFeedback: false`, white schematic surface `bg-white` for crisp contrast in both light and dark themes).
   - Embed it directly in the reply on its own line:

     ```html
     <agent-embed src="file:///<artifact_dir>/<slug>.html"></agent-embed>
     ```

   - Include clickable `file://` links to the `.svg` and `.png` files below the embed.
