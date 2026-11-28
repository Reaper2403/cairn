import html
W, H = 368, 448
C = dict(bg='#000000', white='#FFFFFF', grey='#8A8A8A', dgrey='#2A2A2A',
         green='#00C853', dgreen='#0B3D1E', amber='#FFB300', damber='#4A3300',
         red='#FF3B30', dred='#6B0F0A', cyan='#00D8FF', dcyan='#00343F', blue='#2F7BFF')

def esc(s): return html.escape(s)

class S:
    def __init__(s, op=1.0): s.e = []; s.op = op
    def rect(s, x, y, w, h, f, r=0, st=None, sw=3):
        a = f'stroke="{C[st]}" stroke-width="{sw}"' if st else ''
        s.e.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{C[f] if f else "none"}" {a}/>')
    def circ(s, cx, cy, r, f, st=None, sw=3, o=1):
        a = f'stroke="{C[st]}" stroke-width="{sw}"' if st else ''
        s.e.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{C[f] if f else "none"}" {a} opacity="{o}"/>')
    def line(s, x1, y1, x2, y2, c, w=2):
        s.e.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{C[c]}" stroke-width="{w}" stroke-linecap="round"/>')
    def tri(s, pts, c):
        s.e.append(f'<polygon points="{" ".join(f"{a},{b}" for a,b in pts)}" fill="{C[c]}"/>')
    def text(s, x, y, n, c, t):
        w = 6 * n * len(t)
        s.e.append(f'<text x="{x}" y="{y + 7*n}" font-size="{10*n}" fill="{C[c]}" textLength="{w}" lengthAdjust="spacingAndGlyphs">{esc(t)}</text>')
    def ct(s, y, n, c, t, cx=184):
        s.text(cx - 3 * n * len(t), y, n, c, t)
    def svg(s):
        return (f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" class="dev">'
                f'<rect width="{W}" height="{H}" rx="36" fill="#000"/><g opacity="{s.op}">' + ''.join(s.e) + '</g></svg>')

def status(s, link='beacon', batt=80, dev='#4DD0', lang='en'):
    lab = {'beacon': ('BEACON ON', 'SIGNAL AKTIV', 'grey'), 'near': ('RESCUER NEAR', 'RETTER IN DER NAEHE', 'cyan'),
           'linked': ('RESCUER LINKED', 'RETTER VERBUNDEN', 'green')}[link]
    t = lab[0] if lang == 'en' else lab[1]
    s.circ(22, 20, 5, lab[2]); s.text(34, 12, 2, lab[2], t)
    if len(t) <= 16: s.text(244, 12, 2, 'grey', dev)
    bc = 'green' if batt > 20 else ('amber' if batt > 10 else 'red')
    s.rect(312, 11, 36, 18, None, 3, 'grey', 2); s.rect(349, 16, 4, 8, 'grey')
    s.rect(315, 14, max(2, int(30 * batt / 100)), 12, bc, 1)
    s.line(16, 40, 352, 40, 'dgrey', 2)

def prox(s, band, lang='en'):
    if band is None: return
    if band == 'beacon':
        s.rect(16, 48, 336, 40, 'bg', 10, 'dgrey', 2)
        s.text(28, 60, 2, 'grey', 'YOUR SIGNAL IS ON' if lang == 'en' else 'IHR SIGNAL IST AN'); return
    n, txt, col = {'in_range': (1, 'RESCUE TEAM IN RANGE', 'cyan'), 'near': (2, 'RESCUE TEAM NEARBY', 'cyan'),
                   'very_close': (3, 'RESCUERS VERY CLOSE', 'green')}[band]
    s.rect(16, 48, 336, 40, 'dgreen' if col == 'green' else 'dcyan', 10, col, 2)
    for i in range(3):
        h = 10 + 8 * i
        s.rect(28 + 12 * i, 80 - h, 8, h, col if i < n else 'dgrey')
    s.text(72, 60, 2, col, txt)
    s.circ(336, 68, 10, None, col, 2, 0.5); s.circ(336, 68, 5, col)

def sosband(s, t='4:12'):
    s.rect(16, 48, 336, 28, 'dred', 8, 'red', 2); s.ct(54, 2, 'red', 'SOS ACTIVE  ' + t)

def heart(s, x, y, c='red'):
    s.circ(x + 14, y + 14, 14, c); s.circ(x + 42, y + 14, 14, c)
    s.tri([(x + 1, y + 20), (x + 55, y + 20), (x + 28, y + 50)], c)

def home(band='beacon', link='beacon', still=None, hold=0, batt=80, lang='en', hr='72'):
    s = S(); status(s, link, batt, lang=lang); prox(s, band, lang)
    heart(s, 44, 116); s.text(120, 104, 8, 'white', hr); s.text(224, 152, 2, 'grey', 'BPM')
    if still: s.circ(32, 210, 8, 'amber'); s.text(52, 200, 3, 'amber', ('STILL ' if lang == 'en' else 'RUHIG ') + still)
    else: s.circ(32, 210, 8, 'green'); s.text(52, 200, 3, 'green', 'MOVING' if lang == 'en' else 'BEWEGUNG')
    s.line(16, 244, 352, 244, 'dgrey', 2)
    s.text(16, 258, 2, 'grey', 'NEED HELP? HOLD BELOW' if lang == 'en' else 'HILFE? UNTEN HALTEN')
    s.rect(16, 288, 336, 144, 'dred', 28, 'red', 3)
    if hold:
        s.rect(19, 291, int(330 * hold), 138, 'red', 26)
        s.ct(320, 4, 'white', 'KEEP' if lang == 'en' else 'WEITER'); s.ct(360, 4, 'white', 'HOLDING' if lang == 'en' else 'HALTEN')
        s.ct(400, 2, 'white', '1 s LEFT' if lang == 'en' else 'NOCH 1 s')
    else:
        s.ct(312, 7, 'white', 'HELP' if lang == 'en' else 'HILFE')
        s.ct(384, 3, 'white', 'HOLD 3 s' if lang == 'en' else '3 s HALTEN')
    return s

def check(reason='NO MOVEMENT', n=12, band=None, lang='en'):
    s = S(); status(s); prox(s, band)
    s.rect(4, 44, 360, 400, None, 30, 'amber', 3) if band is None else None
    s.ct(100, 4, 'amber', 'ARE YOU OK?'); s.ct(140, 2, 'grey', reason)
    s.ct(168, 2, 'white', f'Sending help in {n}')
    s.rect(16, 192, 336, 12, 'damber', 6); s.rect(16, 192, int(336 * n / 30), 12, 'amber', 6)
    s.ct(220, 2, 'amber', 'TWIST WRIST = OK'); s.ct(244, 2, 'red', 'HAND UP-DOWN = HELP')
    s.rect(16, 288, 336, 144, 'dgreen', 28, 'green', 3)
    s.ct(320, 6, 'white', "I'M OK"); s.ct(384, 2, 'green', 'TAP  or  TWIST WRIST')
    return s

def sos(band=None, link='beacon', t='2:14', cancel=0, op=1.0, fresh=False):
    s = S(op); status(s, link); prox(s, band)
    s.circ(184, 180, 84, None, 'red', 2, 0.35); s.circ(184, 180, 64, 'red')
    s.ct(160, 5, 'white', 'SOS')
    s.ct(276, 3, 'white', 'HELP REQUESTED')
    s.ct(306, 2, 'grey', 'SENT JUST NOW' if fresh else f'SENT {t} AGO')
    s.ct(334, 2, 'green', 'YOU ARE NOT ALONE')
    s.ct(358, 2, 'white', 'Stay where you are')
    if cancel:
        s.rect(16, 392, 336, 12, 'dgrey', 6); s.rect(16, 392, int(336 * cancel), 12, 'white', 6)
        s.ct(414, 2, 'white', 'KEEP HOLDING TO CANCEL')
    else:
        s.ct(412, 2, 'grey', 'hold 3s to cancel')
    return s

def ask(q=('ARE YOU', 'TRAPPED?'), sel=None, sosb=True):
    s = S(); status(s, 'linked')
    if sosb: sosband(s)
    s.text(16, 88, 2, 'cyan', 'QUESTION')
    for i, l in enumerate(q): s.ct(116 + 44 * i, 4 if len(l) <= 14 else 3, 'white', l)
    s.ct(232, 2, 'grey', 'tap, or move your wrist')
    for x, lab, sub, c, d in ((16, 'YES', 'twist', 'green', 'dgreen'), (188, 'NO', 'up-down', 'red', 'dred')):
        hi = sel == lab
        s.rect(x, 288, 164, 144, c if hi else d, 24, c, 3)
        s.ct(318, 5, 'black' if False else 'white', lab, cx=x + 82); s.ct(380, 2, 'white' if hi else c, sub, cx=x + 82)
    return s

def answered(ans='YES'):
    s = S(); status(s, 'linked'); sosband(s)
    c = 'green' if ans == 'YES' else 'red'
    s.circ(184, 200, 72, c)
    s.line(150, 202, 174, 228, 'white', 12); s.line(174, 228, 220, 172, 'white', 12)
    s.ct(296, 5, c, ans); s.ct(348, 3, 'white', 'ANSWER SENT'); s.ct(384, 2, 'grey', 'thank you')
    return s

def msg(kind='team', lines=('Stay calm. We', 'know where you', 'are. Knock 3x', 'if you hear', 'drilling.'), ago='just now'):
    s = S(); status(s, 'linked'); sosband(s)
    hc, hd, ht = ('cyan', 'dcyan', 'FROM RESCUE TEAM') if kind == 'team' else ('blue', 'bg', 'OFFICIAL UPDATE')
    s.rect(16, 84, 336, 36, hd, 10, hc, 2); s.ct(94, 2, hc, ht)
    for i, l in enumerate(lines): s.text(16, 136 + 34 * i, 3, 'white', l)
    s.text(16, 344, 2, 'grey', ago)
    s.rect(16, 384, 336, 48, 'dgrey', 16); s.ct(400, 2, 'white', 'TAP TO CLOSE')
    return s

def mic(s, cx, cy, c='white'):
    s.rect(cx - 16, cy - 44, 32, 56, c, 16)
    s.line(cx - 28, cy - 4, cx - 28, cy + 4, c, 4); s.line(cx + 28, cy - 4, cx + 28, cy + 4, c, 4)
    s.line(cx - 28, cy + 4, cx - 14, cy + 22, c, 4); s.line(cx + 28, cy + 4, cx + 14, cy + 22, c, 4)
    s.line(cx - 14, cy + 22, cx + 14, cy + 22, c, 4); s.line(cx, cy + 22, cx, cy + 36, c, 4)

def talk(state='idle'):
    s = S(); status(s, 'linked'); sosband(s)
    if state == 'idle':
        s.ct(92, 3, 'cyan', 'HOLD TO TALK')
        s.circ(184, 256, 112, 'dcyan', 'cyan', 4); mic(s, 184, 252)
        s.ct(400, 2, 'grey', 'tap X to close'); s.rect(312, 388, 40, 40, 'dgrey', 12); s.ct(400, 2, 'white', 'X', cx=332)
    elif state == 'rec':
        s.ct(92, 3, 'red', 'RECORDING')
        s.circ(184, 240, 112, 'dred', 'red', 4); mic(s, 184, 236)
        for i, h in enumerate((12, 30, 48, 22, 40, 16, 34)): s.rect(88 + 28 * i, 376 - h // 2, 16, h, 'red', 4)
        s.rect(16, 404, 336, 12, 'dgrey', 6); s.rect(16, 404, 210, 12, 'red', 6)
        s.ct(424, 1, 'grey', '5 s  left - let go to send')
    elif state == 'sent':
        s.circ(184, 210, 72, 'green'); s.line(150, 212, 174, 238, 'white', 12); s.line(174, 238, 220, 182, 'white', 12)
        s.ct(310, 4, 'green', 'SENT'); s.ct(354, 2, 'white', 'They will listen'); s.ct(380, 2, 'grey', 'to your message')
    else:
        s.rect(16, 84, 336, 36, 'dcyan', 10, 'cyan', 2); s.ct(94, 2, 'cyan', 'FROM RESCUE TEAM')
        s.ct(144, 3, 'white', 'PLAYING')
        hs = (10, 24, 40, 60, 36, 70, 50, 28, 64, 44, 20, 54, 72, 38, 26, 58, 34, 16, 46, 30, 12, 22)
        for i, h in enumerate(hs): s.rect(30 + 14 * i, 250 - h // 2, 8, h, 'cyan' if i < 9 else 'dgrey', 3)
        s.rect(16, 320, 336, 12, 'dgrey', 6); s.rect(16, 320, 140, 12, 'cyan', 6); s.ct(344, 2, 'grey', '0:03 / 0:07')
        s.rect(16, 384, 336, 48, 'dgrey', 16); s.ct(400, 2, 'white', 'HOLD TO REPLY')
    return s

def connecting(done=False):
    s = S(); status(s, 'linked' if done else 'near')
    if not done:
        for i, o in enumerate((1, 0.55, 0.25)): s.circ(136 + 48 * i, 190, 14, 'cyan', o=o)
        s.ct(260, 3, 'cyan', 'RESCUER NEARBY'); s.ct(300, 3, 'white', 'CONNECTING...')
        s.ct(360, 2, 'grey', 'keep still, all is ok')
    else:
        s.circ(184, 180, 76, 'green'); s.line(144, 182, 172, 212, 'white', 14); s.line(172, 212, 226, 148, 'white', 14)
        s.ct(288, 3, 'white', 'RESCUE TEAM'); s.ct(320, 4, 'green', 'CONNECTED')
        s.ct(376, 2, 'white', 'YOU ARE NOT ALONE')
    return s

def veryclose():
    s = S(); status(s, 'linked')
    s.rect(4, 44, 360, 400, 'dgreen', 30, 'green', 4)
    for i in range(3): s.rect(136 + 36 * i, 190 - (40 + 30 * i), 24, 40 + 30 * i, 'green', 4)
    s.ct(222, 5, 'white', 'RESCUERS'); s.ct(270, 4, 'green', 'VERY CLOSE')
    s.ct(336, 3, 'amber', 'KNOCK OR SHOUT'); s.ct(376, 2, 'white', 'when you hear them')
    return s

def lowbatt():
    s = S(); status(s, batt=9)
    s.rect(104, 120, 148, 76, None, 12, 'red', 6); s.rect(254, 144, 14, 28, 'red', 3); s.rect(114, 130, 18, 56, 'red', 4)
    s.ct(232, 4, 'amber', 'BATTERY LOW'); s.ct(280, 2, 'white', 'YOUR SIGNAL STAYS ON'); s.ct(308, 2, 'grey', 'screen will dim')
    s.rect(16, 384, 336, 48, 'dgrey', 16); s.ct(400, 2, 'white', 'TAP TO CLOSE')
    return s

def off():
    s = S(0.0); return s

# ---------- page ----------
FX = 84  # gap between frames
def frame(s, cap, sub=''):
    return (f'<div class="cell">{s.svg()}<div class="cap"><b>{esc(cap)}</b><br>{esc(sub)}</div></div>')
def arrow(lbl):
    return f'<div class="arr"><div class="al">{lbl}</div><svg width="{FX}" height="24"><line x1="4" y1="12" x2="{FX-14}" y2="12" stroke="#333" stroke-width="3"/><polygon points="{FX-16},4 {FX-2},12 {FX-16},20" fill="#333"/></svg></div>'

rows = [
 ('1. Wake from OFF (dormant)', 'Panel is off in DORMANT. Three ways in: impact (opens CHECK), BOOT 2 s / hard shake 3 s (straight to SOS), street-node ACTIVATE (HOME). Brightness ramps 0 to 100 % over 400 ms, never a flash.',
  [(off(), 'OFF', 'DORMANT, panel asleep'), 'impact<br>&gt; 2.8 g', (check('IMPACT DETECTED', 28), 'CHECK (impact)', 'chime + ARE_YOU_OK audio'),
   'tap I\'M OK<br>or wrist twist', (home(), 'HOME', 'RESCUE idle, beacon on'), 'BOOT 2 s / shake 3 s<br>(from OFF or any)', (sos(fresh=True), 'SOS', 'rising tone + HELP_COMING')]),
 ('2. Self-care loop (no network needed)', 'Stillness opens CHECK. No answer or hand up-down sends SOS. The person can always say "I am OK" without touching the screen.',
  [(home(still='0:45'), 'HOME (still)', 'still timer counts up'), 'still 30 s', (check('NO MOVEMENT', 12), 'CHECK (countdown)', 'bar shrinks 1 px/s-step, beep last 5 s'),
   'timeout 30 s<br>or hand up-down', (sos(t='0:40'), 'SOS', 'needs_attention flagged'), 'hold 3 s<br>anywhere', (sos(t='0:52', cancel=0.66), 'SOS cancelling', 'release = abort, stays SOS')]),
 ('3. Ask for help by hand', 'One deliberate action: hold the big red button 3 s. Fill shows progress; a soft tick each second. Release before 3 s = nothing happens.',
  [(home(), 'HOME', 'idle'), 'finger down<br>on button', (home(hold=0.66), 'HOME (holding)', 'fill grows over 3 s'), 'held 3 s', (sos(fresh=True), 'SOS', 'pulse 2 s period'),
   'rescuer signal<br>heard', (sos('in_range', 'beacon', '6:30'), 'SOS + proximity', 'band strip appears')]),
 ('4. Rescuer arrives and links', 'Connecting is a full-screen moment so the person knows something changed. Then back to the base screen with RESCUER LINKED.',
  [(sos('in_range', t='9:02'), 'SOS (in range)', ''), 'street node<br>connects', (connecting(), 'CONNECTING', 'dots step every 400 ms'), 'GATT linked', (connecting(True), 'CONNECTED', 'WE_HEARD_YOU audio, 4 s'),
   'after 4 s', (sos('near', 'linked', '9:20'), 'SOS (linked, nearby)', 'header turns green')]),
 ('5. Proximity bands (never metres)', 'Bars fill and the right-hand pulse speeds up: 2.0 s, 1.2 s, 0.6 s. First very_close shows a 6 s takeover and plays RESCUERS_CLOSE.',
  [(sos('in_range', 'linked', '10:05'), 'in range', '1 bar, pulse 2.0 s'), 'band up<br>(hold 5 s)', (sos('near', 'linked', '12:40'), 'nearby', '2 bars, pulse 1.2 s'),
   'very_close<br>first time', (veryclose(), 'VERY CLOSE takeover', '6 s, then base'), 'after 6 s', (sos('very_close', 'linked', '14:10'), 'very close', '3 bars green, pulse 0.6 s')]),
 ('6. Overlays on top of SOS (ASK, MSG)', 'A red SOS ACTIVE band stays at the top of every overlay. Closing an overlay never cancels SOS.',
  [(ask(), 'ASK', 'twist = YES, up-down = NO'), 'wrist twist<br>or tap YES', (answered('YES'), 'ANSWER SENT', '2 s, then base'), 'SHOW,TEAM', (msg(), 'MSG (team)', 'chime first'),
   'SHOW,OFFICIAL', (msg('off', ('Flood level', 'rising in your', 'area. Rescue', 'boats active.'), '2 min ago'), 'MSG (official)', 'tap to close')]),
 ('7. Push-to-talk (TALK overlay)', 'Opened by the rescuer. Hold the circle to record (max 8 s), release to send. Incoming clips play with a waveform.',
  [(talk('idle'), 'TALK idle', 'hold circle'), 'finger down', (talk('rec'), 'TALK recording', 'level bars live, 8 s bar'), 'release', (talk('sent'), 'TALK sent', '2 s, then idle'),
   'clip arrives', (talk('play'), 'TALK playing', 'cyan = played part')]),
 ('8. Power and night', 'Battery icon goes amber at 20 %, red at 10 % with a one-time notice. After 30 s with no touch the SOS screen dims to 25 %; any touch or motion wakes it.',
  [(home(batt=15), 'HOME, battery 15 %', 'icon amber'), 'battery<br>&lt; 10 %', (lowbatt(), 'BATTERY LOW', 'once, tap or 8 s'), 'no touch 30 s<br>(in SOS)', (sos(t='22:31', op=0.3), 'SOS dimmed', 'brightness 25 %')]),
]

css = '''body{margin:0;background:#E6E6E6;font-family:-apple-system,Helvetica,Arial,sans-serif;color:#222}
.page{width:1760px;padding:24px 20px}h1{margin:0 0 4px;font-size:30px}.lead{font-size:15px;max-width:1500px;margin:0 0 18px}
.row{background:#F4F4F4;border-radius:16px;padding:16px 16px 10px;margin-bottom:22px}.row h2{margin:0;font-size:21px}.row p{margin:4px 0 12px;font-size:14px;color:#444}
.flow{display:flex;align-items:flex-start}.cell{width:368px}.cap{font-size:13px;text-align:center;margin-top:6px}
.arr{width:84px;padding-top:196px;text-align:center}.al{font-size:12px;font-weight:600;line-height:14px;min-height:30px}
svg.dev{display:block;border-radius:36px;box-shadow:0 0 0 6px #1a1a1a,0 0 0 8px #555}
svg text{font-family:"Courier New",Courier,monospace;font-weight:bold}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;margin-bottom:18px}.sw{display:inline-block;width:16px;height:16px;border-radius:4px;vertical-align:middle;margin-right:6px}'''
leg = ''.join(f'<span><span class="sw" style="background:{C[k]}"></span>{t}</span>' for k, t in
              (('green', 'green = OK / safe'), ('amber', 'amber = checking'), ('red', 'red = help / SOS'), ('cyan', 'cyan = rescuer / info'), ('blue', 'blue = official'), ('grey', 'grey = secondary text')))
body = ''
for t, d, items in rows:
    f = ''.join(frame(*i) if isinstance(i, tuple) else arrow(i) for i in items)
    body += f'<div class="row"><h2>{t}</h2><p>{d}</p><div class="flow">{f}</div></div>'
page = (f'<!doctype html><html><head><meta charset="utf-8"><title>CAIRN Watch UI Flows</title><style>{css}</style></head><body><div class="page">'
        f'<h1>CAIRN victim watch: emergency UI flows</h1><p class="lead">Every screen at 1:1 (368 x 448 px, 1.8" AMOLED). Text mimics the built-in GFX font: size N = 6N x 8N px per character. '
        f'Spec with coordinates: docs/layers/WATCH_UI.md. OFF is drawn as an empty black panel.</p><div class="legend">{leg}</div>{body}</div></body></html>')
open('/Users/ashutoshchatterjee/Documents/BBH 2026/diagrams/watch_ui/flows.html', 'w').write(page)
print(len(page))
