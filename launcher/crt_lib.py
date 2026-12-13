"""CRT TV channel: shared helpers (no pygame, no mpv, so both the launcher menu and
the player can import it).

Finds the shows on the NAS, puts episodes in order, and remembers where each show
was up to. The bookmark lives on the Pi's SD card (not the NAS) in
~/.local/state/psymatic-arcade/crt.json, so it survives power cuts and a missing NAS.

Folder shapes it understands (names are examples):
    CRT/Mr. Bean/01 MrBean.avi ...                  one flat season
    CRT/Buffy/Season 01/S01E01 Welcome.mp4 ...      one folder per season
    CRT/Sex and the City/S01/S01E01 - Pilot.mkv     same, different folder name
A "season" is simply the folder the episode files sit in. Playback stops at the
end of a season.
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


def list_shows(root):
    """Show names (sub-folders of the CRT folder), in order. Raises OSError if the NAS
    can't be read."""
    with os.scandir(root) as it:
        names = [e.name for e in it if e.is_dir() and _visible(e.name)]
    return sorted(names, key=natural_key)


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


def load_show(root, show):
    """All the show's episodes as a list of Season, in play order. [] if none found."""
    show_dir = Path(root) / show
    groups = {}
    for dirpath, dirnames, filenames in os.walk(show_dir):
        dirnames[:] = [d for d in dirnames if _visible(d)]
        vids = [f for f in filenames if _visible(f) and Path(f).suffix.lower() in VIDEO_EXTS]
        if vids:
            groups[dirpath] = vids
    seasons = []
    for dirpath in sorted(groups, key=lambda d: natural_key(os.path.relpath(d, show_dir))):
        rel_dir = os.path.relpath(dirpath, show_dir)
        eps = [Episode(show_dir, (f if rel_dir == "." else f"{rel_dir}/{f}").replace(os.sep, "/"))
               for f in sorted(groups[dirpath], key=natural_key)]
        seasons.append(Season("" if rel_dir == "." else rel_dir.replace(os.sep, " / "), eps))
    return seasons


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
    """Save atomically (write a temp file, flush it to disk, then rename over the old
    one) so a power cut mid-write can't leave a half-written file."""
    state = _read_state()
    state.setdefault("shows", {})[show] = {
        "file": rel, "pos": round(float(pos), 1), "saved": time.strftime("%F %T")}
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


def find_episode(seasons, rel):
    """(season index, episode index) of the episode with this rel path, else None."""
    for si, s in enumerate(seasons):
        for ei, e in enumerate(s.episodes):
            if e.rel == rel:
                return si, ei
    return None


def resolve_bookmark(seasons, show):
    """Where to resume: (season index, episode index, seconds). If the bookmarked file
    has been renamed or removed, start the show from the top."""
    rel, pos = get_bookmark(show)
    hit = find_episode(seasons, rel) if rel else None
    if hit:
        return hit[0], hit[1], pos
    return 0, 0, 0.0


def after_season(seasons, si):
    """Where the bookmark goes when season `si` finishes: the start of the next season,
    or back to episode 1 when the whole show is done."""
    return (si + 1, 0) if si + 1 < len(seasons) else (0, 0)


def fmt_time(secs):
    secs = int(max(0, secs))
    h, m, s = secs // 3600, secs % 3600 // 60, secs % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
