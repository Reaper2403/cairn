import asyncio, json, base64, subprocess, time, urllib.request, os, sys
import websockets
S=os.path.dirname(os.path.abspath(__file__)); OUT=sys.argv[1]; DUR=float(sys.argv[2]); FPS=30
async def main():
    p=subprocess.Popen(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome","--headless=new","--remote-debugging-port=9334","--hide-scrollbars",f"--user-data-dir={S}/prof2","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try: tabs=json.load(urllib.request.urlopen("http://127.0.0.1:9334/json")); break
            except Exception: time.sleep(0.2)
        ws_url=[t for t in tabs if t["type"]=="page"][0]["webSocketDebuggerUrl"]
        async with websockets.connect(ws_url,max_size=2**28) as ws:
            n=0
            async def cmd(m,**pa):
                nonlocal n; n+=1; i=n; await ws.send(json.dumps({"id":i,"method":m,"params":pa}))
                while True:
                    r=json.loads(await ws.recv())
                    if r.get("id")==i: return r.get("result",{})
            await cmd("Emulation.setDeviceMetricsOverride",width=1920,height=1080,deviceScaleFactor=1,mobile=False)
            await cmd("Page.navigate",url=f"file://{sys.argv[3]}?t=0"); await asyncio.sleep(2)
            ff=subprocess.Popen(["ffmpeg","-v","error","-y","-f","image2pipe","-framerate",str(FPS),"-i","-","-c:v","libx264","-crf","14","-preset","slow","-pix_fmt","yuv420p",OUT],stdin=subprocess.PIPE)
            for k in range(int(DUR*FPS)):
                await cmd("Runtime.evaluate",expression=f"render({k/FPS})")
                r=await cmd("Page.captureScreenshot",format="png"); ff.stdin.write(base64.b64decode(r["data"]))
            ff.stdin.close(); ff.wait()
    finally: p.terminate()
asyncio.run(main())
