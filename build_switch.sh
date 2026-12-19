#!/usr/bin/env bash
# SSXOT -- build SSX On Tour for the Nintendo Switch from your own GameCube disc image.
#
#   ./build_switch.sh                        # the image in the repo root
#   ISO="/path/SSX On Tour.iso" ./build_switch.sh
#
# Runs the devkitPro toolchain in Docker (devkitpro/devkita64: libnx, SDL2, Mesa EGL/GLES,
# Python, CMake, Ninja). Set DEVKITPRO to an install with the switch-sdl2 portlib to use it
# instead. SWITCH_JOBS limits parallel compiles (the generated C is memory-hungry).
#
# Result: dist/switch/ssxot/ssxot.nro. Copy the ssxot folder to sdmc:/switch/ and put your
# disc image in sdmc:/switch/ssxot/rom/. Start it from a game (hold R), not the album.
# Players don't need this: the web installer (SSXOnTourNX-installer) makes the same folder
# from their disc image with the released ssxot.nro.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
ISO="${ISO:-$(ls "$ROOT"/*.iso 2>/dev/null | head -1)}"
[ -f "$ISO" ] || { echo "No disc image: put your GXOE69 .iso in $ROOT or set ISO=."; exit 1; }
[ -f gcn-recomp/CMakeLists.txt ] || tools/setup.sh
JOBS="${SWITCH_JOBS:-$(nproc)}"
# SWITCH_CMAKE_ARGS: more -D options for the configure (they stay in the cache after).
# Paths as the container sees them: the repo at /src, the image's folder at /iso.
ISO_DIR="$(cd "$(dirname "$ISO")" && pwd)"
ISO_NAME="$(basename "$ISO")"

# SWITCH_CLANG=1: compile the generated code with Clang 16 (installed in the container),
# through tools/clang_cc.sh; SWITCH_CLANG=0 goes back to GCC for it. Measured: the race ran
# 6% slower than with GCC 15 (15.65 against 16.67 fps), though Clang spilled less.
CLANG_SETUP=''
case "${SWITCH_CLANG:-}" in
  1) CLANG_SETUP='command -v clang-16 >/dev/null || { apt-get update -qq && apt-get install -y -qq clang-16 >/dev/null; }
'
     SWITCH_CMAKE_ARGS="${SWITCH_CMAKE_ARGS:-} -DGCN_RECOMP_C_LAUNCHER=/src/tools/clang_cc.sh" ;;
  0) SWITCH_CMAKE_ARGS="${SWITCH_CMAKE_ARGS:-} -DGCN_RECOMP_C_LAUNCHER=" ;;
esac

# Profile-guided optimisation of the generated code (gcn-recomp docs/diagnostics.md): with
# a profile in build-switch/pgo (.gcda files from an instrumented build's race replay),
# the build uses it -- the race's main thread did 13% less work (28 -> 24.4 ms a frame).
# SWITCH_PGO=0 builds without; SWITCH_PGO=gen builds the instrumented one, which writes
# to sdmc:/switch/ssxot/pgo (create it, empty) as a replay with GCN_EXIT_AFTER_REPLAY
# quits. Both settings are passed every time, so none stays behind in the CMake cache.
case "${SWITCH_PGO:-}" in
  gen) PGO_ARGS="-DGCN_RECOMP_PGO_GEN=sdmc:/switch/ssxot/pgo -DGCN_RECOMP_PGO_USE=" ;;
  0)   PGO_ARGS="-DGCN_RECOMP_PGO_GEN= -DGCN_RECOMP_PGO_USE=" ;;
  *)   if ls "$ROOT"/build-switch/pgo/*.gcda >/dev/null 2>&1; then
         PGO_ARGS="-DGCN_RECOMP_PGO_GEN= -DGCN_RECOMP_PGO_USE=/src/build-switch/pgo"; echo "using the profile in build-switch/pgo"
       else
         PGO_ARGS="-DGCN_RECOMP_PGO_GEN= -DGCN_RECOMP_PGO_USE="
       fi ;;
esac
SWITCH_CMAKE_ARGS="${SWITCH_CMAKE_ARGS:-} $PGO_ARGS"

# The translator's own switches (GCN_RECOMP_*) carry into the container.
RECOMP_ENV="$(env | { grep '^GCN_RECOMP_[A-Z_]*=[A-Za-z0-9_.-]*$' || true; } | sed 's/^/export /')"
INNER='set -e
'"$RECOMP_ENV"'
'"$CLANG_SETUP"'cmake -S /src -B /src/build-switch -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=$DEVKITPRO/cmake/Switch.cmake -DCMAKE_BUILD_TYPE=Release \
  "-DGAME_ISO=/iso/'"$ISO_NAME"'" '"${SWITCH_CMAKE_ARGS:-}"'
ninja -C /src/build-switch -j '"$JOBS"' ssxot_nro'

case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) export MSYS_NO_PATHCONV=1 ;; esac
if [ -n "${DEVKITPRO:-}" ] && [ -f "$DEVKITPRO/portlibs/switch/lib/libSDL2.a" ]; then
  echo "using devkitPro at $DEVKITPRO"
  ln -sfn "$ROOT" /tmp/ssxot-src 2>/dev/null || true
  sh -c "${INNER//\/src/$ROOT}" 
else
  docker info >/dev/null 2>&1 || { echo "Start Docker Desktop (or set DEVKITPRO) and try again."; exit 1; }
  docker run --rm -v "$ROOT:/src" -v "$ISO_DIR:/iso:ro" devkitpro/devkita64 bash -c "$INNER"
fi
mkdir -p dist/switch/ssxot/rom
cp build-switch/ssxot.nro dist/switch/ssxot/
# The riding controls (the game's control script, edited) and the Switch button prompts:
# copy dist/switch/ssxot/ to the SD card with them.
ISO_PY="$ISO"; command -v cygpath >/dev/null && ISO_PY="$(cygpath -w "$ISO")"  # for a Windows python
python tools/disc_files.py "$ISO_PY" dist/switch/ssxot/disc_files
python tools/button_icons.py dist/switch/ssxot/textures || echo "no button prompts: pip install pillow"
python tools/pad_pictures.py dist/switch/ssxot/textures "$ISO_PY" || echo "no controller pictures: pip install pillow numpy"
echo "built dist/switch/ssxot/ssxot.nro"
