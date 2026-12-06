#!/usr/bin/env python3
"""Checks my footprints against the datasheet numbers and against the symbols.

- pad count, pitch, pad size, row spacing and thermal pad size as in the
  datasheet land pattern
- the package leads land on the pads: toe and heel overlap with the minimum
  and maximum lead span from the package drawing
- the gap between neighbouring pads is at least the 0.2 mm board clearance
- every symbol pin has a pad and every copper pad has a symbol pin

Needs KiCad's Python module (pcbnew). Exit code 1 if anything is off.
"""

import re
import sys
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_lib as L  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LIB = str(ROOT / "lib" / "mdrv.pretty")
MM = 1e6
fails = []


def check(name, ok, msg):
    print(f"{'ok  ' if ok else 'FAIL'}  {name}: {msg}")
    if not ok:
        fails.append(name)


def pads(fp):
    out = {}
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and not p.IsOnLayer(pcbnew.F_Cu):
            continue  # paste-only apertures
        out.setdefault(p.GetNumber(), []).append(p)
    return out


def check_gullwing(fpname, d, n_pins, lead_span_min, lead_span_max, lead_len_min, lead_len_max):
    fp = pcbnew.FootprintLoad(LIB, fpname)
    pd = pads(fp)
    sig = [pd[str(i)][0] for i in range(1, n_pins + 1)]
    ys = sorted({round(p.GetPosition().y / MM, 4) for p in sig})
    pitch = round(min(b - a for a, b in zip(ys, ys[1:])), 4)
    check(fpname, abs(pitch - d["pitch"]) < 1e-6, f"pitch {pitch} mm (datasheet {d['pitch']})")
    size = sig[0].GetSize()
    check(fpname, abs(size.x / MM - d["pad_l"]) < 1e-6 and abs(size.y / MM - d["pad_w"]) < 1e-6,
          f"pad {size.x / MM} x {size.y / MM} mm (datasheet {d['pad_l']} x {d['pad_w']})")
    xs = sorted({round(p.GetPosition().x / MM, 4) for p in sig})
    span = round(xs[-1] - xs[0], 4)
    check(fpname, abs(span - d["row_span"]) < 1e-6, f"row spacing {span} mm (datasheet {d['row_span']})")
    gap = pitch - d["pad_w"]
    check(fpname, gap >= 0.2 - 1e-9, f"gap between pads {gap:.2f} mm (board clearance 0.2)")
    outer = span / 2 + d["pad_l"] / 2
    inner = span / 2 - d["pad_l"] / 2
    toe_min = outer - lead_span_max / 2
    heel = (lead_span_min / 2 - lead_len_max) - inner  # how far the pad reaches in past the lead heel
    check(fpname, toe_min >= 0.15, f"pad reaches {toe_min:.2f} mm beyond the longest lead tip")
    check(fpname, heel >= 0.1, f"pad reaches {heel:.2f} mm in past the heel of the longest lead")
    # pin 1 top left, counter-clockwise numbering
    p1, pn = pd["1"][0].GetPosition(), pd[str(n_pins)][0].GetPosition()
    check(fpname, p1.x < 0 and p1.y < 0 and pn.x > 0 and pn.y < 0, "pin 1 top left, last pin top right")
    return fp, pd


def symbol_pin_numbers(symbol):
    text = (ROOT / "lib" / "mdrv.kicad_sym").read_text()
    start = text.index(f'(symbol "{symbol}"')
    end = text.find('\n  (symbol "', start + 10)
    block = text[start:end if end > 0 else len(text)]
    return set(re.findall(r'\(number "([^"]+)"', block))


def main():
    fp, pd = check_gullwing("HTSSOP-16-1EP_PWP", L.PWP, 16, 6.2, 6.6, 0.5, 0.75)
    ep = pd["17"]
    smd_ep = [p for p in ep if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD][0]
    s = smd_ep.GetSize()
    check("HTSSOP-16-1EP_PWP", abs(s.x / MM - L.PWP["ep_w"]) < 1e-6 and abs(s.y / MM - L.PWP["ep_l"]) < 1e-6,
          f"thermal pad {s.x / MM} x {s.y / MM} mm (datasheet {L.PWP['ep_w']} x {L.PWP['ep_l']})")
    vias = [p for p in ep if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    check("HTSSOP-16-1EP_PWP", len(vias) == 6, f"{len(vias)} thermal vias on a {L.PWP['via_grid']} mm grid")
    inner = L.PWP["row_span"] / 2 - L.PWP["pad_l"] / 2
    clear = inner - L.PWP["ep_w"] / 2
    check("HTSSOP-16-1EP_PWP", clear >= 0.2, f"thermal pad to signal pads {clear:.2f} mm")
    check_gullwing("TSSOP-8_PW", L.PW, 8, 6.2, 6.6, 0.5, 0.75)

    pairs = [("DRV8874", "HTSSOP-16-1EP_PWP"), ("INA240", "TSSOP-8_PW"), ("R", "R_0603"), ("C", "C_0603"),
             ("R_Shunt", "R_2512"), ("CP", "CP_Radial_D8.0mm_P3.50mm"), ("D_TVS", "D_SMB"),
             ("Conn_01x02", "TerminalBlock_1x02_P5.08mm"), ("Conn_01x04", "PinHeader_1x04_P2.54mm"),
             ("Conn_01x12", "PinHeader_1x12_P2.54mm")]
    for sym, fpn in pairs:
        sp = symbol_pin_numbers(sym)
        fpp = set(pads(pcbnew.FootprintLoad(LIB, fpn))) - {""}
        check(f"{sym} -> {fpn}", sp == fpp, f"symbol pins {sorted(sp, key=int)} = pads {sorted(fpp, key=int)}"
              if sp == fpp else f"symbol {sorted(sp)} vs pads {sorted(fpp)}")

    print(f"\n{len(fails)} problems")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
