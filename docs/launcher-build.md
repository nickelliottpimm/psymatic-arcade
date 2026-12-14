# Psymatic Arcade on the Pi: launcher build brief

A standalone summary for other coding threads scoping related projects.
Snapshot 2026-12-10. For the full history see `docs/status.md` and
`docs/findings.md`. For files outside the repo see `pi-system/README.md`.

## What it is

A Raspberry Pi 4 (4 GB, heatsink case, official PSU, microSD) runs native PC
ports of N64 games for events. Four players use wireless N64 clone pads. A
pad-driven launcher picks the game. The Pi replaces a Mac at events.

- OS: Raspberry Pi OS (64-bit), desktop on **Wayland (labwc)** so Pi Connect
  screen sharing works. Games run as native Wayland SDL2 apps.
- Display: one TV on HDMI-1 at **1280x720** (don't switch to 1080p). It goes
  through a MacroSilicon HDMI converter. Every game draws a **4:3 image
  stretched to 16:9** on purpose. The original design feeds a 2x2 splitter to
  four CRTs, which squeeze each quadrant back to 4:3. The splitter is paused
  for now, but the stretch rule stays.
- Underscan: KMS margins in `/boot/firmware/cmdline.txt` (32/32/24/24 px).
  Keep UI clear of the edges anyway.
- Pi Connect screen sharing costs FPS. Stop sharing before playing.

## Games

| Menu name | Port | Run script | Binary location (outside the repo) |
|---|---|---|---|
| Mario Kart 64 | SpaghettiKart 1.0.0, built from source | `tools/pi/run-mk.sh` | `~/PsymaticArcade-Apps/spaghettikart/src/build-cmake/Spaghettify` |
| Perfect Dark | perfect_dark port | `tools/pi/run-pd.sh` | see the script |
| Lylat Wars | Starship (HarbourMasters) | `tools/pi/run-sf.sh` | `~/PsymaticArcade-Apps/starship/src/build-cmake/Starship` |
| GoldenEye | GoldenEye Native (psymatic/stretch43 fork) | `tools/pi/run-ge.sh` | `~/PsymaticArcade-Apps/goldeneye-native/getv/build-linux/goldeneye` |

ROMs live in `~/PsymaticArcade-ROMs` and are **never committed**. Builds live
on local disk, not in the repo or on a network share.

Every run script:
1. Sources `tools/pi/game-env.sh`. This sets the SDL pad mapping file, hides
   the wireless keyboard receiver from SDL, and picks Wayland or X11.
2. `cd`s into the build directory and runs the binary.
3. Logs game output, CPU temperature and throttle state to
   `~/arcade-logs/<game>-<timestamp>.log`.

To add a game: write `tools/pi/run-xx.sh` the same way, add a `[[games]]`
entry to `launcher/games.toml`, and add its process name to `GAMES` in
`tools/pi/pad-quit.py`.

## The launcher: `launcher/arcade.py`

Python 3 + pygame, a single file of about 470 lines. It draws a 320x240 canvas
scaled to fullscreen, so the 4:3 image is stretched like the games.

1. **Player setup.** Each player presses A on their pad to join, and B to
   leave. Pads are locked to player numbers **by USB receiver slot**. The
   lock is saved to `~/.local/state/psymatic-arcade/pads.json`, so it lasts
   across launches. Each joined pad shows a live button test. Receivers that
   aren't plugged in are dropped from the saved order.
2. **Game menu.** Reads `launcher/games.toml` (name + `run` path relative to
   the repo root). When it starts a game, it passes the player order through
   `SDL_JOYSTICK_DEVICE` (event device paths, joined players first). System
   SDL2 opens those first, so player N gets joystick index N-1.
3. **Player lights.** It writes a PS3-style HID output report
   (`01 08 <mask>`) to each pad's `/dev/hidraw*`, re-sent every 20 s. This
   needs `tools/pi/udev/70-psymatic-pads.rules`.

Pads are read straight from evdev (`/dev/input/by-path/*-usb-0:*-event-joystick`),
not through SDL, so the launcher knows which receiver slot sent each press.
Slot `1.3` is the wireless keyboard receiver and is skipped.

Options: `arcade.py --windowed` (960x540, keyboard works) and
`arcade.py --shot DIR` (saves a PNG of each screen and exits).

## Keyboard, and no desktop between screens (added 2026-12-15)

- **Open without a pad:** the "Psymatic Arcade" desktop icon or main menu entry, or
  **Ctrl+Alt+A**. All send SIGUSR1 to pad-quit, which acts as if Home was held: open the
  launcher, or close what is running. Always use `--kill-whom=main` (the launcher runs
  inside that service).
- **Keys:** arrows, Enter = A, Esc = B, Tab = Start (leaves player setup, even with no
  pads), Ctrl+Q closes the launcher. CRT TV playback controls are still pad only.
- **No desktop flash:** the launcher window stays open behind whatever it starts and shows
  a loading screen. `PSYMATIC_KEEP_WINDOW=0` brings back the old way.
- **Pointer:** a labwc window rule hides it for windows named `psymatic-arcade`. SDL games
  inherit the name from the launcher; mpv and Chromium get it as a flag. A new non-SDL
  program needs the same name.
- Files: `pi-system/home/`, `pi-system/usr/local/share/applications/`.

## CRT TV (added 2026-12-13)

Games menu -> "CRT TV" -> list of shows (sub-folders of the `CRT` folder on the NAS) ->
A plays the show from its bookmark; right opens the episode list. B from an
episode list goes up to the seasons list. Loose video files in the folder are films. Code: `launcher/crt_*.py`,
`launcher/crt_aspect.lua`. The NAS folder is found automatically under /mnt and /media, or
set `root` in `launcher/crt.toml` (see `crt.toml.example`). Playback is mpv driven over its
JSON IPC socket; the pause/seek/subtitle menu is an mpv ASS overlay. Bookmarks:
`~/.local/state/psymatic-arcade/crt.json`. Details in `docs/status.md`.

## HTML visualisers (added 2026-12-14)

`[[visualisers]]` entries in `launcher/games.toml` come first in the menu, then CRT TV, then
the games. `launcher/web_viewer.py` shows the page in fullscreen Chromium (own profile) and
closes it on B or Home. The page folder lives outside this public repo, in
`~/PsymaticArcade-Apps/`: `index.html`, plus optional `source.txt` with the path of the master
copy, which is copied over at each launch if it changed and is reachable. `query = "crt=1"`
turns on Christmas Village's own 4:3-to-16:9 stretch; `crt=1&debug=1` also shows the fps.
Log: `~/arcade-logs/web-viewer.log`.

## Christmas look: `launcher/xmas.py`

Snow, fairy lights, tree, snowman and red/green colours, plus the Christmas Village menu
entry (`season = "christmas"` in `games.toml`). Seasonal: on for the whole of December and
off from 1 January, every year, by the Pi's clock. Nothing needs reverting by hand. The
launcher checks once a minute, so it switches even if left running. To change the dates,
edit `active()`. `PSYMATIC_XMAS=1` or `0` forces it. Keep colours off near-white (CRT
audio buzz).

## Home button: `tools/pi/pad-quit.py`

A systemd **user** service (`tools/pi/pad-quit.service`) that uses only the
Python standard library. It reads all pads alongside the game.

- Hold **Home for 2 s** while a game runs: it sends SIGTERM to the game, then
  SIGKILL after 3 s if needed, and you're back in the launcher.
- Hold Home with **no game running**: it opens the launcher. So the arcade is
  reachable from the desktop with only a pad.
- Matches the processes `pd.arm64`, `Spaghettify`, `Starship`, `goldeneye`, `mpv`
  and `web_viewer.py`.

## Pads

- 4 wireless N64-style clone pads, USB id `0e6f:1113`, one USB receiver
  each, all on one external hub (slots `1-1.2.1` to `1-1.2.4`).
- SDL mapping fix: `tools/pi/gamecontrollerdb.txt`. Some ports load
  `./gamecontrollerdb.txt` from their build directory, so that file is a
  symlink to ours. Otherwise the community entry overrides the fix.
- Button codes: A=306, B=305, Start=313, Select=312, Home=316, L=308, R=309,
  Z=310, C-buttons 304/314/315/307. Home (BTN_MODE) isn't mapped in any game.
- Known problems: the pads sleep when idle and need a manual wake. There are
  some radio dropouts in multiplayer (USB stays connected; it's the pad link).
  USB extension leads are a possible fix, not tried yet.
- One pad per N64 port: our libultraship patch, `LUS_ONE_PAD_PER_PORT=1`, is
  applied to SpaghettiKart only so far.

## Pi reliability bits

A Wi-Fi watchdog timer, a NetworkManager hook that restarts rpi-connect,
persistent logs, and Wi-Fi powersave off. See `pi-system/README.md`.

## Not done yet / open

- Pads sleeping when idle, and dropouts.
- GoldenEye: not fully playtested. Audio lag and some rendering bugs.
- Lylat Wars: only port 1 remapped to the N64 layout. No one-pad-per-port patch.
- Launcher colours and font are placeholders.
- No auto-start of the launcher at boot. It opens with Home, Ctrl+Alt+A or the desktop icon.
- The original pi-console project (`~/pi-console`) is not installed. It may be
  adapted later.

## Rules for anyone working on this repo

See `CLAUDE.md`. In short: no ROMs in git, audit before changing code, small
steps, a runtime toggle (default off) for behaviour changes in the ports, and
update `docs/status.md` at the end of a session.
