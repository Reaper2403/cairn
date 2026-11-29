"""Dashboard beat: slow pans/zooms over the 4K dashboard stills + hero callouts."""
import os, subprocess
from PIL import Image, ImageDraw, ImageFont
H0 = os.path.dirname(os.path.abspath(__file__)); D = f"{H0}/../dash"; L = f"{H0}/layers_dash"; os.makedirs(L, exist_ok=True)
OUT = f"{H0}/../edit/cairn_dash_v1.mp4"; W, H, FPS, XF = 1920, 1080, 30, 0.4
def font(sz): return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", sz)
C = {"green": (62, 224, 143), "blue": (74, 168, 255), "amber": (255, 181, 71), "white": (235, 240, 245)}
def callouts(name, items):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for (t, c, x, y) in items:
        f = font(34); tw = d.textlength(t, font=f)
        if x < 0: x = W - 60 - tw - 56
        d.rounded_rectangle([x, y, x + tw + 56, y + 64], 14, fill=(6, 9, 13, 235), outline=C[c] + (255,), width=3)
        d.ellipse([x + 18, y + 25, x + 32, y + 39], fill=C[c] + (255,)); d.text((x + 42, y + 13), t, font=f, fill=(255, 255, 255, 255))
    im.save(f"{L}/{name}.png"); return f"{L}/{name}.png"
def sub(name, text):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(36)
    tw = d.textlength(text, font=f); x = (W - tw) / 2; y = H - 100
    d.rectangle([x - 16, y - 6, x + tw + 16, y + 48], fill=(0, 0, 0, 190)); d.text((x, y), text, font=f, fill=(255, 255, 255, 255))
    im.save(f"{L}/{name}.png"); return f"{L}/{name}.png"
# (image, centre x, centre y, end width, start width, seconds, callouts, subtitle)
SH = [
    ("cc_full_blur.png", 3250, 420, 1200, 1600, 5.2, callouts("a", [("Distilled 2B · offline on this laptop", "green", -1, 640), ("a checker on every action", "green", -1, 720), ("the AI dispatched a rescuer itself", "green", -1, 800)]),
     "At the post, our small model triages every case, with a checker on every action."),
    ("cc_full.png", 1805, 640, 1720, 2000, 2.6, callouts("b", [("R-1 = my phone report · phone → post → HQ", "amber", -1, 820)]),
     "My report is already there."),
    ("hq_full.png", 1150, 760, 2200, 2600, 5.3, callouts("c", [("Gemini fuses every post", "blue", -1, 740), ("advises · the post decides", "blue", -1, 820)]),
     "And when there's a link, Gemini at HQ fuses every post,"),
    ("hq_full.png", 1650, 1560, 1700, 2100, 2.15, callouts("d", [("LIVE = the real watch and report", "white", -1, 120)]),
     "but only advises."),
]
inp, fc = [], []; t = 0; starts = []
for i, (img, cx, cy, w1, w0, d, *_r) in enumerate(SH):
    w0h = w0 * 9 / 16; x0 = max(0, min(3840 - w0, cx - w0 / 2)); y0 = max(0, min(2160 - w0h, cy - w0h / 2))
    z = w0 / w1; fr = round(d * FPS); fx = min(1, max(0, (cx - x0 - w1 / 2) / max(1, w0 - w1))); fy = min(1, max(0, (cy - y0 - w1 * 9 / 32) / max(1, w0h - w1 * 9 / 16)))
    inp += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d}", "-i", f"{D}/{img}"]
    fc.append(f"[{i}:v]crop={int(w0)}:{int(w0h)}:{int(x0)}:{int(y0)},scale=3840:2160,zoompan=z='1+({z-1:.4f})*on/{fr}':x='(iw-iw/zoom)*{fx:.3f}':y='(ih-ih/zoom)*{fy:.3f}':d=1:s={W}x{H}:fps={FPS},trim=end_frame={fr},setpts=PTS-STARTPTS,format=yuv420p[s{i}]")
    starts.append(t); t += d - XF
TOTAL = t + XF; last = "s0"; off = 0
for i in range(1, len(SH)):
    off += SH[i - 1][5] - XF; fc.append(f"[{last}][s{i}]xfade=transition=fade:duration={XF}:offset={off:.2f}[x{i}]"); last = f"x{i}"
n = len(SH)
for i, s in enumerate(SH):
    a, b = starts[i] + 0.3, starts[i] + s[5] - XF
    for png in (s[6], sub(f"s{i}", s[7])):
        inp += ["-loop", "1", "-t", f"{TOTAL}", "-i", png]
        fc.append(f"[{n}:v]format=rgba,fade=in:st={a:.2f}:d=0.3:alpha=1,fade=out:st={b-0.25:.2f}:d=0.25:alpha=1[o{n}];[{last}][o{n}]overlay=0:0:eof_action=pass[v{n}]"); last = f"v{n}"; n += 1
fc.append(f"[{last}]format=yuv420p[vout]")
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{TOTAL}", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-r", str(FPS), OUT], check=True)
print("ok", round(TOTAL, 2), [round(x, 2) for x in starts])
