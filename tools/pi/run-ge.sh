#!/bin/bash
# Start GoldenEye Native (seb-patron port, our psymatic/stretch43 fork) on the Pi.
# Build lives outside the repo, like MK64 and the Starship build:
#   ~/PsymaticArcade-Apps/goldeneye-native/getv/build-linux/goldeneye
# (built with tools/install.sh --yes --rom ~/PsymaticArcade-ROMs/"GoldenEye 007 (USA).z64";
#  needs clang, libsdl2-dev, libgl1-mesa-dev). ROM is copied to roms/ge007.u.z64 there.
# Config: tools/pi/goldeneye.cfg. Stretch 4:3 -> 16:9 via GETV_STRETCH43=1.
# Logs game output plus temperature/throttle at start and end to ~/arcade-logs/.
set -u
HERE="$(dirname "$(readlink -f "$0")")"
. "$HERE/game-env.sh"
GEDIR="${GEDIR:-$HOME/PsymaticArcade-Apps/goldeneye-native}"
export GETV_CONFIG="$HERE/goldeneye.cfg"
export GETV_STRETCH43=1
export GETV_FULLSCREEN=1

LOGDIR="$HOME/arcade-logs"; mkdir -p "$LOGDIR"
LOG="$LOGDIR/ge-$(date +%Y%m%d-%H%M%S).log"
stamp() { echo "== $1 $(date +%T) $(vcgencmd measure_temp) $(vcgencmd get_throttled)" >> "$LOG"; }

stamp start
cd "$GEDIR" && ./getv/build-linux/goldeneye "$@" >> "$LOG" 2>&1
echo "== exit code $?" >> "$LOG"
stamp end
