#!/usr/bin/env bash
# Regenerates everything from the scripts: library, schematic, board, checks and outputs.
# Needs KiCad 7 or 8 (kicad-cli and its Python module) and rsvg-convert for the images.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${KICAD_PYTHON:-/usr/bin/python3}

python3 tools/gen_lib.py
python3 tools/gen_sch.py
$PY tools/check_footprints.py
$PY tools/gen_pcb.py
$PY tools/drc.py
python3 tools/bom.py

# fabrication files
rm -rf fab && mkdir -p fab
kicad-cli pcb export gerbers -l F.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts -o fab/ motor-driver-pcb.kicad_pcb
kicad-cli pcb export drill --format excellon --excellon-separate-th -o fab/ motor-driver-pcb.kicad_pcb
kicad-cli pcb export pos --format csv --units mm --side front -o fab/motor-driver-pcb-pos.csv motor-driver-pcb.kicad_pcb
cp bom.csv fab/
(cd fab && zip -q -r ../motor-driver-pcb-fab.zip .)

# documentation
kicad-cli sch export pdf -o docs/schematic.pdf motor-driver-pcb.kicad_sch
pdftoppm -r 110 -png -singlefile docs/schematic.pdf docs/schematic
kicad-cli pcb export svg -l F.Cu,F.SilkS,F.Mask,Edge.Cuts --page-size-mode 2 --exclude-drawing-sheet -o /tmp/top.svg motor-driver-pcb.kicad_pcb
kicad-cli pcb export svg -l B.Cu,B.SilkS,B.Mask,Edge.Cuts --page-size-mode 2 --exclude-drawing-sheet -m -o /tmp/bottom.svg motor-driver-pcb.kicad_pcb
rsvg-convert -b white -w 1400 /tmp/top.svg -o docs/pcb_top.png
rsvg-convert -b white -w 1400 /tmp/bottom.svg -o docs/pcb_bottom.png
echo "done"
