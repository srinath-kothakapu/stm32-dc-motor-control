#!/usr/bin/env python3
"""Bill of materials from the schematic netlist: bom.csv and docs/bom.md."""

import csv
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design  # noqa: E402
import netlist  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# manufacturer part numbers where the value alone is not enough to order
MPN = {
    "DRV8874PWPR": "Texas Instruments DRV8874PWPR",
    "INA240A1PWR": "Texas Instruments INA240A1PWR",
    "SMBJ24A": "Littelfuse SMBJ24A",
    "10m 1W 1%": "e.g. Vishay WSL2512R0100FEA",
}


def main():
    net = Path(tempfile.gettempdir()) / "motor-driver-pcb.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net),
                    str(ROOT / "motor-driver-pcb.kicad_sch")], check=True, capture_output=True)
    _, comps = netlist.read(net)
    groups = defaultdict(list)
    for ref, (value, fp) in comps.items():
        if ref.startswith(("#", "H")):
            continue
        groups[(value, fp.split(":")[1])].append(ref)

    def key(item):
        refs = item[1]
        return (refs[0].rstrip("0123456789"), int(refs[0].lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")))

    rows = []
    for (value, fp), refs in sorted(groups.items(), key=key):
        refs.sort(key=lambda r: (r.rstrip("0123456789"), int(r.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))))
        desc = "; ".join(sorted({design.PARTS[r][3] for r in refs}))
        rows.append([", ".join(refs), len(refs), value, fp, MPN.get(value, ""), desc])

    with open(ROOT / "bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["References", "Qty", "Value", "Footprint", "Part number", "Purpose"])
        w.writerows(rows)
    md = ["| References | Qty | Value | Footprint | Part number | Purpose |", "|---|---|---|---|---|---|"]
    md += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |" for r in rows]
    (ROOT / "docs" / "bom.md").write_text("\n".join(md) + "\n")
    print(f"{sum(r[1] for r in rows)} parts in {len(rows)} lines (plus 4 mounting holes)")


if __name__ == "__main__":
    main()
