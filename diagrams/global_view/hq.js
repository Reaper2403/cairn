/* CAIRN Global View - HQ layer (GLOBAL.md §4, §5, §7). Simulated unless the HQ API answers
   GET <CAIRN_HQ_URL> with schema cairn.hqstate.v1 (polled every 10 s); then real zones/proposals/audit overlay the mock. */
(function () {
  'use strict';
  const SIM = window.CAIRN_SIM; if (!SIM) return;
  const $ = (id) => document.getElementById(id);
  const P1 = '#ff5c5c', P2 = '#f1c21b', GREY = '#8d8d8d', FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif';
  const HQ_URL = window.CAIRN_HQ_URL || 'http://localhost:8010/api/hq_state';
  const HQ = { status: 'pending', data: null };

  // ---------- simulated sources + zones (GLOBAL §4 shapes) ----------
  const SIM_SOURCES = [
    { id: 's1', publisher: 'DWD', title: 'Weather warning bulletin', time: '09:40', kind: 'pdf' },
    { id: 's2', publisher: 'Copernicus EMS', title: 'Flood extent map', time: '08:15', kind: 'image' },
    { id: 's3', publisher: 'Kreis Ahrweiler', title: 'Road closures', time: '09:20', kind: 'html' },
  ];
  const SIM_ZONES = [
    { id: 'z1', hazard: 'water', level: 'high', outlook: 'next_hour', confidence: 0.72, sources: ['s1', 's2'],
      rationale: 'Gauge Altenahr still rising (DWD 09:40); EMS extent shows the floodplain upstream of Dernau already wet.',
      polygon: [[50.5255, 7.0205], [50.5315, 7.0275], [50.5385, 7.0405], [50.5400, 7.0520], [50.5340, 7.0535], [50.5290, 7.0400], [50.5225, 7.0270]] },
    { id: 'z2', hazard: 'access', level: 'medium', outlook: 'now', confidence: 0.8, sources: ['s3'],
      rationale: 'B267 cut between Mayschoß and Rech (road closures 09:20); teams must come in from the north.',
      polygon: [[50.5180, 7.0150], [50.5235, 7.0195], [50.5250, 7.0260], [50.5200, 7.0270], [50.5165, 7.0210]] },
    { id: 'z3', hazard: 'structural', level: 'high', outlook: 'now', confidence: 0.55, sources: ['s2'],
      rationale: 'Ground floor of the care home flooded (EMS image); upper floors still occupied, wall damage reported by cc-5.',
      polygon: [[50.5462, 7.2440], [50.5466, 7.2495], [50.5432, 7.2502], [50.5428, 7.2448]] },
  ];
  const OUTLOOK = { now: 'now', next_hour: 'next hour', next_6h: 'next 6 h' };
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const zones = () => (HQ.status === 'ok' && HQ.data.risk_zones && HQ.data.risk_zones.length) ? HQ.data.risk_zones : SIM_ZONES;
  const sources = () => (HQ.status === 'ok' && HQ.data.sources) ? HQ.data.sources.map((s) => ({ id: s.id, publisher: s.publisher, title: s.title, kind: s.kind,
    time: s.fetched_ts ? new Date(s.fetched_ts * 1000).toTimeString().slice(0, 5) : '' })) : SIM_SOURCES;
  const srcText = (ids) => (ids || []).map((id) => { const s = sources().find((x) => x.id === id); return s ? s.publisher + ' ' + s.title.toLowerCase() + ' ' + s.time + ' (' + s.kind.toUpperCase() + ')' : id; }).join('; ');

  function inPoly(lat, lng, poly) {
    let ins = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [yi, xi] = poly[i], [yj, xj] = poly[j];
      if ((yi > lat) !== (yj > lat) && lng < (xj - xi) * (lat - yi) / (yj - yi) + xi) ins = !ins;
    }
    return ins;
  }

  // ---------- map drawing (called by sim.js under the case markers) ----------
  let hatch = null, screenPolys = [];
  function drawZones(c, project) {
    if (!hatch) { const pc = document.createElement('canvas'); pc.width = pc.height = 8; const x = pc.getContext('2d');
      x.strokeStyle = 'rgba(198,198,198,0.35)'; x.lineWidth = 1; x.beginPath(); x.moveTo(0, 8); x.lineTo(8, 0); x.stroke(); hatch = c.createPattern(pc, 'repeat'); }
    screenPolys = [];
    zones().forEach((z) => {
      const pts = z.polygon.map(([la, ln]) => project(la, ln)); screenPolys.push({ z, pts });
      c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath();
      c.fillStyle = hatch; c.fill();
      c.strokeStyle = z.level === 'high' ? (z.outlook === 'now' ? P1 : P2) : GREY; c.lineWidth = z.level === 'high' ? 1.5 : 1; c.stroke();
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
      const lx = Math.max(...xs) + 6, ly = Math.min(...ys) + 2;
      c.font = '13px ' + FONT; c.fillStyle = '#c6c6c6';
      const label = cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + (HQ.status === 'ok' ? ' · live' : '');
      if (z.hazard === 'structural') c.fillText(label, Math.min(...xs) - c.measureText(label).width - 8, Math.max(...ys) + 14);
      else if (z.hazard === 'access') c.fillText(label, Math.min(...xs) + 4, Math.max(...ys) + 20);
      else c.fillText(label, Math.max(...xs) + 8, Math.max(...ys) - 6);
    });
  }
  // hover / click tooltip
  const wrap = document.querySelector('.mapwrap'), tip = document.createElement('div'); tip.className = 'ztip'; wrap.appendChild(tip);
  function hit(px, py) {
    return screenPolys.find(({ pts }) => { let ins = false;
      for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) { const [xi, yi] = pts[i], [xj, yj] = pts[j];
        if ((yi > py) !== (yj > py) && px < (xj - xi) * (py - yi) / (yj - yi) + xi) ins = !ins; }
      return ins; });
  }
  function showTip(e) {
    const r = wrap.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, h = hit(x, y);
    if (!h) { tip.style.display = 'none'; wrap.style.cursor = ''; return; }
    const z = h.z; wrap.style.cursor = 'pointer';
    tip.innerHTML = '<b>' + cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + ' · ' + z.level + '</b><br>' + z.rationale +
      '<br><span style="color:#8d8d8d">Sources: ' + srcText(z.sources) + ' · conf. ' + (z.confidence || 0).toFixed(2) + (HQ.status === 'ok' ? '' : ' · simulated') + '</span>';
    tip.style.display = 'block'; tip.style.left = Math.min(x + 14, r.width - 320) + 'px'; tip.style.top = (y + 14) + 'px';
  }
  wrap.addEventListener('mousemove', showTip); wrap.addEventListener('click', showTip);
  wrap.addEventListener('mouseleave', () => { tip.style.display = 'none'; });

  // ---------- Situation · Gemini ----------
  function simProposals(S) {
    const per = S.per.map((x, i) => Object.assign({ i, p: SIM.POSTS[i] }, x));
    const nm = (x) => x.p.id + ' ' + x.p.name.replace('Bad Neuenahr-Ahrweiler', 'Bad Neuenahr');
    const water = SIM_ZONES[0];
    const inZone = S.open.filter((v) => !v.live && v.post === 2 && v.pr === 2 && inPoly(v.lat, v.lng, water.polygon)).length;
    const need = per.slice().sort((a, b) => (b.p1 - b.free * 3) - (a.p1 - a.free * 3))[0];
    const give = per.filter((x) => x.i !== need.i && x.on).sort((a, b) => (b.free - b.p1 * 0.3) - (a.free - a.p1 * 0.3))[0] || per[4];
    const stale = per.filter((x) => !x.live && x.ago !== null && x.ago > 30).sort((a, b) => b.ago - a.ago)[0];
    const liveP = per[SIM.LIVE_IDX];
    const out = [
      { type: 'reprioritise', act: 'Raise ' + Math.max(1, inZone) + ' case' + (inZone === 1 ? '' : 's') + ' in the Dernau water zone to P1',
        why: 'cc-3: ' + Math.max(1, inZone) + ' P2 inside "Water · next hour"; DWD 09:40 gauge rising', conf: 0.71 },
      { type: 'preposition', act: 'Move a boat from ' + nm(give) + ' to ' + nm(need),
        why: need.p.id + ': ' + need.p1 + ' P1 open, ' + need.free + ' free teams' + (need.live ? ' (live feed)' : '') + '; ' + give.p.id + ': ' + give.p1 + ' P1', conf: 0.64 },
      stale ? { type: 'blind_spot', act: 'Blind spot: ' + nm(stale) + ' — data stale',
        why: 'Last sync ' + stale.ago + ' min ago (> 30 min); send satellite terminal or runner', conf: 0.8 }
        : { type: 'blind_spot', act: 'Blind spot: reports north of Rech without beacons', why: '3 reports, no watch beacons in area; send a team to check', conf: 0.5 },
    ];
    const p1 = S.per.reduce((a, x) => a + x.p1, 0);
    const summary = SIM.fmtClock(S.t) + ' · ' + S.seen.length + ' located, ' + p1 + ' P1 open. Rising water upstream of Dernau in the next hour; B267 cut at Mayschoß.' +
      (liveP.on ? ' cc-5 care home: ' + liveP.p1 + ' P1 (live).' : '') + (stale ? ' ' + stale.p.id + ' stale ' + stale.ago + ' min.' : '');
    return { summary, items: out };
  }
  function liveProposals() {
    const d = HQ.data, items = (d.proposals || []).filter((p) => p.status !== 'dismissed').slice(0, 3).map((p) => {
      const a = p.args || {};
      const act = p.type === 'reprioritise' ? 'Raise ' + (a.case_ids || []).length + ' cases at ' + a.post + ' to P' + a.to_priority
        : p.type === 'preposition' ? 'Move ' + String(a.resource || '').replace('_', ' ') + ' from ' + a.from_post + ' to ' + a.to_post
        : p.type === 'blind_spot' ? 'Blind spot: ' + (a.post || 'area')
        : p.type === 'risk_zone' ? 'Approve risk zone: ' + a.hazard + ' · ' + (OUTLOOK[a.outlook] || a.outlook) : p.type;
      return { type: p.type, act, why: p.rationale || a.reason || '', conf: p.confidence || 0 };
    });
    return { summary: d.summary || '', items };
  }
  function panel(S) {
    const live = HQ.status === 'ok', r = live ? liveProposals() : simProposals(S);
    $('hqmode').innerHTML = live ? '<span class="ltag">live HQ</span>' : 'simulated';
    $('situation').textContent = r.summary;
    $('sources').textContent = 'Sources: ' + sources().map((s) => s.publisher + ' ' + s.time + ' (' + s.kind.toUpperCase() + ')').join(' · ');
    $('plan').innerHTML = r.items.map((it) => '<li><span class="act">' + it.act + '</span><span class="btns"><button class="btn pri" type="button">Approve</button><button class="btn" type="button">Dismiss</button></span>' +
      '<span class="why">' + it.type + ' · ' + it.why + ' · conf. ' + it.conf.toFixed(2) + '</span></li>').join('');
    health(S);
  }

  // ---------- Edge model health (GLOBAL §5) ----------
  const SIM_AUDIT = [[94, 1, 0], [91, 2, 1], [86, 4, 2], [92, 3, 1], [89, 2, 1]];
  function health(S) {
    const live = HQ.status === 'ok' && HQ.data.audit;
    const rows = SIM.POSTS.map((p, i) => {
      const a = live ? (HQ.data.audit.posts || []).find((x) => x.post === p.id) : null;
      const s = SIM_AUDIT[i], t = Math.floor(S.t / 40);
      return a ? { id: p.id, ag: a.agreement_pct, fl: a.flagged, co: a.confirmed, mv: a.model_version, live: true }
        : { id: p.id, ag: s[0] - (t + i) % 3, fl: s[1] + (t % 2), co: s[2], mv: i === 3 ? 'coord-4b-v2' : 'coord-4b-v1', live: false };
    });
    const topup = live ? HQ.data.audit.next_topup_rows : rows.reduce((a, r) => a + r.co, 0);
    $('healthmode').innerHTML = live ? 'HQ review · last 2 h <span class="ltag">live</span>' : 'HQ review of post decisions · last 2 h · simulated';
    $('health').innerHTML = '<table><tr><th>Post</th><th>Agreement</th><th>Flagged</th><th>Confirmed</th><th>Model</th></tr>' +
      rows.map((r) => '<tr' + (r.live ? ' class="live"' : '') + '><td>' + r.id + '</td><td><i class="bar" style="width:' + Math.round((r.ag - 70) * 2) + 'px"></i>' + r.ag + '%</td><td>' + r.fl + '</td><td>' + r.co + '</td><td>' + r.mv + '</td></tr>').join('') +
      '</table><p class="topup">' + topup + ' confirmed mistakes → next Distil top-up</p>';
  }

  // ---------- HQ API poll ----------
  async function poll() {
    try {
      const r = await fetch(HQ_URL, { cache: 'no-store' }); if (!r.ok) throw 0;
      const j = await r.json(); if (j.schema !== 'cairn.hqstate.v1') throw 0;
      HQ.data = j; HQ.status = 'ok';
    } catch (e) { HQ.status = 'offline'; HQ.data = null; }
  }
  poll(); setInterval(poll, 10000);
  window.CAIRN_HQ = { drawZones, panel };
  panel(SIM.getSim());
})();
