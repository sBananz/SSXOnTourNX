#!/bin/bash
# Compiler launcher for the generated code on Switch (GCN_RECOMP_C_LAUNCHER): CMake calls
# it as `clang_cc.sh <devkitA64 gcc> <arguments>`, and it compiles with Clang instead. The
# objects keep the AArch64 ABI and link with the rest, built by devkitA64's GCC. Clang's
# register allocation spills far less in the generated functions, which are very large.
# Options only GCC knows are dropped; newlib's headers come from devkitA64.
shift
CL=$(command -v clang-16 || command -v clang)
args=(--target=aarch64-none-elf -mcpu=cortex-a57 -isystem /opt/devkitpro/devkitA64/aarch64-none-elf/include)
for a in "$@"; do
  case "$a" in
    -mtp=*|-ftls-model=*|-mtune=*) ;;
    *) args+=("$a") ;;
  esac
done
exec "$CL" "${args[@]}"
