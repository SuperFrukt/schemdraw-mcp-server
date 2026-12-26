"""
Schemdraw MCP Server

Electronic circuit diagram drawing server using the Model Context Protocol (MCP).
Provides tools for creating, editing, and exporting circuit diagrams using schemdraw.
"""

import json
import asyncio
import argparse
from typing import Any, Sequence
from pathlib import Path
import tempfile
import base64
from io import BytesIO

import schemdraw
import schemdraw.elements as elm
import schemdraw.logic as logic
import schemdraw.dsp as dsp
from schemdraw import Drawing
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
    LoggingLevel
)

# Global state: current drawing and placed component registry
current_drawing = None
components = {}  # Component ID -> Element map
_component_map_cache = None  # Cached schemdraw component class map


def reset_drawing():
    """Reset the active circuit drawing."""
    global current_drawing, components
    current_drawing = Drawing(show=False)
    current_drawing.config(fontsize=8)
    components = {}


def _build_component_map():
    """Dynamically build a lowercase component name -> class map from schemdraw."""
    modules_to_inspect = [
        (elm, "elm"),
        (logic, "logic"),
        (dsp, "dsp"),
    ]
    component_map = {}
    for module, name in modules_to_inspect:
        element_list = [e_name for e_name in dir(module) if e_name[0].isupper()]
        for element_name in element_list:
            element_class = getattr(module, element_name)
            if isinstance(element_class, type):
                key = element_name.lower()
                component_map[key] = element_class
    return component_map


def get_component_class(component_type: str):
    """Return the schemdraw element class matching component_type (with common aliases)."""
    global _component_map_cache
    if _component_map_cache is None:
        _component_map_cache = _build_component_map()
    
    key = component_type.lower()
    aliases = {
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
        "gnd": "ground",
    }
    key = aliases.get(key, key)
    return _component_map_cache.get(key)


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
            name="create_circuit",
            description="Create a new empty circuit diagram",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Optional circuit title"
                    },
                    "fontsize": {
                        "type": "number",
                        "description": "Optional base font size (default: 9)"
                    },
                    "size": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Optional circuit size [width, height]"
                    }
                }
            }
        ),
        Tool(
            name="add_component",
            description="Add an electronic component to the circuit diagram",
            inputSchema={
                "type": "object",
                "properties": {
                    "component_type": {
                        "type": "string",
                        "description": "Component type from schemdraw (e.g. resistor, capacitor, inductor, opamp, bjt_npn, mosfet_n, diode, led, sourcev, ground, vdd, dot, line)"
                    },
                    "component_id": {
                        "type": "string",
                        "description": "Unique identifier for the component"
                    },
                    "label": {
                        "type": "string",
                        "description": "Component label (optional, no length limit)"
                    },
                    "value": {
                        "type": "string",
                        "description": "Component value (optional, shown alongside label)"
                    },
                    "label_loc": {
                        "type": "string",
                        "description": "Label placement: top, bottom, left, right, center (optional)"
                    },
                    "position": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "Absolute position [x, y] (optional)"
                    },
                    "at_component": {
                        "type": "string",
                        "description": "Place relative to an existing component ID (optional)"
                    },
                    "at_anchor": {
                        "type": "string",
                        "description": "Anchor on at_component to attach to (e.g. end, out, collector, emitter, in1, in2)"
                    },
                    "anchor": {
                        "type": "string",
                        "description": "Anchor on THIS component to align to position/at_component (e.g. in2, base, start)"
                    },
                    "direction": {
                        "type": "string",
                        "enum": ["right", "left", "up", "down"],
                        "description": "Component orientation (default: right)"
                    },
                    "flip": {
                        "type": "boolean",
                        "description": "Flip component (e.g. opamp so '+' is on top)"
                    },
                    "reverse": {
                        "type": "boolean",
                        "description": "Reverse component polarity/orientation"
                    },
                    "length": {
                        "type": "number",
                        "description": "Optional explicit length (e.g. for lines/resistors)"
                    }
                },
                "required": ["component_type", "component_id"]
            }
        ),
        Tool(
            name="connect_components",
            description="Connect two components by anchor names with straight, orthogonal, or waypoint routing",
            inputSchema={
                "type": "object",
                "properties": {
                    "from_component": {
                        "type": "string",
                        "description": "Source component ID"
                    },
                    "to_component": {
                        "type": "string",
                        "description": "Target component ID"
                    },
                    "from_anchor": {
                        "type": "string",
                        "description": "Anchor on source component (e.g. end, out, collector, in1, in2, center). Auto-selected if omitted."
                    },
                    "to_anchor": {
                        "type": "string",
                        "description": "Anchor on target component (e.g. start, in1, in2, base, gate, center). Auto-selected if omitted."
                    },
                    "connection_type": {
                        "type": "string",
                        "enum": ["wire", "dot", "dot_end", "dot_both"],
                        "description": "Connection style (default: wire)"
                    },
                    "route": {
                        "type": "string",
                        "enum": ["straight", "hv", "vh", "manhattan"],
                        "description": "Wire routing mode: straight, hv (horiz-then-vert), vh (vert-then-horiz), manhattan (default: straight)"
                    },
                    "waypoints": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "number"}
                        },
                        "description": "Optional intermediate [x, y] points for clean routing around components"
                    },
                    "dashed": {
                        "type": "boolean",
                        "description": "Draw dashed wire (optional)"
                    }
                },
                "required": ["from_component", "to_component"]
            }
        ),
        Tool(
            name="get_component_anchors",
            description="Get exact [x, y] coordinates of all anchors on a placed component",
            inputSchema={
                "type": "object",
                "properties": {
                    "component_id": {
                        "type": "string",
                        "description": "Component ID to inspect"
                    }
                },
                "required": ["component_id"]
            }
        ),
        Tool(
            name="draw_wire",
            description="Draw a polyline wire through explicit [x, y] points",
            inputSchema={
                "type": "object",
                "properties": {
                    "points": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "number"}
                        },
                        "description": "List of [x, y] points"
                    },
                    "dot_start": {"type": "boolean"},
                    "dot_end": {"type": "boolean"},
                    "dashed": {"type": "boolean"}
                },
                "required": ["points"]
            }
        ),
        Tool(
            name="add_label",
            description="Place a text/net label at explicit coordinates or at a component anchor",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "position": {
                        "type": "array",
                        "items": {"type": "number"}
                    },
                    "component_id": {"type": "string"},
                    "anchor": {"type": "string"},
                    "loc": {"type": "string", "description": "top, bottom, left, right, center"}
                },
                "required": ["text"]
            }
        ),
        Tool(
            name="save_circuit",
            description="Save the circuit diagram to an image file",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "Output file path"
                    },
                    "format": {
                        "type": "string",
                        "enum": ["png", "svg", "pdf"],
                        "description": "Output format (default: svg)"
                    },
                    "dpi": {
                        "type": "number",
                        "description": "DPI setting for PNG/PDF output (default: 150)"
                    }
                },
                "required": ["filename"]
            }
        ),
        Tool(
            name="get_circuit_info",
            description="Get summary information about the current circuit diagram",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="list_available_components",
            description="List all available component types from schemdraw",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="add_spacer",
            description="Add invisible spacing between components to avoid label overlap",
            inputSchema={
                "type": "object",
                "properties": {
                    "length": {
                        "type": "number",
                        "description": "Spacer length (default: 1.0)"
                    },
                    "direction": {
                        "type": "string",
                        "enum": ["right", "left", "up", "down"],
                        "description": "Spacer direction (default: right)"
                    }
                }
            }
        ),
        Tool(
            name="optimize_layout",
            description="Optimize font sizing to reduce label overlap",
            inputSchema={
                "type": "object",
                "properties": {}
            }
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
                                "value": {"type": "string"}
                            },
                            "required": ["type", "id"]
                        },
                        "description": "List of components to place in the loop"
                    },
                    "size": {
                        "type": "number",
                        "description": "Side length of the rectangular loop (default: 3)"
                    }
                },
                "required": ["components"]
            }
        )
    ]


@server.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any] | None) -> list[TextContent | ImageContent | EmbeddedResource]:
    """Handle incoming MCP tool calls."""
    global current_drawing, components
    
    if arguments is None:
        arguments = {}
    
    try:
        if name == "create_circuit":
            current_drawing = Drawing(show=False)
            fontsize = arguments.get("fontsize", 9)
            current_drawing.config(fontsize=fontsize)
            components = {}
            title = arguments.get("title", "")
            if title:
                current_drawing.title = title
            return [TextContent(type="text", text=f"Created new circuit{f': {title}' if title else ''} (fontsize={fontsize})")]
        
        elif name == "add_component":
            if current_drawing is None:
                current_drawing = Drawing(show=False)
                current_drawing.config(fontsize=9)
            
            component_type = arguments["component_type"]
            component_id = arguments["component_id"]
            
            ComponentClass = get_component_class(component_type)
            if ComponentClass is None:
                return [TextContent(type="text", text=f"Unknown component type: {component_type}")]
            
            # Instantiate element cleanly using builder methods for max schemdraw compatibility
            elem = ComponentClass()
            
            direction = arguments.get("direction", "right")
            direction_map = {"right": "right", "left": "left", "up": "up", "down": "down"}
            dir_fn = getattr(elem, direction_map.get(direction, "right"), None)
            if callable(dir_fn):
                length = arguments.get("length")
                if length is not None:
                    elem = dir_fn(length)
                else:
                    elem = dir_fn()
            elif arguments.get("length") is not None and hasattr(elem, "length"):
                elem = elem.length(arguments["length"])
            
            if arguments.get("flip") and hasattr(elem, "flip"):
                elem = elem.flip()
            if arguments.get("reverse") and hasattr(elem, "reverse"):
                elem = elem.reverse()
            
            # Anchor on THIS element
            self_anchor = arguments.get("anchor")
            if self_anchor and hasattr(elem, "anchor"):
                elem = elem.anchor(self_anchor)
            
            # Position resolution: at_component+at_anchor > explicit position > chain from previous
            at_comp_id = arguments.get("at_component")
            at_anchor = arguments.get("at_anchor")
            position = arguments.get("position")
            if at_comp_id and at_comp_id in components:
                ref_comp = components[at_comp_id]
                if at_anchor and at_anchor in ref_comp.anchors:
                    pt = ref_comp.absanchors[at_anchor]
                elif hasattr(ref_comp, "end"):
                    pt = ref_comp.end
                elif hasattr(ref_comp, "center"):
                    pt = ref_comp.center
                else:
                    pt = (0, 0)
                elem = elem.at(pt)
            elif position and len(position) >= 2:
                elem = elem.at((position[0], position[1]))
            elif len(components) == 0:
                elem = elem.at((0, 0))
            else:
                last_component = list(components.values())[-1]
                if "end" in getattr(last_component, "absanchors", {}):
                    elem = elem.at(last_component.absanchors["end"])
                elif hasattr(last_component, "end"):
                    elem = elem.at(last_component.end)
            
            # Labels (no truncation!) with screen-space label_loc mapping
            label = arguments.get("label")
            value = arguments.get("value")
            label_loc = arguments.get("label_loc")
            if label_loc:
                # Map screen-space directions to schemdraw's element-rotated loc
                loc_map = {
                    "right": {"top": "top", "bottom": "bottom", "left": "left", "right": "right", "center": "center"},
                    "left": {"top": "bottom", "bottom": "top", "left": "right", "right": "left", "center": "center"},
                    "up": {"left": "top", "right": "bottom", "top": "right", "bottom": "left", "center": "center"},
                    "down": {"left": "top", "right": "bottom", "top": "left", "bottom": "right", "center": "center"},
                }
                mapped_loc = loc_map.get(direction, {}).get(label_loc, label_loc)
                lbl_kwargs = {"loc": mapped_loc}
            else:
                lbl_kwargs = {}
            if label and value:
                elem = elem.label(f"{label}\n{value}", **lbl_kwargs)
            elif label:
                elem = elem.label(label, **lbl_kwargs)
            elif value:
                elem = elem.label(value, **lbl_kwargs)
            
            component = current_drawing.add(elem)
            components[component_id] = component
            anchor_names = sorted(list(getattr(component, "absanchors", {}).keys()))[:12]
            return [TextContent(type="text", text=f"Added '{component_id}' ({component_type}); anchors={anchor_names}")]
        
        elif name == "connect_components":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            
            from_id = arguments["from_component"]
            to_id = arguments["to_component"]
            connection_type = arguments.get("connection_type", "wire")
            route = arguments.get("route", "straight")
            waypoints = arguments.get("waypoints") or []
            dashed = bool(arguments.get("dashed", False))
            
            if from_id not in components:
                return [TextContent(type="text", text=f"Component '{from_id}' not found")]
            if to_id not in components:
                return [TextContent(type="text", text=f"Component '{to_id}' not found")]
            
            from_comp = components[from_id]
            to_comp = components[to_id]
            from_anchors = getattr(from_comp, "absanchors", {})
            to_anchors = getattr(to_comp, "absanchors", {})
            
            def resolve_pt(comp, anchors_dict, req, fallbacks):
                if req:
                    if req in anchors_dict:
                        return tuple(anchors_dict[req]), req
                    raise KeyError(f"Anchor '{req}' not found. Available: {sorted(anchors_dict.keys())}")
                for fb in fallbacks:
                    if fb in anchors_dict:
                        return tuple(anchors_dict[fb]), fb
                if anchors_dict:
                    first = next(iter(anchors_dict))
                    return tuple(anchors_dict[first]), first
                raise KeyError("Component has no anchors")
            
            p_from, used_from = resolve_pt(from_comp, from_anchors, arguments.get("from_anchor"), ["end", "out", "collector", "drain", "center", "start"])
            p_to, used_to = resolve_pt(to_comp, to_anchors, arguments.get("to_anchor"), ["start", "in2", "in1", "base", "gate", "center", "end"])
            
            pts = [p_from]
            if waypoints:
                for wp in waypoints:
                    pts.append((float(wp[0]), float(wp[1])))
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
            for i in range(len(pts) - 1):
                if abs(pts[i][0] - pts[i + 1][0]) > 1e-6 or abs(pts[i][1] - pts[i + 1][1]) > 1e-6:
                    line = elm.Line(ls=ls).at(pts[i]).to(pts[i + 1])
                    current_drawing.add(line)
            
            if connection_type in ("dot", "dot_both"):
                current_drawing.add(elm.Dot().at(p_from))
            if connection_type in ("dot_end", "dot_both"):
                current_drawing.add(elm.Dot().at(p_to))
            
            return [TextContent(type="text", text=f"Connected '{from_id}.{used_from}' -> '{to_id}.{used_to}' ({len(pts) - 1} segments)")]
        
        elif name == "get_component_anchors":
            comp_id = arguments["component_id"]
            if comp_id not in components:
                return [TextContent(type="text", text=f"Component '{comp_id}' not found")]
            anchors = getattr(components[comp_id], "absanchors", {})
            formatted = {k: [round(float(v[0]), 3), round(float(v[1]), 3)] for k, v in anchors.items()}
            return [TextContent(type="text", text=json.dumps(formatted, ensure_ascii=False))]
        
        elif name == "draw_wire":
            if current_drawing is None:
                current_drawing = Drawing(show=False)
            raw_pts = arguments["points"]
            if len(raw_pts) < 2:
                return [TextContent(type="text", text="Need at least 2 points")]
            ls = "--" if arguments.get("dashed") else "-"
            pts = [(float(p[0]), float(p[1])) for p in raw_pts]
            for i in range(len(pts) - 1):
                current_drawing.add(elm.Line(ls=ls).at(pts[i]).to(pts[i + 1]))
            if arguments.get("dot_start"):
                current_drawing.add(elm.Dot().at(pts[0]))
            if arguments.get("dot_end"):
                current_drawing.add(elm.Dot().at(pts[-1]))
            return [TextContent(type="text", text=f"Drew wire with {len(pts) - 1} segments")]
        
        elif name == "add_label":
            if current_drawing is None:
                current_drawing = Drawing(show=False)
            text = arguments["text"]
            loc = arguments.get("loc", "top")
            pos = arguments.get("position")
            comp_id = arguments.get("component_id")
            anc = arguments.get("anchor")
            if comp_id and comp_id in components:
                anchors = getattr(components[comp_id], "absanchors", {})
                if anc and anc in anchors:
                    pt = tuple(anchors[anc])
                else:
                    pt = tuple(next(iter(anchors.values())))
            elif pos and len(pos) >= 2:
                pt = (float(pos[0]), float(pos[1]))
            else:
                pt = (0, 0)
            current_drawing.add(elm.Label().at(pt).label(text, loc=loc))
            return [TextContent(type="text", text=f"Added label '{text}' at {pt}")]
        
        elif name == "save_circuit":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            
            filename = arguments["filename"]
            format_type = arguments.get("format", "svg")
            dpi = arguments.get("dpi", 150)
            
            # Ensure output filename has the requested extension
            if not filename.endswith(f".{format_type}"):
                filename = f"{filename}.{format_type}"
            
            filepath = Path(filename).resolve()
            
            try:
                if len(components) == 0:
                    current_drawing.add(elm.Dot().at((0, 0)))
                
                save_args = {
                    "transparent": False,
                    "dpi": dpi
                }
                
                # Apply DPI only for raster/PDF output; SVG is vector
                if format_type in ["png", "pdf"]:
                    save_args["dpi"] = dpi
                elif format_type == "svg":
                    save_args.pop("dpi", None)
                
                current_drawing.save(str(filepath), **save_args)
                return [TextContent(type="text", text=f"Saved circuit to '{filepath}'")]
            except Exception as e:
                return [TextContent(type="text", text=f"Save error: {str(e)}")]
        
        elif name == "get_circuit_info":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            
            info = {
                "components_count": len(components),
                "component_ids": list(components.keys()),
                "drawing_title": getattr(current_drawing, "title", "unset")
            }
            
            info_text = f"""Current circuit info:
- Components count: {info['components_count']}
- Component IDs: {', '.join(info['component_ids']) if info['component_ids'] else 'none'}
- Title: {info['drawing_title']}"""
            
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
                
                for element_name in element_list:
                    element_class = getattr(module, element_name)
                    if isinstance(element_class, type):
                        components_list.append(f"  - {mod_name}.{element_name}")
                
                valid_elements = [e for e in element_list if isinstance(getattr(module, e), type)]
                total_elements += len(valid_elements)
            
            components_list.append("\n--- Total ---")
            components_list.append(f"Total elements across all modules: {total_elements}")
            
            return [TextContent(type="text", text="\n".join(components_list))]
        
        elif name == "add_spacer":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            
            length = arguments.get("length", 1.0)
            direction = arguments.get("direction", "right")
            direction_map = {
                "right": "right",
                "left": "left",
                "up": "up",
                "down": "down"
            }
            spacer_direction = direction_map.get(direction, "right")
            current_drawing.add(elm.Line(length=length, d=spacer_direction, color='white', lw=0))
            
            return [TextContent(type="text", text=f"Added spacer (length={length}, direction={direction})")]
        
        elif name == "optimize_layout":
            if current_drawing is None:
                return [TextContent(type="text", text="No circuit created")]
            
            current_drawing.config(fontsize=8)
            return [TextContent(type="text", text="Optimized circuit layout (adjusted font size to 8)")]
        
        elif name == "create_loop_circuit":
            current_drawing = Drawing(show=False)
            current_drawing.config(fontsize=8)
            components = {}
            
            component_list = arguments["components"]
            circuit_size = arguments.get("size", 3)
            
            if len(component_list) < 2:
                return [TextContent(type="text", text="A loop circuit requires at least 2 components")]
            
            positions = [
                (0, 0, "right"),                        # Top edge (left -> right)
                (circuit_size, 0, "down"),              # Right edge (top -> bottom)
                (circuit_size, -circuit_size, "left"),  # Bottom edge (right -> left)
                (0, -circuit_size, "up")                # Left edge (bottom -> top)
            ]
            
            for i, comp_info in enumerate(component_list):
                if i >= len(positions):
                    break
                comp_type = comp_info["type"]
                comp_id = comp_info["id"]
                ComponentClass = get_component_class(comp_type)
                if ComponentClass is None:
                    continue
                x, y, direction = positions[i]
                component_args = {"at": (x, y), "d": direction}
                if comp_info.get("label"):
                    component_args["label"] = comp_info["label"]
                if comp_info.get("value"):
                    component_args["value"] = comp_info["value"]
                component = current_drawing.add(ComponentClass(**component_args))
                components[comp_id] = component
            
            comp_ids = [comp["id"] for comp in component_list]
            for i in range(len(comp_ids)):
                if comp_ids[i] in components and comp_ids[(i + 1) % len(comp_ids)] in components:
                    from_comp = components[comp_ids[i]]
                    to_comp = components[comp_ids[(i + 1) % len(comp_ids)]]
                    try:
                        current_drawing.add(elm.Line().at(from_comp.end).to(to_comp.start))
                    except Exception:
                        pass
            
            return [TextContent(type="text", text=f"Created rectangular loop circuit ({len(component_list)} components)")]
        
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    
    except Exception as e:
        return [TextContent(type="text", text=f"Error: {str(e)}")]


async def main():
    """Main entry point."""
    
    # Initialize an empty circuit drawing at startup
    reset_drawing()
    
    # Run the MCP server over stdio
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="schemdraw-mcp-server",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={}
                )
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
