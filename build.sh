#!/bin/sh
# Build the application only. Never sign, package, connect or flash.
set -eu
umask 077
cd "$(dirname "$0")/firmware"
[ "$#" -le 1 ] && [ "${1-release}" = release ] || { echo 'Usage: ./build.sh [release]' >&2; exit 2; }
[ -d vendor/SDK ] || { echo 'Run ./firmware/prepare.sh /path/to/EPD-nRF5 first' >&2; exit 1; }
if [ -z "${ARM_BIN:-}" ]; then
  gcc=$(command -v arm-none-eabi-gcc) || { echo 'Set ARM_BIN to the Arm toolchain bin directory' >&2; exit 1; }
  ARM_BIN=$(dirname "$gcc")
fi
out=_build-release
mkdir -p "$out"
../.venv/bin/python provision.py release "$out" --driver
rm -f "$out/nrf52811_xxaa/EPD_service.c.o" "$out/nrf52811_xxaa/guarded_dfu.c.o" \
      "$out/nrf52811_xxaa.out" "$out/nrf52811_xxaa.bin" "$out/nrf52811_xxaa.hex"
make -j6 GNU_INSTALL_ROOT="$(cd "$ARM_BIN" && pwd)/" OUTPUT_DIRECTORY="$out" default
../.venv/bin/python ../verify.py
