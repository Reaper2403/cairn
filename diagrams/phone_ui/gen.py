"""Generate diagrams/phone_ui/flows.html: CAIRN rescuer phone UI flows (static mockup, v2)."""
import os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "flows.html")

def d(k):  # 6 dp source dot, only on data values. s sensor, r rule, c coordinator, i interpreter
    return f'<i class="d {k}"></i>'

def bars(n, col="#4FC3F7", h=4):
    return '<span class="bars">' + "".join(
        f'<b style="height:{h+i*h}px;background:{col if i<n else "#37474F"}"></b>' for i in range(4)) + '</span>'

def topbar(title, sub="", back=False, offline=False):
    cmd = '<span class="chip-s off">OFFLINE</span>' if offline else '<span class="chip-s on">CMD</span>'
    bk = '<span class="bk">‹</span>' if back else ''
    s = f'<div class="sub">{sub}</div>' if sub else ''
    return f'<div class="tb">{bk}<div class="tt"><div class="ti">{title}</div>{s}</div><div class="chips">{cmd}<span class="chip-s hs">HOTSPOT</span><span class="chip-s bt">78%</span></div></div>'

def bottom(primary, style, secondary=None):
    sec = f'<div class="b2">{secondary}</div>' if secondary else ''
    return f'<div class="ba">{sec}<div class="b1 {style}">{primary}</div></div>'

REPORT = bottom("🎙&nbsp; Hold to report", "rep")

def frame(name, body, caption, extra=""):
    return f'<div class="fw"><div class="ph">{body}{extra}</div><div class="cap"><b>{name}</b><span>{caption}</span></div></div>'

def arrow(label):
    return f'<div class="ar"><div class="al">{label}</div><svg width="100%" height="16" viewBox="0 0 100 16" preserveAspectRatio="none"><line x1="2" y1="8" x2="88" y2="8" stroke="#666" stroke-width="2"/><polygon points="88,2 98,8 88,14" fill="#666"/></svg></div>'

def flow(n, title, purpose, items):
    return f'<section><h2><span class="num">{n}</span>{title}</h2><p class="pp">{purpose}</p><div class="row">{"".join(items)}</div></section>'

P = {1: ("#FF5252", "P1"), 2: ("#FFB300", "P2"), 3: ("#66BB6A", "P3")}
TR = {1: "▲", 0: "▶", -1: "▼"}

def card(id4, pr, band, trend, reason, needs, tag=""):
    col, lab = P[pr]
    badge = '<span class="needs">NEEDS YOU</span>' if needs else '<span class="auto">AUTOPILOT</span>'
    nb = {"VERY CLOSE": 4, "NEARBY": 3, "IN RANGE": 1}[band]
    return f'''<div class="card" style="border-left:6px solid {col}">
<div class="l1"><span class="pri" style="background:{col}">{lab}</span><span class="vid">#{id4}</span>{badge}</div>
<div class="l2">{d("s")}{bars(nb)}<span class="band">{band}</span><span class="tr">{TR[trend]}</span></div>
<div class="l3">{d("c")}{reason}{tag}</div></div>'''

def split(a, b):
    return f'<div class="split"><div class="sn">{d("c")}<b>{a}</b> need you</div><div class="sa">{d("c")}<b>{b}</b> on autopilot</div></div>'

CSS = """
*{box-sizing:border-box}body{margin:0;background:#e4e5e8;font-family:-apple-system,Roboto,Helvetica,Arial,sans-serif;color:#1d1d1f;width:1900px;padding:32px 40px}
h1{margin:0 0 6px;font-size:30px}.intro{margin:0 0 16px;color:#444;font-size:15px}
.legend{display:flex;gap:28px;align-items:center;background:#fff;border-radius:12px;padding:14px 20px;margin-bottom:24px;font-size:15px;flex-wrap:wrap}
.legend .d{width:12px;height:12px;margin-right:8px}.legend span{display:flex;align-items:center}.lp{color:#000;font-weight:800;border-radius:6px;padding:2px 8px;margin-right:6px}
section{background:#f4f4f6;border-radius:16px;padding:24px 24px 16px;margin-bottom:24px}
h2{font-size:20px;margin:0 0 4px;display:flex;align-items:center;gap:10px}.num{background:#1d1d1f;color:#fff;border-radius:50%;width:30px;height:30px;display:inline-flex;align-items:center;justify-content:center;font-size:15px}
.pp{margin:0 0 20px 40px;color:#555;font-size:15px}
.row{display:flex;align-items:flex-start;justify-content:flex-start;gap:0}
.fw{display:flex;flex-direction:column;align-items:center;flex:none}
.cap{width:393px;margin-top:10px;text-align:center;font-size:14px;color:#444;display:flex;flex-direction:column;gap:2px}.cap b{font-size:15px;color:#111}
.ar{flex:1;min-width:80px;max-width:220px;display:flex;flex-direction:column;align-items:center;padding:0 10px;margin-top:400px}
.al{font-size:14px;color:#222;text-align:center;margin-bottom:6px;line-height:1.3}
.ph{width:393px;height:852px;background:#0E1114;border-radius:32px;border:4px solid #202124;overflow:hidden;position:relative;color:#E8EAED;font-size:16px;line-height:1.35}
.d{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:8px;vertical-align:middle;flex:none}
.d.s{background:#2196F3}.d.r{background:#9E9E9E}.d.c{background:#AB47BC}.d.i{background:#43A047}
.tb{height:72px;display:flex;align-items:center;padding:8px 16px;gap:8px;border-bottom:1px solid #1F262C}
.bk{font-size:32px;color:#9AA0A6;width:32px;line-height:1}.tt{flex:1;min-width:0}.ti{font-size:22px;font-weight:800;line-height:1.15}.sub{font-size:13px;color:#9AA0A6}
.chips{display:flex;gap:4px}.chip-s{font-size:10px;font-weight:800;border-radius:8px;padding:3px 6px}.on{background:#1B5E20;color:#A5D6A7}.off{background:#5D4037;color:#FFCC80}.hs{background:#0D47A1;color:#90CAF9}.bt{background:#263238;color:#B0BEC5}
.ct{padding:16px}
.ba{position:absolute;left:0;right:0;bottom:0;padding:16px;background:#0E1114}
.b1{height:72px;border-radius:16px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800}
.b2{height:56px;border-radius:16px;display:flex;align-items:center;justify-content:center;font-size:17px;font-weight:700;background:#263238;margin-bottom:8px}
.go{background:#00C853;color:#000}.warn{background:#FFB300;color:#000}.urg{background:#FF5252;color:#000}.talk{background:#00ACC1;color:#000}
.rep{background:#1C1E2B;color:#E8EAED;border:2px solid #9FA8DA}
.card{background:#1A1F24;border-radius:16px;padding:12px 16px;margin-bottom:8px}
.l1{display:flex;align-items:center;gap:8px}.pri{color:#000;font-weight:900;border-radius:8px;padding:2px 8px;font-size:18px}
.vid{font-size:26px;font-weight:800;font-family:Menlo,monospace}
.needs{margin-left:auto;background:#FF5252;color:#000;font-weight:900;font-size:13px;padding:4px 10px;border-radius:8px}
.auto{margin-left:auto;color:#90A4AE;font-size:12px;font-weight:700;border:1px solid #455A64;padding:3px 8px;border-radius:8px}
.l2{display:flex;align-items:center;gap:8px;margin:8px 0 4px}.band{font-size:20px;font-weight:800;color:#E1F5FE}.tr{font-size:20px;color:#4FC3F7}
.l3{font-size:15px;color:#E1BEE7}
.bars{display:inline-flex;align-items:flex-end;gap:3px}.bars b{width:6px;border-radius:1px;display:inline-block}
.split{display:flex;gap:8px;margin-bottom:8px}.split div{flex:1;border-radius:16px;padding:12px;text-align:center;font-size:16px}.split b{font-size:24px}
.sn{background:#3B1414;color:#FF8A80}.sa{background:#1C2730;color:#90A4AE}
.meta{font-size:13px;color:#9AA0A6;display:flex;justify-content:space-between;margin:0 4px 8px}
.sh{font-size:12px;font-weight:800;letter-spacing:1.2px;color:#9AA0A6;margin:12px 0 6px}
.box{background:#1A1F24;border-radius:16px;padding:12px 16px}
.tiles{display:flex;gap:8px}.tile{flex:1;background:#1A1F24;border-radius:16px;padding:8px 12px}.tile .k{font-size:12px;color:#9AA0A6}.tile .v{font-size:20px;font-weight:800}
.fact{display:inline-flex;align-items:center;background:#16301A;color:#C8E6C9;border-radius:8px;padding:4px 10px;margin:0 4px 6px 0;font-size:14px;font-weight:700}
.msg{border-radius:12px;padding:6px 12px;font-size:14px;margin-bottom:4px;display:flex;align-items:center}
.sug{background:#2A1236;border-radius:16px;padding:12px 16px;border-left:6px solid #AB47BC}
.qp{display:grid;grid-template-columns:1fr 1fr;gap:8px}.qp div{background:#263238;border-radius:12px;height:48px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px}
.ctr{text-align:center}
.alert{position:absolute;top:72px;left:0;right:0;bottom:0;display:flex;flex-direction:column;align-items:center;padding:56px 24px 0;text-align:center}
.ov{position:absolute;inset:0;background:#0009}
.call{position:absolute;border-radius:12px;padding:8px 12px;font-size:14px;font-weight:700;color:#fff;line-height:1.3;box-shadow:0 2px 8px #0008}
.call.c{background:#7B1FA2;border:2px solid #E1BEE7}.call.i{background:#2E7D32;border:2px solid #C8E6C9}.call.s{background:#1565C0;border:2px solid #BBDEFB}.call.r{background:#616161;border:2px solid #E0E0E0}
.hl{position:absolute;border:3px dashed;border-radius:14px}
"""

# ---------- screens ----------
def start():
    rows = [("s", "Command centre", "linked · CMD-1", "#A5D6A7"), ("s", "Hotspot", "CAIRN-R03 on", "#90CAF9"), ("s", "Bluetooth scan", "ready", "#A5D6A7"),
            ("r", "Interpreter model", "loaded", "#E8EAED"), ("r", "Phrase pack", "DE · EN · AR", "#E8EAED"), ("r", "Offline queue", "0", "#E8EAED")]
    lst = "".join(f'<div style="display:flex;align-items:center;height:48px;border-bottom:1px solid #263238">{d(k)}<span style="flex:1;color:#B0BEC5">{a}</span><b style="color:{c}">{b}</b></div>' for k, a, b, c in rows)
    return topbar("CAIRN", "Rescuer R-03 · Team Bravo") + f'''<div class="ct">
<div style="font-size:28px;font-weight:800;margin:8px 0">Ready to start shift</div><div style="color:#9AA0A6">This phone becomes a relay and hotspot for victim watches.</div>
<div class="sh">SYSTEM CHECK</div><div class="box" style="padding:0 16px">{lst}</div>
<div class="sh">IF COMMAND LINK DROPS</div><div class="box" style="color:#B0BEC5">Local rules and the 2B coordinator keep victims on autopilot. Everything syncs later.</div></div>''' + bottom("Start shift", "go")

def near(offline=False, after_report=False):
    body = topbar("Near me", "8 watches heard", offline=offline) + '<div class="ct">'
    if offline:
        body += f'<div class="box" style="background:#3E2723;border:2px solid #FFB74D;margin-bottom:8px"><div style="font-weight:800;color:#FFCC80;font-size:18px">Out of command range</div><div style="font-size:14px">{d("r")}7 updates queued · will sync<br>{d("c")}Local coordinator running (2B + rules)</div></div>'
        body += split(2, 6)
        body += card("4DD0", 1, "NEARBY", 1, "[local] No reply twice", True)
        body += card("22F0", 2, "VERY CLOSE", 0, "[local] Check-in every 5 min", False)
        body += f'<div class="meta"><span>{d("r")}[local] items re-checked by command on sync</span></div>'
    elif after_report:
        body += f'<div class="box" style="background:#1B5E20;margin-bottom:8px;font-weight:700">{d("r")}Report sent and relayed</div>'
        body += split(4, 5)
        body += card("R14", 1, "IN RANGE", 0, "2 upstairs, 1 can't walk", True, ' <span style="color:#81C784;font-size:13px">· new</span>')
        body += card("4DD0", 1, "NEARBY", 1, "Still 12 min, HR rising", True)
        body += card("7A1C", 1, "IN RANGE", 0, "Possible child", True)
    else:
        body += split(3, 5)
        body += f'<div class="meta"><span>{d("s")}scan 2 s ago</span><span>{d("r")}synced · 0 queued</span></div>'
        body += card("4DD0", 1, "NEARBY", 1, "Still 12 min, HR rising", True)
        body += card("7A1C", 1, "IN RANGE", 0, "Possible child", True)
        body += card("22F0", 2, "VERY CLOSE", 1, "Reachable now", True)
        body += card("9B03", 3, "IN RANGE", -1, "Answered OK 1 min ago", False)
    return body + '</div>' + REPORT

def finder():
    return topbar("Find #4DD0", "P1 · still 12 min", back=True) + f'''<div class="ct ctr">
<svg width="320" height="320" viewBox="0 0 320 320" style="margin-top:24px">
<circle cx="160" cy="160" r="150" fill="none" stroke="#2C3E50" stroke-width="3"/>
<circle cx="160" cy="160" r="104" fill="none" stroke="#4FC3F7" stroke-width="6"/>
<circle cx="160" cy="160" r="58" fill="none" stroke="#2C3E50" stroke-width="3"/>
<circle cx="160" cy="56" r="12" fill="#4FC3F7"/></svg>
<div style="font-size:44px;font-weight:900;margin-top:16px">{d("s")}NEARBY</div>
<div style="font-size:30px;font-weight:800;color:#4FC3F7">▲ warmer</div>
<div style="font-size:17px;color:#B0BEC5;margin-top:16px">Walk toward the stronger signal.</div></div>''' + bottom("Activate dormant watches", "warn")

def detail(updated=False):
    last = f'{d("s")}You · voice clip · 21:41' if updated else f'{d("r")}You · HELP_COMING · 21:40'
    return topbar("#4DD0", "P1 · Wi-Fi link · DE", back=True) + f'''<div class="ct" style="padding-top:8px">
<div class="box" style="background:#2A1236;border:2px solid #CE93D8;font-size:15px">{d("c")}<b>Needs a human:</b> unclear speech</div>
<div class="sh">VITALS</div>
<div class="tiles"><div class="tile"><div class="k">Heart</div><div class="v">{d("s")}118 ↑</div></div><div class="tile"><div class="k">Still</div><div class="v">{d("s")}12 min</div></div><div class="tile"><div class="k">Battery</div><div class="v">{d("s")}64%</div></div></div>
<div class="sh">FACTS</div>
<div>{"".join(f'<span class="fact">{d("i")}{x}</span>' for x in ["Trapped","Leg injury","+1 person","Distress high"])}</div>
<div class="sh">CONVERSATION</div>
<div class="msg" style="background:#1F262C">{d("c")}CAIRN asked: Are you trapped?</div>
<div class="msg" style="background:#0D3B2E">{d("s")}Victim: YES (wrist)</div>
<div class="msg" style="background:#1A237E">{last}</div>
<div class="sug" style="margin-top:6px;padding:8px 16px"><div style="font-size:12px;color:#CE93D8;font-weight:800">{d("c")}SUGGESTED NEXT</div><div style="font-size:19px;font-weight:800;margin:2px 0 8px">Is anyone with you?</div>
<div style="display:flex;gap:8px"><div class="b2" style="flex:2;background:#AB47BC;color:#000;margin:0">Ask</div><div class="b2" style="flex:1;margin:0">Skip</div></div></div>
<div class="sh">QUICK PHRASES</div>
<div class="qp"><div>Help is coming</div><div>Stay where you are</div><div>Go upstairs</div><div>Knock or shout</div></div></div>''' + bottom("Hold to talk", "talk")

def talk():
    wave = "".join(f'<rect x="{i*8}" y="{20-h}" width="5" height="{2*h}" rx="1" fill="{"#4DD0E1" if i<26 else "#455A64"}"/>' for i, h in enumerate([4,8,14,10,18,6,12,16,9,5,13,17,7,11,15,4,9,14,18,10,6,12,8,16,5,11,14,7,10,4,9,13,6,8,12,5,10,7,4,6]))
    return topbar("Talk · #4DD0", "Victim speaks DE", back=True) + f'''<div class="ct">
<div class="sh" style="margin-top:0">VICTIM CLIP · 0:03 / 0:05</div>
<div class="box"><svg width="320" height="40">{wave}</svg>
<div style="font-size:17px;margin-top:8px">{d("s")}"Keller… Wasser kommt… mein Bein"</div>
<div style="font-size:14px;color:#81C784;margin-top:4px">{d("i")}Trapped: yes · Injury: leg</div></div>
<div class="ctr" style="margin-top:48px"><div style="width:220px;height:220px;border-radius:50%;background:#123A40;border:8px solid #00ACC1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;font-weight:800;font-size:22px">🎙<br>RECORDING<br><span style="font-size:16px;color:#B2EBF2">0:04 of 8 s</span></div>
<div style="color:#B0BEC5;margin-top:16px">Release to send · slide left to cancel</div></div></div>''' + bottom("Release to send", "talk")

def rep1():
    return topbar("Report", "Say what you see") + f'''<div class="ct ctr">
<div style="margin-top:72px;width:240px;height:240px;border-radius:50%;background:#1C1E2B;border:8px solid #9FA8DA;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;font-weight:800;font-size:24px">🎙<br>LISTENING<br><span style="font-size:16px;color:#C5CAE9">0:09</span></div>
<div class="box" style="margin-top:40px;font-size:18px;text-align:left">{d("s")}"House 14 Rotweinstraße, two people upstairs, old man can't walk, water at the door"</div></div>''' + bottom("Release to finish", "rep")

def rep2():
    rows = [("Trapped", "yes"), ("Others present", "2"), ("Injury", "can't walk"), ("Conscious", "yes"), ("Distress", "medium")]
    lst = "".join(f'<div style="display:flex;align-items:center;height:56px;border-bottom:1px solid #263238">{d("i")}<span style="flex:1;color:#B0BEC5">{k}</span><b style="font-size:18px">{v}</b><span style="color:#9AA0A6;margin-left:12px">✎</span></div>' for k, v in rows)
    return topbar("Confirm report", "Tap a fact to fix it", back=True) + f'''<div class="ct">
<div style="color:#9AA0A6;font-size:15px">"House 14 Rotweinstraße, two people upstairs, old man can't walk, water at the door"</div>
<div class="sh">FACTS FOUND</div><div class="box" style="padding:0 16px">{lst}</div>
<div class="sh">CASE</div><div class="box" style="background:#2A1236">{d("c")}New case R14 · may match #7A1C</div></div>''' + bottom("Send report", "go")

def task1():
    return topbar("New task", "From command") + f'''<div class="ct">
<div style="font-size:34px;font-weight:900;margin:24px 0 16px">Go to #7A1C</div>
<div class="sug" style="font-size:18px">{d("c")}Possible child with an adult, trapped on the ground floor, water rising. You are the nearest free rescuer.</div>
<div style="margin-top:16px;font-size:17px;color:#B0BEC5">{d("s")}IN RANGE ▲ &nbsp; {d("c")}P1</div></div>''' + bottom("Accept", "go", "Can't · busy or blocked")

def task2():
    return topbar("My task", "Accepted 21:44") + f'''<div class="ct">
<div class="sug" style="margin-bottom:8px;font-size:16px">{d("c")}<b>Go to #7A1C</b> · possible child, water rising</div>
{card("7A1C", 1, "IN RANGE", 1, "Possible child", True)}
<div class="b2" style="margin-top:8px">Mark reached</div>
<div style="color:#9AA0A6;font-size:14px;margin-top:8px">{d("r")}Autopilot cases won't interrupt you during this task.</div></div>''' + bottom("Find #7A1C", "talk")

def linkstep(done, title):
    rows = ["Bluetooth connect", "Send hotspot details", "Watch joins Wi-Fi", "Linked"]
    lst = "".join(f'<div style="display:flex;align-items:center;gap:12px;height:56px;font-size:18px;color:{"#A5D6A7" if i<done else ("#fff" if i==done else "#546E7A")}">{"✓" if i<done else ("●" if i==done else "○")} {r}</div>' for i, r in enumerate(rows))
    return topbar("Linking #4DD0", "", back=True) + f'''<div class="ct"><div style="font-size:30px;font-weight:900;margin:48px 0 24px;text-align:center">{title}</div>
<div class="box">{lst}</div><div style="color:#9AA0A6;margin-top:16px;text-align:center">{d("r")}Retries after 15 s per step</div></div>''' + bottom("Cancel", "bt b2")

def linked():
    return topbar("Linking #4DD0", "", back=True) + f'''<div class="ct ctr"><div style="margin-top:120px;width:140px;height:140px;border-radius:50%;background:#00C853;color:#000;font-size:80px;display:inline-flex;align-items:center;justify-content:center">✓</div>
<div style="font-size:32px;font-weight:900;margin-top:24px">#4DD0 linked</div><div style="color:#9AA0A6;margin-top:8px">{d("s")}Wi-Fi · watch said "We heard you"</div></div>''' + bottom("Open #4DD0", "go")

def alert1():
    return topbar("Alert") + f'''<div class="alert" style="background:#4A0000">
<div style="font-size:14px;letter-spacing:2px;color:#FF8A80;font-weight:800">NEEDS YOU NOW</div>
<div style="font-size:64px;font-weight:900;font-family:Menlo">#7A1C</div>
<div style="font-size:28px;font-weight:900">Stopped responding</div>
<div style="font-size:17px;margin-top:16px;color:#FFCDD2">{d("s")}Missed 2 check-ins<br>{d("s")}Heart 132 ↑</div></div>''' + bottom("Go · find", "urg", "Tell command I can't")

def alert2():
    return topbar("Alert") + f'''<div class="alert" style="background:#0B3D1E">
<div style="font-size:14px;letter-spacing:2px;color:#A5D6A7;font-weight:800">VERY CLOSE</div>
<div style="font-size:64px;font-weight:900;font-family:Menlo">#22F0</div>
<div style="font-size:28px;font-weight:900">Call out and listen</div>
<div style="margin:24px 0">{bars(4, "#69F0AE", 8)}</div>
<div style="font-size:16px;color:#C8E6C9">{d("r")}Autopilot paused for this victim</div></div>''' + bottom("I'm taking over", "go", "Play chime on watch")

# attribution overlays (for judges)
def call(k, x, y, w, txt):
    return f'<div class="call {k}" style="left:{x}px;top:{y}px;width:{w}px">{txt}</div>'
def hl(col, x, y, w, h):
    return f'<div class="hl" style="border-color:{col};left:{x}px;top:{y}px;width:{w}px;height:{h}px"></div>'

near_ov = '<div class="ov"></div>' + hl("#E1BEE7", 12, 88, 362, 56) + call("c", 150, 40, 225, "Coordinator: who needs you vs autopilot") \
    + hl("#E1BEE7", 14, 172, 362, 116) + call("c", 30, 296, 330, "Coordinator: priority, one-line reason, needs-you") \
    + hl("#BBDEFB", 34, 360, 200, 40) + call("s", 236, 364, 140, "Radio: band + trend") \
    + call("r", 30, 690, 330, "Rules: check-in timers, offline queue, sync")
det_ov = '<div class="ov"></div>' + hl("#E1BEE7", 14, 78, 362, 48) + call("c", 30, 130, 330, "Coordinator: request_human") \
    + hl("#BBDEFB", 14, 158, 362, 64) + call("s", 240, 226, 135, "Watch sensors") \
    + hl("#C8E6C9", 14, 254, 362, 72) + call("i", 20, 330, 250, "Interpreter: facts from victim speech") \
    + hl("#E1BEE7", 14, 466, 362, 134) + call("c", 40, 606, 310, "Coordinator: next question (rescuer approves)")

html = f'''<!doctype html><html><head><meta charset="utf-8"><title>CAIRN Rescuer Phone</title><style>{CSS}</style></head><body>
<h1>CAIRN rescuer phone (street node)</h1>
<p class="intro">Frames 393 × 852 dp at 1:1 · dark theme · 8 dp grid · one primary action per screen in the bottom area · proximity shown as bands + trend only. Build spec: docs/layers/PHONE_UI.md</p>
<div class="legend"><b>Data source</b><span><i class="d s"></i>Sensor / radio</span><span><i class="d r"></i>Rule / timer</span><span><i class="d c"></i>Coordinator model</span><span><i class="d i"></i>Interpreter model</span>
<b style="margin-left:24px">Priority</b><span><span class="lp" style="background:#FF5252">P1</span>urgent</span><span><span class="lp" style="background:#FFB300">P2</span>soon</span><span><span class="lp" style="background:#66BB6A">P3</span>stable</span></div>
{flow(1, "Start and find", "Start the shift, see who needs you, walk toward one victim.", [frame("Start", start(), "Shift start and system check"), arrow("tap Start shift"), frame("Near me", near(), "Ranked victims, default home"), arrow("tap a card's band"), frame("Finder", finder(), "Warmer / colder by signal band")])}
{flow(2, "Link to a watch", "Open a victim in range: the phone links over Bluetooth, then moves the watch to its Wi-Fi hotspot.", [frame("Linking", linkstep(0, "Connecting…"), "Bluetooth first"), arrow("hotspot details sent"), frame("Linked", linked(), "Watch now on phone Wi-Fi"), arrow("tap Open"), frame("Victim detail", detail(), "Vitals · facts · conversation")])}
{flow(3, "Talk to the victim", "Hold to talk; the victim's reply plays with a transcript and extracted facts.", [frame("Talk", talk(), "Push-to-talk with the victim"), arrow("release to send"), frame("Victim detail (updated)", detail(updated=True), "Your clip added to the timeline")])}
{flow(4, "Rescuer voice report", "Say what you see; the Interpreter turns it into facts you confirm.", [frame("Report", rep1(), "Hold to speak"), arrow("release"), frame("Confirm report", rep2(), "Check and fix facts"), arrow("tap Send"), frame("Near me (updated)", near(after_report=True), "New case ranked in")])}
{flow(5, "Task from command and offline", "Command pushes a task; when the link drops, the phone keeps working.", [frame("New task", task1(), "Full-screen brief"), arrow("tap Accept"), frame("My task", task2(), "Task pinned on top"), arrow("command link lost"), frame("Near me (offline)", near(offline=True), "Queue and local coordinator")])}
{flow(6, "Alerts", "Only two alerts take over the screen: lost response and very close.", [frame("Stopped responding", alert1(), "Missed check-ins, no movement"), arrow("tap Go → Finder"), frame("Very close", alert2(), "Band very close for 5 s")])}
{flow(7, "What the models contribute (judge view)", "Same screens with callouts: purple = Coordinator, green = Interpreter, blue = radio, grey = rules.", [frame("Near me · attribution", near(), "Coordinator ranks and explains", near_ov), arrow("open victim"), frame("Victim detail · attribution", detail(), "Interpreter facts, Coordinator suggestion", det_ov)])}
</body></html>'''
open(OUT, "w").write(html)
print(OUT)
