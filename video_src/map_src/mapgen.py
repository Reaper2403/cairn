import json, math, random, os
S = os.path.dirname(os.path.abspath(__file__))
g = json.load(open(f"{S}/geo.json"))
W, H = 1920, 1080
LON0, LAT1 = 6.80, 50.605          # top-left
K = 4644.0                          # px per degree latitude
CX = math.cos(math.radians(50.5))
def P(lon, lat): return ((lon - LON0) * CX * K, (LAT1 - lat) * K)

ahr = [P(*p) for p in g["ahr"]]
ahr = [p for p in ahr if p[0] > -60]
# simplify a bit
def simp(pts, d=2.5):
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, out[-1]) >= d: out.append(p)
    return out + [pts[-1]]
ahr = simp(ahr)
rh = [simp([P(*p) for p in seg]) for seg in g["rhine"]]
cum = [0]
for a, b in zip(ahr, ahr[1:]): cum.append(cum[-1] + math.dist(a, b))
L = cum[-1]
def at(f):
    d = f * L
    for i in range(1, len(cum)):
        if cum[i] >= d:
            a, b = ahr[i - 1], ahr[i]; u = (d - cum[i - 1]) / max(cum[i] - cum[i - 1], 1e-9)
            return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
    return ahr[-1]
def near_f(x, y):
    i = min(range(len(ahr)), key=lambda k: math.dist(ahr[k], (x, y))); return cum[i] / L

towns = [("Schuld", 6.905, 50.446, (26, 44)), ("Altenahr", 6.991, 50.517, (-118, -14)),
         ("Mayschoß", 7.016, 50.519, (24, 46)), ("Dernau", 7.049, 50.531, (6, -22)),
         ("Bad Neuenahr-Ahrweiler", 7.11, 50.543, (-60, -26)), ("Sinzig", 7.247, 50.545, (14, 36)),
         ("Remagen", 7.23, 50.577, (-96, -12))]
T = []
for n, lo, la, off in towns:
    x, y = P(lo, la)
    if n != "Remagen":
        x, y = at(near_f(x, y))
    T.append(dict(n=n, x=round(x), y=round(y), dx=off[0], dy=off[1], dim=n == "Remagen"))

rnd = random.Random(7)
masts = [dict(**dict(zip("xy", map(round, at(f)))), f=f) for f in (0.30, 0.42, 0.53, 0.63, 0.72, 0.82, 0.92)]
for m in masts: m["y"] -= 46 if masts.index(m) % 2 else -42
watches = []
for k in range(16):
    f = 0.26 + 0.72 * (k + rnd.random() * 0.6) / 16
    x, y = at(f); a = rnd.uniform(0, 6.28); r = rnd.uniform(10, 34)
    watches.append(dict(x=round(x + r * math.cos(a)), y=round(y + r * math.sin(a)), ph=round(rnd.random(), 2)))
phones = []
for k, (f0, f1, ws) in enumerate([(0.30, 0.37, [1, 2, 3]), (0.47, 0.55, [5, 6, 7]), (0.66, 0.73, [9, 10]), (0.85, 0.93, [12, 13, 14])]):
    phones.append(dict(f0=f0, f1=f1, w=ws, post=0 if k < 3 else 1))
alt = at(near_f(*P(6.991, 50.517))); sin_ = at(near_f(*P(7.247, 50.545)))
posts = [dict(x=round(alt[0]) - 10, y=round(alt[1]) + 70, n="Local post · Altenahr", sim=True),
         dict(x=round(sin_[0]) - 30, y=round(sin_[1]) + 62, n="Local post · Sinzig", sim=False)]
hq = dict(x=1760, y=560)
pts = [[round(x, 1), round(y, 1)] for x, y in ahr]
data = dict(ahr=pts, L=L, cum=[round(c, 1) for c in cum], rh=[[[round(x, 1), round(y, 1)] for x, y in s] for s in rh],
            towns=T, masts=masts, watches=watches, phones=phones, posts=posts, hq=hq)
html = open(f"{S}/map_tpl.html").read().replace("/*DATA*/", "const D=" + json.dumps(data) + ";")
open(f"{S}/map.html", "w").write(html)
print("ok", len(pts), round(L))
