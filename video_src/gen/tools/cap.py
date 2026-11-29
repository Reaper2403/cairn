import asyncio, json, sys, base64, subprocess, time, urllib.request, os
import websockets

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SIZES = {"16x9": (1920, 1080), "9x16": (1080, 1920), "1x1": (1080, 1080)}
DECLINE_JS = r"""
(() => {
  const words = ['ablehnen','decline','reject','alle ablehnen','reject all','nur notwendige','nur erforderliche','necessary only','only necessary'];
  const docs = [document];
  for (const f of document.querySelectorAll('iframe')) { try { if (f.contentDocument) docs.push(f.contentDocument); } catch(e){} }
  for (const d of docs) for (const b of d.querySelectorAll('button, a, [role=button]')) {
    const t = (b.innerText||'').trim().toLowerCase();
    if (t && words.some(w => t === w || t.startsWith(w))) { b.click(); return t; }
  }
  return null;
})()
"""

async def main(out_dir, items):
    p = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=9333", "--hide-scrollbars",
                          f"--user-data-dir={os.path.dirname(__file__)}/chrome-prof", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json")); break
            except Exception: time.sleep(0.2)
        ws_url = [t for t in tabs if t["type"] == "page"][0]["webSocketDebuggerUrl"]
        async with websockets.connect(ws_url, max_size=2**28) as ws:
            n = 0
            async def cmd(method, **params):
                nonlocal n; n += 1; i = n
                await ws.send(json.dumps({"id": i, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i: return m.get("result", {})
            for name, url in items:
                for r, (w, h) in SIZES.items():
                    await cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2, mobile=(r == "9x16"))
                    await cmd("Page.navigate", url=url)
                    await asyncio.sleep(6)
                    for _ in range(3):
                        res = await cmd("Runtime.evaluate", expression=DECLINE_JS, returnByValue=True)
                        clicked = res.get("result", {}).get("value")
                        await asyncio.sleep(2)
                        if not clicked: break
                    await cmd("Runtime.evaluate", expression="window.scrollTo(0,0)")
                    await asyncio.sleep(1)
                    shot = await cmd("Page.captureScreenshot", format="png")
                    open(f"{out_dir}/{name}_{r}.png", "wb").write(base64.b64decode(shot["data"]))
                    print(name, r, "declined:", clicked, flush=True)
    finally:
        p.terminate()

items = [l.split() for l in open(sys.argv[2]) if l.strip()]
asyncio.run(main(sys.argv[1], items))
