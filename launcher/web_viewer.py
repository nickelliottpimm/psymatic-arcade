#!/usr/bin/env python3
"""Show a local web page (an HTML visualiser) fullscreen, until B or Home on any pad.

    web_viewer.py ~/PsymaticArcade-Apps/christmas-village [--query crt=1]

The folder holds index.html. If it also holds source.txt (one line: the path of the master
copy, e.g. on the NAS), a changed master is copied over index.html first. If the NAS is
away or slow the copy already on the Pi is shown, so this works with no network.

Chromium runs with its own profile, so it never touches a desktop Chromium's tabs.
"""
import argparse
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crt_player import FifoInput, PadInput, die_with_parent  # noqa: E402

LOG_DIR = Path.home() / "arcade-logs"
PROFILE = Path.home() / ".local/state/psymatic-arcade/web-viewer-profile"
SYNC_TIMEOUT = 4.0   # seconds to wait for the NAS

FLAGS = ["--kiosk", "--no-first-run", "--no-default-browser-check", "--password-store=basic",
         "--noerrdialogs", "--disable-session-crashed-bubble", "--disable-infobars",
         "--disable-component-update", "--disable-sync", "--disable-extensions",
         "--disable-features=Translate",
         "--class=psymatic-arcade"]   # the labwc rule that hides the mouse pointer matches this


def sync(folder):
    """Copy the master over index.html if it differs. Runs cp in a child so that a dead
    network mount can't hang us."""
    page, src_file = folder / "index.html", folder / "source.txt"
    if not src_file.exists():
        return
    src = src_file.read_text().strip()
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".sync-")
    os.close(fd)
    try:
        p = subprocess.Popen(["cp", "--", src, tmp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + SYNC_TIMEOUT
        while p.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        if p.poll() is None:
            p.kill()
        if p.returncode != 0:
            print("web viewer: master copy not reachable, using the one on the Pi", flush=True)
            return
        new = Path(tmp).read_bytes()
        if b"</html>" not in new[-200:].lower():   # caught half way through being saved
            print("web viewer: master copy looks incomplete, using the one on the Pi", flush=True)
        elif not page.exists() or new != page.read_bytes():
            os.replace(tmp, page)
            print("web viewer: updated from", src, flush=True)
    except OSError as e:
        print("web viewer: sync failed:", e, flush=True)
    finally:
        Path(tmp).unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--query", default="", help="added to the page address after '?'")
    ap.add_argument("--keys-fifo", help=argparse.SUPPRESS)   # test hook, as in crt_player.py
    args = ap.parse_args()
    folder = args.folder.expanduser().resolve()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    sync(folder)
    page = folder / "index.html"
    if not page.exists():
        sys.exit(f"missing {page}")
    browser = shutil.which("chromium") or shutil.which("chromium-browser") or sys.exit("chromium not installed")

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE.mkdir(parents=True, exist_ok=True)
    # Say it outright: left to choose, Chromium picked X11 and quit.
    platform = "--ozone-platform=" + ("wayland" if os.environ.get("WAYLAND_DISPLAY") else "x11")
    url = page.as_uri() + (f"?{args.query}" if args.query else "")
    with open(LOG_DIR / "web-viewer.log", "w") as log:
        proc = subprocess.Popen([browser, *FLAGS, platform, f"--user-data-dir={PROFILE}", url], stdout=log,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True, preexec_fn=die_with_parent)
    pads = FifoInput(args.keys_fifo) if args.keys_fifo else PadInput()
    try:
        while proc.poll() is None:
            select.select(pads.fds(), [], [], 0.1)
            if {"b", "home"} & set(pads.poll()):
                break
        else:
            print(f"web viewer: browser closed by itself ({proc.returncode}), see ~/arcade-logs/web-viewer.log", flush=True)
    finally:
        for sig, wait in ((signal.SIGTERM, 3), (signal.SIGKILL, 2)):
            try:
                os.killpg(proc.pid, sig)   # our own browser only: it has its own process group
                proc.wait(timeout=wait)
                break
            except ProcessLookupError:
                break
            except subprocess.TimeoutExpired:
                pass


if __name__ == "__main__":
    main()
