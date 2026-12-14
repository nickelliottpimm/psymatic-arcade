"""CRT TV screens for the launcher: shows (and films), seasons, episodes.

    games menu -> "CRT TV" -> shows -> (A) plays the show where you left off
                                    -> (right) opens its episode list
    Playing runs crt_player.py. When it ends (B, Home, or end of season) you land on the
    episode list of the season you were in, with your episode already selected. B there
    goes up to the list of seasons (if there is more than one), and B again to the shows.
    Each season remembers its own place.
"""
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


def _place_tag(show):
    """Short 'where you are' for the shows list: S01E04, or the time for a loose film."""
    rel, pos = lib.get_bookmark(show)
    num = lib.ep_number(rel) if rel else None
    if num:
        return f"S{num[0]:02d}E{num[1]:02d}"
    return lib.fmt_time(pos) if rel == show and pos > 1 else ""


def _play(app, show, root, episode, pos=0.0):
    app.run_external([sys.executable, str(PLAYER), "--show", show, "--root", str(root),
                      "--episode", episode, "--pos", f"{pos:.1f}"])


class Shows:
    title = "crt tv"

    def __init__(self, app):
        self.app = app
        self.sel = self.top = 0
        self.root, self.names, self.tags, self.error = None, [], {}, ""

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
        self.tags = {n: _place_tag(n) for n in self.names}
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
                seasons = lib.load_show(self.root, show)
            except OSError:
                seasons = []
            if not seasons:
                self.app.toast("can't read " + lib.show_label(show))
                return
            place = lib.resolve_bookmark(seasons, show)
            if place:
                si, ei, pos = place
                _play(self.app, show, self.root, seasons[si].episodes[ei].rel, pos)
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
            tag = self.tags.get(name, "")
            tag_w = f.size(tag)[0] + 8 if tag else 0
            label = app.big.render(self._fit_big(lib.show_label(name), 320 - 2 * MARGIN - 12 - tag_w), False,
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


class Seasons:
    """Pick a season. Uses the show that Episodes has loaded."""
    ROWS = 7

    def __init__(self, app):
        self.app = app
        self.sel = self.top = 0
        self.tags, self.here = [], None

    def enter(self, sel):
        eps = self.app.crt_eps
        place = lib.resolve_bookmark(eps.seasons, eps.show)
        self.here = place[0] if place and lib.get_bookmark(eps.show)[0] else None
        self.tags = []
        for si, season in enumerate(eps.seasons):
            at, n = lib.season_place(eps.seasons, eps.show, si), len(season.episodes)
            self.tags.append(f"{at[0] + 1}/{n}" if at else str(n))
        self.sel, self.top = sel, 0
        self.app.screen = self

    def handle(self, slot, act):
        eps, n = self.app.crt_eps, len(self.app.crt_eps.seasons)
        if act == "b":
            self.app.crt_shows.enter()
        elif act == "up":
            self.sel = (self.sel - 1) % n
        elif act == "down":
            self.sel = (self.sel + 1) % n
        elif act in ("a", "start", "right", "z"):
            eps.enter(eps.show, self.sel)

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        eps, w = app.crt_eps, 320 - 2 * MARGIN
        app.header(s, app.fit(lib.show_label(eps.show), w))
        self.top = min(max(self.top, self.sel - self.ROWS + 1), self.sel)
        for i in range(self.top, min(self.top + self.ROWS, len(eps.seasons))):
            y, on, here = RULE_Y + 8 + (i - self.top) * 20, i == self.sel, i == self.here
            if on:
                pygame.draw.rect(s, T["accent"], (MARGIN, y - 2, w, 18))
            tag = self.tags[i]
            name = ("> " if here else "  ") + (eps.seasons[i].name or "main")
            col = T["hi_text"] if on else (T["accent2"] if here else T["fg"])
            s.blit(app.big.render(app.crt_shows._fit_big(name, w - 16 - f.size(tag)[0]), False, col),
                   (MARGIN + 4, y))
            s.blit(f.render(tag, False, T["hi_text"] if on else T["dim"]),
                   (320 - MARGIN - 4 - f.size(tag)[0], y + 2))
        app.footer(s, "a open season  b shows")


class Episodes:
    """One season's episodes. `seasons` holds the whole show."""
    ROWS = 9
    ROW_H = 16

    def __init__(self, app):
        self.app = app
        self.show, self.seasons, self.si = "", [], 0
        self.sel = self.top = 0
        self.mark = None   # (episode index, seconds) last watched in this season

    @property
    def title(self):
        return self.show

    def enter(self, show, si=None):
        """Open season `si`, or the season the bookmark is in."""
        app = self.app
        try:
            seasons = lib.load_show(app.crt_shows.root, show)
        except OSError:
            seasons = []
        if not seasons or (si is not None and si >= len(seasons)):
            app.toast("can't read " + lib.show_label(show))
            app.crt_shows.enter()
            return
        self.show, self.seasons = show, seasons
        if si is None:
            place = lib.resolve_bookmark(seasons, show)
            if not place:
                app.toast("last episode not found, pick one", 6)
                if len(seasons) > 1:
                    app.crt_seasons.enter(0)
                    return
            si = place[0] if place else 0
        self.si = si
        self.mark = lib.season_place(seasons, show, si)
        self.sel, self.top = self.mark[0] if self.mark else 0, 0
        app.screen = self

    def handle(self, slot, act):
        app, eps = self.app, self.seasons[self.si].episodes
        if act == "b":
            if len(self.seasons) > 1:
                app.crt_seasons.enter(self.si)
            else:
                app.crt_shows.enter()
        elif act == "up":
            self.sel = (self.sel - 1) % len(eps)
        elif act == "down":
            self.sel = (self.sel + 1) % len(eps)
        elif act in ("left", "right"):   # page up / down, no wrap
            step = (self.ROWS - 1) * (1 if act == "right" else -1)
            self.sel = max(0, min(len(eps) - 1, self.sel + step))
        elif act in ("a", "start", "z"):
            resume = act != "z" and self.mark and self.mark[0] == self.sel
            _play(app, self.show, app.crt_shows.root, eps[self.sel].rel, self.mark[1] if resume else 0.0)
            self.enter(self.show)

    def draw(self, s):
        app, T, f = self.app, THEME, self.app.font
        w, season = 320 - 2 * MARGIN, self.seasons[self.si]
        tail = f" / {season.name}" if season.name else ""
        app.header(s, app.fit(app.fit(lib.show_label(self.show), w - f.size(tail)[0]) + tail, w))
        self.top = min(max(self.top, self.sel - self.ROWS + 1), self.sel)
        for i in range(self.top, min(self.top + self.ROWS, len(season.episodes))):
            y, on = RULE_Y + 6 + (i - self.top) * self.ROW_H, i == self.sel
            if on:
                pygame.draw.rect(s, T["accent"], (MARGIN, y - 2, w, self.ROW_H))
            here = self.mark and self.mark[0] == i
            right = lib.fmt_time(self.mark[1]) if here and self.mark[1] > 1 else ""
            left = ("> " if here else "  ") + season.episodes[i].title
            maxw = w - 8 - (f.size(right)[0] + 8 if right else 0)
            col = T["hi_text"] if on else (T["accent2"] if here else T["fg"])
            s.blit(f.render(app.fit(left, maxw), False, col), (MARGIN + 4, y))
            if right:
                s.blit(f.render(right, False, T["hi_text"] if on else T["dim"]),
                       (320 - MARGIN - 4 - f.size(right)[0], y))
        app.footer(s, "a play  z from start  b " + ("seasons" if len(self.seasons) > 1 else "back"))
