"""W5 GATT acceptance test. Run in the macOS Terminal app (Bluetooth permission), from the repo root:
    python3 laptop/gatt_test.py
Connects to CAIRN-xxxx, reads info, writes HELLO, expects SNAP every ~2 s, then stops pinging and
disconnects; the watch serial log should show EVT,mode,RESCUE,link_lost about 15 s later.
"""
import asyncio
import json
import time

from bleak import BleakClient, BleakScanner

CMD = "4c494645-0000-4000-8000-00000000aa01"
EVT = "4c494645-0000-4000-8000-00000000aa02"
INFO = "4c494645-0000-4000-8000-00000000aa03"


async def main():
    dev = await BleakScanner.find_device_by_filter(lambda d, ad: (ad.local_name or d.name or "").startswith("CAIRN-"), timeout=20)
    if not dev:
        raise SystemExit("no CAIRN- watch found")
    print("found", dev.name, dev.address)
    parts, snaps = [], []

    def on_evt(_, data: bytearray):
        line = data.decode(errors="replace")
        if line.startswith("PART,"):
            hdr, chunk = line[5:].split(",", 1)
            n, total = map(int, hdr.split("/"))
            parts.append(chunk)
            if n < total:
                return
            line, parts[:] = "".join(parts), []
        if line.startswith("SNAP,"):
            snap = json.loads(line[5:])
            snaps.append(time.time())
            print(f"SNAP seq={snap['seq']} mode={snap['mode']} body={snap['body_state']['label']} prox={snap['proximity']}")
        else:
            print("EVT:", line)

    async with BleakClient(dev) as c:
        print("info:", (await c.read_gatt_char(INFO)).decode())
        await c.start_notify(EVT, on_evt)
        await c.write_gatt_char(CMD, b"HELLO,laptop-test", response=True)
        for _ in range(4):
            await asyncio.sleep(5)
            await c.write_gatt_char(CMD, b"PING", response=True)
        await c.write_gatt_char(CMD, b"ASK,ARE_YOU_TRAPPED,3", response=True)
        print("ASK sent: answer on the watch within 20 s")
        await asyncio.sleep(20)
    gaps = [b - a for a, b in zip(snaps, snaps[1:])]
    print(f"{len(snaps)} snapshots, mean gap {sum(gaps) / max(1, len(gaps)):.1f} s. Disconnected: link_lost expected on serial in ~15 s.")


asyncio.run(main())
