#!/usr/bin/env python3
"""Runs KiCad's DRC on the board and prints a summary (KiCad 7 Python API).

CI runs the full check with kicad-cli 8 (pcb drc --schematic-parity); this is
the same rule check for working locally.
"""
import re
import sys
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
board = pcbnew.LoadBoard(str(ROOT / "motor-driver-pcb.kicad_pcb"))
report = Path("/tmp/drc.rpt")
pcbnew.WriteDRCReport(board, str(report), pcbnew.EDA_UNITS_MILLIMETRES, True)
text = report.read_text()
for kind in sorted(set(re.findall(r"^\[([a-z_]+)\]", text, re.M))):
    print(kind, len(re.findall(rf"^\[{kind}\]", text, re.M)))
counts = re.findall(r"\*\* Found (\d+) ([^*]+?) \*\*", text)
errors = len(re.findall(r"Severity: error", text))
print("summary:", counts, "| errors:", errors)
sys.exit(1 if errors else 0)
