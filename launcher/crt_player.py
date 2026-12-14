#!/usr/bin/env python3
"""CRT TV player: plays one season of a show with mpv, back to back, and remembers
where you were. Started by the launcher (launcher/crt_ui.py) but can be run by hand:

    crt_player.py --show "Buffy the Vampire Slayer"                  resume where you left off
    crt_player.py --show "Buffy..." --episode "Season 01/S01E04 Teacher's Pet.mp4" [--pos 120]

Pads (any pad):
    Start            pause / play
    A                open the menu (play/pause, seek, episode, subtitles)
    B                close the menu; with no menu open, stop and go back to the episode list
    d-pad / stick    left/right = back 10 s / forward 10 s (menu closed)
                     up/down = volume up / down 5% (menu closed; hold to keep going)
    C-left/C-right   back 15 s / forward 15 s (menu closed)
    Home (hold 2 s)  pad-quit.py kills mpv; the bookmark is already saved
In the menu: up/down choose a row, left/right change it, A does the row's main action.

At the end of the season it stops. The bookmark moves to the start of the next season
(or episode 1 when the whole show is done).

mpv is driven over its JSON IPC socket. The menu is drawn by mpv itself as an ASS overlay,
so it sits on top of the video with no desktop windows involved.
"""
import argparse
import ctypes
import glob
import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crt_lib as lib  # noqa: E402

HERE = Path(__file__).resolve().parent
SOCK_PATH = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "psymatic-crt-mpv.sock")
LOG_DIR = Path.home() / "arcade-logs"

SAVE_EVERY = 5.0       # seconds between bookmark saves while playing
REWIND_ON_RESUME = 5.0 # back up a little when resuming so you catch the line you left on
SEEK_SMALL = 10        # d-pad left/right with the menu closed
SEEK_BIG = 30          # seek row in the menu
SEEK_C = 15            # yellow C-left / C-right with the menu closed
VOLUME_STEP = 5        # d-pad up/down with the menu closed, percent
MENU_TIMEOUT = 8.0     # menu closes itself after this long with no button
TOAST_SECS = 3.0

# Everything mpv-related you might want to tune is here. Your own ~/.config/mpv/mpv.conf
# (if any) is still read first; these command-line settings win over it.
MPV_ARGS = [
    "--fullscreen", "--force-window=immediate", "--keepaspect=no",   # keepaspect=no: fill the 16:9 frame
    "--no-osc", "--no-input-default-bindings", "--no-input-terminal", "--input-cursor=no",
    "--cursor-autohide=always", "--quiet", "--no-resume-playback",   # --quiet: log messages, no status line
    "--wayland-app-id=psymatic-arcade",   # the labwc rule that hides the mouse pointer matches this
    "--idle=no", "--keep-open=no", "--prefetch-playlist=yes",
    "--hwdec=auto-safe", "--audio-channels=stereo",
    "--alang=eng,en", "--slang=eng,en", "--sub-auto=fuzzy",           # English subs when the file has them
    "--sub-font-size=46", "--sub-margin-y=50",
    # Grey, soft-edged subtitles: pure white text makes the CRT's audio crackle (RF buzz
    # on peak white), confirmed on the TV 2026-12-13. Keep below about #C0C0C0.
    "--sub-color=#B4B4B4", "--sub-border-color=#202020", "--sub-border-size=2", "--sub-blur=0.6",
    "--cache=yes", "--demuxer-max-bytes=150MiB", "--demuxer-readahead-secs=90",  # ride out Wi-Fi dips
]

THEME = dict(bg="1C090C", fg="FFDCE2", dim="A06874", accent="C846FF", accent2="FFF046",
             accent3="46DCFF", hi_text="1C090C")  # ASS wants BBGGRR


# --- pads (same evdev reading as launcher/arcade.py) -------------------------------------
PAD_GLOB = "/dev/input/by-path/*-usb-0:*-event-joystick"
SKIP_SLOTS = {"1.3"}  # wireless keyboard receiver
BTN = {306: "a", 305: "b", 313: "start", 312: "select", 316: "home", 308: "l", 309: "r", 310: "z",
       304: "c_left", 314: "c_right"}  # C buttons: see -rightx:b0 / +rightx:b10 in tools/pi/gamecontrollerdb.txt
FMT = "llHHi"
SZ = struct.calcsize(FMT)


def die_with_parent():
    """Runs in the new mpv process: ask Linux to SIGTERM mpv if this wrapper ever dies, so a
    crashed wrapper can't leave a film playing with nobody in control."""
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except OSError:
        pass


class PadInput:
    def __init__(self):
        self.pads = {}   # slot -> dict(fd, x, y, hx, hy, dirs, repeat_at)
        self.next_scan = 0.0

    def scan(self):
        found = {}
        for p in sorted(glob.glob(PAD_GLOB)):
            slot = p.split("-usb-0:")[1].split(":")[0]
            if slot not in SKIP_SLOTS:
                found[slot] = p
        for slot, p in found.items():
            if slot not in self.pads:
                try:
                    self.pads[slot] = dict(fd=os.open(p, os.O_RDONLY | os.O_NONBLOCK), x=0.0, y=0.0,
                                           hx=0, hy=0, dirs=set(), repeat_at=0.0)
                except OSError:
                    pass
        for slot in list(self.pads):
            if slot not in found:
                os.close(self.pads.pop(slot)["fd"])

    def fds(self):
        return [p["fd"] for p in self.pads.values()]

    def poll(self):
        now = time.monotonic()
        if now >= self.next_scan:
            self.scan()
            self.next_scan = now + 2
        out = []
        for pad in self.pads.values():
            try:
                data = os.read(pad["fd"], SZ * 64)
            except OSError:
                self.next_scan = 0
                continue
            for i in range(0, len(data) - SZ + 1, SZ):
                _, _, typ, code, val = struct.unpack(FMT, data[i:i + SZ])
                if typ == 1 and code in BTN and val == 1:
                    out.append(BTN[code])
                elif typ == 3:
                    if code == 0:
                        pad["x"] = (val - 128) / 127
                    elif code == 1:
                        pad["y"] = (val - 128) / 127
                    elif code == 16:
                        pad["hx"] = val
                    elif code == 17:
                        pad["hy"] = val
        for pad in self.pads.values():  # stick / d-pad -> directions, with key repeat
            d = set()
            if pad["x"] < -0.6 or pad["hx"] < 0: d.add("left")
            if pad["x"] > 0.6 or pad["hx"] > 0: d.add("right")
            if pad["y"] < -0.6 or pad["hy"] < 0: d.add("up")
            if pad["y"] > 0.6 or pad["hy"] > 0: d.add("down")
            for k in d - pad["dirs"]:
                out.append(k)
                pad["repeat_at"] = now + 0.38
            if d and d == pad["dirs"] and now >= pad["repeat_at"]:
                out += sorted(d)
                pad["repeat_at"] = now + 0.12
            pad["dirs"] = d
        return out


class FifoInput:
    """Test hook: --keys-fifo PATH reads one button name per line instead of the pads."""

    def __init__(self, path):
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.buf = b""

    def fds(self):
        return [self.fd]

    def poll(self):
        try:
            self.buf += os.read(self.fd, 4096)
        except OSError:
            pass
        *lines, self.buf = self.buf.split(b"\n")
        return [l.decode().strip() for l in lines if l.strip()]


# --- ASS drawing helpers (mpv osd-overlay, 1280x720 coordinates) ---------------------------
def ass_clean(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def ass_box(x, y, w, h, fill, border=None, alpha="00"):
    b = f"\\bord4\\3c&H{border}&" if border else "\\bord0"
    return (f"{{\\an7\\pos({x},{y})\\shad0{b}\\1c&H{fill}&\\1a&H{alpha}&\\p1}}"
            f"m 0 0 l {w} 0 {w} {h} 0 {h}{{\\p0}}")


def ass_text(x, y, text, size, color, align=7, outline=None):
    o = f"\\bord3\\3c&H{outline}&" if outline else "\\bord0"
    return (f"{{\\an{align}\\pos({x},{y})\\fnDejaVu Sans Mono\\b1\\fs{size}\\shad0{o}"
            f"\\1c&H{color}&}}{ass_clean(text)}")


class Player:
    def __init__(self, show, seasons, si, ei, pos, input_src, mpv_extra):
        self.show, self.seasons, self.si = show, seasons, si
        self.eps = seasons[si].episodes
        self.start_idx, self.start_pos = ei, pos
        self.input = input_src
        self.mpv_extra = mpv_extra
        self.proc = self.sock = None
        self.buf = b""
        self.rid = 0
        self.pending = {}
        # live state from mpv
        self.idx = ei
        self.pos = None          # seconds into the current episode (None until known)
        self.duration = None
        self.paused = False
        self.volume = 100        # mpv starts at 100%; d-pad up/down changes it
        self.season_done = self.season_saved = False
        self.quitting = False
        # menu
        self.menu_open = False
        self.row = 0
        self.subs, self.sid = [], None   # [(track id, label)], currently selected id or None
        self.menu_until = 0.0
        self.toast_until = 0.0
        self.next_save = None

    # --- mpv process + socket
    def spawn(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log = open(LOG_DIR / f"crt-{time.strftime('%Y%m%d-%H%M%S')}.log", "w")
        files, first = [], True
        for i, ep in enumerate(self.eps):
            if i == self.start_idx and self.start_pos > REWIND_ON_RESUME:
                files += ["--{", f"--start={self.start_pos - REWIND_ON_RESUME:.1f}", ep.path, "--}"]
            else:
                files.append(ep.path)
        try:
            os.unlink(SOCK_PATH)
        except OSError:
            pass
        cmd = ["mpv", *MPV_ARGS, *self.mpv_extra,
               f"--script={HERE / 'crt_aspect.lua'}", f"--input-ipc-server={SOCK_PATH}",
               f"--playlist-start={self.start_idx}", *files]   # no "--": the per-file "--{ --}" groups must stay options
        # (episode paths are absolute, so none can be mistaken for an option)
        print("mpv:", " ".join(cmd[:3]), "...", len(self.eps), "episodes, start", self.start_idx, flush=True)
        self.proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     preexec_fn=die_with_parent)

    def connect(self, timeout=20.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end and self.proc.poll() is None:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.connect(SOCK_PATH)
                self.sock = s
                return True
            except OSError:
                time.sleep(0.1)
        return False

    def cmd(self, *args, cb=None):
        self.rid += 1
        if cb:
            self.pending[self.rid] = cb
        try:
            self.sock.sendall(json.dumps({"command": list(args), "request_id": self.rid}).encode() + b"\n")
        except OSError:
            pass

    # --- bookmark
    def save_bookmark(self):
        if self.season_done:
            if not self.season_saved:    # once only: this is called again on the way out
                self.season_saved = True
                lib.finish_season(self.seasons, self.show, self.si)
        elif self.pos is not None:
            lib.set_bookmark(self.show, self.eps[self.idx].rel, self.pos)

    # --- events from mpv
    def on_line(self, line):
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if "request_id" in msg:
            cb = self.pending.pop(msg["request_id"], None)
            if cb:
                cb(msg.get("data") if msg.get("error") == "success" else None)
            return
        ev = msg.get("event")
        if ev == "property-change":
            name, data = msg.get("name"), msg.get("data")
            if name == "time-pos" and data is not None:
                self.pos = float(data)
                if self.next_save is None:
                    self.next_save = time.monotonic() + SAVE_EVERY
            elif name == "playlist-pos" and data is not None and 0 <= data < len(self.eps):
                self.idx = int(data)
                self.pos, self.next_save = None, None   # wait for the new file's real position
                self.toast(self.eps[self.idx].title)
            elif name == "duration":
                self.duration = data
            elif name == "pause":
                self.paused = bool(data)
                self.draw_pause()
                self.save_bookmark()
        elif ev == "end-file" and msg.get("reason") == "eof":
            if self.idx >= len(self.eps) - 1:
                self.season_done = True
            else:  # roll the bookmark onto the next episode straight away
                lib.set_bookmark(self.show, self.eps[self.idx + 1].rel, 0)

    # --- overlays
    def overlay(self, oid, ass):
        if ass:
            self.cmd("osd-overlay", oid, "ass-events", ass, 1280, 720)
        else:
            self.cmd("osd-overlay", oid, "none", "")

    def toast(self, text):
        a = ass_text(120, 640, text, 38, THEME["fg"], align=1, outline="000000")
        self.overlay(2, a)
        self.toast_until = time.monotonic() + TOAST_SECS

    def draw_pause(self):
        self.overlay(3, ass_text(1160, 60, "PAUSED", 36, THEME["accent3"], align=9, outline="000000")
                     if self.paused else None)

    def draw_menu(self):
        if not self.menu_open:
            self.overlay(1, None)
            return
        T = THEME
        x0, y0, w, h = 130, 110, 760, 470
        ev = [ass_box(x0, y0, w, h, T["bg"], border=T["accent"], alpha="08")]
        ep = self.eps[self.idx]
        t = lib.fmt_time(self.pos or 0) + (" / " + lib.fmt_time(self.duration) if self.duration else "")
        ev.append(ass_text(x0 + 30, y0 + 22, ep.title if len(ep.title) <= 38 else ep.title[:36] + "..", 30, T["accent2"]))
        ev.append(ass_text(x0 + 30, y0 + 64, f"{t}   ep {self.idx + 1}/{len(self.eps)}", 26, T["dim"]))
        sub_txt = "off"
        for tid, label in self.subs:
            if tid == self.sid:
                sub_txt = label
        rows = [
            ("Play/Pause", "paused" if self.paused else "playing"),
            ("Seek", f"<< -{SEEK_BIG}s   +{SEEK_BIG}s >>"),
            ("Episode", "< previous   next >"),
            ("Subtitles", f"< {sub_txt} >" if self.subs else "none in this file"),
        ]
        for i, (label, val) in enumerate(rows):
            y = y0 + 125 + i * 62
            on = i == self.row
            if on:
                ev.append(ass_box(x0 + 20, y - 6, w - 40, 54, T["accent"], alpha="00"))
            ev.append(ass_text(x0 + 36, y, f"{label:<12}{val}", 32, T["hi_text"] if on else T["fg"]))
        ev.append(ass_text(x0 + 30, y0 + h - 52, "up/down row   left/right change   A do   B close", 22, T["dim"]))
        self.overlay(1, "\n".join(ev))

    # --- menu
    def open_menu(self):
        self.menu_open, self.row = True, 0
        self.menu_until = time.monotonic() + MENU_TIMEOUT
        self.cmd("get_property", "track-list", cb=self.on_tracks)
        self.draw_menu()

    def on_tracks(self, tracks):
        self.subs, self.sid = [], None
        for t in tracks or []:
            if t.get("type") != "sub":
                continue
            label = t.get("title") or t.get("lang") or f"track {t['id']}"
            if t.get("lang") and t.get("title") and t["lang"].lower() not in t["title"].lower():
                label = f"{t['lang']} {t['title']}"
            self.subs.append((t["id"], label[:22]))
            if t.get("selected"):
                self.sid = t["id"]
        if self.menu_open:
            self.draw_menu()

    def cycle_subs(self, step):
        ids = [None] + [tid for tid, _ in self.subs]
        if len(ids) < 2:
            return
        self.sid = ids[(ids.index(self.sid) + step) % len(ids)]
        self.cmd("set_property", "sid", self.sid if self.sid is not None else "no")

    def seek(self, secs):
        self.cmd("seek", secs, "relative")

    def change_volume(self, step):
        """Volume 0-100 in steps; mpv keeps it for the rest of the season."""
        self.volume = max(0, min(100, self.volume + step))
        self.cmd("set_property", "volume", self.volume)
        self.toast(f"Volume {self.volume}%")

    def on_action(self, act):
        now = time.monotonic()
        if self.menu_open:
            self.menu_until = now + MENU_TIMEOUT
            if act == "b":
                self.menu_open = False
            elif act == "up":
                self.row = (self.row - 1) % 4
            elif act == "down":
                self.row = (self.row + 1) % 4
            elif act in ("a", "left", "right"):
                step = -1 if act == "left" else 1
                if self.row == 0 and act == "a":
                    self.cmd("cycle", "pause")
                elif self.row == 1:
                    self.seek(SEEK_BIG * (step if act != "a" else 1))
                elif self.row == 2:
                    self.cmd("playlist-prev" if step < 0 else "playlist-next")
                elif self.row == 3:
                    self.cycle_subs(step)
            elif act == "start":
                self.cmd("cycle", "pause")
            self.draw_menu()
            return
        if act == "a":
            self.open_menu()
        elif act == "b":
            self.quitting = True
            self.cmd("quit")
        elif act == "start":
            self.cmd("cycle", "pause")
        elif act in ("left", "right"):
            self.seek(-SEEK_SMALL if act == "left" else SEEK_SMALL)
        elif act in ("c_left", "c_right"):
            self.seek(-SEEK_C if act == "c_left" else SEEK_C)
        elif act in ("up", "down"):
            self.change_volume(VOLUME_STEP if act == "up" else -VOLUME_STEP)

    # --- main loop
    def run(self):
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # saved + mpv stopped by the finally below
        self.spawn()
        try:
            return self.loop()
        finally:
            self.save_bookmark()
            try:
                self.proc.wait(timeout=1)     # normal exit: mpv is already closing
            except subprocess.TimeoutExpired:
                self.proc.terminate()         # we were told to stop while it was still playing
                try:
                    self.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.proc.kill()

    def loop(self):
        if not self.connect():
            print("could not talk to mpv (did it start? see ~/arcade-logs/crt-*.log)", file=sys.stderr)
            self.proc.terminate()
            return 1
        for i, name in enumerate(("time-pos", "playlist-pos", "duration", "pause"), 1):
            self.cmd("observe_property", i, name)
        while True:
            fds = [self.sock] + self.input.fds()
            try:
                r = select.select(fds, [], [], 0.1)[0]
            except (OSError, ValueError):
                break
            if self.sock in r:
                try:
                    data = self.sock.recv(65536)
                except OSError:
                    data = b""
                if not data:
                    break          # mpv closed: finished, killed by Home, or crashed
                self.buf += data
                *lines, self.buf = self.buf.split(b"\n")
                for line in lines:
                    self.on_line(line)
            for act in self.input.poll():
                self.on_action(act)
            now = time.monotonic()
            if self.menu_open and now > self.menu_until:
                self.menu_open = False
                self.draw_menu()
            if self.toast_until and now > self.toast_until:
                self.toast_until = 0.0
                self.overlay(2, None)
            if self.next_save and now >= self.next_save and not self.paused:
                self.save_bookmark()
                self.next_save = now + SAVE_EVERY
        return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", required=True)
    ap.add_argument("--root", help="CRT folder (default: crt.toml or auto-detect)")
    ap.add_argument("--episode", help="episode path inside the show folder; default is the bookmark")
    ap.add_argument("--pos", type=float, default=0.0, help="start seconds when --episode is given")
    ap.add_argument("--keys-fifo", help=argparse.SUPPRESS)
    args = ap.parse_args()

    root = Path(args.root) if args.root else lib.find_root()
    if not root or not root.is_dir():
        sys.exit("CRT folder not found (is the NAS mounted? set root in launcher/crt.toml)")
    try:
        seasons = lib.load_show(root, args.show)
    except OSError as e:
        sys.exit(f"can't read {root / args.show}: {e}")
    if not seasons:
        sys.exit(f"no video files in {root / args.show}")
    if args.episode:
        hit = lib.find_episode(seasons, args.episode)
        if not hit:
            sys.exit(f"episode not found: {args.episode}")
        si, ei, pos = hit[0], hit[1], args.pos
    else:
        place = lib.resolve_bookmark(seasons, args.show)
        if not place:    # don't guess: playing anything would overwrite the bookmark
            sys.exit(f"bookmarked episode not found: {lib.get_bookmark(args.show)[0]}")
        si, ei, pos = place
    src = FifoInput(args.keys_fifo) if args.keys_fifo else PadInput()
    extra = os.environ.get("CRT_MPV_EXTRA", "").split()   # test hook, e.g. --vo=null --ao=null
    sys.exit(Player(args.show, seasons, si, ei, pos, src, extra).run())


if __name__ == "__main__":
    main()
