# Pi system files

Copies of the files outside the repo that the arcade Pi (Pi 4 4GB, Raspberry Pi
OS, labwc Wayland desktop) depends on. Paths here mirror where they live on the
Pi. These are copies only: editing them here changes nothing on the Pi.
Snapshot taken 2026-12-10.

| File | Purpose |
|---|---|
| `boot/firmware/cmdline.txt` | Underscan fix. It ends with `video=HDMI-A-1:1280x720@60,margin_left=32,...`. Don't copy the whole file to a different Pi (PARTUUID differs). Append only the `video=` part. |
| `usr/local/sbin/wifi-watchdog.sh` + `etc/systemd/system/wifi-watchdog.{service,timer}` | Every 2 min: reconnect wlan0 if it dropped, and restart wpa_supplicant + NetworkManager after 3 failures. Logs: `journalctl -t wifi-watchdog`. |
| `etc/NetworkManager/dispatcher.d/90-restart-rpi-connect` | Restarts the rpi-connect user service when the network comes back. Logs: `-t rpi-connect-hook`. |
| `etc/NetworkManager/conf.d/50-wifi-powersave-off.conf` | Wi-Fi power saving off. |
| `etc/systemd/journald.conf.d/50-persistent.conf` | Keeps logs across reboots. |
| `home/.config/labwc/rc.xml` | Goes to `~/.config/labwc/`. Ctrl+Alt+A shortcut, and hides the mouse pointer over arcade windows. Apply with `labwc -r`. |
| `usr/local/share/applications/psymatic-arcade.desktop` + `home/Desktop/psymatic-arcade.desktop` | Main menu entry, and the desktop icon that links to it. From `~/.local/share` the desktop asks "Execute?" each time. |

Also needed, already elsewhere in the repo:

- `tools/pi/udev/70-psymatic-pads.rules` goes to `/etc/udev/rules.d/`. It controls the pad player lights.
- `tools/pi/pad-quit.service` goes to `~/.config/systemd/user/`, then run `systemctl --user enable --now pad-quit`.

Not in the repo, and set up by hand:

- Passwordless sudo for `nick` (`/etc/sudoers.d/010_nick-nopasswd`).
- Desktop set to Wayland (labwc) with `raspi-config` (do_wayland W2), for Pi Connect screen sharing.
- Wi-Fi profiles. They contain passwords, so they never go in this public repo.

## Restore on a fresh Pi

```sh
cd ~/psymatic-arcade/pi-system
sudo cp usr/local/sbin/wifi-watchdog.sh /usr/local/sbin/
sudo cp etc/systemd/system/wifi-watchdog.* /etc/systemd/system/
sudo cp -r etc/NetworkManager/conf.d/. /etc/NetworkManager/conf.d/
sudo cp etc/NetworkManager/dispatcher.d/90-restart-rpi-connect /etc/NetworkManager/dispatcher.d/
sudo mkdir -p /etc/systemd/journald.conf.d && sudo cp etc/systemd/journald.conf.d/* /etc/systemd/journald.conf.d/
sudo systemctl daemon-reload && sudo systemctl enable --now wifi-watchdog.timer
# then add the video= part to /boot/firmware/cmdline.txt (one line) and reboot
```
