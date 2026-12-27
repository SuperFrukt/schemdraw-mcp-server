"""
Extra standard IEC / GOST elements for schemdraw-mcp-server.

Provides clean monochrome symbols missing from upstream schemdraw or hardcoded
to IEEE style:
  - WheatstoneIEC: Wheatstone bridge using rectangular IEC/GOST resistors
  - CapacitorPolar: GOST 2.728-74 polarized electrolytic capacitor (with '+')
  - Varistor: IEC/GOST voltage-dependent resistor (MOV)
  - Buzzer: 2-terminal piezo buzzer / acoustic sounder
  - OptoTriac: 4-pin opto-triac isolator (e.g. MOC3021 / MOC3063)
  - HallSensor: 3-pin Hall-effect magnetic sensor block
  - GostAnd, GostNand, GostOr, GostNor, GostXor, GostXnor, GostNot:
    GOST 2.743-91 rectangular logic gates (&, 1, =1) with vector '&' glyph
    so both PNG and SVG export cleanly without XML escaping issues.
"""

from __future__ import annotations

import math
from typing import Optional, Sequence

import schemdraw.elements as elm
import schemdraw.segments as seg
from schemdraw.elements.elements import LabelHint


class WheatstoneIEC(elm.ElementCompound):
    """Wheatstone resistor bridge using IEC/GOST rectangular resistors.

    Anchors: N, S, E, W, vo1 (if vout=True), vo2 (if vout=True).
    """

    def __init__(
        self,
        vout: bool = False,
        labels: Optional[Sequence[str]] = None,
        **kwargs,
    ):
        self.vout = vout
        self.labels = labels
        super().__init__(**kwargs)

    def setup(self) -> None:
        A = elm.ResistorIEC().theta(45)
        B = elm.ResistorIEC().theta(-45)
        C = elm.ResistorIEC().theta(-135)
        D = elm.ResistorIEC().theta(135)

        locs = ["top", "top", "bottom", "bottom"]
        if self.labels:
            for lbl, r, loc in zip(self.labels, [A, B, C, D], locs):
                r.label(lbl, loc)

        self.add(A)
        self.add(B)
        self.add(C)
        self.add(D)
        if self.vout:
            self.add(elm.Line().right().at(A.start).length(1))
            vo1 = self.add(elm.Dot(open=True))
            self.add(elm.Line().left().at(C.start).length(1))
            vo2 = self.add(elm.Dot(open=True))
            self.anchors["vo1"] = vo1.center
            self.anchors["vo2"] = vo2.center
            self._labelhints["vo1"] = LabelHint((0, 0.1), halign="center", valign="bottom")
            self._labelhints["vo2"] = LabelHint((0, 0.1), halign="center", valign="bottom")

        self.anchors["W"] = A.start
        self.anchors["N"] = B.start
        self.anchors["E"] = C.start
        self.anchors["S"] = D.start
        self.params["theta"] = 0


class CapacitorPolar(elm.Element2Term):
    """GOST/IEC polarized electrolytic capacitor (anode bar + hollow cathode + '+')."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        plate_h = 0.28
        gap = 0.08
        box_w = 0.16
        x_cat = gap
        # Use NaN break in segments[0] so Element2Term auto-leads attach cleanly to outer edges only
        self.segments.append(
            seg.Segment([(0, 0), (0, -plate_h), (0, plate_h), (math.nan, math.nan), (x_cat + box_w, 0)])
        )
        # Right (cathode) hollow rectangle plate
        self.segments.append(
            seg.SegmentPoly(
                [(x_cat, -plate_h), (x_cat + box_w, -plate_h), (x_cat + box_w, plate_h), (x_cat, plate_h)],
                closed=True,
                fill="white",
            )
        )
        # '+' polarity mark clearly separated on the anode side
        px, py = -0.22, 0.22
        ps = 0.075
        self.segments.append(seg.Segment([(px - ps, py), (px + ps, py)], lw=1.0))
        self.segments.append(seg.Segment([(px, py - ps), (px, py + ps)], lw=1.0))
        self.params["lblloc"] = "top"
        self.params["lblofst"] = 0.14


class Varistor(elm.Element2Term):
    """IEC/GOST voltage-dependent resistor (MOV / VDR)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        res_h = 0.22
        res_w = 1.0
        # Use NaN break in segments[0] so leads stop cleanly at the left and right edges of the body
        self.segments.append(seg.Segment([(0, 0), (math.nan, math.nan), (res_w, 0)]))
        self.segments.append(
            seg.SegmentPoly(
                [(0, -res_h), (res_w, -res_h), (res_w, res_h), (0, res_h)],
                closed=True,
                fill="white",
            )
        )
        # Hockey-stick diagonal line characteristic of varistor (GOST 2.728-74)
        self.segments.append(
            seg.Segment([(0.05, -0.34), (0.32, -0.34), (0.72, 0.34)])
        )
        self.params["lblloc"] = "top"
        self.params["lblofst"] = 0.12


class Buzzer(elm.Element2Term):
    """2-terminal piezo buzzer / acoustic sounder symbol."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        r = 0.30
        # Use NaN break in segments[0] so Element2Term leads attach cleanly outside the dome
        self.segments.append(
            seg.Segment([(0, 0), (0.0, r), (0.0, -r), (math.nan, math.nan), (r, 0.0)])
        )
        # Semicircle dome + subtle inner acoustic bar
        self.segments.append(
            seg.SegmentArc((0.0, 0.0), width=2 * r, height=2 * r, theta1=-90, theta2=90)
        )
        self.segments.append(seg.Segment([(0.12, -0.15), (0.12, 0.15)], lw=0.9))
        self.params["lblloc"] = "top"
        self.params["lblofst"] = 0.14


class OptoTriac(elm.Element):
    """4-pin opto-triac isolator (LED input + photo-triac output).

    Anchors: anode, cathode, mt1, mt2, center.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        w, h = 2.0, 1.5
        lead = 0.5
        self.segments.append(
            seg.SegmentPoly([(0, 0), (w, 0), (w, h), (0, h)], closed=True, fill="white")
        )
        # Left side: LED
        y_top, y_bot = h * 0.72, h * 0.28
        lx = 0.48
        self.segments.append(seg.Segment([(-lead, y_top), (lx, y_top), (lx, h * 0.60)]))
        self.segments.append(seg.Segment([(-lead, y_bot), (lx, y_bot), (lx, h * 0.40)]))
        # Diode triangle pointing down
        self.segments.append(
            seg.SegmentPoly(
                [(lx - 0.18, h * 0.60), (lx + 0.18, h * 0.60), (lx, h * 0.40)],
                closed=True,
                fill="white",
            )
        )
        self.segments.append(seg.Segment([(lx - 0.18, h * 0.40), (lx + 0.18, h * 0.40)]))
        # Two optical coupling arrows pointing right
        for dy in (0.10, -0.10):
            ym = h / 2.0 + dy
            self.segments.append(seg.Segment([(0.76, ym), (1.16, ym)], arrow="->", lw=0.9))
        # Right side: bidirectional triac (two anti-parallel diode triangles)
        rx = 1.48
        self.segments.append(seg.Segment([(w + lead, y_top), (rx, y_top), (rx, h * 0.63)]))
        self.segments.append(seg.Segment([(w + lead, y_bot), (rx, y_bot), (rx, h * 0.37)]))
        # Common top/bottom bars
        self.segments.append(seg.Segment([(rx - 0.22, h * 0.63), (rx + 0.22, h * 0.63)]))
        self.segments.append(seg.Segment([(rx - 0.22, h * 0.37), (rx + 0.22, h * 0.37)]))
        # Left triangle pointing down
        self.segments.append(
            seg.SegmentPoly(
                [(rx - 0.20, h * 0.63), (rx - 0.02, h * 0.63), (rx - 0.11, h * 0.37)],
                closed=True,
                fill="white",
            )
        )
        # Right triangle pointing up
        self.segments.append(
            seg.SegmentPoly(
                [(rx + 0.02, h * 0.37), (rx + 0.20, h * 0.37), (rx + 0.11, h * 0.63)],
                closed=True,
                fill="white",
            )
        )

        self.anchors["anode"] = (-lead, y_top)
        self.anchors["cathode"] = (-lead, y_bot)
        self.anchors["mt1"] = (w + lead, y_top)
        self.anchors["mt2"] = (w + lead, y_bot)
        self.anchors["center"] = (w / 2.0, h / 2.0)
        self.params["lblloc"] = "top"
        self.params["drop"] = (w + lead, y_bot)


class HallSensor(elm.Element):
    """3-pin Hall-effect magnetic sensor block.

    Anchors: vcc, gnd, out, center.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        s = 1.4
        lead = 0.5
        self.segments.append(
            seg.SegmentPoly([(0, 0), (s, 0), (s, s), (0, s)], closed=True, fill="white")
        )
        # Inner Hall diamond emblem with crossed X (IEC 60617 style)
        cx, cy = s / 2.0, s / 2.0
        dr = 0.34
        self.segments.append(
            seg.SegmentPoly(
                [(cx, cy + dr), (cx + dr, cy), (cx, cy - dr), (cx - dr, cy)],
                closed=True,
                fill="white",
                lw=1.0,
            )
        )
        self.segments.append(seg.Segment([(cx - dr * 0.5, cy - dr * 0.5), (cx + dr * 0.5, cy + dr * 0.5)], lw=0.85))
        self.segments.append(seg.Segment([(cx - dr * 0.5, cy + dr * 0.5), (cx + dr * 0.5, cy - dr * 0.5)], lw=0.85))
        # Leads: VCC (top), GND (bottom), OUT (right)
        self.segments.append(seg.Segment([(cx, s), (cx, s + lead)]))
        self.segments.append(seg.Segment([(cx, 0), (cx, -lead)]))
        self.segments.append(seg.Segment([(s, cy), (s + lead, cy)]))
        self.segments.append(seg.SegmentText((cx - 0.50, cy), "B", fontsize=7.5, align=("center", "center")))

        self.anchors["vcc"] = (cx, s + lead)
        self.anchors["gnd"] = (cx, -lead)
        self.anchors["out"] = (s + lead, cy)
        self.anchors["center"] = (cx, cy)
        self.params["lblloc"] = "left"
        self.params["drop"] = (s + lead, cy)


def _draw_vector_ampersand(segments: list, cx: float, cy: float, h: float = 0.42) -> None:
    """Draw a crisp vector '&' glyph without passing raw '&' to schemdraw's XML text parser."""
    s = h / 2.0
    # Upper loop + diagonal crossing down-right + lower bowl + tail
    pts = [
        (cx + s * 0.62, cy - s * 0.85),
        (cx - s * 0.42, cy + s * 0.35),
        (cx - s * 0.38, cy + s * 0.78),
        (cx - s * 0.05, cy + s * 0.96),
        (cx + s * 0.30, cy + s * 0.78),
        (cx + s * 0.25, cy + s * 0.35),
        (cx - s * 0.55, cy - s * 0.25),
        (cx - s * 0.58, cy - s * 0.72),
        (cx - s * 0.15, cy - s * 0.96),
        (cx + s * 0.35, cy - s * 0.68),
        (cx + s * 0.60, cy - s * 0.10),
    ]
    segments.append(seg.Segment(pts, lw=1.25))


class GostGate(elm.Element):
    """GOST 2.743-91 rectangular logic gate base class."""

    _symbol: str = "1"
    _inverted: bool = False
    _default_inputs: int = 2
    _use_vector_amp: bool = False

    def __init__(self, inputs: Optional[int] = None, **kwargs):
        super().__init__(**kwargs)
        n_in = int(inputs if inputs is not None else self._default_inputs)
        n_in = max(1, n_in)
        w = 1.2
        h = max(1.3, 0.55 * n_in + 0.35)
        lead = 0.45
        bubble_r = 0.11

        self.segments.append(
            seg.SegmentPoly([(0, 0), (w, 0), (w, h), (0, h)], closed=True, fill="white")
        )
        # Function symbol inside top-center region (GOST 2.743-91)
        sym_x, sym_y = w / 2.0, h - 0.42 if h > 1.5 else h / 2.0
        if self._use_vector_amp:
            _draw_vector_ampersand(self.segments, sym_x, sym_y, h=0.40)
        else:
            self.segments.append(
                seg.SegmentText(
                    (sym_x, sym_y),
                    self._symbol,
                    fontsize=10.5,
                    align=("center", "center"),
                )
            )

        # Input leads (in1 at top, inN at bottom)
        for i in range(n_in):
            if n_in == 1:
                iy = h / 2.0
            else:
                iy = h - 0.35 - i * ((h - 0.70) / (n_in - 1))
            self.segments.append(seg.Segment([(-lead, iy), (0, iy)]))
            self.anchors[f"in{i + 1}"] = (-lead, iy)

        # Output lead (with optional inversion circle)
        oy = h / 2.0
        if self._inverted:
            self.segments.append(
                seg.SegmentCircle((w + bubble_r, oy), bubble_r, fill="white")
            )
            self.segments.append(seg.Segment([(w + 2 * bubble_r, oy), (w + lead + bubble_r, oy)]))
            out_pt = (w + lead + bubble_r, oy)
        else:
            self.segments.append(seg.Segment([(w, oy), (w + lead, oy)]))
            out_pt = (w + lead, oy)

        self.anchors["out"] = out_pt
        self.anchors["center"] = (w / 2.0, h / 2.0)
        self.params["lblloc"] = "top"
        self.params["drop"] = out_pt


class GostAnd(GostGate):
    """GOST 2.743-91 rectangular AND gate ('&')."""
    _use_vector_amp = True
    _inverted = False
    _default_inputs = 2


class GostNand(GostGate):
    """GOST 2.743-91 rectangular NAND gate ('&' with output bubble)."""
    _use_vector_amp = True
    _inverted = True
    _default_inputs = 2


class GostOr(GostGate):
    """GOST 2.743-91 rectangular OR gate ('1')."""
    _symbol = "1"
    _inverted = False
    _default_inputs = 2


class GostNor(GostGate):
    """GOST 2.743-91 rectangular NOR gate ('1' with output bubble)."""
    _symbol = "1"
    _inverted = True
    _default_inputs = 2


class GostXor(GostGate):
    """GOST 2.743-91 rectangular XOR gate ('=1')."""
    _symbol = "=1"
    _inverted = False
    _default_inputs = 2


class GostXnor(GostGate):
    """GOST 2.743-91 rectangular XNOR gate ('=1' with output bubble)."""
    _symbol = "=1"
    _inverted = True
    _default_inputs = 2


class GostNot(GostGate):
    """GOST 2.743-91 rectangular inverter / NOT gate ('1' with output bubble)."""
    _symbol = "1"
    _inverted = True
    _default_inputs = 1


EXTRA_ELEMENTS = {
    "CapacitorPolar": CapacitorPolar,
    "Varistor": Varistor,
    "Buzzer": Buzzer,
    "OptoTriac": OptoTriac,
    "HallSensor": HallSensor,
    "GostAnd": GostAnd,
    "GostNand": GostNand,
    "GostOr": GostOr,
    "GostNor": GostNor,
    "GostXor": GostXor,
    "GostXnor": GostXnor,
    "GostNot": GostNot,
}
