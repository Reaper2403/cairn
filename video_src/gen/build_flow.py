"""Build the flow beat from the Gemini frames in gen/seq/ + our own overlays.
Run: <venv with pillow>/python -I build_flow.py  -> ../edit/cairn_flow_v1.mp4 + .srt"""
import os, subprocess
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SEQ, OUT = f"{HERE}/seq", f"{HERE}/../edit"
LAY = f"{HERE}/layers"; os.makedirs(LAY, exist_ok=True)
W, H, FPS, XF = 1920, 1080, 30, 0.5

def font(sz, bold=True, mono=False):
    for f in (["/System/Library/Fonts/SFNSMono.ttf", "/System/Library/Fonts/Menlo.ttc"] if mono else
              ["/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf"]):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()

COL = {"white": (235, 240, 245), "amber": (255, 181, 71), "green": (62, 224, 143), "blue": (74, 168, 255), "red": (255, 110, 110), "grey": (150, 162, 175)}

def card(name, x, y, w, rows, border="amber", title=None):
    """rows: list of (text, size, colour, mono)"""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    h = 28 + sum(r[1] + 12 for r in rows) + (0 if not title else 0)
    d.rounded_rectangle([x, y, x + w, y + h], 16, fill=(8, 12, 18, 215), outline=COL[border] + (170,), width=2)
    cy = y + 16
    for t, sz, c, mono in rows:
        d.text((x + 24, cy), t, font=font(sz, mono=mono), fill=COL[c] + (255,)); cy += sz + 12
    im.save(f"{LAY}/{name}.png"); return f"{LAY}/{name}.png"

def chips(name, items, x, y):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(26)
    for i, (t, c) in enumerate(items):
        tw = d.textlength(t, font=f); yy = y + i * 62
        d.rounded_rectangle([x, yy, x + tw + 44, yy + 46], 23, fill=(8, 12, 18, 220), outline=COL[c] + (200,), width=2)
        d.text((x + 22, yy + 9), t, font=f, fill=COL[c] + (255,))
    im.save(f"{LAY}/{name}.png"); return f"{LAY}/{name}.png"

def bars(name, x, y):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    rows = [("our student (laptop bench)", .963, "amber"), ("teacher", .965, "white"), ("gemini-4-neon", .942, "blue"), ("untrained base", .565, "grey")]
    w, h = 720, 330
    d.rounded_rectangle([x, y, x + w, y + h], 16, fill=(8, 12, 18, 225), outline=COL["amber"] + (170,), width=2)
    d.text((x + 24, y + 18), "Interpreter 0.8B · Distil student · offline", font=font(28), fill=(255, 255, 255, 255))
    d.text((x + 24, y + 58), "HELD-OUT TEST SET · SAME TASK", font=font(17), fill=COL["grey"] + (255,))
    for i, (t, v, c) in enumerate(rows):
        yy = y + 96 + i * 46
        d.text((x + 24, yy), t, font=font(21, bold=(i == 0)), fill=COL[c] + (255,))
        d.rounded_rectangle([x + 420, yy + 4, x + 610, yy + 26], 5, fill=(26, 33, 41, 255))
        d.rounded_rectangle([x + 420, yy + 4, x + 420 + int(190 * v), yy + 26], 5, fill=COL[c] + (255,))
        d.text((x + 622, yy), f"{v:.3f}", font=font(22, mono=True), fill=COL[c] + (255,))
    d.text((x + 24, y + h - 44), "~5 s per answer on the phone", font=font(19, bold=False), fill=COL["amber"] + (255,))
    im.save(f"{LAY}/{name}.png"); return f"{LAY}/{name}.png"

def pill(name, y, colour, big, small):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); fb, fs = font(30), font(22)
    w = d.textlength(big, font=fb) + d.textlength(small, font=fs) + 70; x = W - 40 - w
    d.rounded_rectangle([x, y, x + w, y + 56], 14, fill=COL[colour] + (245,))
    d.text((x + 24, y + 11), big, font=fb, fill=(10, 12, 16, 255))
    d.text((x + 46 + d.textlength(big, font=fb), y + 17), small, font=fs, fill=(10, 12, 16, 235))
    im.save(f"{LAY}/{name}.png"); return f"{LAY}/{name}.png"

def sub(name, text):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(40)
    lines = text.split("\n"); lh = 52; y0 = H - 70 - lh * len(lines)
    for k, l in enumerate(lines):
        tw = d.textlength(l, font=f); x = (W - tw) / 2; y = y0 + k * lh
        d.rectangle([x - 16, y - 4, x + tw + 16, y + lh - 4], fill=(0, 0, 0, 160)); d.text((x, y), l, font=f, fill=(255, 255, 255, 255))
    im.save(f"{LAY}/{name}.png"); return f"{LAY}/{name}.png"

# (frame, seconds, zoom from->to, focus x,y in 0..1)
SHOTS = [("f01_aerial", 2.6, 1.00, 1.18, .45, .45), ("f02_street", 2.2, 1.05, 1.15, .45, .5), ("f03_trapped", 2.2, 1.0, 1.14, .62, .55),
         ("f04_watch", 2.4, 1.0, 1.2, .55, .5), ("f05_rescuer", 2.0, 1.04, 1.14, .4, .45), ("f06_link", 3.2, 1.0, 1.08, .5, .5),
         ("f07_phone", 2.8, 1.0, 1.1, .3, .5), ("f08_chip", 4.8, 1.0, 1.08, .55, .45), ("f09_wifi", 2.4, 1.0, 1.1, .5, .45),
         ("f10_post", 3.0, 1.0, 1.12, .6, .55), ("f11_queue", 4.6, 1.0, 1.08, .5, .5), ("f12_dispatch", 3.0, 1.0, 1.08, .5, .5)]
# fit shot groups to the VO line starts (video time): line2 at f04, line3 at f07, line4 at f09, end = total
BEATS = {"f04_watch": 6.72, "f07_phone": 13.68, "f09_wifi": 21.30}; TOTAL_T = 31.76
groups = [(0, 3, 0.0, 6.72), (3, 6, 6.72, 13.68), (6, 8, 13.68, 21.30), (8, 12, 21.30, TOTAL_T - XF)]
S2 = list(SHOTS)
for i0, i1, a0, a1 in groups:
    eff = sum(S2[i][1] - XF for i in range(i0, i1)); k = (a1 - a0) / eff
    for i in range(i0, i1): n_, d_, *r = S2[i]; S2[i] = (n_, (d_ - XF) * k + XF, *r)
SHOTS = S2
starts = []; t = 0
for s in SHOTS: starts.append(t); t += s[1] - XF
TOTAL = t + XF
st = {s[0]: starts[i] for i, s in enumerate(SHOTS)}

# overlays: (png, start, end)
OV = [  # (png, start, end, fly_up)  fly_up: big tile rises + fades into its pill
    (chips("chips", [("BLE beacon v1 · SOS", "red"), ("♥ heart rate 118", "red"), ("wrist twist = YES", "white"), ("voice clip · 4 s", "white")], 120, 300), st["f06_link"] + 0.4, st["f07_phone"] + 0.6, False),
    (card("brief", 1060, 330, 640, [("brief · structured, on the phone", 22, "amber", False), ('{ "trapped": true,', 28, "white", True), ('  "injury": "leg",', 28, "white", True), ('  "conscious": true }', 28, "white", True), ("illustrative example", 16, "grey", False)]), st["f07_phone"] + 0.5, st["f08_chip"] + 0.3, False),
    (bars("scores", 80, 470), st["f08_chip"] + 0.4, st["f08_chip"] + 4.0, True),
    (pill("pill_interp", 32, "amber", "INTERPRETER 0.8B", "0.963 (laptop bench) · 39/40 on the phone"), st["f08_chip"] + 3.7, TOTAL, False),
    (card("wifi", 760, 80, 400, [("Wi-Fi · cairn.street.v1", 26, "green", False), ("local network, no internet", 18, "grey", False)], "green"), st["f09_wifi"] + 0.3, st["f10_post"] + 0.3, False),
    (card("post", 60, 520, 760, [("LOCAL POST · OFFLINE", 22, "green", False), ("Coordinator 2B · Distil student", 34, "white", False), ("triages every case · safety rules check every action", 21, "green", False), ("test set (136): 0.69 · teacher 0.52 · untrained base 0.015", 21, "white", False), ("hands critical cases to a human: 0.91 recall", 21, "white", False), ("~6–13 s per decision on the laptop", 19, "grey", False)], "green"), st["f10_post"] + 0.4, st["f11_queue"] + 2.8, True),
    (pill("pill_coord", 100, "green", "COORDINATOR 2B", "on the laptop · 0.69 vs teacher 0.52"), st["f11_queue"] + 2.5, TOTAL, False),
    (card("count", 80, 820, 560, [("✓ 9 on autopilot   → 2 need a human", 26, "white", False), ("illustrative", 16, "grey", False)], "green"), st["f11_queue"] + 3.0, st["f12_dispatch"] + 0.6, False),
    (card("approve", 80, 120, 520, [("A human approves  →  Team 2", 28, "amber", False)], "amber"), st["f12_dispatch"] + 0.4, TOTAL - 0.3, False),
]
SUBS = [
    (st["f01_aerial"] + 0.3, st["f04_watch"] - 0.1, "Let's zoom into one street. Someone's trapped under the rubble,\nbut they're wearing a cheap wristband."),
    (st["f04_watch"], st["f07_phone"] - 0.1, "It keeps calling out over Bluetooth: their heart rate,\na yes or no from a twist of the wrist, a short voice clip."),
    (st["f07_phone"], st["f09_wifi"] - 0.1, "A rescuer's phone picks that up. Our small model,\nrunning right on the phone, turns it into a clear brief."),
    (st["f09_wifi"], TOTAL - 0.2, "Over local Wi-Fi, the brief reaches the post. A second model\nhandles the routine cases and hands the critical ones to a person."),
]
for k, (a, b, tx) in enumerate(SUBS): OV.append((sub(f"sub{k}", tx), a, b, False))

def ts(x): return f"{int(x//3600):02}:{int(x%3600//60):02}:{int(x%60):02},{int(round(x%1*1000)):03}"
with open(f"{OUT}/cairn_flow_subtitles.srt", "w") as f:
    for k, (a, b, tx) in enumerate(SUBS): f.write(f"{k+1}\n{ts(a)} --> {ts(b)}\n{tx}\n\n")

inp, fc = [], []
for i, (n, d, z0, z1, fx, fy) in enumerate(SHOTS):
    inp += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d}", "-i", f"{SEQ}/{n}.png"]
    fr = round(d * FPS)
    fc.append(f"[{i}:v]scale=3840:-2,setsar=1,zoompan=z='{z0}+({z1}-{z0})*on/{fr}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d=1:s={W}x{H}:fps={FPS},trim=end_frame={fr},setpts=PTS-STARTPTS,format=yuv420p[s{i}]")
last = "s0"; off = 0
for i in range(1, len(SHOTS)):
    off += SHOTS[i - 1][1] - XF
    fc.append(f"[{last}][s{i}]xfade=transition=fade:duration={XF}:offset={off:.3f}[x{i}]"); last = f"x{i}"
n = len(SHOTS)
for k, (png, a, b, fly) in enumerate(OV):
    inp += ["-loop", "1", "-framerate", str(FPS), "-t", f"{TOTAL}", "-i", png]
    fd = 0.5 if fly else 0.3
    fc.append(f"[{n}:v]format=rgba,fade=in:st={a:.2f}:d=0.35:alpha=1,fade=out:st={b-fd:.2f}:d={fd}:alpha=1[o{k}]")
    y = f"'-560*pow(max(0,min(1,(t-{b-0.55:.2f})/0.55)),2)'" if fly else "0"
    x = f"'420*max(0,min(1,(t-{b-0.55:.2f})/0.55))'" if fly else "0"
    fc.append(f"[{last}][o{k}]overlay=x={x}:y={y}:eof_action=pass[v{k}]"); last = f"v{k}"; n += 1
fc.append(f"[{last}]fade=out:st={TOTAL-0.5:.2f}:d=0.5,format=yuv420p[vout]")
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{TOTAL}",
                "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-r", str(FPS), f"{OUT}/cairn_flow_v1.mp4"], check=True)
print("ok", round(TOTAL, 2), {k: round(v, 2) for k, v in st.items()})
