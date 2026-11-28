"""W5b proximity test (WATCH.md §6.5). Run in the macOS Terminal app (Bluetooth permission), from the repo root:

    python3 laptop/prox_walk.py calibrate   # watch 1 m from the laptop, open space, 30 s -> median RSSI (tx_power_1m)
    python3 laptop/prox_walk.py walk        # carry the watch away / towards the laptop; prints band, RSSI, trend per snapshot

Keeps a GATT link (HELLO + PING every 5 s) so the watch measures RSSI of this connection.
"""
import asyncio
import json
import statistics
import sys
import time

from bleak import BleakClient, BleakScanner

CMD = "4c494645-0000-4000-8000-00000000aa01"
EVT = "4c494645-0000-4000-8000-00000000aa02"


async def main(mode: str, seconds: float):
    dev = await BleakScanner.find_device_by_filter(lambda d, ad: (ad.local_name or "").startswith("CAIRN-"), timeout=20)
    if not dev:
        raise SystemExit("no CAIRN- watch found")
    parts, rssis, t0 = [], [], time.time()
    last_band = None

    def on_evt(_, data: bytearray):
        nonlocal last_band
        line = data.decode(errors="replace")
        if line.startswith("PART,"):
            hdr, chunk = line[5:].split(",", 1)
            n, total = map(int, hdr.split("/"))
            parts.append(chunk)
            if n < total:
                return
            line, parts[:] = "".join(parts), []
        if line.startswith("SNAP,"):
            p = json.loads(line[5:])["proximity"]
            if p["rssi"] is not None:
                rssis.append(p["rssi"])
            mark = "  <-- band change" if last_band and p["band"] != last_band else ""
            last_band = p["band"]
            print(f"{time.time() - t0:6.1f}s  band={p['band']:<10} rssi={p['rssi']}  trend={p['trend']:+d}{mark}")
        elif line.startswith("EVT,prox"):
            print("   ", line)

    async with BleakClient(dev) as c:
        await c.start_notify(EVT, on_evt)
        await c.write_gatt_char(CMD, b"HELLO,prox-walk", response=True)
        while time.time() - t0 < seconds:
            await asyncio.sleep(5)
            await c.write_gatt_char(CMD, b"PING", response=True)
    if mode == "calibrate" and rssis:
        print(f"\n1 m median RSSI = {statistics.median(rssis)} dBm over {len(rssis)} snapshots (default -59)")


if __name__ == "__main__":
    m = sys.argv[1] if len(sys.argv) > 1 else "walk"
    asyncio.run(main(m, 30 if m == "calibrate" else 180))
