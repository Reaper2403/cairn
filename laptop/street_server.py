"""Minimal street-node HTTP stub for watch bench tests (WATCH.md §8.4). The real server is the phone (PHONE.md §4.5).

    pip install fastapi uvicorn
    python3 laptop/street_server.py            # listens on 0.0.0.0:8000

Endpoints (exactly the watch's):
  GET  /api/phrases/<lang>/<phrase_id>.wav   real clip from laptop/phrases/<lang>/ if present,
                                             else a PLACEHOLDER tone (16 kHz mono 16-bit; not speech)
  POST /api/watch/<device_id>/clip           audio/wav body -> {"clip_id": "..."}; saved to laptop/out/clips/
  POST /api/watch/<device_id>/history        NDJSON body -> {"n": <records>}; saved to laptop/out/history/
  GET  /clips/<name>.wav                      serves a saved or placeholder clip, for PLAYURL tests
"""
import io
import math
import struct
import time
import wave
import zlib
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

ROOT = Path(__file__).parent
PHRASES = ROOT / "phrases"
OUT = ROOT / "out"
app = FastAPI(title="CAIRN street_server stub")


def placeholder_wav(key: str, seconds: float = 1.2) -> bytes:
    """Deterministic two-tone placeholder per phrase id, so different ids sound different."""
    h = zlib.crc32(key.encode())
    f1, f2 = 400 + h % 400, 500 + (h >> 9) % 500
    n = int(16000 * seconds)
    frames = bytearray()
    for i in range(n):
        f = f1 if i < n // 2 else f2
        env = min(1.0, i / 400, (n - i) / 400)
        frames += struct.pack("<h", int(6000 * env * math.sin(2 * math.pi * f * i / 16000)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(frames))
    return buf.getvalue()


@app.get("/api/phrases/{lang}/{name}")
def phrase(lang: str, name: str):
    if not name.endswith(".wav") or "/" in name or ".." in name or "/" in lang or ".." in lang:
        raise HTTPException(404)
    real = PHRASES / lang / name
    data = real.read_bytes() if real.is_file() else placeholder_wav(f"{lang}/{name}")
    return Response(data, media_type="audio/wav")


@app.post("/api/watch/{device_id}/clip")
async def clip(device_id: str, request: Request):
    body = await request.body()
    clip_id = f"{device_id}_{int(time.time())}"
    (OUT / "clips").mkdir(parents=True, exist_ok=True)
    (OUT / "clips" / f"{clip_id}.wav").write_bytes(body)
    print(f"[clip] {clip_id}: {len(body)} bytes")
    return {"clip_id": clip_id}


@app.post("/api/watch/{device_id}/history")
async def history(device_id: str, request: Request):
    body = (await request.body()).decode(errors="replace")
    lines = [l for l in body.splitlines() if l.strip()]
    (OUT / "history").mkdir(parents=True, exist_ok=True)
    (OUT / "history" / f"{device_id}_{int(time.time())}.ndjson").write_text(body)
    print(f"[history] {device_id}: {len(lines)} lines")
    return {"n": len(lines)}


@app.get("/clips/{name}")
def get_clip(name: str):
    p = OUT / "clips" / name
    if "/" in name or ".." in name:
        raise HTTPException(404)
    return Response(p.read_bytes() if p.is_file() else placeholder_wav(name, 2.5), media_type="audio/wav")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
