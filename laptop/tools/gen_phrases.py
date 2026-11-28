"""Phrase clips for the watch (COMMAND §15). Texts: laptop/tools/phrases_en.json (copied from WATCH.md §10).

  laptop/.venv/bin/python laptop/tools/gen_phrases.py              # Gradium TTS (GRADIUM_API_KEY from .env; network)
  laptop/.venv/bin/python laptop/tools/gen_phrases.py --placeholder  # 0.5 s tone + silence, offline
Output: 16 kHz mono 16-bit WAV per phrase in android/app/src/main/assets/phrases/en/<ID>.wav (or --out).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import struct
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("CAIRN_NO_APP", "1")
RATE = 16000
# COMMAND §15 names /api/post/speech/tts; the Gradium docs name /api/speech/tts. Try both.
TTS_URLS = ["https://api.gradium.ai/api/post/speech/tts", "https://api.gradium.ai/api/speech/tts"]


def to_16k_mono(wav_bytes: bytes) -> bytes:
    with wave.open(io.BytesIO(wav_bytes)) as w:
        ch, sw, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError(f"expected 16-bit audio, got {sw * 8}-bit")
    s = struct.unpack(f"<{len(frames) // 2}h", frames)
    if ch > 1:
        s = [sum(s[i:i + ch]) // ch for i in range(0, len(s), ch)]
    if rate != RATE:  # linear resample (with a simple box low-pass when downsampling)
        k = max(1, rate // RATE)
        if k > 1:
            s = [sum(s[i:i + k]) // len(s[i:i + k]) for i in range(0, len(s), k)]
            rate //= k
        if rate != RATE:
            n = int(len(s) * RATE / rate)
            s = [int(s[min(int(i * rate / RATE), len(s) - 1)]) for i in range(n)]
    return pcm_to_wav(s)


def pcm_to_wav(samples) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *[max(-32768, min(32767, int(x))) for x in samples]))
    return buf.getvalue()


def placeholder(i: int) -> bytes:
    f = 440 + 40 * i
    tone = [int(8000 * math.sin(2 * math.pi * f * t / RATE)) for t in range(RATE // 2)]
    return pcm_to_wav(tone + [0] * (RATE // 2))


def tts(text: str, voice_id: str) -> bytes:
    import httpx
    last = None
    for url in TTS_URLS:
        r = httpx.post(url, headers={"x-api-key": os.environ["GRADIUM_API_KEY"]}, timeout=60,
                       json={"text": text, "voice_id": voice_id, "output_format": "wav", "only_audio": True})
        if r.status_code == 200:
            return r.content
        last = r.status_code
    raise RuntimeError(f"Gradium TTS failed (HTTP {last})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true")
    ap.add_argument("--out", default=str(REPO / "android" / "app" / "src" / "main" / "assets" / "phrases" / "en"))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    spec = json.loads((HERE / "phrases_en.json").read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not a.placeholder:
        from cc.config import load_env
        load_env()
    for i, (pid, text) in enumerate(spec["phrases"].items()):
        if a.only and pid not in a.only:
            continue
        data = placeholder(i) if a.placeholder else to_16k_mono(tts(text, spec["voice_id"]))
        (out / f"{pid}.wav").write_bytes(data)
        print(f"{pid}.wav {len(data)} bytes")


if __name__ == "__main__":
    main()
