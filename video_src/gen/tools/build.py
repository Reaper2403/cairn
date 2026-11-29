import subprocess, os
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

S = os.path.dirname(os.path.abspath(__file__))
A = os.path.expanduser("~/Developer/bbh-video-pitch/assets/video")
OUT = A + "/edit"
os.makedirs(OUT + "/layers", exist_ok=True)
CAM = os.path.expanduser("~/Movies/Camo Studio Recording 2026-11-28 23-56-01 (Trimmed).mov")
W, H, FPS, OFF = 1920, 1080, 30, 3.0   # VO starts at 3.0 s
END_VO = 28.4                          # VO time where the cut ends (1.3 s hold after last word)
P = A + "/photos/Consequences_of_the_floodings_in_Ahrweiler__Germany.%s.jpg"

def font(sz, bold=False):
    for f in ["/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/System/Library/Fonts/Helvetica.ttc"]:
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()

# --- visual segments (VO time) ---
segs = [  # (kind, src, vo_start, vo_end, grade)
    ("cam", None, 0.0, 3.4),
    ("img", P % "23", 3.4, 7.6),
    ("img", A + "/press/telekom_netze_16x9.png", 7.6, 9.9),
    ("img", P % "14", 9.9, 14.6),
    ("img", A + "/press/inclusion_europe_sinzig_16x9.png", 14.6, 19.1),
    ("img", A + "/press/nhess_study_16x9.png", 19.1, 21.5),
    ("cam", None, 21.5, END_VO),
]
# --- subtitles (VO time), proper nouns corrected, wording as spoken ---
subs = [
    (0.0, 3.4, "14th of July 2021, the river Ahr rose faster\nthan anyone had planned for."),
    (3.4, 5.9, "As the power failed,\nthe mobile network went with it."),
    (5.9, 7.6, "Emergency radio was overloaded."),
    (7.6, 9.9, "Many calls for help never got through."),
    (9.9, 12.7, "Warnings to leave reached many residents\nonly around 11 at night,"),
    (12.7, 14.5, "when the water was already in the streets."),
    (14.6, 17.8, "In Sinzig, 12 residents of a care home\nfor people with disabilities"),
    (17.8, 19.0, "drowned on the ground floor."),
    (19.1, 21.4, "In the Ahr valley, 134 people died."),
    (21.6, 25.0, "When the network goes,\nthe people who need help become invisible."),
    (25.1, 27.9, "We built something that works when it doesn't."),
]

def prep_img(src, i):
    im = Image.open(src).convert("RGB")
    if "photos" in src:  # quiet documentary grade: desaturate + darken
        im = ImageEnhance.Color(im).enhance(0.35); im = ImageEnhance.Brightness(im).enhance(0.8)
    tw, th = W * 2, H * 2   # 2x canvas for smooth zoompan
    r = max(tw / im.width, th / im.height); im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x = (im.width - tw) // 2; y = 0 if "press" in src else (im.height - th) // 2
    p = f"{OUT}/layers/seg{i}.png"; im.crop((x, y, x + tw, y + th)).save(p); return p

def text_png(lines, path, size, y_frac=None, box=True):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(size, bold=True)
    ls = lines.split("\n"); lh = size * 1.25; y0 = (H * 0.86 - lh * len(ls)) if y_frac is None else H * y_frac
    for k, l in enumerate(ls):
        tw = d.textlength(l, font=f); x = (W - tw) / 2; y = y0 + k * lh
        if box: d.rectangle([x - 14, y - 6, x + tw + 14, y + lh - 2], fill=(0, 0, 0, 150))
        d.text((x, y), l, font=f, fill=(255, 255, 255, 255))
    im.save(path)

text_png("14 July 2021  ·  Ahr valley, Germany", f"{OUT}/layers/title.png", 54, y_frac=0.46, box=False)
for k, (a, b, t) in enumerate(subs): text_png(t, f"{OUT}/layers/sub{k}.png", 44)

# SRT (final timeline)
def ts(t): h, m = int(t // 3600), int(t % 3600 // 60); return f"{h:02}:{m:02}:{int(t%60):02},{int(round(t%1*1000)):03}"
with open(f"{OUT}/cairn_hook_subtitles.srt", "w") as f:
    for k, (a, b, t) in enumerate(subs): f.write(f"{k+1}\n{ts(a+OFF)} --> {ts(b+OFF)}\n{t}\n\n")

# --- ffmpeg graph ---
inputs = ["-i", CAM]; fc = []; chain = []
fc.append(f"color=black:s={W}x{H}:r={FPS}:d={OFF}[blk]"); chain.append("[blk]")
fc.append(f"[0:v]setpts=PTS/1.5,fps={FPS},scale={W}:{H}:flags=lanczos,eq=brightness=-0.02,split=2[camA][camB]")
cams = iter(["camA", "camB"]); n = 1
for i, (kind, src, a, b) in enumerate(segs):
    d = b - a
    if kind == "cam":
        c = next(cams); fc.append(f"[{c}]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]")
    else:
        p = prep_img(src, i); inputs += ["-loop", "1", "-t", f"{d}", "-i", p]
        frames = round(d * FPS); z = "1+0.06*on/%d" % frames
        fc.append(f"[{n}:v]fps={FPS},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]"); n += 1
    chain.append(f"[v{i}]")
fc.append("".join(chain) + f"concat=n={len(chain)}:v=1:a=0,format=yuv420p[base]")
# overlays
last = "base"
inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(OFF), "-i", f"{OUT}/layers/title.png"]
fc.append(f"[{n}:v]format=rgba,fps={FPS},fade=in:st=0.3:d=0.8:alpha=1,fade=out:st=2.3:d=0.6:alpha=1[tt]"); fc.append(f"[{last}][tt]overlay=eof_action=pass[o_t]"); last = "o_t"; n += 1
for k, (a, b, t) in enumerate(subs):
    inputs += ["-loop", "1", "-i", f"{OUT}/layers/sub{k}.png"]
    fc.append(f"[{last}][{n}:v]overlay=enable='between(t,{a+OFF:.2f},{b+OFF:.2f})'[o{k}]"); last = f"o{k}"; n += 1
total = OFF + END_VO
fc.append(f"[{last}]fade=out:st={total-0.6}:d=0.6,trim=end={total}[vout]")
fc.append(f"[0:a]atempo=1.5,atrim=end={END_VO},adelay={int(OFF*1000)}|{int(OFF*1000)},apad,atrim=end={total},afade=out:st={total-0.6}:d=0.6[aout]")
cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
       "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-t", f"{total}",
       f"{OUT}/cairn_hook_v1.mp4"]
subprocess.run(cmd, check=True); print("ok", total)
