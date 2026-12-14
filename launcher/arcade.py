#!/usr/bin/env python3
"""Psymatic Arcade launcher for the Pi (look adapted from ~/pi-console).

1. Player setup: each player presses A on their pad. That pad is locked to that
   player for the session (by receiver USB slot) and shows a live button test.
2. Game menu: launches the native ports with the pads in that order. The order
   reaches the games through SDL_JOYSTICK_DEVICE (system SDL2 adds the listed
   devices first, so they get joystick index 0, 1, 2, 3).

Pads are read straight from /dev/input (evdev), not through SDL, so we know which
receiver slot each press came from. Hold Home in a game to quit back here
(tools/pi/pad-quit.py does that).

    arcade.py               run fullscreen
    PSYMATIC_KEEP_WINDOW=0  old behaviour: close our window while something else runs
                            (shows the desktop in the gaps)
    arcade.py --windowed    run in a 960x540 window (keyboard works too)
    arcade.py --shot DIR    save preview PNGs of each screen and exit
"""
import glob
import json
import os
import random
import re
import select
import struct
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pygame

import crt_ui
import xmas

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
GAMES_PATH = HERE / "games.toml"
STATE_DIR = Path.home() / ".local/state/psymatic-arcade"
LOCK_PATH = STATE_DIR / "pads.json"

# Stay open behind whatever we start, so the desktop never shows in between.
KEEP_WINDOW = os.environ.get("PSYMATIC_KEEP_WINDOW", "1") != "0"
# Window name for us and, by inheritance, the SDL games. The labwc rule that hides the
# mouse pointer matches it (pi-system/home/.config/labwc/rc.xml).
APP_ID = "psymatic-arcade"
# SDL minimises a fullscreen window that loses focus, which would show the desktop when the
# other program closes. Off for our window only: run_in_front() doesn't pass it on.
MINIMIZE_HINT = "SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS"

CANVAS = (320, 240)  # 4:3, stretched to the 16:9 output on purpose
MARGIN = 24          # side gap, keeps clear of TV overscan
MARGIN_Y = 16        # top/bottom gap
RULE_Y = 52          # line under the header
FOOT_Y = 208         # line above the footer
THEME = dict(
    bg=(12, 9, 28), fg=(226, 220, 255), dim=(116, 104, 160),
    accent=(255, 70, 200), accent2=(70, 240, 255), accent3=(255, 220, 70),
    hi_text=(12, 9, 28),
)
PLAYER_COLS = [(255, 70, 200), (70, 240, 255), (255, 220, 70), (120, 255, 120)]

# --- pads (0e6f:1113 N64 clone, evdev codes; see docs/findings.md) -----------------
PAD_GLOB = "/dev/input/by-path/*-usb-0:*-event-joystick"
SKIP_SLOTS = {"1.3"}  # wireless keyboard receiver
BTN = {306: "a", 305: "b", 313: "start", 312: "select", 316: "home", 308: "l", 309: "r",
       310: "z", 304: "c-left", 314: "c-right", 315: "c-up", 307: "c-down"}
ABS_X, ABS_Y, HAT_X, HAT_Y = 0, 1, 16, 17
# Player lights: PS3 third-party output report 01 08 <mask> ..., mask bit n = light n+1.
# Needs write access to /dev/hidraw* (tools/pi/udev/70-psymatic-pads.rules).
# Re-sent every KEEPALIVE seconds, which may also stop the pads sleeping.
KEEPALIVE = 20
EV_KEY, EV_ABS = 1, 3
FMT = "llHHi"
SZ = struct.calcsize(FMT)
KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
        pygame.K_RETURN: "a", pygame.K_SPACE: "a", pygame.K_ESCAPE: "b", pygame.K_BACKSPACE: "b",
        pygame.K_TAB: "start", pygame.K_s: "select"}


class Pad:
    def __init__(self, path, slot, fd):
        self.path, self.slot, self.fd = path, slot, fd
        self.held = set()
        self.x = self.y = 0.0   # stick, -1..1
        self.hx = self.hy = 0   # d-pad
        self.dirs = set()       # current menu directions (stick or d-pad)
        self.repeat_at = 0.0
        self.last_seen = time.monotonic()
        self.hid = None         # hidraw fd for the lights
        self.light = None       # last mask sent

    @property
    def label(self):
        return "receiver " + self.slot.split(".")[-1]

    def event_path(self):
        return os.path.realpath(self.path)


class Pads:
    """All pad receivers, hotplug-aware. poll() returns [(slot, action)]."""

    def __init__(self):
        self.pads = {}  # slot -> Pad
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
                    self.pads[slot] = Pad(p, slot, os.open(p, os.O_RDONLY | os.O_NONBLOCK))
                except OSError:
                    pass
        for slot in list(self.pads):
            if slot not in found:
                pad = self.pads.pop(slot)
                os.close(pad.fd)
                if pad.hid is not None:
                    os.close(pad.hid)

    def hidraw_for(self, slot):
        pat = re.compile(r"/\d+-" + re.escape(slot) + ":")
        for h in glob.glob("/sys/class/hidraw/hidraw*"):
            if pat.search(os.path.realpath(h)):
                return "/dev/" + os.path.basename(h)
        return None

    def set_light(self, pad, mask):
        """Returns False if the lights can't be written (no permission)."""
        try:
            if pad.hid is None:
                dev = self.hidraw_for(pad.slot)
                if not dev:
                    return True
                pad.hid = os.open(dev, os.O_WRONLY | os.O_NONBLOCK)
            os.write(pad.hid, bytes([0, 0x01, 0x08, mask, 0, 0, 0, 0, 0]))
            pad.light = mask
            return True
        except PermissionError:
            return False
        except OSError:
            if pad.hid is not None:
                os.close(pad.hid)
            pad.hid = None
            return True

    def drain(self):
        """Throw away input that arrived while a game was running."""
        for pad in self.pads.values():
            try:
                while os.read(pad.fd, SZ * 64):
                    pass
            except OSError:
                pass
            pad.held.clear()
            pad.dirs.clear()
            pad.x = pad.y = 0.0
            pad.hx = pad.hy = 0

    def poll(self):
        now = time.monotonic()
        if now >= self.next_scan:
            self.scan()
            self.next_scan = now + 2
        out = []
        by_fd = {p.fd: p for p in self.pads.values()}
        r = select.select(list(by_fd), [], [], 0)[0] if by_fd else []
        for fd in r:
            pad = by_fd[fd]
            try:
                data = os.read(fd, SZ * 64)
            except OSError:
                self.next_scan = 0
                continue
            pad.last_seen = now
            for i in range(0, len(data) - SZ + 1, SZ):
                _, _, typ, code, val = struct.unpack(FMT, data[i:i + SZ])
                if typ == EV_KEY and code in BTN:
                    if val == 1:
                        pad.held.add(BTN[code])
                        out.append((pad.slot, BTN[code]))
                    elif val == 0:
                        pad.held.discard(BTN[code])
                elif typ == EV_ABS:
                    if code == ABS_X:
                        pad.x = (val - 128) / 127
                    elif code == ABS_Y:
                        pad.y = (val - 128) / 127
                    elif code == HAT_X:
                        pad.hx = val
                    elif code == HAT_Y:
                        pad.hy = val
        for pad in self.pads.values():  # stick/d-pad -> menu directions with repeat
            d = set()
            if pad.x < -0.6 or pad.hx < 0: d.add("left")
            if pad.x > 0.6 or pad.hx > 0: d.add("right")
            if pad.y < -0.6 or pad.hy < 0: d.add("up")
            if pad.y > 0.6 or pad.hy > 0: d.add("down")
            for k in d - pad.dirs:
                out.append((pad.slot, k))
                pad.repeat_at = now + 0.38
            if d and d == pad.dirs and now >= pad.repeat_at:
                out += [(pad.slot, k) for k in d]
                pad.repeat_at = now + 0.12
            pad.dirs = d
        return out


# --- screens -----------------------------------------------------------------------
class Setup:
    title = "player setup"

    def __init__(self, app):
        self.app = app

    def handle(self, slot, act):
        app = self.app
        order = app.order
        # A saved lock can name receivers that are no longer plugged in (moved port,
        # fewer pads today). Drop them on any input here so the pads that are present
        # move up and P1 can always start.
        order[:] = [sl for sl in order if sl in app.pads.pads]
        if act == "a" and slot and slot not in order and len(order) < 4:
            order.append(slot)
        elif act == "b" and slot in order:
            order.remove(slot)
        elif act == "z" and slot in order[:1]:
            order.clear()
        elif act == "start" and (slot is None or slot in order[:1]):
            if order:   # keyboard with no pads: carry on, but keep the saved lock
                app.save_lock()
            app.screen = app.menu
        elif act == "b" and slot is None:
            app.order.clear()

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        app.header(s, self.title)
        order = app.order
        bw, bh = (CANVAS[0] - 2 * MARGIN - 6) // 2, 64
        for i in range(4):
            x = MARGIN + (i % 2) * (bw + 6)
            y = RULE_Y + 6 + (i // 2) * (bh + 6)
            col = PLAYER_COLS[i]
            slot = order[i] if i < len(order) else None
            pad = app.pads.pads.get(slot) if slot else None
            pygame.draw.rect(s, col if slot else T["dim"], (x, y, bw, bh), 1)
            s.blit(app.big.render(f"P{i + 1}", False, col if slot else T["dim"]), (x + 6, y + 4))
            if not slot:
                msg = "press A to join" if i == len(order) else ""
                s.blit(f.render(msg, False, T["fg"]), (x + 6, y + 26))
                continue
            if not pad:
                s.blit(f.render("pad missing!", False, T["accent3"]), (x + 6, y + 26))
                continue
            s.blit(f.render(pad.label, False, T["dim"]), (x + 6, y + 21))
            # live stick
            cx, cy, r = x + bw - 19, y + 19, 13
            pygame.draw.rect(s, T["dim"], (cx - r, cy - r, 2 * r, 2 * r), 1)
            px, py = cx + int(pad.x * (r - 2)), cy + int(pad.y * (r - 2))
            pygame.draw.rect(s, col, (px - 2, py - 2, 4, 4))
            held = " ".join(sorted(pad.held)) or "-"
            s.blit(f.render(app.fit(held, bw - 12), False, T["fg"]), (x + 6, y + 35))
            hat = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}.get((pad.hx, pad.hy), "")
            if hat:
                s.blit(f.render("d-pad " + hat, False, T["fg"]), (x + 6, y + 48))
        extra = [p for sl, p in sorted(app.pads.pads.items()) if sl not in order]
        note = f"{len(app.pads.pads)} pads found" + (f", {len(extra)} not joined" if extra else "")
        s.blit(f.render(note, False, T["dim"]), (MARGIN, FOOT_Y - 13))
        app.footer(s, "a join  b leave  p1 start: done" if app.pads.pads else "no pads: press tab to go on")


class Menu:
    title = "games"

    def __init__(self, app):
        self.app = app
        self.sel = 0

    def items(self):
        app = self.app
        shown = [v for v in app.visualisers if v.get("season") != "christmas" or app.xmas]
        return shown + [dict(name="CRT TV", crt=True)] + app.games + [dict(name="player setup", setup=True)]

    def handle(self, slot, act):
        items = self.items()
        if act == "up":
            self.sel = (self.sel - 1) % len(items)
        elif act == "down":
            self.sel = (self.sel + 1) % len(items)
        elif act == "select":
            self.app.screen = self.app.setup
        elif act in ("a", "start"):
            it = items[self.sel]
            if it.get("setup"):
                self.app.screen = self.app.setup
            elif it.get("crt"):
                self.app.crt_shows.enter()
            elif it.get("page"):
                self.app.show_page(it)
            else:
                self.app.launch(it)

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        app.header(s, self.title)
        for i, it in enumerate(self.items()):
            y = RULE_Y + 6 + i * 17     # 7 rows fit above the P1-P4 line
            on = i == self.sel
            if on:
                pygame.draw.rect(s, T["accent"], (MARGIN, y - 1, CANVAS[0] - 2 * MARGIN, 17))
            s.blit(app.big.render(it["name"], False, T["hi_text"] if on else T["fg"]), (MARGIN + 6, y))
        x = MARGIN
        for i in range(4):
            slot = app.order[i] if i < len(app.order) else None
            ok = slot in app.pads.pads
            txt = f"P{i + 1}" + ("" if ok else " -")
            s.blit(f.render(txt, False, PLAYER_COLS[i] if ok else T["dim"]), (x, FOOT_Y - 27))
            x += 40
        s.blit(f.render("quit: hold home or ctrl+alt+a", False, T["dim"]), (MARGIN, FOOT_Y - 13))
        app.footer(s, "a play  select: player setup")


class App:
    def __init__(self, windowed=False, headless=False):
        self.windowed, self.headless = windowed, headless
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        cfg = tomllib.loads(GAMES_PATH.read_text())
        self.games, self.visualisers = cfg["games"], cfg.get("visualisers", [])
        self.themes = [(t, dict(t)) for t in (THEME, crt_ui.THEME)]   # the everyday colours
        self.xmas, self.next_season_check = None, 0.0
        self.check_season()
        # both: this window is X11 (XWayland) when pad-quit opens it, the games are Wayland
        os.environ["SDL_VIDEO_WAYLAND_WMCLASS"] = os.environ["SDL_VIDEO_X11_WMCLASS"] = APP_ID
        os.environ[MINIMIZE_HINT] = "0"
        pygame.display.init()
        pygame.font.init()
        self.open_window()
        self.canvas = pygame.Surface(CANVAS)
        mono = "dejavusansmono,liberationmono,monospace"
        self.font = pygame.font.SysFont(mono, 11, bold=True)
        self.big = pygame.font.SysFont(mono, 14, bold=True)
        self.clock = pygame.time.Clock()
        self.pads = Pads()
        self.pads.scan()
        self.order = self.load_lock()
        self.setup, self.menu = Setup(self), Menu(self)
        self.crt_shows, self.crt_seasons, self.crt_eps = crt_ui.Shows(self), crt_ui.Seasons(self), crt_ui.Episodes(self)
        locked_ok = self.order and all(sl in self.pads.pads for sl in self.order)
        self.screen = self.menu if locked_ok else self.setup
        self.noise, self.frame = [], 0
        self.toast_msg, self.toast_until = "", 0.0
        self.lights_ok, self.next_keepalive = True, 0.0

    def open_window(self):
        if self.headless:
            self.win = pygame.display.set_mode(CANVAS)
        elif self.windowed:
            self.win = pygame.display.set_mode((960, 540))
        else:
            self.win = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.mouse.set_visible(False)
        pygame.display.set_caption("Psymatic Arcade")

    def check_season(self):
        """Christmas look on for December, off again after, even if we run through midnight."""
        now = time.monotonic()
        if now < self.next_season_check:
            return
        self.next_season_check = now + 60
        if xmas.active() == bool(self.xmas):
            return
        menu = getattr(self, "menu", None)
        name = menu.items()[menu.sel]["name"] if menu else None
        self.xmas = None if self.xmas else xmas.Scene()
        for theme, everyday in self.themes:
            theme.update(everyday)
            if self.xmas:
                theme.update(xmas.COLOURS)
        if menu:   # Christmas Village comes or goes: keep the same item selected
            names = [it["name"] for it in menu.items()]
            menu.sel = names.index(name) if name in names else 0

    # --- session pad lock
    def load_lock(self):
        try:
            return [s for s in json.loads(LOCK_PATH.read_text())["order"]][:4]
        except (OSError, ValueError, KeyError):
            return []

    def save_lock(self):
        LOCK_PATH.write_text(json.dumps({"order": self.order, "saved": time.strftime("%F %T")}))

    def update_lights(self, force=False):
        """Joined pads show their player number, others are dark."""
        if not self.lights_ok:
            return
        now = time.monotonic()
        if now >= self.next_keepalive:
            force, self.next_keepalive = True, now + KEEPALIVE
        for slot, pad in self.pads.pads.items():
            mask = 1 << self.order.index(slot) if slot in self.order else 0
            if force or pad.light != mask:
                if not self.pads.set_light(pad, mask):
                    self.lights_ok = False
                    print("lights: no write access to hidraw, see tools/pi/udev", flush=True)
                    return

    def joystick_order(self):
        """Event device paths, joined players first, then any other pads."""
        slots = [s for s in self.order if s in self.pads.pads]
        slots += [s for s in sorted(self.pads.pads) if s not in slots]
        return [self.pads.pads[s].event_path() for s in slots]

    # --- drawing
    def fit(self, text, maxw):
        if self.font.size(text)[0] <= maxw:
            return text
        while text and self.font.size(text + "..")[0] > maxw:
            text = text[:-1]
        return text + ".."

    def header(self, s, title):
        T, f = THEME, self.font
        s.fill(T["bg"])
        if self.xmas:
            self.xmas.back(s)
            self.xmas.lights(s, MARGIN, CANVAS[0] - MARGIN, MARGIN_Y - 2)
            self.xmas.tree(s, CANVAS[0] - MARGIN - 20, MARGIN_Y + 7)
        else:
            if self.frame % 4 == 0 or not self.noise:
                cols = [T["accent"], T["accent2"], T["accent3"], T["dim"], T["dim"], T["bg"]]
                self.noise = [random.choice(cols) for _ in range((CANVAS[0] - 2 * MARGIN) // 4)]
            for i, c in enumerate(self.noise):
                pygame.draw.rect(s, c, (MARGIN + i * 4, MARGIN_Y, 4, 3))
        s.blit(self.big.render("psymatic arcade", False, T["accent2"]), (MARGIN, MARGIN_Y + 6))
        s.blit(f.render(title, False, T["fg"]), (MARGIN, MARGIN_Y + 22))
        pygame.draw.line(s, T["accent"], (MARGIN, RULE_Y), (CANVAS[0] - MARGIN, RULE_Y))

    def footer(self, s, text):
        T = THEME
        pygame.draw.line(s, T["dim"], (MARGIN, FOOT_Y), (CANVAS[0] - MARGIN, FOOT_Y))
        s.blit(self.font.render(text, False, T["dim"]), (MARGIN, FOOT_Y + 3))
        if self.xmas:
            self.xmas.snowman(s, CANVAS[0] - MARGIN - 12, FOOT_Y + 11)
        if time.monotonic() < self.toast_until:
            w = CANVAS[0] - 2 * MARGIN
            pygame.draw.rect(s, T["accent3"], (MARGIN, FOOT_Y - 46, w, 16))
            s.blit(self.font.render(self.fit(self.toast_msg, w - 8), False, T["hi_text"]), (MARGIN + 4, FOOT_Y - 44))

    def toast(self, msg, secs=3.0):
        self.toast_msg, self.toast_until = msg, time.monotonic() + secs

    def draw(self):
        self.screen.draw(self.canvas)
        pygame.transform.scale(self.canvas, self.win.get_size(), self.win)
        pygame.display.flip()
        self.frame += 1

    # --- games
    def launch(self, game):
        script = REPO / game["run"]
        if not script.exists():
            self.toast("missing: " + game["run"])
            return
        env = dict(os.environ)
        if order := self.joystick_order():
            env["SDL_JOYSTICK_DEVICE"] = ":".join(order)
        self.run_external([str(script)], env, game["name"])

    def show_page(self, item):
        """An HTML visualiser, fullscreen until B (web_viewer.py)."""
        folder = Path(item["page"]).expanduser()
        if not (folder / "index.html").exists():
            self.toast("missing: " + item["name"])
            return
        self.run_external([sys.executable, str(HERE / "web_viewer.py"), str(folder),
                           "--query", item.get("query", "")], name=item["name"])

    def run_external(self, argv, env=None, name=""):
        """Hand the screen to another program (a game, the CRT TV player) and take it back."""
        if KEEP_WINDOW and not self.windowed:
            self.run_in_front(argv, env, name)
            return
        pygame.display.quit()  # free the screen for it
        try:
            subprocess.run(argv, env=env)
        finally:
            pygame.display.init()
            self.open_window()
            self.pads.drain()
            self.update_lights(force=True)

    def run_in_front(self, argv, env, name):
        """Our window stays open behind the other program: "loading" until its window takes
        over, then the menu, ready for when it closes. Input is ignored meanwhile."""
        self.draw_loading(name)
        env = dict(env or os.environ)
        env.pop(MINIMIZE_HINT, None)
        try:
            proc = subprocess.Popen(argv, env=env)
        except OSError as e:
            self.toast(f"can't start: {e.strerror}")
            return
        covered = False
        while proc.poll() is None:
            for e in pygame.event.get():
                if e.type == pygame.WINDOWFOCUSLOST and not covered:
                    covered = True
                    self.draw()
            time.sleep(0.05)
        pygame.event.clear()
        self.pads.drain()
        self.update_lights(force=True)

    def draw_loading(self, name):
        s, T = self.canvas, THEME
        self.header(s, "loading")
        label = self.big.render(name or "loading", False, T["fg"])
        s.blit(label, label.get_rect(center=(CANVAS[0] // 2, (RULE_Y + FOOT_Y) // 2)))
        pygame.transform.scale(s, self.win.get_size(), self.win)
        pygame.display.flip()

    def run(self):
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    return
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_q and e.mod & pygame.KMOD_CTRL:
                        return
                    if e.key in KEYS:
                        self.screen.handle(None, KEYS[e.key])
            for slot, act in self.pads.poll():
                self.screen.handle(slot, act)
            self.update_lights()
            self.check_season()
            self.draw()
            self.clock.tick(30)


def shots(out):
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    app = App(headless=True)
    Path(out).mkdir(parents=True, exist_ok=True)
    slots = sorted(app.pads.pads)
    app.order = slots[:2]
    if slots:
        app.pads.pads[slots[0]].held = {"a", "z"}
        app.pads.pads[slots[0]].x = 0.7
    for name, scr in (("setup", app.setup), ("menu", app.menu)):
        app.screen = scr
        scr.draw(app.canvas)
        pygame.image.save(pygame.transform.scale(app.canvas, (1280, 720)), f"{out}/{name}.png")
    print("saved to", out)


def main():
    if "--shot" in sys.argv:
        shots(sys.argv[sys.argv.index("--shot") + 1])
        return
    App(windowed="--windowed" in sys.argv).run()


if __name__ == "__main__":
    main()
