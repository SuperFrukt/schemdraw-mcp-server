"""
Extended schematic symbol renderers (monochrome GOST/IEC UGO) for libraries/arduino_kit.json.

Each renderer receives a `SymbolContext` (`ctx`) in local IC box coordinates [0, ctx.w] x [0, ctx.h]
and draws strictly within `ctx.safe_rect()` so decorative elements never collide with active pins
(even when `hide_unused_pins` reduces or re-slots pins).
"""

from __future__ import annotations

import math
from typing import Any


def _lbl(ctx: Any, fallback: str = "") -> str:
    txt = ctx.label if ctx.label is not None else ctx.spec.get("label", fallback)
    return str(txt or fallback).replace("&", "and")


def _draw_meander_antenna(
    ctx: Any,
    x1: float,
    y1: float,
    width: float,
    height: float,
    teeth: int = 4,
    lw: float = 1.0,
) -> None:
    """Draw a clean PCB meander trace antenna inside [x1, x1+width] x [y1, y1+height]."""
    step = width / float(teeth * 2)
    pts: list[tuple[float, float]] = [(x1, y1)]
    for i in range(teeth):
        xa = x1 + (2 * i) * step
        xb = xa + step
        xc = xb + step
        pts.extend([(xa, y1 + height), (xb, y1 + height), (xb, y1), (xc, y1)])
    ctx.line(pts, lw=lw, zorder=3)


def _draw_7seg_digit(ctx: Any, x: float, y: float, w: float, h: float, lw: float = 0.85) -> None:
    """Draw a miniature 7-segment '8' outline inside [x, x+w] x [y, y+h]."""
    ym = y + h / 2.0
    g = min(w, h) * 0.08
    # Horizontal segments: top, middle, bottom
    ctx.line([(x + g, y + h), (x + w - g, y + h)], lw=lw, zorder=3)
    ctx.line([(x + g, ym), (x + w - g, ym)], lw=lw, zorder=3)
    ctx.line([(x + g, y), (x + w - g, y)], lw=lw, zorder=3)
    # Left verticals
    ctx.line([(x, ym + g), (x, y + h - g)], lw=lw, zorder=3)
    ctx.line([(x, y + g), (x, ym - g)], lw=lw, zorder=3)
    # Right verticals
    ctx.line([(x + w, ym + g), (x + w, y + h - g)], lw=lw, zorder=3)
    ctx.line([(x + w, y + g), (x + w, ym - g)], lw=lw, zorder=3)


# ---------------------------------------------------------------------------
# Displays
# ---------------------------------------------------------------------------


def draw_nokia_5110_lcd(ctx: Any) -> None:
    """Nokia 5110 LCD: outer display frame + inner screen + vertical rotated title."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    # Outer bezel
    ctx.rect(x1, y1, sw, sh, lw=1.15, fill="white", zorder=2)
    # Inner LCD active screen
    mx = min(0.22, sw * 0.12)
    my = min(0.22, sh * 0.08)
    ctx.rect(x1 + mx, y1 + my, sw - 2 * mx, sh - 2 * my, lw=1.0, fill="white", zorder=3)
    ctx.text(
        (x1 + x2) / 2.0,
        (y1 + y2) / 2.0,
        _lbl(ctx, "5110 LCD"),
        fontsize=9.5,
        rotation=90.0,
        zorder=4,
    )
    ctx.hide_default_label()


def draw_lcd1602_i2c(ctx: Any) -> None:
    """LCD 1602 I2C: rounded bezel + inner active screen + centered label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.14)
    # Give extra clearance on pin side so bezel never kisses SCL/SDA text
    if "R" in ctx.sides_used:
        x2 = min(x2, ctx.w - 1.18)
    if "L" in ctx.sides_used:
        x1 = max(x1, 1.18)
    sw, sh = x2 - x1, y2 - y1
    ctx.rect(x1, y1, sw, sh, lw=1.15, cornerradius=0.08, fill="white", zorder=2)
    mx = min(0.14, sw * 0.08)
    my = min(0.14, sh * 0.12)
    ctx.rect(x1 + mx, y1 + my, sw - 2 * mx, sh - 2 * my, lw=0.95, fill="white", zorder=3)
    ctx.text((x1 + x2) / 2.0, (y1 + y2) / 2.0, _lbl(ctx, "LCD 1602\nI2C"), fontsize=6.8, zorder=4)
    ctx.hide_default_label()


def draw_oled_ssd1306_i2c(ctx: Any) -> None:
    """OLED 0.96 SSD1306: glass bezel + inner screen + bottom ribbon notch."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.14)
    if "L" in ctx.sides_used:
        x1 = max(x1, 1.18)
    if "R" in ctx.sides_used:
        x2 = min(x2, ctx.w - 1.18)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    ctx.rect(x1, y1, sw, sh, lw=1.15, fill="white", zorder=2)
    mx = min(0.12, sw * 0.08)
    mt = min(0.12, sh * 0.10)
    mb = min(0.22, sh * 0.18)
    ctx.rect(x1 + mx, y1 + mb, sw - 2 * mx, sh - mt - mb, lw=0.95, fill="white", zorder=3)
    # Flex cable ribbon notch at bottom of glass bezel
    rw = min(0.55, sw * 0.28)
    ctx.rect(cx - rw / 2.0, y1, rw, mb * 0.72, lw=0.85, fill="white", zorder=3)
    ctx.text(cx, y1 + mb + (sh - mt - mb) / 2.0, _lbl(ctx, "OLED 0.96\"\nSSD1306"), fontsize=6.4, zorder=4)
    ctx.hide_default_label()


def draw_tm1637_4digit(ctx: Any) -> None:
    """TM1637 4-digit 7-segment display: window with 88:88 digits + label below."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.14)
    if "L" in ctx.sides_used:
        x1 = max(x1, 1.24)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    win_h = min(sh * 0.56, 0.74)
    win_y = y2 - win_h - 0.06
    ctx.rect(x1, win_y, sw, win_h, lw=1.05, fill="white", zorder=2)

    # 4 miniature 7-segment '8' digits + center colon
    pad_x = 0.12
    colon_gap = 0.16
    digit_gap = 0.09
    dw = (sw - 2 * pad_x - colon_gap - 2 * digit_gap) / 4.0
    dh = win_h * 0.64
    dy = win_y + (win_h - dh) / 2.0
    if dw > 0.12 and dh > 0.18:
        xs = [
            x1 + pad_x,
            x1 + pad_x + dw + digit_gap,
            x1 + pad_x + 2 * dw + digit_gap + colon_gap,
            x1 + pad_x + 3 * dw + 2 * digit_gap + colon_gap,
        ]
        for dx in xs:
            _draw_7seg_digit(ctx, dx, dy, dw, dh, lw=0.8)
        col_x = x1 + pad_x + 2 * dw + digit_gap + colon_gap / 2.0
        ctx.circle(col_x, dy + dh * 0.68, 0.032, lw=0.8, fill="black", zorder=4)
        ctx.circle(col_x, dy + dh * 0.32, 0.032, lw=0.8, fill="black", zorder=4)

    short_lbl = _lbl(ctx, "TM1637").splitlines()[0]
    ctx.text(cx, y1 + max(0.16, (win_y - y1) * 0.48), short_lbl, fontsize=7.0, zorder=4)
    ctx.hide_default_label()


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------


def draw_rotary_encoder(ctx: Any) -> None:
    """KY-040 rotary encoder: square housing + mounting tabs + concentric knob shaft + slot."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    lbl_h = 0.34
    avail_h = max(0.6, sh - lbl_h)
    side = min(sw * 0.64, avail_h * 0.78, 1.35)
    body_cy = y1 + lbl_h + avail_h / 2.0
    bx = cx - side / 2.0
    by = body_cy - side / 2.0

    # Square encoder housing
    ctx.rect(bx, by, side, side, lw=1.35, fill="white", zorder=2)
    # Top and bottom vertical mounting tabs (matching reference encoder symbol)
    tab_w = side * 0.28
    ctx.rect(cx - tab_w / 2.0, by, tab_w, side, lw=0.95, fill="white", zorder=2)
    # Outer shaft ring
    r_out = side * 0.37
    ctx.circle(cx, body_cy, r_out, lw=1.25, fill="white", zorder=3)
    # Inner knob circle
    r_in = side * 0.21
    ctx.circle(cx, body_cy, r_in, lw=1.1, fill="white", zorder=4)
    # Horizontal screwdriver / shaft detent slot
    slot_half_w = r_in * 0.78
    slot_half_h = r_in * 0.24
    ctx.line([(cx - slot_half_w, body_cy + slot_half_h), (cx + slot_half_w, body_cy + slot_half_h)], lw=0.95, zorder=5)
    ctx.line([(cx - slot_half_w, body_cy - slot_half_h), (cx + slot_half_w, body_cy - slot_half_h)], lw=0.95, zorder=5)

    short_lbl = _lbl(ctx, "KY-040").splitlines()[0]
    ctx.text(cx, y1 + 0.14, short_lbl, fontsize=7.2, zorder=4)
    ctx.hide_default_label()


def draw_joystick_2axis(ctx: Any) -> None:
    """KY-023 dual-axis joystick: gimbal square + concentric thumbstick + 4-way X/Y arrows."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    lbl_h = 0.34
    avail_h = max(0.6, sh - lbl_h)
    side = min(sw * 0.52, avail_h * 0.60, 1.05)
    body_cy = y1 + lbl_h + avail_h / 2.0

    # Gimbal base
    ctx.rect(cx - side / 2.0, body_cy - side / 2.0, side, side, lw=1.1, fill="white", zorder=2)
    # Concentric thumbstick cap
    ctx.circle(cx, body_cy, side * 0.34, lw=1.15, fill="white", zorder=3)
    ctx.circle(cx, body_cy, side * 0.15, lw=0.95, fill="white", zorder=4)
    # 4-way directional arrows
    arr = min(0.28, (sw - side) * 0.42, (avail_h - side) * 0.42)
    if arr > 0.08:
        half = side / 2.0
        ctx.line([(cx, body_cy + half), (cx, body_cy + half + arr)], lw=0.95, arrow="->", zorder=3)
        ctx.line([(cx, body_cy - half), (cx, body_cy - half - arr)], lw=0.95, arrow="->", zorder=3)
        ctx.line([(cx - half, body_cy), (cx - half - arr, body_cy)], lw=0.95, arrow="->", zorder=3)
        ctx.line([(cx + half, body_cy), (cx + half + arr, body_cy)], lw=0.95, arrow="->", zorder=3)

    short_lbl = _lbl(ctx, "KY-023").splitlines()[0]
    ctx.text(cx, y1 + 0.14, short_lbl, fontsize=7.2, zorder=4)
    ctx.hide_default_label()


# ---------------------------------------------------------------------------
# Sensors
# ---------------------------------------------------------------------------


def draw_hc_sr04(ctx: Any) -> None:
    """HC-SR04 ultrasonic sensor: two circular transducer meshes + label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    lbl_h = 0.30
    avail_h = max(0.5, sh - lbl_h)
    r = min(sw * 0.21, avail_h * 0.40, 0.42)
    ty = y1 + lbl_h + avail_h / 2.0
    gap = max(r * 2.35, min(sw * 0.50, r * 2.6))
    for tx in (cx - gap / 2.0, cx + gap / 2.0):
        ctx.circle(tx, ty, r, lw=1.15, fill="white", zorder=2)
        ctx.circle(tx, ty, r * 0.70, lw=0.85, fill="white", zorder=3)
        # Subtle acoustic mesh crosshairs
        ctx.line([(tx - r * 0.48, ty), (tx + r * 0.48, ty)], lw=0.65, zorder=4)
        ctx.line([(tx, ty - r * 0.48), (tx, ty + r * 0.48)], lw=0.65, zorder=4)

    ctx.text(cx, y1 + 0.13, _lbl(ctx, "HC-SR04"), fontsize=7.0, zorder=4)
    ctx.hide_default_label()


def draw_dht22(ctx: Any) -> None:
    """DHT22 temperature/humidity sensor: slatted vent grille + label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    lbl_h = 0.28
    gh = min(sh - lbl_h - 0.08, 0.56)
    gw = min(sw * 0.72, 1.35)
    gx = cx - gw / 2.0
    gy = y2 - gh - 0.04
    if gh > 0.20:
        ctx.rect(gx, gy, gw, gh, lw=1.05, fill="white", zorder=2)
        for frac in (0.28, 0.52, 0.76):
            ctx.line([(gx + 0.08, gy + gh * frac), (gx + gw - 0.08, gy + gh * frac)], lw=0.75, zorder=3)
        for frac in (0.35, 0.65):
            ctx.line([(gx + gw * frac, gy + 0.05), (gx + gw * frac, gy + gh - 0.05)], lw=0.70, zorder=3)
    ctx.text(cx, y1 + 0.12, _lbl(ctx, "DHT22"), fontsize=7.0, zorder=4)
    ctx.hide_default_label()


def draw_bme280_i2c(ctx: Any) -> None:
    """BME280 environmental sensor: MEMS metal-lid package with pressure port."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    side = min(sw * 0.56, sh * 0.44, 1.05)
    my = y2 - side - 0.18
    mx = cx - side / 2.0
    ctx.rect(mx, my, side, side, lw=1.2, fill="white", zorder=2)
    ctx.rect(mx + 0.09, my + 0.09, side - 0.18, side - 0.18, lw=0.75, fill="white", zorder=3)
    # Circular MEMS pressure port hole in top-right corner
    ctx.circle(mx + side * 0.72, my + side * 0.72, side * 0.10, lw=0.95, fill="white", zorder=4)
    ctx.text(cx, y1 + max(0.32, (my - y1) * 0.46), f"{_lbl(ctx, 'BME280')}\nT/P/H", fontsize=7.2, zorder=4)
    ctx.hide_default_label()


def draw_ds18b20_mod(ctx: Any) -> None:
    """DS18B20 1-Wire temperature sensor: thermometer bulb/stem icon + label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cy = (y1 + y2) / 2.0
    tx = x1 + min(0.34, sw * 0.22)
    bulb_r = min(0.14, sh * 0.18)
    stem_bot = cy - sh * 0.22
    stem_top = cy + sh * 0.34
    # Thermometer stem & bulb
    ctx.line([(tx - 0.05, stem_bot), (tx - 0.05, stem_top), (tx + 0.05, stem_top), (tx + 0.05, stem_bot)], lw=0.9, zorder=2)
    ctx.circle(tx, stem_bot - bulb_r * 0.4, bulb_r, lw=1.0, fill="white", zorder=3)
    ctx.circle(tx, stem_bot - bulb_r * 0.4, bulb_r * 0.45, lw=0.8, fill="black", zorder=4)
    ctx.line([(tx, stem_bot), (tx, stem_bot + (stem_top - stem_bot) * 0.62)], lw=0.9, zorder=4)
    # Scale ticks
    for frac in (0.3, 0.55, 0.8):
        ty_t = stem_bot + (stem_top - stem_bot) * frac
        ctx.line([(tx + 0.08, ty_t), (tx + 0.18, ty_t)], lw=0.75, zorder=3)

    ctx.text((tx + 0.22 + x2) / 2.0, cy, _lbl(ctx, "DS18B20"), fontsize=7.2, zorder=4)
    ctx.hide_default_label()


def draw_mpu6050(ctx: Any) -> None:
    """MPU-6050 6-axis IMU: 3-axis X/Y/Z triad + rotation arc + label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    ox = cx - sw * 0.06
    oy = y2 - sh * 0.36
    alen = min(sw * 0.38, sh * 0.24, 0.72)

    # Y (up), X (right), Z (down-left)
    ctx.line([(ox, oy), (ox, oy + alen)], lw=1.1, arrow="->", zorder=3)
    ctx.line([(ox, oy), (ox + alen, oy)], lw=1.1, arrow="->", zorder=3)
    ctx.line([(ox, oy), (ox - alen * 0.62, oy - alen * 0.55)], lw=1.1, arrow="->", zorder=3)
    ctx.text(ox + 0.15, oy + alen - 0.04, "Y", fontsize=6.5, zorder=4)
    ctx.text(ox + alen + 0.06, oy - 0.15, "X", fontsize=6.5, zorder=4)
    ctx.text(ox - alen * 0.68, oy - alen * 0.72, "Z", fontsize=6.5, zorder=4)
    # Curved gyro rotation arc around Y axis
    ctx.arc(ox, oy + alen * 0.52, alen * 0.75, alen * 0.32, 200, -20, lw=0.85, arrow="cw", zorder=3)

    ctx.text(cx, y1 + max(0.42, sh * 0.20), _lbl(ctx, "MPU-6050\n6-Axis IMU"), fontsize=7.2, zorder=4)
    ctx.hide_default_label()


# ---------------------------------------------------------------------------
# Converters / Power / ADC / DAC / RTC
# ---------------------------------------------------------------------------


def _draw_diagonal_converter_box(
    ctx: Any,
    top_left: str,
    bot_right: str,
    fallback_label: str,
    step_down_arrow: bool = False,
) -> None:
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    bw = min(sw * 0.76, 1.45)
    bh = min(sh * 0.40, 0.96)
    bx = cx - bw / 2.0
    by = y2 - bh - 0.14
    ctx.rect(bx, by, bw, bh, lw=1.15, fill="white", zorder=2)
    ctx.line([(bx, by), (bx + bw, by + bh)], lw=1.0, zorder=3)
    ctx.text(bx + bw * 0.27, by + bh * 0.72, top_left, fontsize=7.6, zorder=4)
    ctx.text(bx + bw * 0.73, by + bh * 0.28, bot_right, fontsize=7.6, zorder=4)
    if step_down_arrow:
        ax = bx + bw * 0.86
        ctx.line([(ax, by + bh * 0.86), (ax, by + bh * 0.56)], lw=0.85, arrow="->", zorder=4)
    ctx.text(cx, y1 + max(0.32, (by - y1) * 0.48), _lbl(ctx, fallback_label), fontsize=7.2, zorder=4)
    ctx.hide_default_label()


def draw_ads1115(ctx: Any) -> None:
    """ADS1115 16-bit ADC: IEC diagonal A / D symbol."""
    _draw_diagonal_converter_box(ctx, "A", "D", "ADS1115\n16-bit ADC")


def draw_mcp4725(ctx: Any) -> None:
    """MCP4725 12-bit DAC: IEC diagonal D / A symbol."""
    _draw_diagonal_converter_box(ctx, "D", "A", "MCP4725\n12-bit DAC")


def draw_buck_lm2596(ctx: Any) -> None:
    """LM2596 DC-DC buck converter: IEC diagonal = / = box with step-down arrow."""
    _draw_diagonal_converter_box(ctx, "=", "=", "LM2596\nBuck DC-DC", step_down_arrow=True)


def draw_ds3231_rtc(ctx: Any) -> None:
    """DS3231 RTC: analog clock face with cardinal ticks and hands."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    r = min(sw * 0.34, sh * 0.27, 0.54)
    ccy = y2 - r - 0.16
    ctx.circle(cx, ccy, r, lw=1.15, fill="white", zorder=2)
    # 4 cardinal tick marks
    for ang_deg in (0, 90, 180, 270):
        ang = math.radians(ang_deg)
        ctx.line(
            [
                (cx + math.cos(ang) * r * 0.78, ccy + math.sin(ang) * r * 0.78),
                (cx + math.cos(ang) * r * 0.96, ccy + math.sin(ang) * r * 0.96),
            ],
            lw=0.85,
            zorder=3,
        )
    # Clock hands (approx 10:10)
    ctx.line([(cx, ccy), (cx - r * 0.46, ccy + r * 0.30)], lw=1.15, zorder=4)
    ctx.line([(cx, ccy), (cx + r * 0.58, ccy + r * 0.38)], lw=0.95, zorder=4)
    ctx.circle(cx, ccy, 0.04, lw=0.8, fill="black", zorder=5)

    ctx.text(cx, y1 + max(0.32, (ccy - r - y1) * 0.48), _lbl(ctx, "DS3231\nRTC"), fontsize=7.4, zorder=4)
    ctx.hide_default_label()


def draw_level_shifter_4ch(ctx: Any) -> None:
    """4-ch bidirectional logic level shifter: dual <-> arrows between LV and HV."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    aw = min(sw * 0.74, 1.45)
    ax1, ax2 = cx - aw / 2.0, cx + aw / 2.0
    y_top = y2 - sh * 0.24
    y_mid = y_top - 0.38
    ctx.line([(ax1, y_top), (ax2, y_top)], lw=1.05, arrow="<->", zorder=3)
    ctx.line([(ax1, y_mid), (ax2, y_mid)], lw=1.05, arrow="<->", zorder=3)
    ctx.text(ax1 + 0.14, y_top + 0.24, "LV", fontsize=6.6, zorder=4)
    ctx.text(ax2 - 0.14, y_top + 0.24, "HV", fontsize=6.6, zorder=4)
    ctx.text(cx, y1 + max(0.45, (y_mid - y1) * 0.44), _lbl(ctx, "Level Shift\n4-CH"), fontsize=7.4, zorder=4)
    ctx.hide_default_label()


# ---------------------------------------------------------------------------
# Drivers / Actuators / Logic / Comms
# ---------------------------------------------------------------------------


def draw_relay_1ch(ctx: Any) -> None:
    """1-channel relay module: IEC coil rectangle + dashed link + SPDT switch contact."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.08)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    lbl_h = 0.34
    avail_h = max(0.55, sh - lbl_h)
    gy = y1 + lbl_h + avail_h / 2.0

    # IEC coil rectangle on left
    cw = min(0.40, sw * 0.24)
    ch = min(0.72, avail_h * 0.64)
    coil_x = x1 + sw * 0.10
    ctx.rect(coil_x, gy - ch / 2.0, cw, ch, lw=1.1, fill="white", zorder=2)
    ctx.line([(coil_x, gy - ch / 2.0), (coil_x + cw, gy + ch / 2.0)], lw=0.9, zorder=3)

    # Dashed mechanical linkage
    sw_x = x2 - sw * 0.28
    ctx.line([(coil_x + cw, gy), (sw_x, gy)], lw=0.9, ls="--", zorder=2)

    # SPDT switch contact on right
    ctx.circle(sw_x, gy - ch * 0.36, 0.045, lw=0.9, fill="white", zorder=4)
    ctx.circle(sw_x + 0.22, gy + ch * 0.36, 0.045, lw=0.9, fill="white", zorder=4)
    ctx.circle(sw_x - 0.10, gy + ch * 0.36, 0.045, lw=0.9, fill="white", zorder=4)
    ctx.line([(sw_x, gy - ch * 0.32), (sw_x + 0.18, gy + ch * 0.30)], lw=1.15, zorder=3)

    ctx.text(cx, y1 + 0.14, _lbl(ctx, "Relay 1CH"), fontsize=7.0, zorder=4)
    ctx.hide_default_label()


def draw_l298n(ctx: Any) -> None:
    """L298N dual H-bridge motor driver: dual (M) motor symbols + label."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    r = min(sw * 0.22, sh * 0.14, 0.44)
    my = y2 - r - 0.30
    dx = max(r * 1.45, min(sw * 0.28, 0.65))
    for mx in (cx - dx, cx + dx):
        ctx.circle(mx, my, r, lw=1.15, fill="white", zorder=2)
        ctx.text(mx, my, "M", fontsize=8.0, zorder=4)
        # Short brush/lead marks
        ctx.line([(mx, my + r), (mx, my + r + 0.14)], lw=0.95, zorder=2)
        ctx.line([(mx, my - r), (mx, my - r - 0.14)], lw=0.95, zorder=2)
    # Bridge bus line connecting the pair
    ctx.line([(cx - dx, my + r + 0.14), (cx + dx, my + r + 0.14)], lw=0.85, zorder=2)
    ctx.line([(cx - dx, my - r - 0.14), (cx + dx, my - r - 0.14)], lw=0.85, zorder=2)

    ctx.text(cx, y1 + max(0.55, (my - r - y1) * 0.45), _lbl(ctx, "L298N\nH-Bridge"), fontsize=7.6, zorder=4)
    ctx.hide_default_label()


def draw_a4988(ctx: Any) -> None:
    """A4988 stepper driver: stepper motor (M) with 4 pole ticks + step pulse icon."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    r = min(sw * 0.28, sh * 0.16, 0.52)
    my = y2 - r - 0.34
    ctx.circle(cx, my, r, lw=1.2, fill="white", zorder=2)
    ctx.text(cx, my, "M", fontsize=8.5, zorder=4)
    for ang_deg in (45, 135, 225, 315):
        ang = math.radians(ang_deg)
        ctx.line(
            [
                (cx + math.cos(ang) * r, my + math.sin(ang) * r),
                (cx + math.cos(ang) * (r + 0.16), my + math.sin(ang) * (r + 0.16)),
            ],
            lw=1.0,
            zorder=2,
        )
    # Compact step-pulse square wave icon below motor
    py = my - r - 0.44
    pw = min(sw * 0.56, 1.0)
    px0 = cx - pw / 2.0
    step = pw / 4.0
    ctx.line(
        [
            (px0, py),
            (px0 + step, py),
            (px0 + step, py + 0.20),
            (px0 + 2 * step, py + 0.20),
            (px0 + 2 * step, py),
            (px0 + 3 * step, py),
            (px0 + 3 * step, py + 0.20),
            (px0 + 4 * step, py + 0.20),
        ],
        lw=0.9,
        zorder=3,
    )
    ctx.text(cx, y1 + max(0.55, (py - y1) * 0.45), _lbl(ctx, "A4988\nStepper"), fontsize=7.6, zorder=4)
    ctx.hide_default_label()


def draw_servo_sg90(ctx: Any) -> None:
    """SG90 micro servo: gear hub + angled servo horn + swing arc."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.12)
    if "L" in ctx.sides_used:
        x1 = max(x1, 1.38)
    sw, sh = x2 - x1, y2 - y1
    cy = (y1 + y2) / 2.0
    r = min(0.18, sh * 0.22)
    hx = x1 + r + 0.08
    ctx.circle(hx, cy, r, lw=1.1, fill="white", zorder=3)
    ctx.circle(hx, cy, r * 0.35, lw=0.85, fill="white", zorder=4)
    # Angled horn arm
    arm_len = min(0.42, sw * 0.28)
    ang = math.radians(32)
    ex, ey = hx + math.cos(ang) * arm_len, cy + math.sin(ang) * arm_len
    ctx.line([(hx + math.cos(ang) * r, cy + math.sin(ang) * r), (ex, ey)], lw=1.4, zorder=3)
    ctx.circle(ex, ey, 0.035, lw=0.8, fill="white", zorder=4)
    # Swing arc
    ctx.arc(hx, cy, arm_len * 1.65, arm_len * 1.65, -30, 50, lw=0.8, ls="--", zorder=2)

    ctx.text((hx + arm_len * 0.85 + x2) / 2.0, cy, _lbl(ctx, "SG90\nServo"), fontsize=6.8, zorder=4)
    ctx.hide_default_label()


def draw_cd4051(ctx: Any) -> None:
    """CD4051 8:1 analog MUX: classic IEC multiplexer trapezoid."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    tw = min(sw * 0.64, 1.35)
    th_l = min(sh * 0.50, 1.35)
    th_r = th_l * 0.56
    tcy = y2 - th_l / 2.0 - 0.16
    tx1, tx2 = cx - tw / 2.0, cx + tw / 2.0
    verts = [
        (tx1, tcy - th_l / 2.0),
        (tx2, tcy - th_r / 2.0),
        (tx2, tcy + th_r / 2.0),
        (tx1, tcy + th_l / 2.0),
    ]
    ctx.poly(verts, closed=True, lw=1.15, fill="white", zorder=2)
    ctx.text(cx, tcy, "8:1\nMUX", fontsize=7.2, zorder=4)
    short_lbl = _lbl(ctx, "CD4051").splitlines()[0]
    ctx.text(cx, y1 + max(0.32, (tcy - th_l / 2.0 - y1) * 0.48), short_lbl, fontsize=7.6, zorder=4)
    ctx.hide_default_label()


def draw_74hc595(ctx: Any) -> None:
    """74HC595 8-bit shift register: IEC control-header block + SRG8 shift indicator."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    bw = min(sw * 0.80, 1.60)
    bh = min(sh * 0.46, 2.15)
    bx = cx - bw / 2.0
    by = y2 - bh - 0.24
    ctx.rect(bx, by, bw, bh, lw=1.1, fill="white", zorder=2)
    # Control-block horizontal divider (IEC 60617 style)
    div_y = by + bh * 0.66
    ctx.line([(bx, div_y), (bx + bw, div_y)], lw=1.0, zorder=3)
    ctx.text(cx, div_y + (by + bh - div_y) / 2.0, "SRG8", fontsize=7.4, zorder=4)
    # Shift direction arrow + bit cells in lower half
    ay = by + (div_y - by) * 0.58
    ctx.line([(bx + 0.22, ay), (bx + bw - 0.22, ay)], lw=1.0, arrow="->", zorder=3)
    ctx.text(cx, by + (div_y - by) * 0.22, "8-bit SIPO", fontsize=6.6, zorder=4)

    ctx.text(cx, y1 + max(0.55, (by - y1) * 0.44), _lbl(ctx, "74HC595\nShift Reg"), fontsize=7.6, zorder=4)
    ctx.hide_default_label()


def draw_sd_card_spi(ctx: Any) -> None:
    """MicroSD SPI module: iconic chamfered/notched MicroSD silhouette + contact pads."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    cw = min(sw * 0.58, 1.05)
    ch = min(sh * 0.54, 1.20)
    cx0 = cx - cw / 2.0
    cy0 = y2 - ch - 0.14
    # MicroSD polygon with right-side notch and top-right chamfer
    notch_d = cw * 0.14
    chamf = cw * 0.18
    verts = [
        (cx0, cy0),
        (cx0 + cw, cy0),
        (cx0 + cw, cy0 + ch * 0.38),
        (cx0 + cw - notch_d, cy0 + ch * 0.48),
        (cx0 + cw - notch_d, cy0 + ch * 0.62),
        (cx0 + cw, cy0 + ch * 0.70),
        (cx0 + cw, cy0 + ch - chamf),
        (cx0 + cw - chamf, cy0 + ch),
        (cx0, cy0 + ch),
    ]
    ctx.poly(verts, closed=True, lw=1.15, fill="white", zorder=2)
    # Contact pad stripes near top
    pad_top = cy0 + ch - 0.08
    pad_bot = cy0 + ch * 0.70
    for i in range(5):
        px = cx0 + cw * (0.16 + i * 0.14)
        ctx.line([(px, pad_bot), (px, pad_top)], lw=0.85, zorder=3)

    ctx.text(cx, y1 + max(0.32, (cy0 - y1) * 0.48), _lbl(ctx, "MicroSD\nSPI"), fontsize=7.2, zorder=4)
    ctx.hide_default_label()


def draw_hc05_bt(ctx: Any) -> None:
    """HC-05 Bluetooth module: PCB meander antenna + radio wave arcs."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.10)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    aw = min(sw * 0.66, 1.35)
    ah = min(sh * 0.24, 0.48)
    ay = y2 - ah - 0.16
    _draw_meander_antenna(ctx, cx - aw / 2.0, ay, aw, ah, teeth=4, lw=1.05)
    # Small radio-wave arcs below meander
    ry = ay - 0.34
    ctx.circle(cx, ry, 0.04, lw=0.9, fill="black", zorder=3)
    ctx.arc(cx, ry, 0.36, 0.36, -45, 45, lw=0.85, zorder=3)
    ctx.arc(cx, ry, 0.62, 0.62, -45, 45, lw=0.85, zorder=3)
    ctx.arc(cx, ry, 0.36, 0.36, 135, 225, lw=0.85, zorder=3)
    ctx.arc(cx, ry, 0.62, 0.62, 135, 225, lw=0.85, zorder=3)

    ctx.text(cx, y1 + max(0.36, (ry - y1) * 0.44), _lbl(ctx, "HC-05\nBluetooth"), fontsize=7.2, zorder=4)
    ctx.hide_default_label()


# ---------------------------------------------------------------------------
# MCU Boards
# ---------------------------------------------------------------------------


def draw_arduino_nano(ctx: Any) -> None:
    """Arduino Nano: Mini-USB port outline + rotated QFP ATmega328P silhouette + title."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.12)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0

    # Mini-USB silhouette near top of safe area
    uw = min(sw * 0.46, 0.92)
    uh = min(0.54, sh * 0.10)
    uy = y2 - uh - 0.14
    ctx.rect(cx - uw / 2.0, uy, uw, uh, lw=1.1, fill="white", zorder=2)
    ctx.text(cx, uy + uh / 2.0, "USB", fontsize=6.4, zorder=4)

    # Rotated 45-deg QFP MCU silhouette
    qr = min(sw * 0.24, sh * 0.10, 0.48)
    qy = cy + sh * 0.14
    diamond = [(cx, qy + qr), (cx + qr, qy), (cx, qy - qr), (cx - qr, qy)]
    ctx.poly(diamond, closed=True, lw=1.05, fill="white", zorder=2)
    ctx.circle(cx, qy + qr * 0.52, 0.04, lw=0.8, fill="black", zorder=3)

    # Main board title in lower clear region
    ctx.text(cx, cy - sh * 0.16, _lbl(ctx, "Arduino Nano\n(ATmega328P)"), fontsize=8.0, zorder=4)
    ctx.hide_default_label()


def draw_arduino_uno(ctx: Any) -> None:
    """Arduino Uno R3: USB-B + DC jack silhouettes + DIP-28 MCU outline + title."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.12)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0

    # Top connectors: USB-B (left) + DC barrel jack (right)
    uh = min(0.56, sh * 0.10)
    uw = min(sw * 0.36, 0.72)
    uy = y2 - uh - 0.16
    if sw > 1.2:
        ctx.rect(cx - sw * 0.42, uy, uw, uh, lw=1.05, fill="white", zorder=2)
        ctx.text(cx - sw * 0.42 + uw / 2.0, uy + uh / 2.0, "USB", fontsize=6.2, zorder=4)
        ctx.rect(cx + sw * 0.42 - uw, uy, uw, uh, lw=1.05, fill="white", zorder=2)
        ctx.text(cx + sw * 0.42 - uw / 2.0, uy + uh / 2.0, "DC", fontsize=6.2, zorder=4)

    # Board title centered in clean middle area
    ctx.text(cx, cy + sh * 0.06, _lbl(ctx, "Arduino Uno\nR3"), fontsize=8.6, zorder=4)

    # DIP-28 ATmega328P silhouette in lower area
    dw = min(sw * 0.34, 0.62)
    dh = min(sh * 0.22, 1.40)
    dy = y1 + 0.26
    if dy + dh < cy - 0.35:
        ctx.rect(cx - dw / 2.0, dy, dw, dh, lw=1.0, fill="white", zorder=2)
        # IC pin-1 notch at top
        ctx.arc(cx, dy + dh, dw * 0.36, dw * 0.36, 180, 360, lw=0.85, zorder=3)
        ctx.text(cx, dy + dh / 2.0, "328P", fontsize=6.2, rotation=90.0, zorder=4)

    ctx.hide_default_label()


def draw_esp32_devkit(ctx: Any) -> None:
    """ESP32 DevKit V1: PCB meander Wi-Fi antenna + RF shield box + Micro-USB."""
    x1, y1, x2, y2 = ctx.safe_rect(pad=0.12)
    sw, sh = x2 - x1, y2 - y1
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0

    # Meander Wi-Fi/BLE antenna near top
    aw = min(sw * 0.62, 1.50)
    ah = min(0.40, sh * 0.08)
    ay = y2 - ah - 0.14
    _draw_meander_antenna(ctx, cx - aw / 2.0, ay, aw, ah, teeth=5, lw=1.0)

    # Shielded ESP-WROOM RF module box below antenna
    rw = min(sw * 0.72, 1.75)
    rh = min(sh * 0.20, 1.25)
    ry = ay - rh - 0.12
    ctx.rect(cx - rw / 2.0, ry, rw, rh, lw=1.1, fill="white", zorder=2)
    ctx.text(cx, ry + rh / 2.0, "ESP-WROOM", fontsize=6.6, zorder=4)

    # Board title
    ctx.text(cx, cy - sh * 0.14, _lbl(ctx, "ESP32\nDevKit V1"), fontsize=8.0, zorder=4)

    # Micro-USB connector at bottom
    uw = min(sw * 0.40, 0.80)
    uh = min(0.46, sh * 0.08)
    ctx.rect(cx - uw / 2.0, y1 + 0.12, uw, uh, lw=1.0, fill="white", zorder=2)
    ctx.text(cx, y1 + 0.12 + uh / 2.0, "USB", fontsize=6.2, zorder=4)

    ctx.hide_default_label()


SYMBOLS = {
    "arduino_nano": draw_arduino_nano,
    "arduino_uno": draw_arduino_uno,
    "esp32_devkit": draw_esp32_devkit,
    "nokia_5110_lcd": draw_nokia_5110_lcd,
    "lcd1602_i2c": draw_lcd1602_i2c,
    "oled_ssd1306_i2c": draw_oled_ssd1306_i2c,
    "tm1637_4digit": draw_tm1637_4digit,
    "rotary_encoder": draw_rotary_encoder,
    "joystick_2axis": draw_joystick_2axis,
    "hc_sr04": draw_hc_sr04,
    "dht22": draw_dht22,
    "bme280_i2c": draw_bme280_i2c,
    "ds18b20_mod": draw_ds18b20_mod,
    "mpu6050": draw_mpu6050,
    "ads1115": draw_ads1115,
    "mcp4725": draw_mcp4725,
    "ds3231_rtc": draw_ds3231_rtc,
    "buck_lm2596": draw_buck_lm2596,
    "level_shifter_4ch": draw_level_shifter_4ch,
    "relay_1ch": draw_relay_1ch,
    "l298n": draw_l298n,
    "a4988": draw_a4988,
    "servo_sg90": draw_servo_sg90,
    "cd4051": draw_cd4051,
    "74hc595": draw_74hc595,
    "sd_card_spi": draw_sd_card_spi,
    "hc05_bt": draw_hc05_bt,
}
