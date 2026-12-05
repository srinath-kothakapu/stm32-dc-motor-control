#!/bin/sh
# Fetch the CMSIS headers and the startup file at fixed versions.
set -e
mkdir -p cmsis
cd cmsis
[ -d cmsis_device_f4 ] || git clone --depth 1 --branch v2.6.12 https://github.com/STMicroelectronics/cmsis_device_f4
[ -d CMSIS_5 ] || git clone --depth 1 --branch 5.9.0 --filter=blob:none --sparse https://github.com/ARM-software/CMSIS_5 \
  && (cd CMSIS_5 && git sparse-checkout set CMSIS/Core/Include)
