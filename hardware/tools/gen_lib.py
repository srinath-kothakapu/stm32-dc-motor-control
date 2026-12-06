#!/usr/bin/env python3
"""Writes my KiCad library for this board: footprints (lib/mdrv.pretty) and
symbols (lib/mdrv.kicad_sym).

Every footprint dimension is a named constant with the datasheet it comes
from, so tools/check_footprints.py can check the finished footprints against
the same numbers. Nothing here is copied from the KiCad standard library.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRETTY = ROOT / "lib" / "mdrv.pretty"
SYMLIB = ROOT / "lib" / "mdrv.kicad_sym"

# ---------------------------------------------------------------------------
# Datasheet numbers
# ---------------------------------------------------------------------------

# DRV8874 (TI SLVSF66), PWP 16-pin HTSSOP, "Example board layout"
PWP = dict(
    pitch=0.65,
    pad_w=0.45,        # across the pitch
    pad_l=1.5,         # along the lead
    row_span=5.8,      # pad centre to pad centre, left row to right row
    ep_w=2.46,         # thermal pad land, across the rows
    ep_l=3.55,         # thermal pad land, along the rows
    via_grid=1.2,      # thermal via grid under the pad
    body_w=4.4,        # body width (nominal)
    body_l=5.0,        # body length (nominal)
    lead_span=6.4,     # tip to tip (6.2 to 6.6)
)

# INA240 (TI SBOS662), PW 8-pin TSSOP, "Example board layout"
PW = dict(pitch=0.65, pad_w=0.45, pad_l=1.5, row_span=5.8, body_w=4.4, body_l=3.0, lead_span=6.4)

# Passives: IPC-7351 nominal land patterns
CHIP = {
    # name: (pad length along axis, pad width, pad centre distance, body L, body W)
    "0603": (0.8, 0.95, 1.65, 1.6, 0.8),
    "2512": (1.4, 3.35, 5.9, 6.3, 3.2),
}
SMB = dict(pad_l=2.5, pad_w=2.3, centre=4.3, body_l=4.3, body_w=3.6)  # DO-214AA
CP_RADIAL = dict(d=8.0, pitch=3.5, pad=1.6, drill=0.8)                  # 8 mm can, 3.5 mm lead spacing
TERMINAL = dict(pitch=5.08, pad=2.6, drill=1.3, body_w=10.16, body_d=7.6, pin_to_front=3.6)
HEADER = dict(pitch=2.54, pad=1.7, drill=1.0)
M3 = dict(drill=3.2, keepout=6.0)

SILK = 0.12
FAB = 0.10
CRT = 0.05
COURTYARD_MARGIN = 0.25


def f(x: float) -> str:
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---------------------------------------------------------------------------
# Footprints
# ---------------------------------------------------------------------------

class Fp:
    def __init__(self, name: str, descr: str, smd: bool = True):
        self.name, self.descr, self.smd = name, descr, smd
        self.items: list[str] = []

    def line(self, x1, y1, x2, y2, layer, w):
        self.items.append(
            f'  (fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {f(w)}) (type solid)) (layer "{layer}"))'
        )

    def rect(self, x1, y1, x2, y2, layer, w):
        self.items.append(
            f'  (fp_rect (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width {f(w)}) (type solid)) '
            f'(fill none) (layer "{layer}"))'
        )

    def circle(self, cx, cy, r, layer, w):
        self.items.append(
            f'  (fp_circle (center {f(cx)} {f(cy)}) (end {f(cx + r)} {f(cy)}) (stroke (width {f(w)}) (type solid)) '
            f'(fill none) (layer "{layer}"))'
        )

    def text(self, kind, txt, x, y, layer, size=1.0):
        self.items.append(
            f'  (fp_text {kind} "{txt}" (at {f(x)} {f(y)}) (layer "{layer}") '
            f'(effects (font (size {f(size)} {f(size)}) (thickness {f(size * 0.15)}))))'
        )

    def smd_pad(self, num, x, y, w, h, shape="roundrect", layers='"F.Cu" "F.Paste" "F.Mask"'):
        extra = " (roundrect_rratio 0.25)" if shape == "roundrect" else ""
        self.items.append(f'  (pad "{num}" smd {shape} (at {f(x)} {f(y)}) (size {f(w)} {f(h)}) (layers {layers}){extra})')

    def tht_pad(self, num, x, y, size, drill, shape="circle"):
        self.items.append(
            f'  (pad "{num}" thru_hole {shape} (at {f(x)} {f(y)}) (size {f(size)} {f(size)}) (drill {f(drill)}) '
            f'(layers "*.Cu" "*.Mask"))'
        )

    def write(self, ref_y: float, val_y: float):
        attr = "smd" if self.smd else "through_hole"
        head = [
            f'(footprint "{self.name}" (version 20221018) (generator pcbnew)',
            '  (layer "F.Cu")',
            f'  (descr "{self.descr}")',
            f"  (attr {attr})",
        ]
        self.text("reference", "REF**", 0, ref_y, "F.SilkS")
        self.text("value", self.name, 0, val_y, "F.Fab")
        self.text("user", "${REFERENCE}", 0, 0, "F.Fab", 0.6)
        (PRETTY / f"{self.name}.kicad_mod").write_text("\n".join(head + self.items) + "\n)\n")


def soic_like(name, descr, d, pins_per_side, ep=False):
    """Pins 1..n down the left side, n+1..2n up the right side (looking from the top)."""
    fp = Fp(name, descr)
    n = pins_per_side
    x = d["row_span"] / 2
    y0 = -(n - 1) * d["pitch"] / 2
    for i in range(n):
        fp.smd_pad(i + 1, -x, y0 + i * d["pitch"], d["pad_l"], d["pad_w"])
        fp.smd_pad(2 * n - i, x, y0 + i * d["pitch"], d["pad_l"], d["pad_w"])
    if ep:
        # thermal pad: copper and mask as one pad, paste split into 4 windows (about 60 % coverage)
        num = 2 * n + 1
        fp.smd_pad(num, 0, 0, d["ep_w"], d["ep_l"], shape="rect", layers='"F.Cu" "F.Mask"')
        pw, pl = d["ep_w"] * 0.38, d["ep_l"] * 0.38
        for sx in (-1, 1):
            for sy in (-1, 1):
                fp.smd_pad("", sx * d["ep_w"] / 4, sy * d["ep_l"] / 4, pw, pl, shape="rect", layers='"F.Paste"')
        # thermal vias on the datasheet grid, plugged/tented as the datasheet asks
        g = d["via_grid"]
        for vx in (-g / 2, g / 2):
            for vy in (-g, 0, g):
                fp.items.append(
                    f'  (pad "{num}" thru_hole circle (at {f(vx)} {f(vy)}) (size 0.6 0.6) (drill 0.3) (layers "*.Cu"))'
                )
    bw, bl = d["body_w"] / 2, d["body_l"] / 2
    fp.rect(-bw, -bl, bw, bl, "F.Fab", FAB)
    fp.line(-bw, -bl + 1, -bw + 1, -bl, "F.Fab", FAB)  # pin 1 corner
    # silk: top and bottom edge only (the sides are full of pads), pin-1 mark
    fp.line(-bw + 0.3, -bl - 0.1, bw, -bl - 0.1, "F.SilkS", SILK)
    fp.line(-bw, bl + 0.1, bw, bl + 0.1, "F.SilkS", SILK)
    p1x = -x - d["pad_l"] / 2
    fp.line(p1x, y0 - d["pitch"] * 0.8, p1x + d["pad_l"], y0 - d["pitch"] * 0.8, "F.SilkS", SILK)
    cx = x + d["pad_l"] / 2 + COURTYARD_MARGIN
    cy = max(bl, -y0 + d["pad_w"] / 2) + COURTYARD_MARGIN
    fp.rect(-cx, -cy, cx, cy, "F.CrtYd", CRT)
    fp.write(-cy - 0.8, cy + 0.8)


def chip(name, kind, descr):
    pl, pw, c, bl, bw = CHIP[kind]
    fp = Fp(name, descr)
    fp.smd_pad(1, -c / 2, 0, pl, pw)
    fp.smd_pad(2, c / 2, 0, pl, pw)
    fp.rect(-bl / 2, -bw / 2, bl / 2, bw / 2, "F.Fab", FAB)
    gap = c / 2 - pl / 2 - 0.2
    if kind != "0603":  # 0603 has no room for silk between the pads
        fp.line(-gap, -bw / 2 - 0.15, gap, -bw / 2 - 0.15, "F.SilkS", SILK)
        fp.line(-gap, bw / 2 + 0.15, gap, bw / 2 + 0.15, "F.SilkS", SILK)
    cx = max(c / 2 + pl / 2, bl / 2) + COURTYARD_MARGIN
    cy = max(pw, bw) / 2 + COURTYARD_MARGIN
    fp.rect(-cx, -cy, cx, cy, "F.CrtYd", CRT)
    fp.write(-cy - 0.7, cy + 0.7)


def smb():
    d = SMB
    fp = Fp("D_SMB", "DO-214AA (SMB) diode, cathode = pad 1")
    fp.smd_pad(1, -d["centre"] / 2, 0, d["pad_l"], d["pad_w"])
    fp.smd_pad(2, d["centre"] / 2, 0, d["pad_l"], d["pad_w"])
    bl, bw = d["body_l"] / 2, d["body_w"] / 2
    fp.rect(-bl, -bw, bl, bw, "F.Fab", FAB)
    fp.line(-bl + 0.8, -bw, -bl + 0.8, bw, "F.Fab", FAB)  # cathode band
    # silk outside the pads: two long sides and the cathode bar beyond pad 1
    xb = -(d["centre"] / 2 + d["pad_l"] / 2 + 0.25)
    fp.line(xb, -bw - 0.2, bl, -bw - 0.2, "F.SilkS", SILK)
    fp.line(xb, bw + 0.2, bl, bw + 0.2, "F.SilkS", SILK)
    fp.line(xb, -bw - 0.2, xb, bw + 0.2, "F.SilkS", SILK)
    cx = d["centre"] / 2 + d["pad_l"] / 2 + COURTYARD_MARGIN
    cy = bw + COURTYARD_MARGIN
    fp.rect(-cx, -cy, cx, cy, "F.CrtYd", CRT)
    fp.write(-cy - 0.8, cy + 0.8)


def cp_radial():
    d = CP_RADIAL
    fp = Fp("CP_Radial_D8.0mm_P3.50mm", "Electrolytic capacitor, 8 mm can, 3.5 mm pitch, + = pad 1", smd=False)
    fp.tht_pad(1, 0, 0, d["pad"], d["drill"], shape="rect")
    fp.tht_pad(2, d["pitch"], 0, d["pad"], d["drill"])
    cx = d["pitch"] / 2
    r = d["d"] / 2
    fp.circle(cx, 0, r, "F.Fab", FAB)
    fp.circle(cx, 0, r + 0.12, "F.SilkS", SILK)
    fp.line(-2.0, -2.6, -1.0, -2.6, "F.SilkS", SILK)  # + sign
    fp.line(-1.5, -3.1, -1.5, -2.1, "F.SilkS", SILK)
    fp.circle(cx, 0, r + COURTYARD_MARGIN + 0.1, "F.CrtYd", CRT)
    fp.write(-r - 1.2, r + 1.2)


def terminal():
    d = TERMINAL
    fp = Fp("TerminalBlock_1x02_P5.08mm", "2-pole PCB screw terminal, 5.08 mm, wire entry to -x", smd=False)
    fp.tht_pad(1, 0, 0, d["pad"], d["drill"], shape="rect")
    fp.tht_pad(2, 0, d["pitch"], d["pad"], d["drill"])
    x1, x2 = -d["pin_to_front"], d["body_d"] - d["pin_to_front"]
    y1, y2 = -d["pitch"] / 2 - 0.0, d["pitch"] * 1.5
    y1 = (d["pitch"] - d["body_w"]) / 2
    y2 = y1 + d["body_w"]
    fp.rect(x1, y1, x2, y2, "F.Fab", FAB)
    fp.rect(x1 - 0.12, y1 - 0.12, x2 + 0.12, y2 + 0.12, "F.SilkS", SILK)
    fp.rect(x1 - COURTYARD_MARGIN - 0.1, y1 - COURTYARD_MARGIN - 0.1, x2 + COURTYARD_MARGIN + 0.1,
            y2 + COURTYARD_MARGIN + 0.1, "F.CrtYd", CRT)
    fp.write(y1 - 1.0, y2 + 1.0)


def header(n):
    d = HEADER
    fp = Fp(f"PinHeader_1x{n:02d}_P2.54mm", f"1x{n} pin header, 2.54 mm", smd=False)
    for i in range(n):
        fp.tht_pad(i + 1, 0, i * d["pitch"], d["pad"], d["drill"], shape="rect" if i == 0 else "circle")
    h = d["pitch"] / 2
    fp.rect(-h, -h, h, (n - 1) * d["pitch"] + h, "F.Fab", FAB)
    fp.rect(-h - 0.12, -h - 0.12, h + 0.12, (n - 1) * d["pitch"] + h + 0.12, "F.SilkS", SILK)
    fp.rect(-h - 0.3, -h - 0.3, h + 0.3, (n - 1) * d["pitch"] + h + 0.3, "F.CrtYd", CRT)
    fp.write(-h - 1.0, (n - 1) * d["pitch"] + h + 1.0)


def mounting_hole():
    fp = Fp("MountingHole_3.2mm_M3", "M3 mounting hole, no copper", smd=False)
    fp.items.append(f'  (pad "" np_thru_hole circle (at 0 0) (size {M3["drill"]} {M3["drill"]}) (drill {M3["drill"]}) (layers "*.Cu" "*.Mask"))')
    fp.circle(0, 0, M3["keepout"] / 2, "Cmts.User", FAB)
    fp.circle(0, 0, M3["keepout"] / 2 + 0.05, "F.CrtYd", CRT)
    # the attribute is "exclude from BOM and position files"
    fp.items.insert(0, "  (attr exclude_from_pos_files exclude_from_bom)")
    fp.smd = False
    fp.write(-4.0, 4.0)
    p = PRETTY / "MountingHole_3.2mm_M3.kicad_mod"
    p.write_text(p.read_text().replace("  (attr through_hole)\n", ""))


# ---------------------------------------------------------------------------
# Symbols
# ---------------------------------------------------------------------------

def pin(kind, x, y, rot, name, num, length=2.54, hidden=False):
    h = " hide" if hidden else ""
    return (
        f'      (pin {kind} line (at {f(x)} {f(y)} {rot}) (length {f(length)}){h} '
        f'(name "{name}" (effects (font (size 1.27 1.27)))) (number "{num}" (effects (font (size 1.27 1.27)))))'
    )


def symbol(name, ref, value, footprint, datasheet, descr, body, pins, ref_y, val_y, power=False, extra=""):
    p = "(power) " if power else ""
    hide_names = " hide" if power else ""
    lines = [
        f'  (symbol "{name}" {p}(pin_names (offset 1.016){hide_names}) {extra}(in_bom {"no" if power else "yes"}) '
        f'(on_board {"no" if power else "yes"})',
        f'    (property "Reference" "{ref}" (at 0 {f(ref_y)} 0) (effects (font (size 1.27 1.27))))',
        f'    (property "Value" "{value}" (at 0 {f(val_y)} 0) (effects (font (size 1.27 1.27))))',
        f'    (property "Footprint" "{footprint}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
        f'    (property "Datasheet" "{datasheet}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
        f'    (property "ki_description" "{descr}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
        f'    (symbol "{name}_0_1"',
        *[f"      {b}" for b in body],
        "    )",
        f'    (symbol "{name}_1_1"',
        *pins,
        "    )",
        "  )",
    ]
    return "\n".join(lines)


def rect(x1, y1, x2, y2):
    return f"(rectangle (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) (stroke (width 0.254) (type default)) (fill (type background)))"


def poly(*pts, fill="none"):
    p = " ".join(f"(xy {f(x)} {f(y)})" for x, y in pts)
    return f"(polyline (pts {p}) (stroke (width 0.254) (type default)) (fill (type {fill})))"


# Symbol pin positions are exported for gen_sch.py
DRV_PINS = [
    # left side: inputs and logic, top to bottom
    ("input", "EN/IN1", 1, "L", 10.16),
    ("input", "PH/IN2", 2, "L", 7.62),
    ("input", "nSLEEP", 3, "L", 5.08),
    ("open_collector", "nFAULT", 4, "L", 2.54),
    ("input", "VREF", 5, "L", 0),
    ("output", "IPROPI", 6, "L", -2.54),
    ("input", "IMODE", 7, "L", -5.08),
    ("input", "PMODE", 16, "L", -7.62),
    # right side: power and outputs
    ("power_in", "VM", 11, "R", 10.16),
    ("passive", "VCP", 12, "R", 7.62),
    ("passive", "CPH", 13, "R", 5.08),
    ("passive", "CPL", 14, "R", 2.54),
    ("output", "OUT1", 8, "R", -2.54),
    ("output", "OUT2", 10, "R", -5.08),
    # bottom: grounds
    ("power_in", "PGND", 9, "B", -2.54),
    ("power_in", "GND", 15, "B", 0),
    ("passive", "PAD", 17, "B", 2.54),
]

INA_PINS = [
    ("input", "IN+", 2, "L", 2.54),
    ("input", "IN-", 3, "L", -2.54),
    ("input", "REF1", 7, "L", -5.08),
    ("input", "REF2", 6, "L", -7.62),
    ("power_in", "VS", 5, "T", 0),
    ("power_in", "GND", 4, "B", 0),
    ("output", "OUT", 8, "R", 0),
    ("no_connect", "NC", 1, "R", -5.08),
]


def ic_pins(pins, half_w, top, bottom):
    out = []
    for kind, name, num, side, pos in pins:
        if side == "L":
            out.append(pin(kind, -half_w - 2.54, pos, 0, name, num))
        elif side == "R":
            out.append(pin(kind, half_w + 2.54, pos, 180, name, num))
        elif side == "T":
            out.append(pin(kind, pos, top + 2.54, 270, name, num))
        else:
            out.append(pin(kind, pos, bottom - 2.54, 90, name, num))
    return out


def write_symbols():
    syms = []
    syms.append(symbol(
        "DRV8874", "U", "DRV8874PWPR", "mdrv:HTSSOP-16-1EP_PWP",
        "https://www.ti.com/lit/ds/symlink/drv8874.pdf",
        "H-bridge motor driver 37 V 6 A with current sense output (IPROPI) and current regulation",
        [rect(-10.16, 12.7, 10.16, -10.16)], ic_pins(DRV_PINS, 10.16, 12.7, -10.16), 15.24, -15.24,
    ))
    syms.append(symbol(
        "INA240", "U", "INA240A1PWR", "mdrv:TSSOP-8_PW",
        "https://www.ti.com/lit/ds/symlink/ina240.pdf",
        "Current-sense amplifier with PWM rejection, -4 V to 80 V common mode, gain 20 (A1)",
        [rect(-7.62, 5.08, 7.62, -10.16)], ic_pins(INA_PINS, 7.62, 5.08, -10.16), 10.16, -15.24,
    ))
    two = [pin("passive", 0, 3.81, 270, "~", 1, 1.27), pin("passive", 0, -3.81, 90, "~", 2, 1.27)]
    syms.append(symbol("R", "R", "R", "mdrv:R_0603", "~", "Resistor",
                       [rect(-1.016, 2.54, 1.016, -2.54)], two, 3.81, -3.81,
                       extra="(pin_numbers hide) "))
    syms.append(symbol("R_Shunt", "R", "R_Shunt", "mdrv:R_2512", "~", "Current-sense shunt resistor",
                       [rect(-1.016, 2.54, 1.016, -2.54)], two, 3.81, -3.81,
                       extra="(pin_numbers hide) "))
    syms.append(symbol("C", "C", "C", "mdrv:C_0603", "~", "Capacitor",
                       [poly((-2.032, 0.762), (2.032, 0.762)), poly((-2.032, -0.762), (2.032, -0.762))],
                       [pin("passive", 0, 3.81, 270, "~", 1, 3.048), pin("passive", 0, -3.81, 90, "~", 2, 3.048)],
                       3.81, -3.81, extra="(pin_numbers hide) "))
    syms.append(symbol("CP", "C", "CP", "mdrv:CP_Radial_D8.0mm_P3.50mm", "~", "Polarised capacitor, pin 1 = +",
                       [poly((-2.032, 0.762), (2.032, 0.762)), poly((-2.032, -0.762), (2.032, -0.762)),
                        poly((-1.524, 1.778), (-0.508, 1.778)), poly((-1.016, 2.286), (-1.016, 1.27))],
                       [pin("passive", 0, 3.81, 270, "~", 1, 3.048), pin("passive", 0, -3.81, 90, "~", 2, 3.048)],
                       3.81, -3.81, extra="(pin_numbers hide) "))
    syms.append(symbol("D_TVS", "D", "D_TVS", "mdrv:D_SMB", "~", "Unidirectional TVS diode, pin 1 = cathode",
                       [poly((-1.27, 1.27), (1.27, 1.27)), poly((0, 1.27), (-1.27, -1.27), (1.27, -1.27), (0, 1.27)),
                        poly((-1.27, 1.27), (-1.778, 1.778))],
                       [pin("passive", 0, 3.81, 270, "K", 1, 2.54), pin("passive", 0, -3.81, 90, "A", 2, 2.54)],
                       3.81, -3.81, extra="(pin_names hide) "))
    for n, fpn in ((2, "TerminalBlock_1x02_P5.08mm"), (4, "PinHeader_1x04_P2.54mm"), (12, "PinHeader_1x12_P2.54mm")):
        h = n * 2.54 / 2
        pins = [pin("passive", -5.08, h - 1.27 - i * 2.54, 0, f"Pin_{i + 1}", i + 1, 3.81) for i in range(n)]
        syms.append(symbol(f"Conn_01x{n:02d}", "J", f"Conn_01x{n:02d}", f"mdrv:{fpn}", "~",
                           f"Connector, {n} pins", [rect(-1.27, h, 1.27, -h)], pins, h + 1.27, -h - 1.27))
    syms.append(symbol("MountingHole", "H", "MountingHole", "mdrv:MountingHole_3.2mm_M3", "~", "Mounting hole",
                       ["(circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))"],
                       [], 2.54, -2.54))
    syms.append(symbol("PWR_FLAG", "#FLG", "PWR_FLAG", "", "~", "Marks a net as driven by a power source (for ERC)",
                       [poly((0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27))],
                       [pin("power_out", 0, 0, 90, "pwr", 1, 0, hidden=True)], 3.81, 5.08, power=True,
                       extra="(pin_numbers hide) "))
    SYMLIB.write_text("(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n"
                      + "\n".join(syms) + "\n)\n")


def main():
    PRETTY.mkdir(parents=True, exist_ok=True)
    soic_like("HTSSOP-16-1EP_PWP", "TI PWP0016 HTSSOP-16 with thermal pad, land pattern from the DRV8874 datasheet",
              PWP, 8, ep=True)
    soic_like("TSSOP-8_PW", "TI PW0008A TSSOP-8, land pattern from the INA240 datasheet", PW, 4)
    chip("R_0603", "0603", "Resistor 0603 (1608 metric)")
    chip("C_0603", "0603", "Capacitor 0603 (1608 metric)")
    chip("R_2512", "2512", "Resistor 2512 (6332 metric), current shunt")
    smb()
    cp_radial()
    terminal()
    header(4)
    header(12)
    mounting_hole()
    write_symbols()
    print(f"wrote {len(list(PRETTY.glob('*.kicad_mod')))} footprints and {SYMLIB.name}")


if __name__ == "__main__":
    main()
