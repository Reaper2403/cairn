"""CAIRN watch bench harness (WATCH.md §13 / App. K). Sends serial commands and asserts on EVT/SNAP replies.

    python3 laptop/watch_bench.py [scenario ...]      # default: all offline scenarios
    scenarios: w1 w2 w3 w4 w5b w6 w8 w10 w11 legacy
Needs pyserial. Never run while uploading firmware (it holds the port).
Transcript steps: ("> CMD",) sends a line; ("< PREFIX", timeout_s) waits for a line starting with PREFIX.
"""
import glob
import json
import sys
import time

import serial

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from cairn_beacon import decode, snapshot_missing_keys  # noqa: E402

SCENARIOS = {
    "w1": ["> CLEAR", "> STATUS", ("< EVT,status,", 3), "> ASK Are you hurt?", ("< EVT,screen,ASK", 3),
           "> CLEAR", "> ASK,ARE_YOU_TRAPPED,3", ("< EVT,screen,ASK", 3), "> SHOW,TEAM,Help is coming, stay calm", "> MSG hello", "> CHECK", ("< EVT,screen,CHECK", 3),
           "> CLEAR", ("< EVT,screen,HOME", 3), "> LANG,en", ("< EVT,lang,en", 3), "> TIME,1795867200", ("< EVT,time,1795867200", 3),
           "> SIMBATT,50", ("< EVT,battery,50,sim", 3), "> SIMBATT,-1", ("< EVT,battery,", 3), "> PING", "> BOGUS", ("< EVT,error,unknown_cmd", 3)],
    "w2": ["> CLEAR", "> DISARM", ("< EVT,mode,DORMANT,serial", 3), ("< EVT,screen,OFF", 3), "> ARM", ("< EVT,mode,RESCUE,serial", 3), ("< EVT,screen,HOME", 3)],
    "w4": ["> SNAP", ("< SNAP,{", 3)],
    "w5b": ["> PROX,near", ("< EVT,prox,near,", 3, ",rescuer"), "> PROX,unknown", ("< EVT,prox,unknown,", 3)],
    "w6": ["> CLEAR", "> PLAY,HELP_COMING", ("< EVT,played,HELP_COMING", 6), "> PLAY,NOPE_NOT_A_PHRASE", ("< EVT,error,no_clip", 3)],
    "w8": ["> CLEAR", "> CHECKIN", ("< EVT,screen,CHECK", 3), ("< EVT,sos,no_response", 25), ("< EVT,screen,SOS", 3), "> CLEAR"],
    "w10": ["> CLEAR", "> DISARM", ("< EVT,mode,DORMANT", 3), "> ACTIVATE,0001,DEADBEEF,1795867200,00000000", ("< EVT,error,bad_tag", 3),
            "> ACTIVATE,0001,DEADBEEF,1795867200,87d107ff", ("< EVT,mode,RESCUE,activate", 3),
            "> ACTIVATE,0001,DEADBEEF,1795867200,87d107ff", ("< EVT,error,replay", 3)],
    "w11": ["> HISTORY,60", ("< EVT,history_uploaded,", 15)],
}
ORDER = ["w1", "w2", "w3", "w4", "w5b", "w6", "w8"]   # w10 needs a fresh boot (nonce ring), w11 needs Wi-Fi + street_server


def open_port():
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if not ports:
        sys.exit("no /dev/cu.usbmodem* port (board unplugged?)")
    s = serial.Serial(ports[0], 115200, timeout=0.1)
    time.sleep(0.3)
    s.reset_input_buffer()
    return s


class Bench:
    def __init__(self, s):
        self.s, self.buf = s, b""

    def send(self, cmd):
        print(f"> {cmd}")
        self.s.write((cmd + "\n").encode())

    def lines(self, timeout):
        end = time.time() + timeout
        while time.time() < end:
            self.buf += self.s.read(4096)
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                yield line.decode(errors="replace").strip()

    def expect(self, prefix, timeout, suffix=None):
        for line in self.lines(timeout):
            if line.startswith(prefix) and (suffix is None or line.endswith(suffix)):
                print(f"< {line[:160]}")
                return line
        raise AssertionError(f"timeout waiting for '{prefix}'" + (f" ...'{suffix}'" if suffix else ""))

    def run(self, steps):
        for st in steps:
            if isinstance(st, str):
                self.send(st[2:])
            else:
                self.expect(st[0][2:], st[1], st[2] if len(st) > 2 else None)


def w4_check(b):
    b.send("SNAP")
    line = b.expect("SNAP,{", 3)
    snap = json.loads(line[5:])
    miss = snapshot_missing_keys(snap)
    assert not miss, f"missing keys: {miss}"
    assert len(line) - 5 < 900, f"snapshot is {len(line) - 5} bytes (> 900)"
    print(f"  snapshot OK: all §9.1 keys, {len(line) - 5} bytes")
    return snap


def w3_check(b):
    """Beacon payload (from STATUS beacon=<hex>) decodes to the same fields as SNAP."""
    b.send("STATUS")
    st = b.expect("EVT,status,", 3)
    hexpl = dict(kv.split("=", 1) for kv in st.split(",")[2:] if "=" in kv)["beacon"]
    d = decode(bytes.fromhex(hexpl))
    snap = w4_check(b)
    assert d["id4"] == snap["device_id"], (d["id4"], snap["device_id"])
    assert d["mode"] == snap["mode"] or snap["mode"] == "LINKED", (d["mode"], snap["mode"])
    assert d["body_state"] == snap["body_state"]["label"], (d["body_state"], snap["body_state"])
    assert d["sos_count"] == snap["interaction"]["sos_count"] and d["missed_checkins"] == snap["interaction"]["missed_checkins"]
    assert d["last_answer"] == snap["interaction"]["last_answer"]
    assert d["flags"]["sos_active"] == snap["interaction"]["sos_active"]
    assert (d["hr_bpm"] or None) == snap["vitals"]["hr_bpm"] or abs((d["hr_bpm"] or 0) - (snap["vitals"]["hr_bpm"] or 0)) <= 3
    print("  beacon OK: " + json.dumps(d))


def main():
    names = sys.argv[1:] or ORDER
    b = Bench(open_port())
    failed = []
    for n in names:
        print(f"=== {n}")
        try:
            if n == "w3":
                w3_check(b)
            elif n == "w4":
                w4_check(b)
            elif n == "legacy":
                b.run(["> CLEAR", "> ASK Are you hurt?", ("< EVT,screen,ASK", 3), "> MSG hi", "> CHECK", ("< EVT,screen,CHECK", 3), "> CLEAR", "> SOS", ("< EVT,screen,SOS", 3), "> CLEAR", ("< EVT,screen,HOME", 3)])
            else:
                b.run(SCENARIOS[n])
            print(f"PASS {n}")
        except AssertionError as e:
            print(f"FAIL {n}: {e}")
            failed.append(n)
    print("ALL PASS" if not failed else f"FAILED: {' '.join(failed)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()


def gesture_trial(b, n=10, wait=12):
    """W7: open ASK (wrist only) n times; the wearer answers each with the gesture asked for. Prints DBG,gwin energies."""
    got = []
    for i in range(n):
        b.send("CLEAR")
        b.send(f"ASK,ARE_YOU_OK,2,Q{i + 1}")
        ans = "timeout"
        for line in b.lines(wait):
            if line.startswith("DBG,gwin"):
                print(f"  Q{i + 1} {line}")
            if line.startswith("EVT,answer,ARE_YOU_OK,"):
                ans = line.split(",")[3]
                break
        got.append(ans)
        time.sleep(1.5)
    return got
