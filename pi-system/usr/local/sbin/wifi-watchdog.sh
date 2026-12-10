#!/bin/bash
# Wi-Fi watchdog: reconnect wlan0 if it drops and NetworkManager stalls.
# Runs every 2 min from wifi-watchdog.timer. Logs: journalctl -t wifi-watchdog
STATE=/run/wifi-watchdog.fails
log() { logger -t wifi-watchdog "$*"; }

# Respect Wi-Fi being switched off on purpose.
[ "$(nmcli radio wifi)" = "enabled" ] || exit 0

wstate=$(nmcli -t -g GENERAL.STATE device show wlan0 2>/dev/null)
case "$wstate" in
  100*)  # connected: also check the gateway answers
    gw=$(ip -4 route show default dev wlan0 | awk '{print $3; exit}')
    if [ -z "$gw" ] || ping -c 3 -W 2 -I wlan0 "$gw" >/dev/null 2>&1; then
      rm -f "$STATE"; exit 0
    fi
    log "wlan0 connected but gateway $gw not answering" ;;
  40*|50*|60*|70*|80*|90*) exit 0 ;;  # mid-connection, leave it alone
  *) log "wlan0 not connected (state: ${wstate:-unknown})" ;;
esac

fails=$(( $(cat "$STATE" 2>/dev/null || echo 0) + 1 ))
echo "$fails" > "$STATE"

if [ "$fails" -ge 3 ]; then
  # Don't bounce NetworkManager if ethernet is carrying traffic.
  if nmcli -t -f TYPE,STATE device | grep -q '^ethernet:connected'; then
    log "ethernet up; skipping service restart, retrying wlan0 only"
  else
    log "attempt $fails: restarting wpa_supplicant and NetworkManager"
    systemctl restart wpa_supplicant NetworkManager
    sleep 20
  fi
fi

log "attempt $fails: rescanning and reconnecting wlan0"
nmcli device wifi rescan ifname wlan0 >/dev/null 2>&1
sleep 5
if nmcli device connect wlan0 >/dev/null 2>&1; then
  log "wlan0 reconnected"; rm -f "$STATE"
else
  log "reconnect failed"
fi
