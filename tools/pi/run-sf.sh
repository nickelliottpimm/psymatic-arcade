#!/bin/bash
# Start Lylat Wars (Star Fox 64; HarbourMasters Starship, built from source on the Pi).
# Build lives outside the repo: ~/PsymaticArcade-Apps/starship/src/build-cmake/
#   (built by ~/PsymaticArcade-Apps/starship/build.sh; log ~/sf-build.log).
# starship.cfg.json (build dir), set 2026-11-23 to match Mario Kart: gAdvancedResolution
#   Enabled=1, AspectRatio 4:3, IgnoreAspectCorrection=1, Window.Fullscreen.Enabled=true,
#   plus gInterpolationFPS=30 (default 60 made it choppy on the Pi 4). Backup: *.bak-20261123.
#   gamecontrollerdb.txt there is a symlink to tools/pi/gamecontrollerdb.txt (pad mapping
#   fix; without it the game logged "Invalid RWops").
#   Port1 buttons remapped by hand to the N64 layout (Starship's defaults are Xbox-style:
#   Z on leftshoulder, C-down on lefttrigger, C-left on righttrigger, B on x). Now:
#   A=a B=b Z=lefttrigger L=leftshoulder R=rightshoulder C=right stick. Ports 2-4 not done.
#   Backup before the remap: *.bak-20261123-pads.
# Our pad-per-port libultraship patch is SpaghettiKart-only; not applied here yet.
# Logs game output plus temperature/throttle at start and end to ~/arcade-logs/.
set -u
HERE="$(dirname "$(readlink -f "$0")")"
. "$HERE/game-env.sh"
SFDIR="${SFDIR:-$HOME/PsymaticArcade-Apps/starship/src/build-cmake}"

LOGDIR="$HOME/arcade-logs"; mkdir -p "$LOGDIR"
LOG="$LOGDIR/sf-$(date +%Y%m%d-%H%M%S).log"
stamp() { echo "== $1 $(date +%T) $(vcgencmd measure_temp) $(vcgencmd get_throttled)" >> "$LOG"; }

stamp start
cd "$SFDIR" && ./Starship "$@" >> "$LOG" 2>&1
echo "== exit code $?" >> "$LOG"
stamp end
