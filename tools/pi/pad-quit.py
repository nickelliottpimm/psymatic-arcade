#!/usr/bin/env python3
"""Hold Home on any N64 pad for HOLD_SECONDS to close the running game.
With no game running, holding Home opens the launcher (launcher/arcade.py)
instead, so the arcade can be reached from the desktop with only a pad.

SIGUSR1 does the same as holding Home, for keyboard users: Ctrl+Alt+A (labwc rc.xml)
and the Psymatic Arcade desktop icon send it. Use --kill-whom=main, because the
launcher runs inside this service and would be killed by the signal:
    systemctl --user kill --kill-whom=main -s USR1 pad-quit.service

Runs in the background (systemd user service pad-quit.service). Reads the pads'
/dev/input event devices directly, alongside the game, so it still works when a
game has frozen. Home is BTN_MODE (316) on our 0e6f:1113 clone pads, and no game
maps it (SDL "guide" is unmapped in gamecontrollerdb.txt).

Sends SIGTERM to the game, then SIGKILL if it is still running after 3 s.
No dependencies beyond the Python standard library.
"""
import glob, os, select, signal, struct, subprocess, sys, time

HOME_KEY = 316
HOLD_SECONDS = 2.0
GAMES = ["pd.arm64", "Spaghettify", "Starship", "goldeneye", "mpv"]  # process names of the native ports + CRT TV player
FMT = "llHHi"
SZ = struct.calcsize(FMT)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAUNCHER = os.path.join(REPO, "launcher", "arcade.py")
LAUNCHER_LOG = os.path.expanduser("~/arcade-logs/launcher.log")
PAD_GLOB = "/dev/input/by-path/*-usb-0:*-event-joystick"
SKIP_SLOTS = {"1.3"}  # wireless keyboard receiver


def log(msg):
    print(time.strftime("%T"), msg, flush=True)


def scan(devs):
    """Open newly plugged-in pads; forget ones that went away."""
    paths = set()
    for p in glob.glob(PAD_GLOB):
        slot = p.split("-usb-0:")[1].split(":")[0]
        if slot in SKIP_SLOTS:
            continue
        paths.add(p)
        if p not in {d[0] for d in devs.values()}:
            try:
                fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
                devs[fd] = (p, slot)
                log(f"pad on slot {slot}")
            except OSError:
                pass
    for fd, (p, slot) in list(devs.items()):
        if p not in paths:
            os.close(fd)
            del devs[fd]
            log(f"pad gone from slot {slot}")


def running_games():
    pids = []
    for name in GAMES:
        r = subprocess.run(["pgrep", "-x", "-u", str(os.getuid()), name],
                           capture_output=True, text=True)
        pids += [int(x) for x in r.stdout.split()]
    r = subprocess.run(["pgrep", "-f", "-u", str(os.getuid()), r"^\S*python3?\S* \S*launcher/web_viewer\.py"],
                       capture_output=True, text=True)   # it closes its own browser on SIGTERM
    return pids + [int(x) for x in r.stdout.split()]


def desktop_env():
    """The service may start before the desktop, so read the display vars now."""
    env = dict(os.environ)
    r = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        k, _, v = line.partition("=")
        if k in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE"):
            env[k] = v
    env.setdefault("WAYLAND_DISPLAY", "wayland-0")
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return env


def open_launcher(who):
    r = subprocess.run(["pgrep", "-f", "-u", str(os.getuid()), r"^\S*python3?\S* \S*launcher/arcade\.py"],
                       capture_output=True)
    if r.returncode == 0:
        log(f"{who}: launcher already open")
        return
    log(f"{who}: opening launcher")
    os.makedirs(os.path.dirname(LAUNCHER_LOG), exist_ok=True)
    with open(LAUNCHER_LOG, "a") as out:
        subprocess.Popen([sys.executable, LAUNCHER], env=desktop_env(), cwd=REPO,
                         stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)


def quit_games(who):
    pids = running_games()
    if not pids:
        open_launcher(who)
        return
    log(f"{who}: closing {pids}")
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.time() + 3
    while time.time() < deadline and any(os.path.exists(f"/proc/{p}") for p in pids):
        time.sleep(0.1)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
            log(f"pid {pid} ignored SIGTERM, killed")
        except ProcessLookupError:
            pass


def main():
    devs = {}       # fd -> (path, slot)
    held = {}       # slot -> time Home went down
    next_scan = 0
    asked = []      # SIGUSR1 received
    signal.signal(signal.SIGUSR1, lambda *_: asked.append(1))
    while True:
        if asked:
            asked.clear()
            quit_games("keyboard or icon")
        now = time.time()
        if now >= next_scan:
            scan(devs)
            next_scan = now + 2
        r, _, _ = select.select(list(devs), [], [], 0.1) if devs else ([], [], time.sleep(0.1))
        for fd in r:
            try:
                data = os.read(fd, SZ * 64)
            except OSError:
                next_scan = 0  # unplugged; rescan now
                continue
            slot = devs[fd][1]
            for i in range(0, len(data) - SZ + 1, SZ):
                _, _, typ, code, val = struct.unpack(FMT, data[i:i + SZ])
                if typ == 1 and code == HOME_KEY:
                    if val == 1:
                        held[slot] = time.time()
                    elif val == 0:
                        held.pop(slot, None)
        for slot, t in list(held.items()):
            if time.time() - t >= HOLD_SECONDS:
                held.pop(slot)
                quit_games(f"Home held on slot {slot}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
