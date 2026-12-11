#!/bin/sh
# Rebuild and boot for N seconds, logging to $LOG. Usage: tools/run.sh SECONDS [args...]
S=${LOG:-run.log}; T=$1; shift
cd "$(dirname "$0")/.." && ninja -C build > build/ninja.log 2>&1 || { grep -E "error|FAILED" build/ninja.log | head -20; exit 1; }
cd build && timeout "$T" ./ssxot.exe --no-input-log "$@" > "$S" 2>&1; echo "exit $?"
