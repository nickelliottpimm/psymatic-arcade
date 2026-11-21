#!/usr/bin/env python3
"""Print raw button presses from every N64 pad receiver, labelled by USB slot.
Usage: padkeys.py [seconds]. No dependencies (reads /dev/input/event* directly)."""
import glob, os, select, struct, sys, time
FMT = 'llHHi'; SZ = struct.calcsize(FMT)
devs = {}
for p in sorted(glob.glob('/dev/input/by-path/*-usb-0:*-event-joystick')):
    slot = p.split('-usb-0:')[1].split(':')[0]
    if slot == '1.3':  # keyboard receiver
        continue
    devs[os.open(p, os.O_RDONLY | os.O_NONBLOCK)] = slot
print('watching slots:', ', '.join(devs.values()), flush=True)
end = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 60)
while time.time() < end:
    r, _, _ = select.select(list(devs), [], [], 0.5)
    for fd in r:
        data = os.read(fd, SZ * 64)
        for i in range(0, len(data), SZ):
            _, _, typ, code, val = struct.unpack(FMT, data[i:i+SZ])
            if typ == 1 and val in (0, 1):
                print(f'{time.strftime("%T")} slot {devs[fd]} key {code} (0x{code:x}) {"down" if val else "up"}', flush=True)
