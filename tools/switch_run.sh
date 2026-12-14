#!/usr/bin/env bash
# Send dist/switch/ssxot/ssxot.nro to a Switch with nxlink and stream its log back.
#   SWITCH_IP=192.168.2.159 tools/switch_run.sh [game args...]
# The Switch must be in its netloader (hbmenu: Y; sphaira: its nxlink option), started over
# a game (hold R) for full memory; this waits until it is. The log is shown and kept in
# build-switch/switch.log. tools/switch_wait.py ftp waits for the FTP server instead.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="${SWITCH_IP:-192.168.2.159}"
# SWITCH_NRO=<file> sends another build (kept anywhere under the repository) in its place,
# to the same path on the card, for comparing two builds.
NRO="${SWITCH_NRO:-$ROOT/dist/switch/ssxot/ssxot.nro}"
NRO="$(cd "$(dirname "$NRO")" && pwd)/$(basename "$NRO")"
[ -f "$NRO" ] || { echo "no $NRO: run ./build_switch.sh"; exit 1; }
mkdir -p "$ROOT/build-switch"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) export MSYS_NO_PATHCONV=1 ;; esac
docker info >/dev/null 2>&1 || { echo "Start Docker Desktop and try again."; exit 1; }
# Wait for the netloader (nxlink's UDP discovery; never a TCP probe, which Sphaira takes as
# a session). SWITCH_NOWAIT=1 skips it.
WAIT="$ROOT/tools/switch_wait.py"
command -v cygpath >/dev/null && WAIT="$(cygpath -w "$WAIT")"  # path conversion is off for docker
[ -n "${SWITCH_NOWAIT:-}" ] || python "$WAIT" netloader "$IP"
# -p: relative to sdmc:/switch/, so sdmc:/switch/ssxot/ssxot.nro (so it runs from its own folder, beside rom/
# and saves/); -s: stay up as the server the Switch's stdout/stderr connect back to (28771).
# SWITCH_NOLOG=1: send and start it without the log server, so the game writes its log to
# sdmc:/switch/ssxot/log.txt instead (fetch it over FTP afterwards): a run that must not
# depend on the stream back staying up the whole time.
export NRO_NAME="$(basename "$NRO")"
SERVE=-s; [ -n "${SWITCH_NOLOG:-}" ] && SERVE=
export SERVE
docker run --rm -i -e NRO_NAME -e SERVE -p 28771:28771 -v "$(dirname "$NRO"):/nro:ro" devkitpro/devkita64 \
  sh -c '$DEVKITPRO/tools/bin/nxlink -a "$0" -p ssxot/ssxot.nro ${1:+--args "$*"} $SERVE "/nro/$NRO_NAME"' "$IP" "$@" \
  2>&1 | tee "$ROOT/build-switch/switch.log" "$ROOT/build-switch/switch-$(date +%Y%m%d-%H%M%S).log"
