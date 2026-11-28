"""Lifeline rescuer console (laptop side).

1. Scans BLE for the watch beacon "Lifeline-*".
2. Connects and writes "JOIN\\n<ssid>\\n<password>" so the watch joins this Wi-Fi.
3. Listens on UDP 4210 for the watch's HELLO, replies ACK, then relays commands.

Wi-Fi credentials come from environment variables, never from this file:
    export LIFELINE_SSID="<hotspot name>"
    export LIFELINE_PASS="<hotspot password>"

Type commands at the prompt: ASK <question> | MSG <text> | SOS | CHECK | CLEAR
"""
import asyncio
import os
import socket
import sys

from bleak import BleakClient, BleakScanner

LINK_CMD = "4c494645-0000-4000-8000-00000000aa01"
UDP_PORT = 4210


async def wake_watch(ssid: str, password: str) -> None:
    print("[ble] scanning for CAIRN-/Lifeline beacon...")
    dev = await BleakScanner.find_device_by_filter(
        lambda d, ad: (ad.local_name or d.name or "").startswith(("Lifeline", "CAIRN-")), timeout=20
    )
    if dev is None:
        sys.exit("[ble] no CAIRN-/Lifeline beacon found")
    print(f"[ble] found {dev.name} ({dev.address}); sending join request")
    async with BleakClient(dev) as client:
        await client.write_gatt_char(LINK_CMD, f"JOIN\n{ssid}\n{password}".encode(), response=True)
    print("[ble] join request sent, disconnecting")


async def wifi_session() -> None:
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", UDP_PORT))
    sock.setblocking(False)
    watch = None
    print(f"[wifi] waiting for watch on UDP {UDP_PORT}...")

    async def reader():
        nonlocal watch
        while True:
            data, addr = await loop.sock_recvfrom(sock, 512)
            line = data.decode(errors="ignore").strip()
            if line.startswith("HELLO") and watch is None:
                watch = (addr[0], UDP_PORT)
                print(f"[wifi] watch connected from {addr[0]}: {line}")
                sock.sendto(b"ACK", watch)
            elif not line.startswith("HELLO"):
                print(f"[watch] {line}")

    async def writer():
        while True:
            cmd = (await loop.run_in_executor(None, sys.stdin.readline)).strip()
            if not cmd:
                continue
            if watch is None:
                print("[wifi] watch not connected yet")
                continue
            sock.sendto(cmd.encode(), watch)

    await asyncio.gather(reader(), writer())


async def main() -> None:
    ssid, password = os.environ.get("LIFELINE_SSID"), os.environ.get("LIFELINE_PASS")
    if not ssid or password is None:
        sys.exit("Set LIFELINE_SSID and LIFELINE_PASS first (see top of file).")
    if "--skip-ble" not in sys.argv:
        await wake_watch(ssid, password)
    await wifi_session()


if __name__ == "__main__":
    asyncio.run(main())
