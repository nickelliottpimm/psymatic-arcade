"""CRT TV channel: shared helpers (no pygame, no mpv, so both the launcher menu and
the player can import it).

Finds the shows on the NAS, puts episodes in order, and remembers where each show
was up to. The bookmark lives on the Pi's SD card (not the NAS) in
~/.local/state/psymatic-arcade/crt.json, so it survives power cuts and a missing NAS.

Folder shapes it understands (names are examples):
    CRT/Mr. Bean/01 MrBean.avi ...                  one flat season
    CRT/Buffy/Season 01/S01E01 Welcome.mp4 ...      one folder per season
    CRT/Sex and the City/S01/S01E01 - Pilot.mkv     same, different folder name
    CRT/The Ref (1994)/The.Ref.1994.mkv             a film in its own folder
    CRT/The Muppet Christmas Carol (1992).mkv       a film as a loose file
A "season" is simply the folder the episode files sit in. Playback stops at the
end of a season. Extras folders (Featurettes, Extras, ...) are listed last and are
never "next up".
"""
import json
import os
import re
import tempfile
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "crt.toml"
STATE_DIR = Path.home() / ".local/state/psymatic-arcade"
STATE_PATH = STATE_DIR / "crt.json"

VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".mov", ".m4v", ".webm", ".mpg", ".mpeg", ".ts", ".wmv", ".flv"}

# Where to look for a folder called CRT when crt.toml doesn't say. First hit wins.
AUTO_GLOBS = ["/mnt/*/CRT", "/mnt/*/*/CRT", "/media/*/CRT", "/media/*/*/CRT",
              "/media/*/*/*/CRT", "~/*/CRT", "~/*/*/CRT"]


def natural_key(s):
    """'Episode 2' sorts before 'Episode 10'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def find_root():
    """The CRT folder: crt.toml `root = "..."` if set, else the first CRT folder found
    under the usual mount points. Returns a Path or None."""
    try:
        cfg = tomllib.loads(CONFIG_PATH.read_text())
        root = Path(os.path.expanduser(cfg.get("root", ""))) if cfg.get("root") else None
        if root:
            return root if root.is_dir() else None
    except (OSError, ValueError):
        pass
    import glob
    for pat in AUTO_GLOBS:
        for p in sorted(glob.glob(os.path.expanduser(pat))):
            if os.path.isdir(p):
                return Path(p)
    return None


def _visible(name):
    # '.', '._x' (Mac junk), '@Recycle' and '.@__thumb' (QNAP's own folders) are not shows.
    return not name.startswith((".", "@"))


def _is_video(name):
    return _visible(name) and Path(name).suffix.lower() in VIDEO_EXTS


def list_shows(root):
    """Show names (sub-folders of the CRT folder, plus loose video files = films), in
    order. Raises OSError if the NAS can't be read."""
    with os.scandir(root) as it:
        names = [e.name for e in it if (_visible(e.name) if e.is_dir() else _is_video(e.name))]
    return sorted(names, key=natural_key)


def show_label(name):
    """What to call a show on screen: a loose film loses its '.mkv'."""
    return Path(name).stem if _is_video(name) else name


EXTRAS = re.compile(r"(^|/)(featurettes?|extras?|bonus.*|behind the scenes|deleted scenes|"
                    r"interviews?|trailers?|samples?|shorts)(/|$)", re.I)


class Episode:
    def __init__(self, show_dir, rel):
        self.rel = rel                       # path inside the show folder, '/' separated
        self.path = str(Path(show_dir) / rel)
        stem = Path(rel).stem
        self.title = stem

    def __repr__(self):
        return f"Episode({self.rel!r})"


class Season:
    def __init__(self, name, episodes):
        self.name = name                     # folder name, or "" for files directly in the show
        self.episodes = episodes

    @property
    def is_extras(self):
        return bool(EXTRAS.search(self.name.replace(" / ", "/")))


def _raise(err):
    raise err


def load_show(root, show):
    """All the show's episodes as a list of Season, in play order. [] if none found.
    Raises OSError if any of it can't be read: a half-read show would look as if the
    bookmarked episode had gone."""
    show_dir = Path(root) / show
    if _is_video(show) and show_dir.is_file():      # a film sitting directly in the CRT folder
        return [Season("", [Episode(root, show)])]
    groups = {}
    for dirpath, dirnames, filenames in os.walk(show_dir, onerror=_raise):
        dirnames[:] = [d for d in dirnames if _visible(d)]
        vids = [f for f in filenames if _is_video(f)]
        if vids:
            groups[dirpath] = vids
    seasons = []
    for dirpath in sorted(groups, key=lambda d: natural_key(os.path.relpath(d, show_dir))):
        rel_dir = os.path.relpath(dirpath, show_dir)
        eps = [Episode(show_dir, (f if rel_dir == "." else f"{rel_dir}/{f}").replace(os.sep, "/"))
               for f in sorted(groups[dirpath], key=natural_key)]
        seasons.append(Season("" if rel_dir == "." else rel_dir.replace(os.sep, " / "), eps))
    return sorted(seasons, key=lambda s: s.is_extras)   # stable: extras go last


# --- bookmarks -----------------------------------------------------------------------
def _read_state():
    try:
        return json.loads(STATE_PATH.read_text())
    except (OSError, ValueError):
        return {}


def get_bookmark(show):
    """(episode rel path, seconds in) or (None, 0.0)."""
    b = _read_state().get("shows", {}).get(show) or {}
    try:
        return b.get("file"), float(b.get("pos", 0.0))
    except (TypeError, ValueError):
        return None, 0.0


def set_bookmark(show, rel, pos):
    """Remember this as the show's place, and as the place within its season (so watching
    another season doesn't lose it). Saves atomically (write a temp file, flush it to disk,
    then rename over the old one) so a power cut mid-write can't leave a half-written file."""
    state = _read_state()
    old = state.setdefault("shows", {}).get(show) or {}
    place = {"file": rel, "pos": round(float(pos), 1), "saved": time.strftime("%F %T")}
    places = dict(old.get("seasons") or {})
    if not places and old.get("file"):               # bookmark from before places were kept
        places[_folder(old["file"])] = {k: old.get(k) for k in ("file", "pos", "saved")}
    places[_folder(rel)] = place
    state["shows"][show] = {**place, "seasons": places}
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=STATE_DIR, prefix=".crt-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(state, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, STATE_PATH)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _folder(rel):
    return rel.rpartition("/")[0]


def ep_number(rel):
    """(season, episode) from 'S08E12', 'S0812' or '8x12' in the file name, or from a
    numbered file in a numbered folder ('Season 8/12 Title.avi'). None if unclear."""
    folder, _, name = rel.rpartition("/")
    m = (re.search(r"(?<![a-z])S(\d{1,2})[ ._-]*E(\d{1,3})", name, re.I)
         or re.match(r"S(\d\d)(\d\d)(?!\d)", name, re.I)
         or re.search(r"(?<!\d)(\d{1,2})x(\d\d)(?!\d)", name, re.I))
    if m:
        return int(m.group(1)), int(m.group(2))
    d = re.search(r"(?:season|series|s)[ ._-]*(\d{1,2})$", folder, re.I)
    e = re.match(r"(?:episode|ep|e)?[ ._-]*(\d{1,3})(?!\d)", name, re.I)
    return (int(d.group(1)), int(e.group(1))) if d and e else None


def find_episode(seasons, rel):
    """(season index, episode index) of the episode with this rel path. If its folder or
    file has been renamed since, look for the same file name elsewhere in the show, then for
    the same season and episode number. None if there is no single clear match."""
    every = [(si, ei, e.rel) for si, s in enumerate(seasons) for ei, e in enumerate(s.episodes)]
    name, num = rel.rpartition("/")[2].lower(), ep_number(rel)
    for same in (lambda r: r == rel,
                 lambda r: r.rpartition("/")[2].lower() == name,
                 lambda r: num is not None and ep_number(r) == num):
        hits = [(si, ei) for si, ei, r in every if same(r)]
        if len(hits) == 1:
            return hits[0]
    return None


def resolve_bookmark(seasons, show):
    """Where to resume: (season index, episode index, seconds). A show never watched starts
    at the top. None if there is a bookmark but its episode can't be found: let the viewer
    choose, because playing anything would overwrite the bookmark."""
    rel, pos = get_bookmark(show)
    if not rel:
        return 0, 0, 0.0
    hit = find_episode(seasons, rel)
    return (*hit, pos) if hit else None


def season_place(seasons, show, si):
    """(episode index, seconds) last watched in season `si`, or None if not watched."""
    b = _read_state().get("shows", {}).get(show) or {}
    best = None
    for p in [*(b.get("seasons") or {}).values(), b]:
        hit = find_episode(seasons, p["file"]) if p.get("file") else None
        if hit and hit[0] == si and (best is None or (p.get("saved") or "") >= best[0]):
            best = (p.get("saved") or "", hit[1], float(p.get("pos") or 0.0))
    return best[1:] if best else None


def finish_season(seasons, show, si):
    """Season `si` played to the end: it starts from the top next time, and the show's
    bookmark moves to the next season (where you left off in it, if you had started it), or
    back to the first season when the whole show is done."""
    set_bookmark(show, seasons[si].episodes[0].rel, 0)
    nxt = si + 1 if si + 1 < len(seasons) and not seasons[si + 1].is_extras else 0
    ei, pos = season_place(seasons, show, nxt) or (0, 0.0)
    set_bookmark(show, seasons[nxt].episodes[ei].rel, pos)


def fmt_time(secs):
    secs = int(max(0, secs))
    h, m, s = secs // 3600, secs % 3600 // 60, secs % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
