"""G4: official sources for situation fusion (GLOBAL §4.2). Tavily search on allowlisted official domains (COMMAND §14.2),
PDFs/images passed to Gemini as file parts, plus operator uploads (POST /api/source). Each source keeps url, fetch time, publisher."""
from __future__ import annotations

import json
import os
import struct
import time
import zlib
from urllib.parse import urlparse

from . import config, db

ALLOWED = ["dwd.de", "warnung.bund.de", "bbk.bund.de", "kreis-ahrweiler.de", "emergency.copernicus.eu", "lfu.rlp.de", "hochwasser.rlp.de"]
PUBLISHER = {"dwd.de": "DWD", "warnung.bund.de": "NINA / BBK", "bbk.bund.de": "BBK", "kreis-ahrweiler.de": "Kreis Ahrweiler",
             "emergency.copernicus.eu": "Copernicus EMS", "lfu.rlp.de": "LfU Rheinland-Pfalz", "hochwasser.rlp.de": "Hochwassermeldedienst RLP"}
QUERIES = ["Hochwasser Warnung Ahrweiler", "Pegel Ahr Altenahr Hochwasser", "flood warning Ahrweiler", "Notunterkunft Ahrweiler"]
MAX_PDF = 8 * 1024 * 1024
MAX_ACTIVE = 6
IMAGE_MIME = {"image/png", "image/jpeg", "image/webp"}


def _domain_ok(url: str) -> str | None:
    host = (urlparse(url).hostname or "").lower()
    for d in ALLOWED:
        if host == d or host.endswith("." + d):
            return d
    return None


def _next_id() -> str:
    n = (db.kv_get("source_seq", 0) or 0) + 1
    db.kv_set("source_seq", n)
    return f"s{n}"


def _save_bytes(sid: str, data: bytes, ext: str) -> str:
    config.DOCS_DIR.mkdir(parents=True, exist_ok=True)
    p = config.DOCS_DIR / f"{sid}.{ext}"
    p.write_bytes(data)
    return str(p)


def add_doc(title: str, publisher: str, url: str, kind: str, mime: str, data: bytes | None = None, text: str = "", meta: dict | None = None,
            simulated: bool = False) -> dict:
    if url:
        old = db.one("SELECT * FROM doc WHERE url=? AND url != ''", (url,))
        if old:
            db.ex("UPDATE doc SET fetched_ts=?, text=?, active=1 WHERE id=?", (time.time(), text or old["text"], old["id"]))
            return db.one("SELECT * FROM doc WHERE id=?", (old["id"],))
    sid = _next_id()
    path = _save_bytes(sid, data, {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "bin")) if data else ""
    db.ex("INSERT INTO doc(id,title,publisher,url,fetched_ts,kind,mime,path,text,meta,simulated,active) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
          (sid, title[:200], publisher[:80], url, time.time(), kind, mime, path, text[:20000], json.dumps(meta or {}), int(simulated)))
    return db.one("SELECT * FROM doc WHERE id=?", (sid,))


import re as _re
TOPIC = _re.compile(r"hochwasser|überflut|ueberflut|pegel|unwetter|starkregen|flood|wasserstand|dauerregen|sturzflut|lagebericht|wetterlage", _re.I)


def relevant(title: str, text: str, url: str) -> bool:
    """Only flood-related official pages reach the AI. Old pages stay only if they are about the July 2021 Ahr flood
    (the reference case); other past-year pages (e.g. 2025 winter warnings) are dropped."""
    t = f"{title} {text[:1500]} {url}"
    if _re.search(r"betrüger|betrueger|bombenfund|flüchtling|fluechtling|containerdorf|antrag", title, _re.I):
        return False                      # aftermath/admin news, not situation information
    if not (TOPIC.search(title) or len(TOPIC.findall(text[:3000])) >= 3):
        return False
    years = [int(y) for y in _re.findall(r"(?<!\d)(20[12]\d)(?!\d)", f"{title} {url}")]
    if years and max(years) < int(time.strftime("%Y")):
        return max(years) == 2021 and _re.search(r"ahr|juli|july", t, _re.I) is not None
    return True


def search_once(query: str, max_results: int = 4) -> list[dict]:
    """One allowlisted Tavily search on the AI's request. Results become sources (deduplicated by URL) it can cite."""
    from tavily import TavilyClient
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("TAVILY_API_KEY not set")
    res = TavilyClient(api_key=key).search(query[:120], include_domains=ALLOWED, max_results=max_results, search_depth="advanced")
    out = []
    for r in res.get("results", []):
        url = r.get("url") or ""
        dom = _domain_ok(url)
        if not dom:
            continue
        content = (r.get("content") or "")[:4000]
        if not relevant(r.get("title") or "", content, url):
            continue
        d = add_doc(r.get("title") or url, PUBLISHER[dom], url, "html", "text/html", None, content,
                    {"query": query, "by": "ai", "published": r.get("published_date")})
        out.append({"id": d["id"], "title": d["title"], "publisher": d["publisher"], "url": url, "published": r.get("published_date"),
                    "excerpt": content[:1200]})
    db.kv_set("last_ai_search", {"ts": time.time(), "query": query, "n": len(out)})
    return out


def tavily_pull(max_results: int = 4) -> dict:
    """Search allowlisted official domains; keep HTML excerpts, download PDFs (from allowlisted hosts only)."""
    from tavily import TavilyClient
    import httpx
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        return {"ok": False, "error": "TAVILY_API_KEY not set"}
    cli = TavilyClient(api_key=key)
    added, seen = [], set()
    for q in QUERIES:
        try:
            res = cli.search(q, include_domains=ALLOWED, max_results=max_results, search_depth="advanced")
        except Exception as e:
            return {"ok": False, "error": f"tavily: {type(e).__name__}", "added": added}
        for r in res.get("results", []):
            url = r.get("url") or ""
            dom = _domain_ok(url)
            if not dom or url in seen:
                continue
            seen.add(url)
            title, content = r.get("title") or url, (r.get("content") or "")[:4000]
            if not relevant(title, content, url):
                continue
            if url.lower().endswith(".pdf"):
                try:
                    with httpx.Client(timeout=20, follow_redirects=True) as h:
                        resp = h.get(url)
                    if resp.status_code == 200 and resp.content[:4] == b"%PDF" and len(resp.content) <= MAX_PDF and _domain_ok(str(resp.url)):
                        d = add_doc(title, PUBLISHER[dom], url, "pdf", "application/pdf", resp.content, content, {"query": q})
                        added.append(d["id"])
                        continue
                except Exception:
                    pass
            d = add_doc(title, PUBLISHER[dom], url, "html", "text/html", None, content, {"query": q})
            added.append(d["id"])
    db.kv_set("last_tavily", {"ts": time.time(), "added": added})
    return {"ok": True, "added": added}


def upload(data: bytes, mime: str, title: str, publisher: str, georef: str = "", url: str = "") -> dict:
    if mime == "application/pdf" and data[:4] != b"%PDF":
        raise ValueError("not a PDF")
    if mime not in IMAGE_MIME | {"application/pdf"}:
        raise ValueError("only PNG/JPEG/WebP images or PDF")
    if len(data) > MAX_PDF:
        raise ValueError("file too large (8 MB max)")
    kind = "pdf" if mime == "application/pdf" else "image"
    return add_doc(title or "Uploaded source", publisher or "Operator upload", url, kind, mime, data, georef, {"georef": georef, "uploaded": True})


def _rank(d):
    t = (d["title"] + " " + (d["text"] or "")[:600]).lower()
    hits = sum(w in t for w in ("hochwasser", "pegel", "warnung", "flood", "starkregen", "lage", "überflut", "evaku"))
    return (d["kind"] == "image" or bool(json.loads(d["meta"] or "{}").get("uploaded")), hits, d["fetched_ts"])


def listing() -> list[dict]:
    docs = sorted([d for d in db.rows("SELECT * FROM doc WHERE active=1") if d["simulated"] or relevant(d["title"], d["text"] or "", d["url"] or "")],
                  key=_rank, reverse=True)[:20]
    return [dict(_age(d), id=d["id"], title=d["title"], publisher=d["publisher"], url=d["url"], fetched_ts=d["fetched_ts"], kind=d["kind"],
                 simulated=bool(d["simulated"]), by_ai=json.loads(d["meta"] or "{}").get("by") == "ai") for d in docs]


def _age(d) -> dict:
    """Publication year from the feed date or from years in the URL/title; pages from before this year are archive material."""
    import re
    m = json.loads(d["meta"] or "{}")
    years = [int(y) for y in re.findall(r"(?<!\d)(20[12]\d)(?!\d)", (m.get("published") or "") + " " + (d["url"] or "") + " " + (d["title"] or ""))]
    year = max(years) if years else None
    return {"year": year, "archive": bool(year and year < int(time.strftime("%Y")))}


LAST_FILTERED: list = []   # off-topic / outdated sources dropped before the last assessment (shown in "How Neon reached this")


def parts_for_neon():
    """→ (genai parts, metadata list) for the newest MAX_ACTIVE active sources (uploads/images first)."""
    from google.genai import types
    alld = db.rows("SELECT * FROM doc WHERE active=1")
    keep = [d for d in alld if d["simulated"] or json.loads(d["meta"] or "{}").get("uploaded") or relevant(d["title"], d["text"] or "", d["url"] or "")]
    LAST_FILTERED[:] = [{"id": d["id"], "title": d["title"][:90], "publisher": d["publisher"]} for d in alld if d not in keep]
    docs = sorted(keep, key=_rank, reverse=True)[:MAX_ACTIVE]
    parts, meta = [], []
    for d in docs:
        m = json.loads(d["meta"] or "{}")
        info = {"id": d["id"], "title": d["title"], "publisher": d["publisher"], "url": d["url"], "kind": d["kind"],
                "fetched": time.strftime("%H:%M", time.localtime(d["fetched_ts"])), "simulated": bool(d["simulated"]), **_age(d)}
        if not info["year"] and not d["simulated"]:
            info["date"] = "unknown publication date"
        if m.get("georef"):
            info["georef"] = m["georef"]
        meta.append(info)
        parts.append(types.Part.from_text(text=f"--- source {d['id']} ({d['publisher']}, {d['kind']}) ---"))
        if d["path"] and os.path.exists(d["path"]) and d["kind"] in ("pdf", "image"):
            with open(d["path"], "rb") as f:
                parts.append(types.Part.from_bytes(data=f.read(), mime_type=d["mime"]))
            if d["text"]:
                parts.append(types.Part.from_text(text=d["text"][:1500]))
        else:
            parts.append(types.Part.from_text(text=(d["text"] or "(no text)")[:3000]))
    return parts, meta


# ------------------------------------------------------------------ demo flood-extent map (clearly simulated)
RIVER = [[50.509, 6.958], [50.512, 6.975], [50.516, 6.988], [50.512, 7.000], [50.519, 7.013], [50.527, 7.024], [50.535, 7.045], [50.539, 7.068],
         [50.545, 7.090], [50.544, 7.113], [50.547, 7.140], [50.551, 7.170], [50.548, 7.200], [50.545, 7.225], [50.544, 7.247], [50.549, 7.266], [50.556, 7.284]]
MAP_BOX = {"lat_min": 50.495, "lat_max": 50.575, "lng_min": 6.950, "lng_max": 7.300}


def _png(w: int, h: int, rgb: bytearray) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def flood_map_png(w: int = 1050, h: int = 360) -> bytes:
    """A Copernicus-EMS-style delineation image of a SIMULATED flood extent along the Ahr (exercise data, not real observations)."""
    import numpy as np
    import shapely
    from shapely.geometry import LineString
    b = MAP_BOX
    k = 0.636  # cos(50.5 deg): distances in roughly metric space
    line = LineString([(p[1] * k, p[0]) for p in RIVER])
    xs = np.linspace(b["lng_min"], b["lng_max"], w)
    ys = np.linspace(b["lat_max"], b["lat_min"], h)
    X, Y = np.meshgrid(xs, ys)
    pts = shapely.points(X.ravel() * k, Y.ravel())
    dist = shapely.distance(line, pts).reshape(h, w)
    # flood width (deg lat) by longitude: narrow gorge at Altenahr, widest Mayschoss-Dernau-Rech, then Bad Neuenahr, Sinzig
    width = np.interp(X, [6.95, 6.99, 7.01, 7.03, 7.06, 7.10, 7.14, 7.20, 7.25, 7.30], [0.0011, 0.0016, 0.0030, 0.0046, 0.0050, 0.0036, 0.0030, 0.0022, 0.0028, 0.0024])
    noise = 0.00055 * np.sin(X * 410 + 1.3) * np.cos(Y * 520) + 0.00035 * np.sin(X * 1290 + Y * 870) + 0.0002 * np.cos(X * 2900 - Y * 1900)
    inside = dist < width + noise
    river = dist < 0.00032
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:] = (226, 221, 205)
    img[inside] = (64, 132, 214)
    img[river] = (24, 70, 140)
    for lat in np.arange(0.50, 0.58, 0.01):
        y = int(round((b["lat_max"] - (50 + lat)) / (b["lat_max"] - b["lat_min"]) * (h - 1)))
        if 0 <= y < h:
            img[y, ::3] = (150, 150, 150)
    for lng in np.arange(6.95, 7.31, 0.05):
        x = int(round((lng - b["lng_min"]) / (b["lng_max"] - b["lng_min"]) * (w - 1)))
        if 0 <= x < w:
            img[::3, x] = (150, 150, 150)
    img[0, :] = img[-1, :] = img[:, 0] = img[:, -1] = (200, 30, 30)
    return _png(w, h, bytearray(img.tobytes()))


def add_demo_flood_map() -> dict:
    georef = (f"Georeferenced raster, north up, equirectangular. Top edge lat {MAP_BOX['lat_max']}, bottom edge lat {MAP_BOX['lat_min']}, "
              f"left edge lng {MAP_BOX['lng_min']}, right edge lng {MAP_BOX['lng_max']}. Grey dotted grid every 0.01 deg lat and 0.05 deg lng. "
              "Light blue = observed flood extent, dark blue = normal river channel. SIMULATED exercise product in the style of a Copernicus EMS "
              "delineation map; not a real observation.")
    return add_doc("Simulated satellite flood map, Ahr valley (exercise)", "Simulated satellite flood map", "", "image", "image/png",
                   flood_map_png(), georef, {"georef": georef}, simulated=True)
