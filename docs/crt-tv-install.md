# CRT TV channel: install brief (for the Claude Code thread on the Pi)

Zooey is not a coder. Explain what you do in plain English, one step at a time, and say
what you changed. Don't delete anything. Don't commit or push unless she asks.

## What this is

A "CRT TV" entry in the launcher menu. It lists the shows in the `CRT` folder on her
QNAP NAS, plays a season back to back with mpv, and remembers where she was (bookmark
file `~/.local/state/psymatic-arcade/crt.json`, on the SD card). Controls: Start
pause/play, A menu (play/pause, seek, episode, subtitles), B back, Home-hold stops it.
Full description: `docs/status.md`, section "CRT TV channel (2026-12-13)".

It was built and tested on a laptop with a fake NAS and mpv 0.37. It has **not** been
run on the Pi, with a pad, or on the real NAS. Part of your job is to find what that breaks.

## 1. Install

The repo is `~/psymatic-arcade` (pad-quit.service points there). The zip is
`~/crt-tv-channel.zip`, with paths relative to the repo root.

1. Back up the two files the zip overwrites: `launcher/arcade.py`, `tools/pi/pad-quit.py`
   (if the repo is clean in git, `git stash`/diff is enough; say which you did).
2. `cd ~/psymatic-arcade && unzip -o ~/crt-tv-channel.zip`. New files: `launcher/crt_lib.py`,
   `crt_player.py`, `crt_aspect.lua`, `crt_ui.py`, `crt.toml.example`. Edited: `launcher/arcade.py`,
   `tools/pi/pad-quit.py`, `docs/status.md`, `docs/launcher-build.md`, plus this file.
3. `sudo apt install mpv`, then `mpv --version`. Want 0.38 or newer (Debian 13 should be 0.40).
   Older still works (software crop) but tell her.
4. `systemctl --user restart pad-quit` (it now also stops `mpv` when Home is held).

## 2. Answer these from the Pi (don't ask her unless you can't tell)

- **Where is the NAS mounted?** (`findmnt`, `ls /mnt /media`, `~/`.) Find the `CRT` folder.
  The launcher looks under `/mnt/*/CRT`, `/mnt/*/*/CRT`, `/media/...` and `~/*/CRT`. If
  it isn't found there, copy `launcher/crt.toml.example` to `launcher/crt.toml` and set `root`.
  Is the mount automatic at boot, and does it come back after Wi-Fi drops?
- **Does she have `~/.config/mpv/mpv.conf` or a script that launches mpv already?** Her mpv is
  known to be stable (more than VLC). `crt_player.py` has `MPV_ARGS` at the top; if her
  existing settings (hwdec, vo, gpu-context, etc.) differ from mine, prefer hers and say so.
- **Is video hardware decoded?** Play one real episode with
  `mpv -v --hwdec=auto-safe --vo=gpu <file> 2>&1 | grep -i -E "hwdec|decoder"` and report
  CPU use. Her files are mp4/mkv/avi/mov, some old AVI (DivX/Xvid), some H.264/H.265.
- **Wi-Fi:** note the bitrate of a couple of her biggest episodes, and whether playback stutters.

## 3. Things I could not test. Please check each, from the launcher with a real pad

1. Launcher -> CRT TV -> a show -> A: mpv goes fullscreen under labwc/Wayland, the launcher
   window is gone, and when the player ends the launcher comes back and the pads work.
2. Pads: Start pauses, A opens the menu (it draws on top of the video), up/down/left/right
   work in it, B closes it. The wireless pads sleep when idle, so wake them first.
3. Aspect: a 4:3 file fills the frame; a 16:9 file loses its sides (centre 4:3 stretched).
   Check one of each. On mpv >= 0.38 this uses `video-crop`.
4. Subtitles: English is chosen automatically when the file has it. Check size/position
   suit the CRT (`--sub-font-size`, `--sub-margin-y` in `MPV_ARGS`).
5. Menu text is readable and inside the safe area on the CRT (font is DejaVu Sans Mono, drawn
   by mpv in a 1280x720 space). It should match the launcher's colours.
6. Hold Home while an episode plays: mpv stops, the launcher returns, and the bookmark is
   where she was (within about 5 s).
7. Pull the power mid-episode (ask her first), reboot, resume: it should land about 5-10 s
   before where she was.
8. End of season: playback stops, the episode list shows, and the cursor is on the first
   episode of the next season (or episode 1 if it was the last season).
9. Gap between episodes: should be short. If it is long over Wi-Fi, look at
   `--demuxer-max-bytes` / `--prefetch-playlist` before changing anything else.

Logs: `~/arcade-logs/crt-<time>.log` (mpv output) and `~/arcade-logs/launcher.log`.

## 4. Known limits

- Going back to an earlier episode with the menu's "previous" after resuming mid-season
  can restart an episode at its old resume point (a per-file mpv option). Minor.
- Bookmark is per show, and a renamed episode file resets that show to its first episode.
- No "watched" ticks in the episode list, only the current-episode marker and its time.

## 5. Report back

Tell her: what you installed, the NAS path you found, the mpv.conf finding, hardware
decoding yes/no, and the result of each check in section 3. If you change any file, list
the change. If you update `docs/status.md`, add to the CRT TV section rather than replacing it.
