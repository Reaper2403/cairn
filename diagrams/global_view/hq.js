/* CAIRN Global View - HQ layer (GLOBAL.md §4, §5, §7). Simulated unless the HQ API answers
   GET <CAIRN_HQ_URL> with schema cairn.hqstate.v1 (polled every 10 s); then real zones/proposals/audit replace the mock. */
(function () {
  'use strict';
  const SIM = window.CAIRN_SIM; if (!SIM) return;
  const $ = (id) => document.getElementById(id);
  const P1 = '#ff5c5c', P2 = '#f1c21b', GREY = '#8d8d8d', FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif';
  const HQ_URL = window.CAIRN_HQ_URL || 'http://localhost:8010/api/hq_state';
  const API = HQ_URL.replace(/\/api\/hq_state$/, '');
  const HQ = { status: 'pending', data: null, busy: '' };
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const setH = (el, html) => { if (el && el.__h !== html) { el.innerHTML = html; el.__h = html; } };
  const hm = (ts) => ts ? new Date(ts * 1000).toTimeString().slice(0, 5) : '';

  // ---------- simulated sources + zones (GLOBAL §4 shapes) ----------
  const SIM_SOURCES = [
    { id: 's1', publisher: 'DWD', title: 'Weather warning bulletin', time: '09:40', kind: 'pdf' },
    { id: 's2', publisher: 'Copernicus EMS', title: 'Flood extent map', time: '08:15', kind: 'image' },
    { id: 's3', publisher: 'Kreis Ahrweiler', title: 'Road closures', time: '09:20', kind: 'html' },
  ];
  const SIM_ZONES = [
    { id: 'z1', hazard: 'water', level: 'high', outlook: 'next_hour', confidence: 0.72, sources: ['s1', 's2'], status: 'approved',
      rationale: 'Gauge Altenahr still rising (DWD 09:40); EMS extent shows the floodplain upstream of Dernau already wet.',
      polygon: [[50.5255, 7.0205], [50.5315, 7.0275], [50.5385, 7.0405], [50.5400, 7.0520], [50.5340, 7.0535], [50.5290, 7.0400], [50.5225, 7.0270]] },
    { id: 'z2', hazard: 'access', level: 'medium', outlook: 'now', confidence: 0.8, sources: ['s3'], status: 'approved',
      rationale: 'B267 cut between Mayschoß and Rech (road closures 09:20); teams must come in from the north.',
      polygon: [[50.5180, 7.0150], [50.5235, 7.0195], [50.5250, 7.0260], [50.5200, 7.0270], [50.5165, 7.0210]] },
    { id: 'z3', hazard: 'structural', level: 'high', outlook: 'now', confidence: 0.55, sources: ['s2'], status: 'approved',
      rationale: 'Ground floor of the care home flooded (EMS image); upper floors still occupied, wall damage reported by cc-5.',
      polygon: [[50.5462, 7.2440], [50.5466, 7.2495], [50.5432, 7.2502], [50.5428, 7.2448]] },
  ];
  const OUTLOOK = { now: 'now', next_hour: 'next hour', next_6h: 'next 6 h' };
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const live = () => HQ.status === 'ok';
  const zones = () => live() ? (HQ.data.risk_zones || []) : SIM_ZONES;
  const sources = () => live() ? (HQ.data.sources || []).map((s) => ({ id: s.id, publisher: s.publisher, title: s.title, kind: s.kind, url: s.url,
    time: hm(s.fetched_ts), simulated: s.simulated })) : SIM_SOURCES;
  const srcText = (ids) => (ids || []).map((id) => { const s = sources().find((x) => x.id === id); return s ? s.id + ' ' + s.publisher + ' · ' + s.title + ' ' + s.time + ' (' + s.kind.toUpperCase() + ')' : id; }).join('; ');

  function inPoly(lat, lng, poly) {
    let ins = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [yi, xi] = poly[i], [yj, xj] = poly[j];
      if ((yi > lat) !== (yj > lat) && lng < (xj - xi) * (lat - yi) / (yj - yi) + xi) ins = !ins;
    }
    return ins;
  }

  // ---------- map drawing (called by sim.js under the case markers) ----------
  let hatch = null, hatchFaint = null, screenPolys = [];
  function mkHatch(c, a) { const pc = document.createElement('canvas'); pc.width = pc.height = 8; const x = pc.getContext('2d');
    x.strokeStyle = 'rgba(198,198,198,' + a + ')'; x.lineWidth = 1; x.beginPath(); x.moveTo(0, 8); x.lineTo(8, 0); x.stroke(); return c.createPattern(pc, 'repeat'); }
  function drawZones(c, project) {
    if (!hatch) { hatch = mkHatch(c, 0.35); hatchFaint = mkHatch(c, 0.16); }
    screenPolys = [];
    zones().forEach((z) => {
      const prop = z.status === 'proposed';
      const pts = z.polygon.map(([la, ln]) => project(la, ln)); screenPolys.push({ z, pts });
      c.beginPath(); pts.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath();
      let pat = prop ? hatchFaint : hatch;
      if (z.hazard === 'water' && pat.setTransform) { pat.setTransform(new DOMMatrix().translateSelf((performance.now() / 90) % 8, 0)); }
      c.fillStyle = pat; c.fill();
      c.strokeStyle = z.level === 'high' ? (z.outlook === 'now' ? P1 : P2) : GREY; c.lineWidth = z.level === 'high' ? 1.5 : 1;
      if (prop) c.setLineDash([5, 4]); c.stroke(); c.setLineDash([]);
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
      c.font = '13px ' + FONT; c.fillStyle = '#c6c6c6';
      const label = cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + (live() ? (prop ? ' · proposed' : ' · live HQ') : '');
      if (!live() && z.hazard === 'structural') c.fillText(label, Math.min(...xs) - c.measureText(label).width - 8, Math.max(...ys) + 14);
      else if (!live() && z.hazard === 'access') c.fillText(label, Math.min(...xs) + 4, Math.max(...ys) + 20);
      else { const w = c.measureText(label).width, cw = c.canvas.width / (window.devicePixelRatio || 1); let lx = Math.max(...xs) + 8, ly = Math.max(...ys) - 6;
        if (lx + w > cw - 8) { lx = Math.min(...xs) - w - 8; ly = Math.min(...ys) + 14; } if (lx < 8) { lx = 8; ly = Math.min(...ys) - 8; } c.fillText(label, lx, ly); }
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
    if (!h) { tip.style.display = 'none'; return; }
    const z = h.z;
    tip.innerHTML = '<b>' + cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + ' · ' + z.level + (z.status === 'proposed' ? ' · proposed, not approved' : '') + '</b><br>' + esc(z.rationale) +
      '<br><span style="color:#8d8d8d">Sources: ' + esc(srcText(z.sources)) + ' · conf. ' + (z.confidence || 0).toFixed(2) + (live() ? ' · Gemini proposal' : ' · simulated') + '</span>';
    tip.style.display = 'block'; tip.style.left = Math.min(x + 14, r.width - 320) + 'px'; tip.style.top = (y + 14) + 'px';
  }
  wrap.addEventListener('mousemove', showTip, true); wrap.addEventListener('click', showTip, true);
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
  const RES = (r) => String(r || '').replace(/_/g, ' ');
  function actText(p) {
    const a = p.args || {};
    if (p.type === 'reprioritise') return 'Raise ' + (a.case_ids || []).length + ' case' + ((a.case_ids || []).length === 1 ? '' : 's') + ' at ' + a.post + ' to P' + a.to_priority;
    if (p.type === 'preposition') return 'Move ' + RES(a.resource) + ' ' + a.from_post + ' → ' + a.to_post;
    if (p.type === 'blind_spot') return 'Blind spot: ' + (a.post || 'area') + ' · ' + (a.suggestion || '');
    if (p.type === 'risk_zone') return cap(a.hazard || '') + ' zone · ' + (OUTLOOK[a.outlook] || a.outlook) + ' · ' + a.level;
    return p.type;
  }
  function liveProposals() {
    const d = HQ.data, items = (d.proposals || []).slice(0, 5).map((p) => {
      const a = p.args || {};
      const why = (p.type === 'preposition' ? a.reason + ' · ' + a.expected_effect : p.type === 'risk_zone' ? a.rationale + ' [' + (a.sources || []).join(', ') + ']' : (a.reason || p.rationale || ''));
      return { id: p.id, status: p.status, type: p.type, act: actText(p), why, conf: p.confidence };
    });
    return { summary: d.summary || '', items };
  }
  function hqBar() {
    const d = HQ.data, m = d.model || {};
    const st = m.running ? 'assessing…' : m.available === false ? 'HQ model unavailable' : m.last_assessed_ts ? 'last assessed ' + hm(m.last_assessed_ts) : 'not assessed yet';
    return '<div class="hqbar"><button class="btn pri" data-hq="reassess" type="button"' + (d.uplink ? '' : ' disabled') + '>Re-assess</button>' +
      '<button class="btn" data-hq="upload" type="button">Add source…</button><button class="btn" data-hq="demomap" type="button">Add exercise flood map</button>' +
      '<button class="btn" data-hq="tavily" type="button">Pull official updates</button></div>' +
      '<p class="hqmeta">' + esc(m.name || 'gemini') + ' · ' + esc(st) + (HQ.busy ? ' · ' + esc(HQ.busy) : '') + (d.uplink ? '' : ' · uplink off') + '</p>';
  }
  function panel(S) {
    const lv = live(), r = lv ? liveProposals() : simProposals(S);
    setH($('hqmode'), lv ? '<span class="ltag">live HQ</span>' : 'simulated');
    let bar = $('hqbarwrap'); if (!bar) { bar = document.createElement('div'); bar.id = 'hqbarwrap'; $('situation').before(bar); }
    setH(bar, lv ? hqBar() : '');
    $('situation').textContent = r.summary || (lv ? 'No assessment yet. Press Re-assess (needs the uplink).' : '');
    const src = sources();
    setH($('sources'), 'Sources: ' + (src.length ? src.slice(0, 6).map((s) => (s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' : '') + esc(s.id + ' ' + s.publisher) + (s.url ? '</a>' : '') +
      ' ' + esc(s.time) + ' (' + esc((s.kind || '').toUpperCase()) + (s.simulated ? ', simulated' : '') + ')').join(' · ') : 'none yet'));
    setH($('plan'), r.items.length ? r.items.map((it) => '<li' + (it.status === 'approved' ? ' class="done"' : '') + '><span class="act">' + esc(it.act) + '</span><span class="btns">' +
      (it.status === 'approved' ? '<span class="conf">approved · relay to post</span>' :
        '<button class="btn pri" type="button" data-act="approve" data-id="' + esc(it.id || '') + '">Approve</button><button class="btn" type="button" data-act="dismiss" data-id="' + esc(it.id || '') + '">Dismiss</button>') +
      '</span><span class="why" title="' + esc(it.why) + '">' + esc(it.type) + ' · ' + esc(it.why) + ' · conf. ' + (it.conf || 0).toFixed(2) + '</span></li>').join('')
      : '<li><span class="why">No open proposals.</span></li>');
    health(S);
  }

  // ---------- actions ----------
  async function post(path, body, headers) {
    const r = await fetch(API + path, { method: 'POST', headers: headers || { 'Content-Type': 'application/json' }, body: body instanceof Blob ? body : JSON.stringify(body || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || ('HTTP ' + r.status));
    return j;
  }
  const fileIn = document.createElement('input'); fileIn.type = 'file'; fileIn.accept = 'image/png,image/jpeg,image/webp,application/pdf'; fileIn.style.display = 'none'; document.body.appendChild(fileIn);
  fileIn.onchange = async () => {
    const f = fileIn.files[0]; if (!f) return;
    const georef = f.type.startsWith('image/') ? prompt('Geo-reference of the image (edges in lat/lng), e.g. "top 50.575, bottom 50.495, left 6.95, right 7.30":', '') || '' : '';
    await act(() => post('/api/source', f, { 'Content-Type': f.type, 'X-Title': f.name, 'X-Publisher': 'Operator upload', 'X-Georef': georef }), 'uploaded ' + f.name);
    fileIn.value = '';
  };
  async function act(fn, ok) {
    try { HQ.busy = 'working…'; rerender(); const j = await fn(); HQ.busy = j && j.error ? j.error : ok; } catch (e) { HQ.busy = 'error: ' + e.message; }
    await poll(); rerender(); setTimeout(() => { HQ.busy = ''; rerender(); }, 8000);
  }
  function rerender() { panel(SIM.getSim()); }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.dataset.act && b.dataset.id && live()) act(() => post('/api/proposal/' + b.dataset.id, { action: b.dataset.act }), b.dataset.act === 'approve' ? 'approved' : 'dismissed');
    else if (b.dataset.hq === 'reassess') act(() => post('/api/reassess'), 'assessing with Gemini (30–90 s)…');
    else if (b.dataset.hq === 'upload') fileIn.click();
    else if (b.dataset.hq === 'demomap') act(() => post('/api/source/demo_flood_map'), 'exercise flood map added (simulated)');
    else if (b.dataset.hq === 'tavily') act(() => post('/api/source/tavily'), 'official updates pulled');
    else if (b.dataset.hq === 'review') openReview();
    else if (b.dataset.hq === 'closereview') $('review').classList.remove('on');
    else if (b.dataset.hq === 'export') act(() => post('/api/export_topups'), 'top-up rows exported').then(openReview);
    else if (b.dataset.hq === 'auditrun') act(() => post('/api/audit_run?n=6'), 'audit started (Gemini re-decides a sample)');
    else if (b.dataset.verdict) act(() => post('/api/audit/' + b.dataset.id, { verdict: b.dataset.verdict }), 'review saved').then(openReview);
  });

  // ---------- Edge model health (GLOBAL §5) + review queue ----------
  const SIM_AUDIT = [[94, 1, 0], [91, 2, 1], [86, 4, 2], [92, 3, 1], [89, 2, 1]];
  function health(S) {
    const lv = live() && HQ.data.audit;
    const rows = SIM.POSTS.map((p, i) => {
      const a = lv ? (HQ.data.audit.posts || []).find((x) => x.post === p.id) : null;
      const s = SIM_AUDIT[i], t = Math.floor(S.t / 40);
      return lv ? { id: p.id, ag: a ? a.agreement_pct : null, fl: a ? a.flagged : 0, co: a ? a.confirmed : 0, mv: a && a.model_version ? a.model_version.replace('.Q4_K_M.gguf', '').replace('cairn-coordinator-', '') : '—', live: true, n: a ? a.audited : 0 }
        : { id: p.id, ag: s[0] - (t + i) % 3, fl: s[1] + (t % 2), co: s[2], mv: i === 3 ? 'coord-4b-v2' : 'coord-4b-v1', live: false };
    });
    const topup = lv ? HQ.data.audit.next_topup_rows : rows.reduce((a, r) => a + r.co, 0);
    setH($('healthmode'), lv ? 'Gemini re-check of post decisions · last 2 h <span class="ltag">live</span>' : 'HQ review of post decisions · last 2 h · simulated');
    setH($('health'), '<table><tr><th>Post</th><th>Agreement</th><th>Flagged</th><th>Confirmed</th><th>Model</th></tr>' +
      rows.map((r) => '<tr' + (r.live ? ' class="live"' : '') + '><td>' + r.id + '</td><td>' + (r.ag == null ? '<span class="muted">no audit</span>' : '<i class="bar" style="width:' + Math.max(2, Math.round((r.ag - 50))) + 'px"></i>' + r.ag + '%') +
        '</td><td>' + r.fl + '</td><td>' + r.co + '</td><td>' + esc(r.mv) + '</td></tr>').join('') +
      '</table><p class="topup">' + topup + ' confirmed mistake' + (topup === 1 ? '' : 's') + ' → next Distil top-up' +
      (lv ? ' · <button class="btn" data-hq="review" type="button">Review ' + (HQ.data.audit.pending_review || 0) + '</button> <button class="btn" data-hq="auditrun" type="button">Audit now</button>' : '') + '</p>');
  }
  const rv = document.createElement('div'); rv.id = 'review'; rv.className = 'review'; document.body.appendChild(rv);
  const callsTxt = (cs) => (cs || []).map((c) => c.name + '(' + Object.entries(c.arguments || {}).map(([k, v]) => k + '=' + JSON.stringify(v)).join(', ') + ')').join('\n') || 'NO_ACTION';
  async function openReview() {
    let items = [];
    try { items = (await (await fetch(API + '/api/audit?status=pending', { cache: 'no-store' })).json()).items || []; } catch (e) { /* offline */ }
    rv.innerHTML = '<h3>Audit-and-teach · review queue <span class="muted">edge 4B decision vs Gemini re-decision on the same §7.1 input</span>' +
      '<button class="btn pri" data-hq="export" type="button">Export confirmed → Distil top-up</button><button class="btn" data-hq="closereview" type="button">Close</button></h3>' +
      (items.length ? items.map((it) => '<div class="ritem"><div class="hd"><b>' + esc(it.post) + ' · case ' + esc(it.case_id) + '</b> · ' + hm(it.decision_ts) + ' · ' + esc(it.model_version || '') +
        ' · event ' + esc((it.event || {}).type) + ' · case P' + esc(it.case_priority) + (it.simulated ? ' <span class="simtag">SIM</span>' : ' <span class="ltag">real</span>') + '</div>' +
        '<div><span class="muted">Edge model (post)</span><pre>' + esc(callsTxt(it.edge_calls)) + '</pre></div><div><span class="muted">Gemini (HQ)</span><pre>' + esc(callsTxt(it.neon_calls)) + '</pre></div>' +
        '<div class="fl">' + esc((it.flags || []).join(' · ')) + '</div><div class="act"><button class="btn" type="button" data-verdict="edge" data-id="' + it.id + '">Edge right</button>' +
        '<button class="btn pri" type="button" data-verdict="neon" data-id="' + it.id + '">Gemini right → top-up</button><button class="btn" type="button" data-verdict="both" data-id="' + it.id + '">Both acceptable</button></div></div>').join('')
        : '<p class="muted">No disagreements waiting for review.</p>');
    rv.classList.add('on');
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
  // ---------- Gemini proposals on the map: moves as marching arrows, re-prioritised cases ringed ----------
  function postXY(id, project) { const p = SIM.POSTS.find((x) => x.id === id); return p ? project(p.lat, p.lng) : null; }
  function drawProposals(c, project, now, valley) {
    if (!live()) return;
    (HQ.data.proposals || []).forEach((p) => {
      const a = p.args || {}, appr = p.status === 'approved';
      if (p.type === 'preposition') {
        const A = postXY(a.from_post, project), B = postXY(a.to_post, project); if (!A || !B) return;
        const mx = (A[0] + B[0]) / 2, my = (A[1] + B[1]) / 2 - Math.max(30, Math.hypot(B[0] - A[0], B[1] - A[1]) * 0.25);
        c.strokeStyle = '#78a9ff'; c.lineWidth = appr ? 2 : 1.5; c.setLineDash(appr ? [] : [6, 5]); c.lineDashOffset = -now / 40;
        c.beginPath(); c.moveTo(A[0], A[1]); c.quadraticCurveTo(mx, my, B[0], B[1]); c.stroke(); c.setLineDash([]);
        const t = (now / 2600) % 1, x = (1 - t) * (1 - t) * A[0] + 2 * (1 - t) * t * mx + t * t * B[0], y = (1 - t) * (1 - t) * A[1] + 2 * (1 - t) * t * my + t * t * B[1];
        c.fillStyle = '#78a9ff'; c.fillRect(x - 4, y - 4, 8, 8);
        c.font = '12px ' + FONT; c.fillStyle = '#c6c6c6'; c.fillText(RES(a.resource) + (appr ? ' · approved' : ' · proposed'), mx + 6, my);
      } else if (p.type === 'reprioritise' && valley) {
        const ids = new Set(a.case_ids || []);
        valley.cases.forEach((cs) => { if (cs.post !== a.post || !ids.has(cs.id)) return; const [x, y] = project(cs.lat, cs.lng);
          c.strokeStyle = appr ? P1 : '#78a9ff'; c.lineWidth = 1.5; c.setLineDash([3, 3]); c.lineDashOffset = -now / 60;
          c.beginPath(); c.arc(x, y, 9, 0, 6.283); c.stroke(); c.setLineDash([]); });
      } else if (p.type === 'blind_spot' && a.post) {
        const A = postXY(a.post, project); if (!A) return; const r = 26 + 4 * Math.sin(now / 700);
        c.strokeStyle = '#8d8d8d'; c.lineWidth = 1; c.setLineDash([2, 4]); c.beginPath(); c.arc(A[0], A[1], r, 0, 6.283); c.stroke(); c.setLineDash([]);
        c.font = '12px ' + FONT; c.fillStyle = '#8d8d8d'; c.fillText('blind spot?', A[0] + r + 4, A[1] - r + 8);
      }
    });
    // ticker: a new Gemini assessment
    const ts = (HQ.data.model || {}).last_assessed_ts;
    if (ts && ts !== HQ.lastTs) { if (HQ.lastTs && window.CAIRN_TICK) CAIRN_TICK('Gemini · new assessment, ' + (HQ.data.proposals || []).filter((p) => p.status === 'pending').length + ' proposals', 'ai'); HQ.lastTs = ts; }
  }
  window.CAIRN_HQ = { drawZones, panel, drawProposals };
  panel(SIM.getSim());
})();
