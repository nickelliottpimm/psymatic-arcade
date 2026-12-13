#!/bin/bash
# Start Mario Kart 64 (SpaghettiKart 1.0.0, built from source on the Pi) on the Pi.
# Build and config live outside the repo (SpaghettiKart has no license):
#   ~/PsymaticArcade-Apps/spaghettikart/src/build-cmake/
#   spaghettify.cfg.json: gAdvancedResolution Enabled=1, AspectRatio 4:3,
#   IgnoreAspectCorrection=1, gLowResMode=0, Window.Fullscreen.Enabled=true.
#   gamecontrollerdb.txt there is a symlink to tools/pi/gamecontrollerdb.txt, because the
#   game loads ./gamecontrollerdb.txt after SDL starts and the community file's entries for
#   our pads would override the fix.
# Logs game output plus temperature/throttle at start and end to ~/arcade-logs/.
set -u
HERE="$(dirname "$(readlink -f "$0")")"
. "$HERE/game-env.sh"
# Our libultraship patch (ports/pending-patches/spaghettikart/libultraship/): pad N -> port N.
export LUS_ONE_PAD_PER_PORT=1
MKDIR="${MKDIR:-$HOME/PsymaticArcade-Apps/spaghettikart/src/build-cmake}"

LOGDIR="$HOME/arcade-logs"; mkdir -p "$LOGDIR"
LOG="$LOGDIR/mk-$(date +%Y%m%d-%H%M%S).log"
stamp() { echo "== $1 $(date +%T) $(vcgencmd measure_temp) $(vcgencmd get_throttled)" >> "$LOG"; }

stamp start
# Always start with the settings menu (F1 overlay) closed. The game remembers whether it
# was open (CVars.gOpenMenu in spaghettify.cfg.json) and reopens it over the game otherwise.
python3 -I - "$MKDIR/spaghettify.cfg.json" >> "$LOG" 2>&1 <<'EOF' || true
import json, sys
p = sys.argv[1]
d = json.load(open(p))
if d.get("CVars", {}).get("gOpenMenu"):
    d["CVars"]["gOpenMenu"] = 0
    json.dump(d, open(p, "w"), indent=4)
    print("closed the settings menu left open last time")
EOF
cd "$MKDIR" && ./Spaghettify "$@" >> "$LOG" 2>&1
echo "== exit code $?" >> "$LOG"
stamp end
