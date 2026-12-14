# Status

Last updated: 2026-11-21 (Pi session: Perfect Dark runs on the Pi 4; earlier sessions below)

## Keyboard launch and seamless switching (2026-12-15)

Desktop icon and Ctrl+Alt+A open the arcade or close what is running; Tab leaves player
setup with no pads. The launcher stays open behind games, and the pointer is hidden.
Tested on the Pi's screen with a virtual keyboard and mouse: all 6 menu items open and
close with no desktop or pointer showing. Not tested: Home on a real pad after the
change, gameplay/FPS with the launcher behind, playing the games by keyboard. Details in
`docs/launcher-build.md`.

## CRT TV channel (2026-12-13)

New "CRT TV" entry in the launcher menu: pick a show, it plays the season back to back
with mpv, and remembers where you were. Built and tested on a laptop with a fake NAS and
real mpv 0.37 (26 playback checks + launcher screen checks pass). **Not yet run on the Pi,
a pad, or the real NAS.**

- Files: `launcher/crt_lib.py` (shows, episode order, bookmarks), `launcher/crt_player.py`
  (mpv wrapper, pad controls, A-menu), `launcher/crt_aspect.lua` (4:3 stretch, 16:9 centre
  crop), `launcher/crt_ui.py` (show + episode screens), `launcher/crt.toml.example`.
- Edited: `launcher/arcade.py` (menu entry, `run_external()` shared with `launch()`),
  `tools/pi/pad-quit.py` (`mpv` added to GAMES so Home-hold stops the player).
- Bookmark: `~/.local/state/psymatic-arcade/crt.json` on the SD card, saved every 5 s,
  on pause, at each episode change, and on exit. Resumes 5 s before the saved spot.
- Playback stops at the end of a season; the bookmark moves to the next season's first
  episode (or episode 1 when the whole show is done).
- Pads: Start pause/play; A menu (play/pause, seek +-30 s, prev/next episode, subtitles);
  B closes the menu, or with no menu stops and returns to the episode list; d-pad left/right
  +-10 s with the menu closed. English subtitles/audio preferred (`--slang`/`--alang`).
- Needs: `sudo apt install mpv` (0.38 or newer uses GPU crop; older falls back to a
  software crop), then `systemctl --user restart pad-quit`.
- Test harness is not in the repo (it used a fake NAS of generated clips).

**Pi install (2026-12-13):** mpv 0.40 already present. Shows are in `00_CRT` on the NAS
`02_media` share, mounted read-only at `/mnt/nas` by `/etc/fstab` (cifs, automount;
credentials in root-only `/etc/samba/creds-beaird01`); `launcher/crt.toml` sets
`root = "/mnt/nas/00_CRT"`. Decoding: H.265 1080p (Sex and the City) uses the hardware
decoder at ~0% CPU; H.264 640x360 (Buffy) and Xvid AVI (Mr. Bean) decode in software at
~30-45% of one core. NAS reads ~20 Mbit/s over Wi-Fi (gvfs path was ~8). Pad/launcher checks
in docs/crt-tv-install.md section 3 not yet done.
Sex and the City S01 (1080p 10-bit HEVC) showed a blue screen: the Pi 4's HEVC decoder output
(drm_prime rpi4_10) can't be shown by vo=gpu/gpu-next, dmabuf-wayland hides it under any
OSD, and software decode drops ~2/3 of frames. Files were converted to 720p H.264 and play fine.
Subtitles changed from white to grey #B4B4B4 (soft border): pure white made the CRT's audio
crackle. The A-menu's near-white colours (THEME) may do the same; not changed yet.
Pad controls added (menu closed): d-pad up/down = volume +-5% (0-100, kept for the season,
not between launches), C-left/C-right (codes 304/314) = -+15 s. Not yet tried on a real pad.

**Seasons, safer bookmarks, films (2026-12-14):** Family Guy jumped from S08 to S01E01 after
earlier seasons were added: the bookmarked path no longer matched, and the old code then
started at episode 1 and overwrote the bookmark. Now:
- B in the player -> episode list of the current season -> B -> list of seasons -> B -> shows.
  Each season keeps its own place (`seasons` in crt.json), also when another season is played.
- If a folder or file was renamed, the bookmark is matched by file name, then by season and
  episode number. If still not found, nothing plays: the viewer picks from the seasons list.
- An unreadable season folder is an error, not a silently shorter show.
- When a season ends, the next one resumes at its own place if it was already started.
- Films: loose video files in the CRT folder are listed, and a film in its own folder works.
  Extras folders (Featurettes etc.) are listed last and never play next.
Tested with a fake library and real mpv (no video/audio output), and the real NAS listing;
not yet on the TV with a pad. Files wider than 4:3 lose their sides, films included.

## Mario Kart 64 fixes (2026-12-13)

- Settings menu (F1 overlay) kept opening over the game: SpaghettiKart saves
  `CVars.gOpenMenu` in `spaghettify.cfg.json`. `tools/pi/run-mk.sh` now resets it to 0 before
  every launch.
- Pad B did nothing: the default binding puts N64 B on SDL X, which the clone pads don't have,
  and pad B (SDL B) was on C-down. Changed in the game's `spaghettify.cfg.json` (outside the repo)
  for ports 1-4: N64 B = SDL button 1, removed from C-down. Backup:
  `spaghettify.cfg.json.bak-20261213-bbutton`. Not yet confirmed in a race.

## Backup and sharing (2026-12-10)

Added `docs/launcher-build.md` (a standalone brief for other threads) and
`pi-system/` (copies of the /etc, /usr/local and cmdline.txt files the Pi
depends on, with restore steps). Committed the Lylat Wars + GoldenEye
launcher entries, `run-sf.sh`, and the setup-screen fix that drops absent
receivers. `gh` installed for pushing. NAS backup not set up yet.

## GoldenEye pad mapping (2026-12-03)

The `n64` preset binds fire=rt, aim=lt. Our clone pads (0e6f:1113) have no
rt: Z is lt, R is rb. So Fire did nothing and Aim sat on Z. Set in
`tools/pi/goldeneye.cfg`: fire=lt (Z), aim=rb (R), use=b, weapon_next=a.
Not yet playtested on the pad.

Home button: pad-quit.py's GAMES list lacked `goldeneye` (and the running
service predated `Starship`), so holding Home during GoldenEye found no game,
saw the launcher already open behind it, and did nothing. Added both, restarted
the service. Not yet re-tested with a pad.

Open GoldenEye issues from playtest (audit only, nothing changed): gunshot
audio lags (port_audio.c GE_QUEUE_TARGET = 4 x 736 = ~133 ms queued, comment
says two frames); flattened boxes, thin white diagonal lines in the scope, and
sky moving non-linearly are rendering bugs, cause not yet found. If the layout feels wrong, change those four
lines (button names: a b x y lb rb lt rt start back dup ddown dleft dright).

## Pi session (2026-11-21, Claude Code on the Pi)

Answers to handover section 8: heatsink case, official PSU, microSD. The Pi
replaces the Mac at events and any game may move. Order changed to Perfect
Dark, then GoldenEye X, then Mario Kart 64. One TV on HDMI-1 at 1280x720;
the 2x2 splitter is paused. NAS skipped. Details in `docs/findings.md`,
"Raspberry Pi 4".

### Done
- Perfect Dark builds and runs on the Pi: high 50s FPS in 1P, 2P and 4P
  (lowest 53), 58.9 C after a 31 min session, no throttling. Correct 4:3 stretch,
  no tearing once `xcompmgr` is stopped.
- Pads: corrected SDL mapping for the `0e6f:1113` clones, keyboard receiver
  hidden. `tools/pi/`: `gamecontrollerdb.txt`, `pad-env.sh`, `run-pd.sh`.

- Mario Kart 64: SpaghettiKart 1.0.0 built from source on the Pi
  (`~/PsymaticArcade-Apps/spaghettikart/src/build-cmake/Spaghettify`). Not run yet.
- Desktop switched from X11 (`rpd-x`) to Wayland (labwc) so Pi Connect screen
  sharing works.

- PD re-tested under labwc (Wayland), 2026-11-21: correct stretch, no tearing,
  FPS fine, 4-player worked, all 4 pads connected. FPS drops while a Pi
  Connect screen-sharing session is open: stop sharing before playing. One pad
  had intermittent dropouts (likely signal or battery). 52.5 to 57.4 C over
  5 min, no throttling.

- MK64 first run on the Pi, 2026-11-21 (`tools/pi/run-mk.sh`, with
  `LUS_ONE_PAD_PER_PORT=1`): looked great, correct stretch, 1P and 4P played.
  No way to quit from the pads (closed with pkill).
- Pad dropouts in multiplayer (PD and MK64), seemingly when another pad is in
  use at the same time. The kernel log shows no USB disconnects: all 4
  receivers stay enumerated (all on one external hub, `1-1.2.1` to `1-1.2.4`),
  so the loss is on the radio link between pad and receiver.

- Launcher (`launcher/arcade.py`, games in `launcher/games.toml`): player
  setup screen (press A to join; pads locked to players by receiver USB slot,
  saved in `~/.local/state/psymatic-arcade/pads.json`), game menu, passes the
  order to the games via `SDL_JOYSTICK_DEVICE`. Launched MK64 from it; Home
  hold quits back. Player lights: udev rule `tools/pi/udev/70-psymatic-pads.rules`
  installed 2026-11-21, writes succeed on all 4 receivers; lights not yet
  confirmed by eye. Lights are re-sent every 20 s (may keep pads awake: untested).

- Hold Home on a pad with no game running opens the launcher (pad-quit.py).
  Pads re-pair to the same slot, and the user says the lights work great.
- Underscan, 2026-11-21: the display reports as a MacroSilicon HDMI converter
  (no Just Scan option likely). Added KMS margins to `/boot/firmware/cmdline.txt`:
  `video=HDMI-A-1:1280x720@60,margin_left=32,margin_right=32,margin_top=24,margin_bottom=24`
  (backup `cmdline.txt.bak-20261121`). Checked after the reboot with the test
  card: the user confirmed the fix is good, margins kept as they are.

- GoldenEye Native on the Pi, 2026-12-01: built from the psymatic/stretch43 fork with its own
  `tools/install.sh` (needs `clang`, `libgl1-mesa-dev`; SDL 2.32.4 from apt). Build in
  `~/PsymaticArcade-Apps/goldeneye-native/getv/build-linux/goldeneye`, ROM at `roms/ge007.u.z64`.
  `tools/pi/run-ge.sh` + `tools/pi/goldeneye.cfg` (fullscreen, controls 1.1, GETV_STRETCH43=1).
  Smoke test: boots to the Nintendo logo, 300 frames, 58 C, no throttling, pad maps to N64 port 0.
  NOT yet played by a person: stretch look, 4 pads, FPS in a mission, Home-to-quit. The installer's
  32-bit Apple layout probe prints a stdint.h error on Linux; harmless to the native build.
  Launcher entry added to `launcher/games.toml`.

### Next
1. Pad dropouts (waiting: no USB extension leads yet): spread receivers out on USB extension leads, away from the
   Pi's blue USB 3 ports and the router; fresh batteries; then a padmon
   test with 2 to 4 people pressing at once.
2. Launcher (handover step 8), adapted from `~/pi-console`: pad setup screen
   that locks pads to players for the session, game list, quit-game combo
   on the pads (Home or Select).
3. Play PD with pads properly (menus, Z/R/C-buttons, 4 people).
4. GoldenEye X (skipped for now by the user): needs the GE-X 6a mod files (`GE-X_6a_01-19-25/`) copied
   from the Mac to the Pi. Build Dab's Mod the same way.
5. Later: pad sleep and re-pair order, keeping pads awake,
   pi-console launcher for the native ports.


## Lylat Wars Mac test: not done (2026-11-08, cloud session)

The prompt was run in a Linux cloud container, not on the Mac, so the ROM,
Starship, pads and versus steps were not attempted. Only finding: Starship
has tags `v1.0.0` and `v2.0.0`; release asset names are unchecked. Details in
`docs/findings.md`. No launcher yet. Re-run `docs/prompts/lylat-wars-mac.md`
in Claude Code on the Mac.

## Added 2026-11-08 (chat thread, nothing built)

- Pi handover written: `docs/handover/pi-handover.md`, start prompt in
  `docs/prompts/pi-setup.md`, decision 0003 (proposed). Open questions for
  Zooey are in handover section 8 (Pi model and RAM, cooling, storage, which
  games, ROM transfer).
- Lylat Wars (Star Fox 64) proposed as game 5 via HarbourMasters/Starship:
  decision 0004 (proposed). CC0 license, same stretch setting as MK64, needs a
  US ROM (US 1.0 or 1.1, .z64). No Star Fox 64 ROM has been confirmed in the
  share yet. Not set up.
- Pi confirmed: Raspberry Pi 4 Model B, 4 GB, bare board. The Star Fox 64 US
  ROM (`Star Fox 64 (USA) (Rev 1).z64`) is in the share; not copied or hash-checked.
  Mac test prompt: `docs/prompts/lylat-wars-mac.md`.
- Pi facts so far are repo reads only: no performance numbers exist for any
  port on any Pi. PD and Dab's Mod list no Linux arm64 build; GoldenEye Native
  lists Linux arm64 but says Linux is unplayed.

## Next (updated 2026-11-08)

1. Zooey answers the handover section 8 questions, then the Pi session starts
   with `docs/prompts/pi-setup.md`.
2. In parallel, on the Mac, time-boxed: check for a Star Fox 64 US ROM, run
   Starship, try `IgnoreAspectCorrection`, test 4P versus with four pads.
3. The older list below still applies to the Mac work.

## Earlier session (2026-10-18, Code session on the M1 laptop: setup, patches, playtests)

## Done

- ROMs: copied from the share to `~/PsymaticArcade-ROMs`. MK64 US, GE US
  and PD NTSC v1.1 are all `.z64` and all match the reference hashes. The
  share path is `/Volumes/01_PRODUCTION/01_PROJECTS/Psymatic2000/...`, not
  the one in the prompt.
- All four games are installed under `~/PsymaticArcade-Apps` and launched
  from `~/Desktop/Psymatic Arcade/*.command`. Copies of the launchers are
  in `tools/launchers/`. `0 Claude (this project).command` reopens this
  conversation.
  - **Mario Kart 64** (SpaghettiKart 1.0.0 arm64): plays. 2 pads work after
    assigning pad 2 to Port 2 in Esc > Settings > Controller. The 4:3 to
    16:9 stretch is done by config (`IgnoreAspectCorrection`), and the user
    confirmed it on the wall.
  - **GoldenEye** (seb-patron/goldeneye-native, built from source): plays
    2P on the wall, and the user reports it working well. Local branch
    `psymatic/stretch43` has the stretch toggle, two upstream bug fixes
    (Library/Basement/Stack crash, MP weapon-cycle hang), C-button
    thresholds, and an SDL 2.32.10 build.
  - **Perfect Dark** (fgsfdsfgs port, built from source) and **GoldenEye X**
    (Dab's Mod v3.14.0, built from source, GE-X 6a imported): both open
    fullscreen on the CRT (`Video.Display=1`) with `Video.Stretch43=1`. GE-X
    boots straight into the mod via `--moddir`. Dab's built-in updater is
    disabled because it had replaced our binary.
- Pad drift: root cause was an SDL 2.30.9 calibration bug. GoldenEye, PD
  and Dab's Mod now use SDL 2.32.10. Details in `docs/findings.md`
  ("Controllers").
- Forks under github.com/nickelliottpimm, branch `psymatic/stretch43`,
  added as submodules: `ports/goldeneye-native`, `ports/perfect_dark`,
  `ports/perfect-dark-dabs-mod` (2026-10-18). The local build clones in
  `~/PsymaticArcade-Apps` have the fork as remote `fork`. `gh` is logged
  in as nickelliottpimm with `repo` and `workflow` scopes.
  `ports/pending-patches/` keeps the same 9 commits as patch files.
  Pad and display diagnostic tools are in `tools/pads/`. Upstream bug
  report drafts are in `docs/upstream-drafts/`.

## Blocked / unknown

- SpaghettiKart still has no license. Do not fork until that is resolved.
- GE-X Virtual Reality runs with 4 players and the N64 pad layout plus
  control style 1.1 (`ExtendedControls=0`). Plain Perfect Dark with the
  same layout is not yet playtested.
- SpaghettiKart's per-port pad assignment resets each launch (libultraship
  keeps the ignore list in memory only).
- goldeneye-pc-port was not attempted (GoldenEye Native works). Decision
  0002 needs revisiting.

## Next

1. Playtest plain Perfect Dark 2P with the new pad layout and style 1.1.
2. Decide whether to post the upstream drafts.
3. Write playtest observations into `docs/playtest-notes.md`.
4. Then: the quadrant menu mirror and the 4P layout work from the brief.

## Ideas from the user (2026-10-18), not started

- Pad re-pair changes player number. Likely cause: both pads report the
  same VID/PID/serial, so on reconnect a game can only order them by
  connection time. Lead to audit: the HID device path encodes the USB
  port, which could pin pad N to the physical socket N. User observed
  (2026-10-18) that each pad reliably wakes on the same USB socket, which
  supports this approach. Also check
  whether the pads' sleep timer can be held off by host output reports.
- Mario Kart 64: early experiment, 4 humans + AI opponents in Grand Prix
  (already the brief's first target).
- Exhibition launcher: first choice is number of players, then jump
  straight to each game's character select, skipping title menus. Quit
  back to the launcher with one button combo.
- GoldenEye X is the preferred GoldenEye; Native stays for purists.
