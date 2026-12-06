#!/usr/bin/env python3
"""Draws the schematic (motor-driver-pcb.kicad_sch) from tools/design.py.

Every pin gets a short wire and a net label; the symbols are grouped by
function on an A3 sheet, with the design calculations as notes.
"""

from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "motor-driver-pcb"
NS = uuid.UUID("6f1c2a52-4b7e-4c3e-9a51-2d0f8f9c1e01")  # fixed, so the files are reproducible


def uid(*parts) -> str:
    return str(uuid.uuid5(NS, "/".join(map(str, parts))))


ROOT_UUID = uid("root")


def f(x: float) -> str:
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ---------------------------------------------------------------- library

def read_symbols() -> dict[str, str]:
    """name -> full (symbol ...) block from lib/mdrv.kicad_sym"""
    text = (ROOT / "lib" / "mdrv.kicad_sym").read_text()
    out, i = {}, 0
    while True:
        m = re.compile(r'\n  \(symbol "([^"]+)"').search(text, i)
        if not m:
            return out
        depth, j = 0, m.start() + 3
        while True:
            c = text[j]
            depth += c == "("
            depth -= c == ")"
            j += 1
            if depth == 0:
                break
        out[m.group(1)] = text[m.start() + 3:j]
        i = j


def symbol_pins(block: str) -> dict[str, tuple[float, float, int]]:
    """pin number -> (x, y, rotation) of the connection point, symbol coordinates (y up)"""
    pins = {}
    for m in re.finditer(r'\(pin \w+ line \(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(number "([^"]+)"', block):
        pins[m.group(4)] = (float(m.group(1)), float(m.group(2)), int(m.group(3)))
    return pins


# ---------------------------------------------------------------- placement (mm, A3, 2.54 grid)

G = 2.54
# positions in grid units of 2.54 mm (A4 sheet)
PLACE = {
    # power input
    "J1": (10, 14), "D1": (16, 14), "C1": (21, 14), "C2": (26, 14),
    # motor driver
    "U1": (46, 34), "C3": (60, 14), "C4": (68, 14),
    "R2": (32, 52), "R3": (37, 52), "R4": (42, 52), "R5": (47, 52), "R6": (52, 52),
    # current sense
    "J2": (10, 30), "R1": (72, 30), "U2": (84, 30), "R7": (96, 30), "C6": (101, 30), "C5": (84, 16),
    # supply measurement
    "R8": (16, 52), "R9": (21, 52), "C7": (26, 52),
    # connectors to the controller and encoder
    "J3": (104, 46), "J4": (104, 64),
    # mounting holes
    "H1": (66, 62), "H2": (69, 62), "H3": (72, 62), "H4": (75, 62),
}
FLAGS = {"VM": (30, 8), "GND": (34, 8), "+3V3": (38, 8)}

TITLES = [
    (6, 8, "Supply input and protection"), (6, 24, "Motor"), (40, 8, "H-bridge DRV8874 and charge pump"),
    (68, 10, "Current sense (Kelvin to the shunt)"), (98, 38, "To NUCLEO-F446RE"), (98, 59, "Encoder"),
    (28, 46, "Current limit, IMODE, nFAULT"), (10, 46, "Supply voltage sense"), (64, 58, "Mounting holes"),
]

NOTES = [
    (10, 68, "Current sense: INA240A1 at 3.3 V, REF1 = VS, REF2 = GND  ->  1.65 V + 0.2 V/A  (10 mOhm x 20)"),
    (10, 69.5, "DRV8874 current limit: VREF = 3.3 V x 27k / 29.2k = 3.05 V, ITRIP = VREF / (1.5k x 450 uA/A) = 4.5 A"),
    (10, 71, "IMODE = 20k: cycle-by-cycle chopping with auto retry.  PMODE = GND: PH/EN mode"),
    (10, 72.5, "Supply sense: VM x 6.8k / 53.8k = 0.126 x VM  (1.52 V at 12 V, 26 V full scale)"),
    (10, 74, "TVS SMBJ24A clamps at 38.9 V, below the 40 V absolute maximum of the DRV8874; bulk capacitor rated 50 V"),
]


def snap(v: float) -> float:
    return round(v / G) * G


def main():
    syms = read_symbols()
    used = sorted({p[0] for p in design.PARTS.values()} | {"PWR_FLAG"})
    lib_blocks = []
    for name in used:
        b = syms[name]
        lib_blocks.append(b.replace(f'(symbol "{name}"', f'(symbol "mdrv:{name}"', 1))

    items: list[str] = []

    def wire(x1, y1, x2, y2):
        items.append(f'  (wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) (stroke (width 0) (type default)) '
                     f'(uuid {uid("w", x1, y1, x2, y2)}))')

    def label(net, x, y, side):
        rot, just = {"L": (180, "right"), "R": (0, "left"), "U": (90, "left"), "D": (270, "right")}[side]
        items.append(f'  (label "{net}" (at {f(x)} {f(y)} {rot}) (fields_autoplaced) '
                     f'(effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {uid("l", net, x, y)}))')

    def place_symbol(ref, libname, value, footprint, x, y, pins_nets, no_connects=()):
        block = syms[libname]
        pins = symbol_pins(block)
        is_flag = libname == "PWR_FLAG"
        props = [
            f'    (property "Reference" "{ref}" (at {f(x + 3.81)} {f(y - 1.27)} 0) '
            f'(effects (font (size 1.27 1.27)){" hide" if is_flag else ""} (justify left)))',
            f'    (property "Value" "{value}" (at {f(x + 3.81)} {f(y + 1.27)} 0) '
            f'(effects (font (size 1.27 1.27)) (justify left)))',
            f'    (property "Footprint" "{("mdrv:" + footprint) if footprint else ""}" (at {f(x)} {f(y)} 0) '
            f'(effects (font (size 1.27 1.27)) hide))',
            f'    (property "Datasheet" "~" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))',
        ]
        if ref.startswith(("U",)):
            props[0] = props[0].replace(f"(at {f(x + 3.81)} {f(y - 1.27)} 0)", f"(at {f(x)} {f(y - 16.51)} 0)")
            props[1] = props[1].replace(f"(at {f(x + 3.81)} {f(y + 1.27)} 0)", f"(at {f(x + 12.7)} {f(y + 20.32)} 0)")
        pin_lines = [f'    (pin "{n}" (uuid {uid("p", ref, n)}))' for n in pins]
        items.append("\n".join([
            f'  (symbol (lib_id "mdrv:{libname}") (at {f(x)} {f(y)} 0) (unit 1)',
            f'    (in_bom {"no" if is_flag or libname == "MountingHole" else "yes"}) '
            f'(on_board {"no" if is_flag else "yes"}) (dnp no)',
            f"    (uuid {uid('s', ref)})",
            *props,
            *pin_lines,
            f'    (instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))',
            "  )",
        ]))
        for num, (px, py, rot) in pins.items():
            ax, ay = x + px, y - py  # symbol y is up, sheet y is down
            if num in map(str, no_connects):
                continue  # the pin's type is "no connect" already; a flag on it only makes ERC warn
            net = pins_nets.get(int(num) if num.isdigit() else num)
            if net is None:
                raise SystemExit(f"{ref} pin {num} has no net")
            # the pin body points in direction rot; the wire goes the other way
            dx, dy, side = {0: (-G, 0, "L"), 180: (G, 0, "R"), 90: (0, G, "D"), 270: (0, -G, "U")}[rot]
            wire(ax, ay, ax + dx, ay + dy)
            label(net, ax + dx, ay + dy, side)

    for ref, (libname, value, fp, _d) in design.PARTS.items():
        x, y = PLACE[ref]
        place_symbol(ref, libname, value, fp, snap(x * G), snap(y * G), design.NETS.get(ref, {}), design.NO_CONNECT.get(ref, ()))
    for i, (net, (x, y)) in enumerate(FLAGS.items(), 1):
        place_symbol(f"#FLG0{i}", "PWR_FLAG", "PWR_FLAG", "", snap(x * G), snap(y * G), {1: net})

    for x, y, t in NOTES:
        items.append(f'  (text "{t}" (at {f(round(x * G, 2))} {f(round(y * G, 2))} 0) '
                     f'(effects (font (size 1.27 1.27)) (justify left bottom)) (uuid {uid("t", t)}))')
    for x, y, t in TITLES:
        items.append(f'  (text "{t}" (at {f(snap(x * G))} {f(snap(y * G))} 0) '
                     f'(effects (font (size 1.778 1.778) (thickness 0.3556) bold) (justify left bottom)) '
                     f'(uuid {uid("h", t)}))')

    head = "\n".join([
        "(kicad_sch (version 20230121) (generator eeschema)",
        f"  (uuid {ROOT_UUID})",
        '  (paper "A4")',
        '  (title_block (title "Motor driver board: DRV8874 + INA240") (date "2026-12-06") (rev "A")',
        '    (company "Srinath Reddy Kothakapu") (comment 1 "github.com/srinath-kothakapu/stm32-dc-motor-control (hardware)"))',
        "  (lib_symbols",
        *["    " + b.replace("\n", "\n  ") for b in lib_blocks],
        "  )",
    ])
    tail = '  (sheet_instances (path "/" (page "1")))\n)\n'
    (ROOT / f"{PROJECT}.kicad_sch").write_text(head + "\n" + "\n".join(items) + "\n" + tail)
    print(f"wrote {PROJECT}.kicad_sch with {len(design.PARTS)} parts")


if __name__ == "__main__":
    main()
