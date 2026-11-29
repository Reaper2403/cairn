"""Demo section: walk-around + real phone footage + close card. Silent, subtitles burned for VO pacing."""
import os, subprocess
from PIL import Image, ImageDraw, ImageFont
H0 = os.path.dirname(os.path.abspath(__file__)); L = f"{H0}/layers_demo"; os.makedirs(L, exist_ok=True)
OUT = f"{H0}/../edit"; DL = os.path.expanduser("~/Downloads"); W, H, FPS = 1920, 1080, 30
WALK = os.path.expanduser("~/Movies/Camo Studio Recording 2026-11-29 04-45-40.mov")
def font(sz, bold=True):
    return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf", sz)
C = {"amber": (255, 181, 71), "green": (62, 224, 143), "white": (235, 240, 245), "grey": (150, 162, 175), "red": (255, 110, 110)}

bg = Image.new("RGB", (W, H), (7, 11, 16)); d = ImageDraw.Draw(bg)
for x in range(0, W, 48): d.line([(x, 0), (x, H)], fill=(16, 20, 26))
for y in range(0, H, 48): d.line([(0, y), (W, y)], fill=(16, 20, 26))
bg.save(f"{L}/bg.png")

def caption(name, title, lines, colour, speed):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    x, y, w = 90, 300, 760
    h = 70 + 48 * len(lines) + 70
    d.rounded_rectangle([x, y, x + w, y + h], 18, fill=(8, 12, 18, 230), outline=C[colour] + (200,), width=3)
    d.text((x + 32, y + 26), title, font=font(24), fill=C[colour] + (255,))
    for i, l in enumerate(lines): d.text((x + 32, y + 70 + i * 48), l, font=font(36), fill=(255, 255, 255, 255))
    tag = f"REAL FOOTAGE · {speed}"
    tw = d.textlength(tag, font=font(20)); d.rounded_rectangle([x + 32, y + h - 54, x + 32 + tw + 28, y + h - 18], 18, fill=(30, 36, 44, 255))
    d.text((x + 46, y + h - 49), tag, font=font(20), fill=C["grey"] + (255,))
    im.save(f"{L}/{name}.png"); return f"{L}/{name}.png"

def sub(name, text, cx=W / 2):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(38 if cx == W / 2 else 32)
    tw = d.textlength(text, font=f); x = cx - tw / 2; y = H - 110
    d.rectangle([x - 16, y - 6, x + tw + 16, y + 50], fill=(0, 0, 0, 170)); d.text((x, y), text, font=f, fill=(255, 255, 255, 255))
    im.save(f"{L}/{name}.png"); return f"{L}/{name}.png"

def endcard():
    im = Image.new("RGB", (W, H), (0, 0, 0)); d = ImageDraw.Draw(im)
    t = "CAIRN"; f = font(150); d.text(((W - d.textlength(t, font=f)) / 2, 360), t, font=f, fill=(255, 255, 255))
    s = "Coordinating Aid In Radio-silent Networks"; f2 = font(36, False); d.text(((W - d.textlength(s, font=f2)) / 2, 540), s, font=f2, fill=(180, 190, 200))
    s = "Big Berlin Hack 2026 · built with Distil Labs, Gemini, Gradium, ClickHouse"; f3 = font(24, False); d.text(((W - d.textlength(s, font=f3)) / 2, 640), s, font=f3, fill=(130, 140, 150))
    s = "Archive: Wikimedia Commons (CC BY 4.0, EC), HRW, Inclusion Europe, NHESS, Telekom · Map data © OpenStreetMap contributors · Illustrations AI-generated (Gemini) · Music: \"Investigation\" by leberch (Pixabay)"
    f4 = font(17, False); d.text(((W - d.textlength(s, font=f4)) / 2, 1010), s, font=f4, fill=(100, 110, 120))
    im.save(f"{L}/end.png"); return f"{L}/end.png"

# segments: (kind, src, in, out, speed_factor, caption, subtitle)
def slot(name, title, note):
    im = Image.new("RGB", (W, H), (12, 16, 22)); d = ImageDraw.Draw(im)
    d.rectangle([60, 60, W - 60, H - 60], outline=(255, 181, 71), width=4)
    d.text(((W - d.textlength(title, font=font(64))) / 2, 440), title, font=font(64), fill=(255, 181, 71))
    d.text(((W - d.textlength(note, font=font(30, False))) / 2, 540), note, font=font(30, False), fill=(180, 190, 200))
    im.save(f"{L}/{name}.png"); return f"{L}/{name}.png"
SEG = [
    ("walk", WALK, 1.0, 3.21, 1.0, None, "As a rescuer, this is what I see."),
    ("phone", f"{DL}/cairn_phone_p1.mp4", 26.0, 42.0, 5.95, caption("c1", "WATCH → PHONE · BLUETOOTH", ["Watch #4DD0 found", "no network, no internet"], "white", "sped up 6×"), "My phone picks up a watch nearby, over Bluetooth."),
    ("phone", f"{DL}/cairn_phone_p1.mp4", 48.0, 66.0, 6.47, caption("c2", "LOCAL POST AI → RESCUER", ["The post's AI assigns", "the case · I accept"], "green", "sped up 6.5×"), "The post's AI has already assigned it to me."),
    ("phone", f"{DL}/cairn_phone_p2.mp4", 104.0, 120.0, 10.0, caption("c4", "INTERPRETER 0.8B · ON THIS PHONE", ["Spoken report → structured", "offline · 7.1 s on device"], "amber", "sped up 10×"), "I describe what I find, and the model on my phone turns it into a structured report, offline."),
    ("phone", f"{DL}/cairn_phone_p2.mp4", 120.0, 126.8, 2.0, caption("c5", "INTERPRETER 0.8B · ON THIS PHONE", ["Spoken report → structured", "offline · 7.1 s on device"], "amber", "sped up 2×"), "I describe what I find, and the model on my phone turns it into a structured report, offline."),
]
inp, fc, parts = [], [], []; t0 = 0; overlays = []; n = 0
for i, (k, src, a, b, sp, cap, sb) in enumerate(SEG):
    dur = (b - a) / sp
    if k == "walk":
        inp += ["-ss", str(a), "-t", str(b - a), "-i", src]
        fc.append(f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setpts=PTS-STARTPTS,format=yuv420p[p{i}]"); n += 1
    elif k == "phone":
        inp += ["-ss", str(a), "-t", str(b - a), "-i", src, "-loop", "1", "-t", f"{dur}", "-i", f"{L}/bg.png"]
        fc.append(f"[{n}:v]setpts=(PTS-STARTPTS)/{sp},fps={FPS},scale=-2:900[ph{i}];[{n+1}:v]fps={FPS},format=yuv420p[bg{i}];[bg{i}][ph{i}]overlay=x=1240:y=170:shortest=1,trim=duration={dur:.3f},format=yuv420p[p{i}]"); n += 2
    else:
        inp += ["-loop", "1", "-t", f"{dur}", "-i", src]
        fc.append(f"[{n}:v]fps={FPS},scale={W}:{H},setsar=1,format=yuv420p[p{i}]"); n += 1
    parts.append(f"[p{i}]")
    if cap: overlays.append((cap, t0 + 0.2, t0 + dur - 0.1))
    overlays.append((sub(f"s{i}", sb, 620 if k == "phone" else W / 2), t0 + 0.15, t0 + dur - 0.1)); t0 += dur
TOTAL = t0
fc.append("".join(parts) + f"concat=n={len(parts)}:v=1:a=0[base]"); last = "base"
for pl in ["pill_interp", "pill_coord"]:
    overlays.append((f"{H0}/layers/{pl}.png", 2.3, sum((s[3] - s[2]) / s[4] for s in SEG)))
for j, (png, a, b) in enumerate(overlays):
    inp += ["-loop", "1", "-t", f"{TOTAL}", "-i", png]
    fc.append(f"[{n}:v]format=rgba,fade=in:st={a:.2f}:d=0.25:alpha=1,fade=out:st={b-0.25:.2f}:d=0.25:alpha=1[o{j}];[{last}][o{j}]overlay=0:0:eof_action=pass[v{j}]"); last = f"v{j}"; n += 1
fc.append(f"[{last}]format=yuv420p[vout]")
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inp, "-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{TOTAL}",
                "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-r", str(FPS), f"{OUT}/cairn_demo_phone.mp4"], check=True)
starts = []; t = 0
for s in SEG: starts.append(round(t, 2)); t += (s[3] - s[2]) / s[4]
print("ok", round(TOTAL, 2), starts)

def still(png, dur, subtxt, out, fadein=0.3, fadeout=0.0):
    a=["ffmpeg","-nostdin","-v","error","-y","-loop","1","-framerate",str(FPS),"-t",f"{dur}","-i",png,"-i",sub("x_"+os.path.basename(out),subtxt,W/2)]
    vf=f"[0:v]scale={W}:{H},setsar=1[b];[b][1:v]overlay=0:0,fade=in:d={fadein}"+(f",fade=out:st={dur-fadeout}:d={fadeout}" if fadeout else "")+",format=yuv420p[v]"
    subprocess.run(a+["-filter_complex",vf,"-map","[v]","-c:v","libx264","-crf","18","-preset","veryfast","-r",str(FPS),out],check=True)
still(slot("slotw2","[ WATCH FOOTAGE ]","SOS on the wrist · twist to answer YES"), 4.94, "And for the person under the rubble, all it takes is the watch on their wrist.", f"{OUT}/cairn_watch_slot.mp4")
still(endcard(), 6.2, "Next time the network goes down, nobody should be left talking to a busy tone.", f"{OUT}/cairn_end.mp4", 0.4, 0.8)
