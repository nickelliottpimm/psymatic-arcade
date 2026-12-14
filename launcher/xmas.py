"""Christmas look for the launcher: falling pixel snow, fairy lights, a tree, a snowman.

On by itself from 1 December to 6 January, then the normal look comes back.
PSYMATIC_XMAS=1 forces it on, PSYMATIC_XMAS=0 forces it off.

Nothing here is brighter than about (190, 195, 205): near-white areas make the CRT's
audio buzz (see the subtitle note in crt_player.py).
"""
import math
import os
import random
import time

COLOURS = dict(bg=(8, 14, 30), dim=(104, 124, 150), accent=(214, 48, 58), accent2=(96, 208, 116),
               accent3=(240, 190, 70))
SNOW = (186, 194, 205)
BULBS = [(226, 56, 60), (240, 190, 70), (80, 200, 100), (80, 150, 235)]
W, H = 320, 240

TREE = ["......y......",
        ".....yyy.....",
        "......g......",
        ".....ggg.....",
        "....ggogg....",
        ".....ggg.....",
        "....gggog....",
        "...goggggg...",
        "....ggggg....",
        "...gggoggg...",
        "..ggggggogg..",
        ".gogggoggggg.",
        "......b......",
        "......b......"]
SNOWMAN = ["...kkkk...",
           "...kkkk...",
           "..kkkkkk..",
           "...ssss...",
           "..sksksss.",
           "..ssooss..",
           "..ssssss..",
           "..rrrrrr..",
           ".sssrrsss.",
           "ssssrsssss",
           "sssskssss.",
           "ssssssssss",
           "sssskssss.",
           ".ssssssss."]
INK = dict(y=(240, 190, 70), g=(40, 140, 70), b=(120, 76, 44), k=(52, 58, 78), s=SNOW,
           o=(226, 120, 50), r=(214, 48, 58))


def active():
    force = os.environ.get("PSYMATIC_XMAS")
    if force in ("0", "1"):
        return force == "1"
    t = time.localtime()
    return t.tm_mon == 12 or (t.tm_mon == 1 and t.tm_mday <= 6)


class Scene:
    def __init__(self):
        # x, y, speed, sway phase, size: far flakes are small, dim and slow
        self.flakes = [[random.uniform(0, W), random.uniform(0, H), 0, random.uniform(0, 6.3), s]
                       for s in [0] * 34 + [1] * 16 + [2] * 7]
        for f in self.flakes:
            f[2] = (9, 17, 26)[f[4]] * random.uniform(0.8, 1.25)
        self.last = time.monotonic()
        self.drift = [int(231 + 3 * math.sin(x / 31) + 2 * math.sin(x / 13 + 1)) for x in range(W)]

    def back(self, s):
        """Snow and ground, drawn straight after the background so text stays on top."""
        now = time.monotonic()
        dt, self.last = min(now - self.last, 0.1), now
        for f in self.flakes:
            f[1] += f[2] * dt
            if f[1] > H:
                f[0], f[1] = random.uniform(0, W), -4
            x, y = int(f[0] + 5 * math.sin(now * 0.9 + f[3])) % W, int(f[1])
            if f[4] == 0:
                s.fill((66, 78, 104), (x, y, 1, 1))
            elif f[4] == 1:
                s.fill((110, 122, 146), (x, y, 2, 2))
            else:                                    # a little six-pointed-ish flake
                for dx, dy in ((0, 0), (-1, -1), (1, -1), (-1, 1), (1, 1), (-2, 0), (2, 0), (0, -2), (0, 2)):
                    s.fill((140, 152, 174), (x + dx, y + dy, 1, 1))
        for x, y in enumerate(self.drift):
            s.fill((112, 126, 152), (x, y, 1, H - y))
            s.fill((160, 172, 192), (x, y, 1, 1))

    def lights(self, s, x0, x1, y):
        """A string of bulbs; every other one lit, swapping about once a second."""
        beat = int(time.monotonic() * 1.2)
        for x in range(x0, x1):
            s.fill((50, 84, 66), (x, y + int(1.5 + 1.5 * math.sin((x - x0) / 16 * math.pi)), 1, 1))
        for n, x in enumerate(range(x0 + 4, x1 - 2, 10)):
            col = BULBS[n % len(BULBS)]
            if (n + beat) % 2:
                col = tuple(c * 2 // 5 for c in col)
            s.fill(col, (x, y + 2, 3, 3))

    def tree(self, s, x, y):
        self._art(s, TREE, x, y, int(time.monotonic() * 1.5))

    def snowman(self, s, x, y):
        self._art(s, SNOWMAN, x, y)

    @staticmethod
    def _art(s, art, x, y, beat=None):
        n = 0
        for j, row in enumerate(art):
            for i, ch in enumerate(row):
                if ch == ".":
                    continue
                col = INK[ch]
                if ch == "o" and beat is not None:   # baubles twinkle
                    n += 1
                    col = BULBS[(n + beat) % len(BULBS)]
                s.fill(col, (x + i, y + j, 1, 1))
