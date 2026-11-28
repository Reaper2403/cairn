"""CAIRN beacon v1 reference decoder/encoder (docs/layers/WATCH.md §7, golden vector in App. K).

    python3 laptop/cairn_beacon.py selftest          # golden vector round-trip (no Bluetooth needed)
    python3 laptop/cairn_beacon.py decode <hex>      # decode a manufacturer payload
    python3 laptop/cairn_beacon.py scan [seconds]    # live scan with bleak (run in macOS Terminal: Bluetooth permission)
"""
import json
import struct
import sys
from pathlib import Path

COMPANY_ID = 0xFFFF
MAGIC = 0x43
MODES = ["DORMANT", "RESCUE", "LINKED"]
BODY_STATES = ["ok", "moving", "still_long", "fall", "impact", "shaking", "sos"]
ANSWERS = ["none", "yes", "no", "unclear"]
FLAG_BITS = ["vad", "sos_active", "fall_recent", "answered_recent", "low_battery", "hr_external", "needs_attention", "reserved"]
FMT = "<HBBIBBBBBbBBBBBBBb"  # 22 bytes, little-endian
FIXTURES = Path(__file__).parent / "fixtures"


def decode(payload: bytes) -> dict:
    """Decode the 22-byte manufacturer payload (company id included)."""
    if len(payload) != 22:
        raise ValueError(f"beacon v1 is 22 bytes, got {len(payload)}")
    (cid, magic, ver, dev, seq, mode, bs, bconf, hr, trend, still, flags, motion, sos_count, batt, ans, missed, tx) = struct.unpack(FMT, payload)
    if cid != COMPANY_ID or magic != MAGIC or ver != 1:
        raise ValueError("not a CAIRN v1 beacon")
    return {
        "device_id": dev, "id4": f"{dev & 0xFFFF:04X}", "seq": seq,
        "mode": MODES[mode] if mode < len(MODES) else mode,
        "body_state": BODY_STATES[bs] if bs < len(BODY_STATES) else bs, "body_conf": bconf / 100,
        "hr_bpm": hr or None, "hr_trend": trend, "still_min": still,
        "flags": {name: bool(flags >> i & 1) for i, name in enumerate(FLAG_BITS) if name != "reserved"}, "flags_raw": flags,
        "motion_level": motion, "sos_count": sos_count, "battery_pct": None if batt == 255 else batt,
        "last_answer": ANSWERS[ans] if ans < len(ANSWERS) else ans, "missed_checkins": missed, "tx_power_1m": tx,
    }


def encode(d: dict) -> bytes:
    flags = d["flags_raw"] if "flags_raw" in d else sum(1 << i for i, n in enumerate(FLAG_BITS) if d.get("flags", {}).get(n))
    return struct.pack(FMT, COMPANY_ID, MAGIC, 1, d["device_id"], d["seq"], MODES.index(d["mode"]), BODY_STATES.index(d["body_state"]),
                       round(d["body_conf"] * 100), d["hr_bpm"] or 0, d["hr_trend"], d["still_min"], flags, d["motion_level"],
                       d["sos_count"], 255 if d["battery_pct"] is None else d["battery_pct"], ANSWERS.index(d["last_answer"]),
                       d["missed_checkins"], d["tx_power_1m"])


GOLDEN = {"device_id": 0x46464DD0, "seq": 7, "mode": "RESCUE", "body_state": "fall", "body_conf": 0.60, "hr_bpm": 118, "hr_trend": 1,
          "still_min": 12, "flags_raw": 0x42, "motion_level": 1, "sos_count": 1, "battery_pct": 64, "last_answer": "yes",
          "missed_checkins": 2, "tx_power_1m": -59}

SNAPSHOT_KEYS = {
    "": ["schema", "device_id", "seq", "uptime_s", "mode", "body_state", "gesture", "audio_class", "vitals", "motion", "audio", "proximity", "interaction", "device"],
    "body_state": ["label", "confidence", "source", "model_version"], "gesture": ["label", "confidence", "source", "model_version"],
    "audio_class": ["label", "confidence", "source", "model_version"], "vitals": ["hr_bpm", "hr_trend", "hr_source"],
    "motion": ["still_s", "motion_rms", "impact_g_max_60s", "fall_recent"], "audio": ["vad", "rms"], "proximity": ["band", "rssi", "trend", "source"],
    "interaction": ["screen", "sos_active", "sos_count", "last_answer", "last_answer_mode", "last_question_id", "missed_checkins", "lang"],
    "device": ["battery_pct", "fw"],
}


def snapshot_missing_keys(snap: dict) -> list:
    """Return the §9.1 keys missing from a snapshot (empty list = valid shape)."""
    missing = []
    for section, keys in SNAPSHOT_KEYS.items():
        obj = snap if section == "" else snap.get(section)
        if not isinstance(obj, dict):
            missing.append(section)
            continue
        missing += [f"{section}.{k}".lstrip(".") for k in keys if k not in obj]
    return missing


def selftest() -> None:
    golden_hex = (FIXTURES / "beacon_v1.hex").read_text().split()
    golden = bytes(int(b, 16) for b in golden_hex)
    assert encode(GOLDEN) == golden, encode(GOLDEN).hex(" ")
    d = decode(golden)
    assert d["id4"] == "4DD0" and d["body_state"] == "fall" and d["flags"]["sos_active"] and d["flags"]["needs_attention"], d
    assert encode(d) == golden
    snap = json.loads((FIXTURES / "snapshot_v1.json").read_text())
    assert snapshot_missing_keys(snap) == [], snapshot_missing_keys(snap)
    print("selftest OK: golden beacon round-trips; snapshot fixture has every §9.1 key")
    print(json.dumps(d, indent=1))


async def scan(seconds: float) -> None:
    from bleak import BleakScanner

    seen = {}

    def cb(dev, ad):
        raw = ad.manufacturer_data.get(COMPANY_ID)
        name = ad.local_name or dev.name or ""
        if raw is None:
            if name.startswith("CAIRN-D"):
                print(f"{name:12} {dev.address}  DORMANT  rssi={ad.rssi}")
            return
        try:
            d = decode(struct.pack("<H", COMPANY_ID) + bytes(raw))
        except ValueError:
            return
        if seen.get(dev.address) == d["seq"]:
            return
        seen[dev.address] = d["seq"]
        print(f"{name:12} rssi={ad.rssi:4}  " + json.dumps(d))

    async with BleakScanner(cb):
        import asyncio
        await asyncio.sleep(seconds)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if cmd == "selftest":
        selftest()
    elif cmd == "decode":
        print(json.dumps(decode(bytes.fromhex("".join(sys.argv[2:]))), indent=1))
    elif cmd == "scan":
        import asyncio
        asyncio.run(scan(float(sys.argv[2]) if len(sys.argv) > 2 else 30))
    else:
        sys.exit(__doc__)
