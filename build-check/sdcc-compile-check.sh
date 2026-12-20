#!/bin/sh
# Optional compile check with SDCC (not the Keil toolchain the project was written for).
# Uses a one-line shim so Keil's <reg52.h> resolves to SDCC's <8052.h>.
# This only shows the source compiles and links; it does NOT test behaviour or hardware.
set -e
cd "$(dirname "$0")"
mkdir -p out
sdcc -mmcs51 -I. ../src/alarm_system.c -o out/alarm_system.ihx
