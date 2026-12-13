"""CRT TV screens for the launcher: a list of shows, then a list of episodes.

    games menu -> "CRT TV" -> shows -> (A) plays the show where you left off
                                    -> (right) opens its episode list
    Playing runs crt_player.py. When it ends (B, Home, or end of season) you land on the
    show's episode list with the episode you were last on already selected.
"""
import re
import sys
from pathlib import Path

import pygame

import crt_lib as lib

PLAYER = Path(__file__).resolve().parent / "crt_player.py"
THEME = dict(
    bg=(12, 9, 28), fg=(226, 220, 255), dim=(116, 104, 160),
    accent=(255, 70, 200), accent2=(70, 240, 255), accent3=(255, 220, 70),
    hi_text=(12, 9, 28),
)
MARGIN, RULE_Y, FOOT_Y = 24, 52, 208   # same geometry as arcade.py


def _ep_tag(rel):
    """'S01E04' from a file name, or ''."""
    m = re.search(r"S(\d+)E(\d+)", rel, re.I)
    return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}" if m else ""


def _play(app, show, root, episode=None):
    argv = [sys.executable, str(PLAYER), "--show", show, "--root", str(root)]
    if episode:
        argv += ["--episode", episode]
    app.run_external(argv)


class Shows:
    title = "crt tv"

    def __init__(self, app):
        self.app = app
        self.sel = self.top = 0
        self.root, self.names, self.error = None, [], ""

    def enter(self):
        self.root, self.names, self.error = lib.find_root(), [], ""
        if not self.root:
            self.error = "CRT folder not found"
        else:
            try:
                self.names = lib.list_shows(self.root)
            except OSError:
                self.error = "can't read the NAS"
            if not self.error and not self.names:
                self.error = "no shows in the CRT folder"
        self.sel = min(self.sel, max(len(self.names) - 1, 0))
        self.app.screen = self

    def handle(self, slot, act):
        n = len(self.names)
        if act == "b":
            self.app.screen = self.app.menu
        elif not n:
            return
        elif act == "up":
            self.sel = (self.sel - 1) % n
        elif act == "down":
            self.sel = (self.sel + 1) % n
        elif act in ("right", "z"):
            self.app.crt_eps.enter(self.names[self.sel])
        elif act in ("a", "start"):
            show = self.names[self.sel]
            try:
                ok = bool(lib.load_show(self.root, show))
            except OSError:
                ok = False
            if not ok:
                self.app.toast("can't read " + show)
                return
            _play(self.app, show, self.root)
            self.app.crt_eps.enter(show)

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        app.header(s, self.title)
        if self.error:
            s.blit(app.big.render(self.error, False, T["accent3"]), (MARGIN, RULE_Y + 12))
            for n, line in enumerate(("is the NAS mounted?", "or set root in launcher/crt.toml")):
                s.blit(f.render(line, False, T["dim"]), (MARGIN, RULE_Y + 36 + n * 14))
            app.footer(s, "b back")
            return
        rows = 6
        self.top = min(max(self.top, self.sel - rows + 1), self.sel)
        for i in range(self.top, min(self.top + rows, len(self.names))):
            name = self.names[i]
            y = RULE_Y + 8 + (i - self.top) * 20
            on = i == self.sel
            if on:
                pygame.draw.rect(s, T["accent"], (MARGIN, y - 2, 320 - 2 * MARGIN, 18))
            tag = _ep_tag(lib.get_bookmark(name)[0] or "")
            tag_w = f.size(tag)[0] + 8 if tag else 0
            label = app.big.render(self._fit_big(name, 320 - 2 * MARGIN - 12 - tag_w), False,
                                   T["hi_text"] if on else T["fg"])
            s.blit(label, (MARGIN + 6, y))
            if tag:
                s.blit(f.render(tag, False, T["hi_text"] if on else T["dim"]),
                       (320 - MARGIN - 4 - f.size(tag)[0], y + 2))
        if len(self.names) > rows:
            s.blit(f.render(f"{self.sel + 1}/{len(self.names)}", False, T["dim"]), (MARGIN, FOOT_Y - 13))
        app.footer(s, "a play  right: episodes  b back")

    def _fit_big(self, text, maxw):
        big = self.app.big
        if big.size(text)[0] <= maxw:
            return text
        while text and big.size(text + "..")[0] > maxw:
            text = text[:-1]
        return text + ".."


class Episodes:
    ROWS = 8
    ROW_H = 16

    def __init__(self, app):
        self.app = app
        self.show, self.seasons, self.rows = "", [], []
        self.sel = self.top = 0
        self.mark = None   # (rel, seconds) of the bookmark

    @property
    def title(self):
        return self.show

    def enter(self, show):
        app = self.app
        root = app.crt_shows.root
        try:
            seasons = lib.load_show(root, show)
        except OSError:
            seasons = []
        if not seasons:
            app.toast("can't read " + show)
            app.crt_shows.enter()
            return
        self.show, self.seasons = show, seasons
        self.mark = lib.get_bookmark(show)
        self.rows = []
        for si, season in enumerate(seasons):
            if len(seasons) > 1 or season.name:
                self.rows.append(("hdr", season.name or "episodes"))
            self.rows += [("ep", si, ei) for ei in range(len(season.episodes))]
        want = lib.resolve_bookmark(seasons, show)[:2]
        self.sel = next((i for i, r in enumerate(self.rows) if r[0] == "ep" and r[1:] == want), 0)
        if self.rows[self.sel][0] == "hdr":
            self.sel = 1
        self.top = 0
        app.screen = self

    def _ep(self, row):
        return self.seasons[row[1]].episodes[row[2]]

    def _move(self, step):
        i = self.sel
        for _ in range(len(self.rows)):
            i = (i + step) % len(self.rows)
            if self.rows[i][0] == "ep":
                self.sel = i
                return

    def handle(self, slot, act):
        app = self.app
        if act == "b":
            app.crt_shows.enter()
        elif act == "up":
            self._move(-1)
        elif act == "down":
            self._move(1)
        elif act in ("left", "right"):   # page up / down, no wrap
            step = 1 if act == "right" else -1
            for _ in range(self.ROWS - 1):
                j = self.sel + step
                while 0 <= j < len(self.rows) and self.rows[j][0] == "hdr":
                    j += step
                if not 0 <= j < len(self.rows):
                    break
                self.sel = j
        elif act in ("a", "start", "z"):
            ep = self._ep(self.rows[self.sel])
            resume = act != "z" and self.mark and self.mark[0] == ep.rel
            _play(app, self.show, app.crt_shows.root, None if resume else ep.rel)
            self.enter(self.show)

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        app.header(s, app.fit(self.show, 320 - 2 * MARGIN))
        first = self.sel - 1 if self.sel and self.rows[self.sel - 1][0] == "hdr" else self.sel  # keep its season title in view
        if first < self.top:
            self.top = first
        if self.sel >= self.top + self.ROWS:
            self.top = self.sel - self.ROWS + 1
        for n, i in enumerate(range(self.top, min(self.top + self.ROWS, len(self.rows)))):
            row = self.rows[i]
            y = RULE_Y + 6 + n * self.ROW_H
            w = 320 - 2 * MARGIN
            if row[0] == "hdr":
                s.blit(f.render(app.fit(row[1].lower(), w), False, T["accent3"]), (MARGIN, y))
                continue
            ep, on = self._ep(row), i == self.sel
            if on:
                pygame.draw.rect(s, T["accent"], (MARGIN, y - 2, w, self.ROW_H))
            here = self.mark and self.mark[0] == ep.rel
            right = lib.fmt_time(self.mark[1]) if here and self.mark[1] > 1 else ""
            left = ("> " if here else "  ") + ep.title
            maxw = w - 8 - (f.size(right)[0] + 8 if right else 0)
            col = T["hi_text"] if on else (T["accent2"] if here else T["fg"])
            s.blit(f.render(app.fit(left, maxw), False, col), (MARGIN + 4, y))
            if right:
                s.blit(f.render(right, False, T["hi_text"] if on else T["dim"]),
                       (320 - MARGIN - 4 - f.size(right)[0], y))
        app.footer(s, "a play  z from start  b back")
