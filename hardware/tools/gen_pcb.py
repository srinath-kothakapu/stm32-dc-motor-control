#!/usr/bin/env python3
"""Builds the PCB (motor-driver-pcb.kicad_pcb) with KiCad's Python API.

The nets come from the netlist KiCad exports from the schematic, and every
footprint is linked to its schematic symbol, so KiCad's schematic parity
check can compare the two. Placement and routing are written out below by
hand (coordinates in mm from the top-left board corner).

Run with KiCad's Python:  python3 tools/gen_pcb.py  (needs kicad-cli on PATH)
"""

from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import pcbnew

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_sch  # noqa: E402  (for the symbol UUIDs)
import netlist  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "motor-driver-pcb"
LIB = str(ROOT / "lib" / "mdrv.pretty")
OX, OY = 100.0, 100.0          # board origin on the KiCad canvas
W, H = 70.0, 50.0              # board size

F, B = pcbnew.F_Cu, pcbnew.B_Cu


def P(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def mm(v):
    return pcbnew.ToMM(v)


# ------------------------------------------------------------------ placement
# ref: (x, y, rotation, which pad goes where) - the last entry makes the
# rotation explicit for two-pin parts: e.g. "1:top" means pad 1 above pad 2.
PLACE = {
    "J2": (5, 10, 0, None),            # motor terminal, wire entry from the left edge
    "J1": (5, 35, 0, None),            # supply terminal
    "D1": (11.6, 37.6, None, "1:top"),
    "C1": (18, 35, None, "1:bottom"),
    "C2": (25.0, 24.85, None, "1:top"),
    "C3": (27.0, 24.85, None, "2:top"),
    "C4": (30.55, 29.5, None, "1:left"),
    "U1": (35, 25, 180, None),
    "R1": (34, 13, None, "1:left"),
    "U2": (44, 13, 0, None),
    "C5": (49.2, 14.8, None, "1:top"),
    "R7": (50.5, 12.025, None, "1:left"),
    "C6": (56, 12.85, None, "1:top"),
    "R6": (50, 19.335, None, "1:top"),
    "R2": (54, 18.445, None, "1:top"),
    "R5": (40.0, 31.8, None, "1:top"),
    "R4": (41.8, 31.8, None, "1:top"),
    "R3": (43.6, 31.8, None, "1:bottom"),
    "R8": (24, 30.8, None, "1:top"),
    "R9": (24, 34.1, None, "1:top"),
    "C7": (26, 34.1, None, "1:top"),
    "J3": (65, 10, 0, None),
    "J4": (58, 38, 0, None),
    "H1": (3.5, 3.5, 0, None),
    "H2": (66.5, 3.5, 0, None),
    "H3": (3.5, 46.5, 0, None),
    "H4": (66.5, 46.5, 0, None),
}


REF_POS = {
    "U1": (35, 29.3), "U2": (44, 10.4), "R1": (34, 10.3), "C1": (18, 28.3), "C2": (25.0, 22.5),
    "C3": (27.4, 22.5), "C4": (30.55, 31.0), "R5": (40.0, 35.0), "R4": (41.8, 35.0), "R3": (43.6, 35.0),
    "R2": (56.2, 18.4), "R6": (48.6, 19.3), "C5": (47.7, 15.6), "R7": (50.5, 10.6), "C6": (57.6, 13.3),
    "R8": (25.7, 30.4), "R9": (22.6, 35.0), "C7": (27.8, 35.3), "D1": (14.3, 38.5), "J1": (5, 31.3),
    "J2": (5, 6.6), "J3": (65, 7.6), "J4": (58, 48.0),
}


def export_netlist() -> Path:
    out = Path(tempfile.gettempdir()) / f"{PROJECT}.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out),
                    str(ROOT / f"{PROJECT}.kicad_sch")], check=True, capture_output=True)
    return out


def pad_pos(fp, num):
    p = [q for q in fp.Pads() if q.GetNumber() == str(num) and q.IsOnLayer(F)][0].GetPosition()
    return mm(p.x) - OX, mm(p.y) - OY


def orient(fp, x, y, want):
    """try the four rotations until pad 1 sits where 'want' says"""
    num, side = want.split(":")
    other = "2" if num == "1" else "1"
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(P(x, y))
        a, b = pad_pos(fp, num), pad_pos(fp, other)
        ok = {"top": a[1] < b[1] - 0.1, "bottom": a[1] > b[1] + 0.1,
              "left": a[0] < b[0] - 0.1, "right": a[0] > b[0] + 0.1}[side]
        if ok and (side in ("top", "bottom")) == (abs(a[0] - b[0]) < 0.01):
            return
    raise SystemExit(f"no rotation puts pad {num} {side}")


def build_board():
    pins, comps = netlist.read(export_netlist())
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)

    # PCB nets get exactly the schematic names ("/VM"); the routing below uses the short names
    nets = {}
    for ref in pins:
        for net in pins[ref].values():
            key = net.lstrip("/")
            if key not in nets:
                ni = pcbnew.NETINFO_ITEM(board, net)
                board.Add(ni)
                nets[key] = ni

    fps = {}
    for ref, (value, fpid) in comps.items():
        if ref.startswith("#"):
            continue
        lib, name = fpid.split(":")
        fp = pcbnew.FootprintLoad(LIB, name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPath(pcbnew.KIID_PATH(f"/{gen_sch.uid('s', ref)}"))
        board.Add(fp)
        x, y, rot, want = PLACE[ref]
        if want:
            orient(fp, x, y, want)
        else:
            fp.SetOrientationDegrees(rot)
            fp.SetPosition(P(x, y))
        for pad in fp.Pads():
            net = pins.get(ref, {}).get(pad.GetNumber())
            if net:
                pad.SetNet(nets[net.lstrip("/")])
        fps[ref] = fp
        # reference designators: placed by hand where there is room, mounting holes hidden
        txt = fp.Reference()
        if ref in REF_POS:
            txt.SetPosition(P(*REF_POS[ref]))
            txt.SetTextAngleDegrees(0)
            txt.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
            txt.SetTextThickness(pcbnew.FromMM(0.12))
        elif ref.startswith("H"):
            txt.SetVisible(False)
    # U1 pins 9, 15 and 16 are tied straight to the thermal pad with traces; a
    # thermal-relief spoke from the pour next to the fine-pitch pins can't fit
    for pad in fps["U1"].Pads():
        if pad.GetNumber() in ("9", "15", "16"):
            pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
        # thermal pad and its vias: solid copper on both layers, no relief spokes, so the heat gets out
        if pad.GetNumber() == "17":
            pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    return board, fps, nets


# ------------------------------------------------------------------ routing
# (net, width, layer, [points]); a via is ("via", net, x, y)
PWR = 1.5
ROUTES = [
    # --- VM: terminal -> TVS -> bulk -> trunk -> bypass, charge pump cap, VM pin
    ("VM", PWR, F, [(5, 35), (22, 35), (22, 24.025)]),
    ("VM", 1.2, F, [(22, 24.025), (25.0, 24.025)]),
    ("VM", 0.8, F, [(25.0, 24.025), (27.0, 24.025)]),
    ("VM", 0.4, F, [(27.0, 24.025), (32.1, 24.025)]),                    # narrow next to VCP
    ("VM", 0.3, F, [(22, 29.975), (24.0, 29.975)]),                       # supply divider
    # --- OUT2: pin 10 -> motor terminal 2
    ("OUT2", 0.4, F, [(32.1, 23.375), (30.8, 23.375), (29.8, 22.375)]),
    ("OUT2", 1.2, F, [(29.8, 22.375), (29.8, 16.3), (28.58, 15.08), (5, 15.08)]),
    # --- OUT1: pin 8 -> shunt (R1 pad 2)
    ("OUT1", 0.4, F, [(37.9, 22.725), (38.4, 22.725), (39.0, 22.125), (39.0, 21.5)]),
    ("OUT1", 1.0, F, [(39.0, 21.5), (39.0, 16.3), (36.95, 16.3), (36.95, 14.0)]),
    # --- MOT_A: shunt (R1 pad 1) -> motor terminal 1
    ("MOT_A", 1.2, F, [(31.05, 13.0), (29.6, 13.0), (28.1, 11.5), (6.5, 11.5), (5, 10)]),
    # --- Kelvin sense: IN+ straight to the shunt pad, IN- on the bottom under the shunt
    ("OUT1", 0.25, F, [(41.1, 12.675), (37.4, 12.675)]),
    ("MOT_A", 0.25, F, [(41.1, 13.325), (39.8, 13.325)]),
    ("via", "MOT_A", 39.8, 13.325),
    ("MOT_A", 0.25, B, [(39.8, 13.325), (32.6, 13.0)]),
    ("via", "MOT_A", 32.6, 13.0),
    ("MOT_A", 0.25, F, [(32.6, 13.0), (31.4, 13.0)]),
    # --- grounds of U1 into the thermal pad
    ("GND", 0.3, F, [(32.6, 22.725), (33.9, 22.725), (33.9, 23.5)]),
    ("GND", 0.3, F, [(32.6, 26.625), (33.9, 26.625)]),
    ("GND", 0.3, F, [(32.6, 27.275), (33.6, 27.275), (34.2, 26.6)]),
    # --- charge pump
    ("VCP", 0.25, F, [(32.1, 24.675), (28.2, 24.675), (27.2, 25.675)]),
    ("CPH", 0.25, F, [(32.1, 25.325), (30.2, 25.325), (29.725, 25.8), (29.725, 29.5)]),
    ("CPL", 0.25, F, [(32.1, 25.975), (30.95, 25.975), (30.95, 29.075), (31.375, 29.5)]),
    # --- logic to the NUCLEO header, fanned out so nothing crosses
    ("IPROPI", 0.25, F, [(37.9, 24.025), (41.0, 24.025), (41.0, 17.62), (65, 17.62)]),
    ("NFAULT", 0.25, F, [(37.9, 25.325), (42.0, 25.325), (42.0, 20.16), (65, 20.16)]),
    ("NSLEEP", 0.25, F, [(37.9, 25.975), (43.0, 25.975), (43.0, 22.7), (65, 22.7)]),
    ("PH", 0.25, F, [(37.9, 26.625), (44.0, 26.625), (44.0, 25.24), (65, 25.24)]),
    ("EN", 0.25, F, [(37.9, 27.275), (45.0, 27.275), (45.0, 27.78), (65, 27.78)]),
    # --- IMODE and VREF drop to the bottom and come up at their resistors
    ("IMODE", 0.25, F, [(37.9, 23.375), (40.0, 23.375)]),
    ("via", "IMODE", 40.0, 23.375),
    ("IMODE", 0.25, B, [(40.0, 23.375), (40.0, 29.9)]),
    ("via", "IMODE", 40.0, 29.9),
    ("IMODE", 0.25, F, [(40.0, 29.9), (40.0, 30.975)]),
    ("VREF", 0.25, F, [(37.9, 24.675), (40.9, 24.675)]),
    ("via", "VREF", 40.9, 24.675),
    ("VREF", 0.25, B, [(40.9, 24.675), (40.9, 29.9)]),
    ("via", "VREF", 40.9, 29.9),
    ("VREF", 0.25, F, [(40.9, 29.9), (41.8, 30.975), (43.6, 30.975)]),
    # --- INA240 supply, references and output
    ("+3V3", 0.3, F, [(46.9, 13.975), (49.2, 13.975), (50.3, 13.975), (50.6, 14.6)]),
    ("+3V3", 0.25, F, [(46.9, 12.675), (48.2, 12.675), (48.2, 13.975)]),
    ("GND", 0.25, F, [(46.4, 13.325), (43.0, 13.325), (42.35, 13.975), (41.6, 13.975)]),  # REF2 to GND pin
    ("GND", 0.3, F, [(40.6, 13.975), (39.9, 14.7)]),
    ("ISENSE_RAW", 0.25, F, [(46.9, 12.025), (49.675, 12.025)]),
    ("ISENSE", 0.25, F, [(51.325, 12.025), (58, 12.025), (61, 15.08), (65, 15.08)]),
    # --- +3V3 distribution: bottom trunk from the header, and along the right edge to the encoder
    ("via", "+3V3", 50.6, 14.6),
    ("+3V3", 0.4, B, [(65, 12.54), (62.5, 12.54), (62.5, 15.9), (51.2, 15.9), (51.2, 15.2), (50.6, 14.6)]),
    ("+3V3", 0.4, B, [(51.2, 15.9), (51.2, 18.51)]),
    ("via", "+3V3", 51.2, 18.51),
    ("+3V3", 0.3, F, [(50.0, 18.51), (51.2, 18.51)]),
    ("+3V3", 0.4, B, [(51.2, 18.51), (51.2, 33.8), (43.6, 33.8)]),
    ("via", "+3V3", 43.6, 33.8),
    ("+3V3", 0.3, F, [(43.6, 32.625), (43.6, 33.8)]),
    ("+3V3", 0.4, F, [(65, 12.54), (67.5, 12.54), (67.5, 43.08), (58, 43.08)]),
    # --- supply voltage divider -> header (bottom)
    ("VBUS_SNS", 0.25, F, [(24, 31.625), (24, 33.275), (26, 33.275), (27.3, 33.275)]),
    ("via", "VBUS_SNS", 27.3, 33.275),
    ("VBUS_SNS", 0.25, B, [(27.3, 33.275), (27.3, 36.6), (62.5, 36.6), (62.5, 30.32), (65, 30.32)]),
    # --- encoder pass-through
    ("ENC_A", 0.25, F, [(65, 32.86), (60.5, 32.86), (58, 35.36), (58, 38)]),
    ("ENC_B", 0.25, F, [(65, 35.4), (61.5, 35.4), (61.5, 39.04), (60, 40.54), (58, 40.54)]),
    # --- local ground connections and stitching to the bottom pour
    ("GND", 1.2, F, [(11.6, 39.75), (9.5, 40.08), (5, 40.08)]),
    ("GND", 0.3, F, [(25.0, 25.675), (25.0, 26.9)]),
    ("GND", 0.3, F, [(40.0, 32.625), (40.0, 33.8)]),
    ("GND", 0.3, F, [(41.8, 32.625), (41.8, 33.8)]),
    ("GND", 0.3, F, [(49.2, 15.625), (49.2, 16.8)]),
    ("GND", 0.3, F, [(56, 13.675), (56, 14.9)]),
    ("GND", 0.3, F, [(54, 19.27), (55.3, 19.27)]),
    ("GND", 0.3, F, [(24, 34.925), (25, 36.1), (26, 34.925)]),
]
GND_VIAS = [(39.9, 14.7), (25.0, 26.9), (40.0, 33.8), (41.8, 33.8), (49.2, 16.8), (56, 14.9), (55.3, 19.27),
            (25, 36.1), (13, 27), (20, 8), (45, 5), (55, 7), (56, 30), (35, 34), (48, 40), (30, 44),
            (12, 46), (20, 41), (30, 9), (47, 30),
            # one via in each channel between the logic traces, so the pour there stays and shields them
            (60, 18.89), (60, 21.43), (60, 23.97), (60, 26.51)]


def add_routes(board, nets):
    for r in ROUTES:
        if r[0] == "via":
            _, net, x, y = r
            add_via(board, nets[net], x, y)
            continue
        net, width, layer, pts = r
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(P(x1, y1))
            t.SetEnd(P(x2, y2))
            t.SetWidth(pcbnew.FromMM(width))
            t.SetLayer(layer)
            t.SetNet(nets[net])
            board.Add(t)
    for x, y in GND_VIAS:
        add_via(board, nets["GND"], x, y)


def add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(P(x, y))
    v.SetWidth(pcbnew.FromMM(0.6))
    v.SetDrill(pcbnew.FromMM(0.3))
    v.SetNet(net)
    board.Add(v)


def add_outline_and_zones(board, nets):
    corners = [(0, 0), (W, 0), (W, H), (0, H)]
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(x1, y1))
        s.SetEnd(P(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        board.Add(s)
    for layer in (F, B):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets["GND"])
        z.SetLocalClearance(pcbnew.FromMM(0.3))
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetThermalReliefGap(pcbnew.FromMM(0.3))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        poly = z.Outline()
        poly.NewOutline()
        for x, y in corners:
            poly.Append(P(x, y).x, P(x, y).y)
        board.Add(z)


def add_text(board, txt, x, y, size=1.0, layer=pcbnew.F_SilkS, just=None):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(txt)
    t.SetPosition(P(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(size * 0.15))
    if just == "left":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif just == "right":
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    board.Add(t)


def add_silk(board):
    add_text(board, "motor-driver-pcb rev A", 35, 48.3, 1.0)
    add_text(board, "DRV8874 + INA240", 35, 46.6, 0.8)
    add_text(board, "+12V", 11.0, 31.3, 0.8)
    add_text(board, "GND", 11.6, 43.3, 0.8)
    add_text(board, "M1", 11.2, 9.0, 0.8)
    add_text(board, "M2", 11.2, 17.0, 0.8)
    names = ["GND", "3V3", "ISNS", "IPRP", "nFLT", "nSLP", "PH", "EN", "VBUS", "ENCA", "ENCB", "GND"]
    for i, n in enumerate(names):
        add_text(board, n, 66.8, 10 + i * 2.54, 0.8, just="left")
    for i, n in enumerate(["A", "B", "3V3", "GND"]):
        add_text(board, n, 56.5, 38 + i * 2.54, 0.8, just="right")


def main():
    board, fps, nets = build_board()
    add_outline_and_zones(board, nets)
    add_routes(board, nets)
    add_silk(board)
    out = ROOT / f"{PROJECT}.kicad_pcb"
    pcbnew.SaveBoard(str(out), board)
    # the zone filler needs a board that was loaded from a file (it crashes on a fresh BOARD())
    board = pcbnew.LoadBoard(str(out))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(out), board)
    print(f"wrote {out.name}: {len(fps)} footprints, {len(board.GetTracks())} tracks and vias")


if __name__ == "__main__":
    main()
