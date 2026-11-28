#!/usr/bin/env python3
"""Phrase WAVs for the phone app (PHONE §4.5): android/app/src/main/assets/phrases/<lang>/<ID>.wav, 16 kHz mono 16-bit.

    python3 laptop/tools/gen_phrases.py --placeholder      # 0.5 s tone + silence per phrase (no key needed)

The Gradium mode (real voices, key from .env) is not written yet; S6 ships placeholders until then.
"""
import argparse, math, struct, sys, wave
from pathlib import Path

IDS = ["CHIME", "HELP_COMING", "STAY_STILL", "MOVE_IF_HEAR", "ARE_YOU_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT",
       "CAN_YOU_MOVE", "ANYONE_WITH_YOU", "BREATHING_OK", "RESCUERS_CLOSE", "RESCUERS_MINUTES", "COVER_MOUTH",
       "GO_UP", "SAVE_ENERGY", "WE_HEARD_YOU", "SPEAK_NOW", "CHECKING_AGAIN"]  # WATCH.md §10
OUT = Path(__file__).resolve().parents[2] / "android/app/src/main/assets/phrases"


def placeholder(path: Path, idx: int):
    rate, f = 16000, 440 + 40 * idx
    frames = [int(8000 * math.sin(2 * math.pi * f * i / rate) * min(1, i / 400, (8000 - i) / 400)) for i in range(8000)]
    frames += [0] * 8000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(frames)}h", *frames))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true")
    ap.add_argument("--lang", default="en")
    a = ap.parse_args()
    if not a.placeholder:
        sys.exit("Only --placeholder is implemented so far (Gradium mode pending).")
    d = OUT / a.lang; d.mkdir(parents=True, exist_ok=True)
    for i, pid in enumerate(IDS):
        placeholder(d / f"{pid}.wav", i)
    print(f"wrote {len(IDS)} placeholder WAVs to {d}")

if __name__ == "__main__":
    main()
