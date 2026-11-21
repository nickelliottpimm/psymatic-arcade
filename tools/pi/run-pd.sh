#!/bin/bash
# Start Perfect Dark (fgsfdsfgs port, our psymatic/stretch43 fork) on the Pi.
# Config: ~/.local/share/perfectdark/pd.ini (Stretch43=1, Display=0, DefaultFullscreen=1).
# Logs game output plus temperature/throttle at start and end to ~/arcade-logs/.
set -u
HERE="$(dirname "$(readlink -f "$0")")"
REPO="$(readlink -f "$HERE/../..")"
. "$HERE/pad-env.sh"
export DISPLAY="${DISPLAY:-:0}"

LOGDIR="$HOME/arcade-logs"; mkdir -p "$LOGDIR"
LOG="$LOGDIR/pd-$(date +%Y%m%d-%H%M%S).log"
stamp() { echo "== $1 $(date +%T) $(vcgencmd measure_temp) $(vcgencmd get_throttled)" >> "$LOG"; }

# Pi OS autostarts xcompmgr. It ignores the game's VSync and causes tearing
# (measured 2026-11-21: tearing gone once it was stopped). Pause it while playing.
# Restart it on exit with the same flags Pi OS uses (/usr/bin/cmstart: xcompmgr -aR).
if pkill -x xcompmgr; then
  trap 'pgrep -x xcompmgr >/dev/null || setsid xcompmgr -aR >/dev/null 2>&1 &' EXIT
fi

stamp start
cd "$REPO/ports/perfect_dark/build" && ./pd.arm64 "$@" >> "$LOG" 2>&1
echo "== exit code $?" >> "$LOG"
stamp end
