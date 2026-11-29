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
    time: s.archive ? 'archive ' + s.year : 'fetched ' + hm(s.fetched_ts), simulated: s.simulated, byAi: s.by_ai })) : SIM_SOURCES;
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
      if (HQ.hl && HQ.hl.id === z.id && performance.now() - HQ.hl.t < 12000) { c.strokeStyle = '#ffffff'; c.lineWidth = 3 + 2 * Math.sin(performance.now() / 200); c.stroke(); }
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
      c.font = '13px ' + FONT; c.fillStyle = '#c6c6c6';
      const label = cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + (prop ? ' · proposed' : '');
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
  const PRW = { 1: 'Life-threatening', 2: 'Urgent', 3: 'Stable' };
  function nearest(x, y) {
    const S = SIM.last && SIM.last(); if (!S) return null;
    for (const m of SIM.LIVE_MARK || []) if (Math.hypot(m.x - x, m.y - y) < 12) return { live: m.id };
    for (const p of SIM.POSTS) if (p.screen && Math.hypot(p.screen[0] - x, p.screen[1] - y) < 14) return { post: p, st: S.per[SIM.POSTS.indexOf(p)] };
    for (const p of SIM.POSTS) if (p.bubble && !SIM.expanded() && Math.hypot(p.bubble.x - x, p.bubble.y - y) < p.bubble.r + 2) return { post: p, st: S.per[SIM.POSTS.indexOf(p)], bubble: p.bubble };
    const hq = SIM.project(SIM.HQPOS.lat, SIM.HQPOS.lng); if (Math.hypot(hq[0] - x, hq[1] - y) < 10) return { hq: true };
    let best = null, bd = 8;
    S.open.forEach((v) => { if (!v.cloud) return; const [cx, cy] = SIM.project(v.lat, v.lng), d = Math.hypot(cx - x, cy - y); if (d < bd) { bd = d; best = v; } });
    return best ? { kase: best } : null;
  }
  function showTip(e) {
    const r = wrap.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, nb = nearest(x, y);
    if (nb) {
      wrap.style.cursor = 'pointer';
      if (nb.live) { tip.innerHTML = '<b>LIVE case ' + esc(nb.live) + ' · Sinzig</b><br>A real watch case, traced end to end<br><span style="color:#8d8d8d">Click for the case journey</span>'; }
      else if (nb.hq) { tip.innerHTML = '<b>Regional HQ</b><br>' + esc(SIM.HQPOS.name) + '<br><span style="color:#8d8d8d">Sees every post when it syncs; runs the AI assessment</span>'; }
      else if (nb.post) { const st = nb.st, ps = SIM.postState(st);
        tip.innerHTML = '<b>Post ' + esc(nb.post.name) + (st.sim ? ' · simulated' : st.live ? ' · live' : '') + '</b><br>' + esc(ps.text) + '<br>Life-threatening open: ' + st.p1 + ' · open cases: ' + st.open +
          '<br>Free teams: ' + (st.nteams ? st.free + ' of ' + st.nteams : '–') + ' · awaiting a decision: ' + (st.needs || 0) + (nb.bubble ? '<br>' + nb.bubble.n + ' open cases here, ' + nb.bubble.p1 + ' life-threatening (red arc) · zoom in for single cases' : '') +
          (st.live ? '<br>White ring = real live post' : '') + '<br><span style="color:#8d8d8d">Click for the case list</span>'; }
      else { const v = nb.kase; tip.innerHTML = '<b>Case ' + esc(v.id) + ' · ' + PRW[v.pr] + (v.sim ? ' · simulated' : '') + '</b><br>Post ' + esc(SIM.placeOf(SIM.POSTS[v.post].id)) +
        (v.needs ? ' · awaiting a decision' : '') + '<br><span style="color:#8d8d8d">Click for the timeline</span>'; }
      tip.style.display = 'block'; tip.style.left = Math.min(x + 14, r.width - 320) + 'px'; tip.style.top = (y + 14) + 'px';
      if (e.type === 'click') { if (nb.live) { openJourney(nb.live); return; } if (nb.hq) return; if (nb.post) openPost(nb.post.id); else openCase(SIM.POSTS[nb.kase.post].id, nb.kase.id); }
      return;
    }
    wrap.style.cursor = '';
    const h = hit(x, y);
    if (!h) { tip.style.display = 'none'; return; }
    const z = h.z;
    tip.innerHTML = '<b>' + cap(z.hazard) + ' · ' + OUTLOOK[z.outlook] + ' · ' + z.level + (z.status === 'proposed' ? ' · proposed, not approved' : '') + '</b><br>' + esc(z.rationale) +
      '<br><span style="color:#8d8d8d">Sources: ' + esc(srcText(z.sources)) + ' · conf. ' + (z.confidence || 0).toFixed(2) + (live() ? ' · Gemini proposal' : ' · simulated') + '</span>';
    tip.style.display = 'block'; tip.style.left = Math.min(x + 14, r.width - 320) + 'px'; tip.style.top = (y + 14) + 'px';
  }
  wrap.addEventListener('mousemove', showTip, true); wrap.addEventListener('click', showTip, true);
  wrap.addEventListener('mouseleave', () => { tip.style.display = 'none'; });

  // ---------- Situation · Gemini ----------
  const SIMST = {};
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
    const summary = 'Replay time ' + SIM.fmtClock(S.t) + ' (simulated) · ' + S.seen.length + ' located, ' + p1 + ' P1 open. Rising water upstream of Dernau in the next hour; B267 cut at Mayschoß.' +
      (liveP.on ? ' cc-5 care home: ' + liveP.p1 + ' P1 (live).' : '') + (stale ? ' ' + stale.p.id + ' stale ' + stale.ago + ' min.' : '');
    out.forEach((it, k) => { it.rawType = it.type; it.actH = esc(it.act); it.id = 'sim-' + it.type + '-' + k; it.post = it.post || (it.type === 'reprioritise' ? 'cc-3' : it.type === 'preposition' ? need.p.id : stale ? stale.p.id : null);
      const st = SIMST[it.id]; if (st) { it.status = st.status; it.decided = st.t; it.relayText = 'Approved (simulated) · sent to Post ' + PLACE(it.post || 'cc-3'); } });
    return { summary, items: out.filter((it) => it.status !== 'dismissed') };
  }
  const RES = (r) => String(r || '').replace(/_/g, ' ');
  const PLACE = (id) => SIM.placeOf ? SIM.placeOf(id) : id;
  const TYPE = { reprioritise: 'Raise priority', preposition: 'Move resources', blind_spot: 'No contact', risk_zone: 'Danger zone', situation_summary: 'Summary' };
  const RESN = { rescue_team: 'a rescue team', boat: 'a boat', medic: 'a medic', satellite_terminal: 'a satellite terminal', generator: 'a generator', other: 'resources' };
  // plain language for AI text: place names, footnotes instead of source ids, no internal field names
  function plain(t, fn) {
    return String(t || '').replace(/cc-(\d)/g, (m) => PLACE(m))
      .replace(/\b(?:still_long)\b/g, 'no movement').replace(/needs_human/g, 'awaiting a decision').replace(/\buplink\b/gi, 'connection to HQ')
      .replace(/(\d+(?:\.\d+)?)\s*ev(?:ents)?\/min/gi, '$1 updates/min').replace(/\bblind[ _]spot\b/gi, 'no contact')
      .replace(/\s*\b(?:flood |danger |risk )?zone z-[0-9a-f]{6,}\b/gi, ' (inside the marked danger zone)').replace(/\bz-[0-9a-f]{6,}\b/g, 'the marked danger zone')
      .replace(/\(?\b(?:[0-9A-F]{4}|R-\d+)(?:\s*(?:\/|,|&|and)\s*(?:[0-9A-F]{4}|R-\d+))+\b\)?/g, (m) => (m.match(/[0-9A-F]{4}|R-\d+/g) || []).length + ' cases')
      .replace(/\bR-\d+\b/g, 'a report').replace(/\b[0-9A-F]{4}\b/g, (m) => (knownIds().has(m) ? 'a case' : m))
      .replace(/\blive posts?\b/gi, 'simulated posts').replace(/\bSinzig is live\b/gi, 'Sinzig is connected')
      .replace(/[\[(]\s*(s\d+(?:\s*,\s*s\d+)*)\s*[\])]/g, (m, ids) => ids.split(/\s*,\s*/).map((i) => fn ? fn(i) : '').join(''));
  }
  let _ids = null, _idsAt = 0;
  function knownIds() { if (!_ids || Date.now() - _idsAt > 10000) { _ids = new Set(((SIM.VAL && SIM.VAL.data && SIM.VAL.data.cases) || []).map((c) => c.id)); _idsAt = Date.now(); } return _ids; }
  function confWord(c) { if (c == null || !(c > 0)) return ''; return c >= 0.75 ? 'High confidence' : c >= 0.5 ? 'Medium confidence' : 'Low confidence'; }
  function actText(p) {
    const a = p.args || {}, n = (a.case_ids || []).length;
    if (p.type === 'reprioritise') return 'Raise ' + n + ' case' + (n === 1 ? '' : 's') + ' at ' + PLACE(a.post) + ' to ' + (a.to_priority === 1 ? 'life-threatening' : 'urgent');
    if (p.type === 'preposition') return PLACE(a.from_post) + ' gives ' + (RESN[a.resource] || 'resources') + ' → ' + PLACE(a.to_post) + ' receives';
    if (p.type === 'blind_spot') return 'No contact with ' + (a.post ? PLACE(a.post) : 'an area') + (a.suggestion ? ': ' + a.suggestion : '');
    if (p.type === 'risk_zone') return cap(a.hazard || '') + ' danger zone · ' + (OUTLOOK[a.outlook] || a.outlook) + ' · ' + a.level + ' risk';
    return TYPE[p.type] || p.type;
  }
  function targetPost(p) { const a = p.args || {}; return a.to_post || a.post || null; }
  function liveProposals(fn) {
    const d = HQ.data, items = (d.proposals || []).slice(0, 5).map((p) => {
      const a = p.args || {};
      const why = p.type === 'preposition' ? (costLine(p) ? costLine(p) + ' · ' : '') + a.reason + ' · ' + a.expected_effect : p.type === 'risk_zone' ? a.rationale + ' ' + (a.sources || []).map((x) => '[' + x + ']').join('') : (a.reason || p.rationale || '');
      const act = plain(actText(p)), ids = p.type === 'reprioritise' ? (a.case_ids || []) : null;
      const actH = ids && ids.length ? esc(act).replace(/(\d+ cases?)/, '<span class="clink" data-post="' + esc(targetPost(p)) + '" data-ids="' + esc(ids.join(',')) + '">$1</span>') : esc(act);
      return { id: p.id, status: p.status, type: TYPE[p.type] || p.type, rawType: p.type, act, actH, why: (p.live_changed ? 'Sinzig\u2019s numbers changed since this was proposed · re-checking · ' : '') + plain(why, fn), conf: p.confidence, decided: p.decided_ts, created: p.created_ts, post: targetPost(p),
        ids, relayText: p.relay ? p.relay.text : '', because: a.because || [] };
    });
    return { summary: plain(d.summary || '', fn), items };
  }
  function hqBar() {
    const d = HQ.data, m = d.model || {};
    const st = m.running ? 'assessing…' : m.available === false ? 'AI assessment unavailable' : '';
    return '<div class="hqbar"><button class="btn pri" data-hq="reassess" type="button"' + (d.uplink ? '' : ' disabled') + '>Refresh assessment</button>' +
      '<details class="hqmenu"><summary aria-label="More actions">⋯</summary><div class="mi"><button class="btn" data-hq="upload" type="button">Add a source (map, PDF)…</button>' +
      '<button class="btn" data-hq="demomap" type="button">Add simulated satellite flood map</button><button class="btn" data-hq="tavily" type="button">Pull official updates</button></div></details>' +
      (st || HQ.busy ? '<span class="hqmeta">' + esc([st, HQ.busy].filter(Boolean).join(' · ')) + '</span>' : '') + (d.uplink ? '' : '<span class="hqmeta">no connection to the cloud</span>') + '</div>';
  }
  // ---------- Neon hero (information-dense layout): headline → proposals | findings → provenance behind disclosure ----------
  // Everything shown comes from the recorded call (summary headline, findings, proposals, tool log, sources) or from live data.
  const TOOLN = { posts_overview: 'all posts’ synced cases', cases_in_area: 'cases in a map area', trend: 'trend of a post', team_status: 'team status',
    data_age: 'data age per post', search_official_sources: 'official-source search' };
  const TOOLS_SHORT = { posts_overview: 'posts', cases_in_area: 'area', trend: 'trend', team_status: 'teams', data_age: 'data age', search_official_sources: 'search' };
  const ICON = { risk_zone: '▧', reprioritise: '▲', preposition: '⇄', blind_spot: '◎' };
  const short = (t, n) => { t = String(t || ''); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
  const noCoords = (t) => String(t || '').replace(/\s*\((?:[^()]*\b(?:lat|lng|lon)\b[^()]*)\)/gi, '').replace(/\b(?:lat|lng|lon)\s*[\d.]+\s*[-–]\s*[\d.]+/gi, '');
  const boldNums = (h) => h.replace(/(^|[\s(·:,])(\d+(?:\.\d+)?(?:\s?(?:min|m|P1|P2|cases?|teams?|free|%))?)/g, '$1<b>$2</b>');
  const firstSentence = (t, words) => { const s = String(t || '').split(/(?<=[.!?])\s/)[0]; const w = s.split(/\s+/); return w.length > words ? w.slice(0, words).join(' ') + '…' : s; };
  function kchips() {
    const S = SIM.last && SIM.last(); if (!S) return '';
    const per = S.per.map((x, i) => Object.assign({ p: SIM.POSTS[i] }, x));
    const worst = per.slice().sort((a, b) => b.p1 - a.p1)[0];
    const silent = per.filter((x) => !(x.live && x.liveOk) && x.ago != null && x.ago >= 5).sort((a, b) => b.ago - a.ago)[0];
    const spare = per.slice().sort((a, b) => (b.free || 0) - (a.free || 0))[0];
    const nm = (x) => x.p.name.replace('Bad Neuenahr-Ahrweiler', 'Bad Neuenahr');
    return '<span class="kc red" title="Most life-threatening cases open now">Worst: <b>' + esc(nm(worst)) + ' ' + worst.p1 + ' P1</b></span>' +
      (silent ? '<span class="kc amber" title="Longest time without contact">No contact: <b>' + esc(nm(silent)) + ' ' + silent.ago + ' min</b></span>' : '<span class="kc">All posts in contact</span>') +
      (spare && spare.free ? '<span class="kc green" title="Most free teams">Spare: <b>' + esc(nm(spare)) + ' ' + spare.free + ' team' + (spare.free > 1 ? 's' : '') + '</b></span>' : '<span class="kc red">No free team anywhere</span>');
  }
  function srcTag(x) { return x.simulated ? 'simulated' : x.archive ? 'archive ' + x.year : x.year ? String(x.year) : 'undated'; }
  function srcTitle(x) { const t = x.title || ''; return t.toLowerCase().startsWith((x.publisher || '').toLowerCase()) ? t : (x.publisher + ' · ' + t); }
  function panel(S) {
    const lv = live(), src = sources(), A = lv ? (HQ.data.assessment || {}) : {};
    const fnIds = [], fn = (id) => { let k = fnIds.indexOf(id); if (k < 0) { fnIds.push(id); k = fnIds.length - 1; } return '<span class="fnm" title="' + esc(srcTitle(src.find((x) => x.id === id) || { title: id })) + '">[' + (k + 1) + ']</span>'; };
    (A.sources_used || []).forEach((x) => fn(x.id));   // source numbers follow the order Neon received them
    // 1 · headline row (Neon's own headline; first sentence of its summary for older runs) + live KPI chips
    const r = lv ? liveProposals(fn) : simProposals(S);
    const head = lv ? (A.headline ? plain(esc(noCoords(A.headline))) : firstSentence(noCoords(r.summary.replace(/<[^>]+>/g, '')), 20)) : esc(firstSentence(r.summary, 20));
    setH($('headline'), head || (lv ? 'No assessment yet. Press Refresh.' : ''));
    setH($('kchips'), kchips());
    // meta: one line
    const age = A.data_ts ? Math.round((Date.now() / 1000 - A.data_ts) / 60) : null;
    const OOD = (lv && HQ.data && HQ.data.assessment_out_of_date) || {}, OODL = { p1_open: 'life-threatening', teams_free: 'free teams', p1_waiting_no_team: 'P1 waiting for a team' };
    const ood = Object.keys(OOD).length ? '<span class="kc amber" title="Sinzig\u2019s live numbers differ from the ones this assessment used">Out of date · Sinzig now ' +
      Object.keys(OOD).map((k) => OOD[k].now + ' ' + (OODL[k] || k) + ' (was ' + OOD[k].assessed + ')').join(', ') + ' · re-assessing</span> ' : '';
    setH($('herometa'), lv ? (A.ts ? (HQ.data && HQ.data.assessment_stale ? '<span class="kc amber">Stale after demo reset · re-assessing</span> ' : '') + ood + '<b>Data as of ' + hm(A.data_ts || A.ts) + '</b> · re-assessed <b>' + hm(A.ts) + '</b> · data ' + (age != null ? age + ' min old' : '–') + ' · ' + (A.sources_used || []).length + ' sources' +
      ((A.new_sources || []).length ? ' (' + A.new_sources.length + ' new)' : '') + ' · ' + (A.withdrawn || 0) + ' withdrawn' : 'Not assessed yet') : 'Simulated replay · start the HQ API for Neon’s real assessment');
    let bar = $('hqbarwrap'); setH(bar, lv ? hqBar() : '');
    setH($('hqmode'), lv ? '' : '<span class="simtag">simulated</span>');
    // 2 · proposals (open first, compact rows) + handled collapsed
    const open = r.items.filter((it) => it.status !== 'approved'), done = r.items.filter((it) => it.status === 'approved');
    const pid = (it) => esc(it.id || '');
    const row = (it) => { const cw = confWord(it.conf), fl = (it.because || []);
      const why = boldNums(esc(short(String(it.why).replace(/<[^>]+>/g, '').replace(/\s*\[\d+\]/g, ''), 110)));
      const srcs = (String(it.why).match(/\[\d+\]/g) || []).filter((v, i, a) => a.indexOf(v) === i).join('');
      return '<li class="pcard prow t-' + esc(it.rawType || '') + '" data-pid="' + pid(it) + '" data-f="' + esc(fl.join(' ')) + '" tabindex="0" title="Click for the full proposal">' +
        '<span class="pico">' + (ICON[it.rawType] || '•') + '</span><span class="pmain"><span class="ptitle">' + it.actH + '</span><span class="pwhy">' + why + '</span></span>' +
        '<span class="ptags">' + fl.map((f) => '<span class="ftag">' + esc(f) + '</span>').join('') + (srcs ? '<span class="stag">' + srcs + '</span>' : '') + '</span>' +
        '<span class="pill' + (cw ? '' : ' none') + '" title="' + esc(cw || 'Confidence not given') + '">' + esc(cw ? cw.split(' ')[0] : '–') + '</span>' +
        '<span class="btns"><button class="btn pri" type="button" data-act="approve" data-id="' + pid(it) + '">Approve</button><button class="btn" type="button" data-act="dismiss" data-id="' + pid(it) + '">Dismiss</button></span></li>'; };
    setH($('plan'), open.length ? open.map(row).join('') : '<li class="empty">No open proposals.</li>');
    setH($('handled'), done.length ? '<details' + ($('handled').querySelector('details[open]') ? ' open' : '') + '><summary>' + done.length + ' handled ▸</summary><ul>' + done.map((it) =>
      '<li class="pcard" data-pid="' + pid(it) + '"><span>' + esc(it.act) + '</span><span class="ok">' + esc(it.relayText || ('approved ' + hm(it.decided))) + '</span><span class="muted">figures as at ' + hm(it.created || it.decided) + '</span></li>').join('') + '</ul></details>' : '');
    // 3 · findings: one line each, number first; tooltip has the full text and what it is based on
    const F = A.findings || {};
    setH($('findings'), lv && Object.keys(F).length ? Object.entries(F).map(([id, f]) => { const txt = noCoords(plain(esc(f.text), fn).replace(/<span class="fnm"[^>]*>\[\d+\]<\/span>/g, ''));
      const based = (f.based_on || []).map((b) => /^s\d+$/.test(b) ? fn(b) : '<span class="btag">' + esc(TOOLS_SHORT[b] || b) + '</span>').join('');
      return '<li data-fid="' + esc(id) + '" title="' + esc(noCoords(f.text)) + ' — based on: ' + esc((f.based_on || []).map((b) => TOOLN[b] || b).join(', ')) + '"><span class="fid">' + esc(id) + '</span><span class="ftxt">' + boldNums(txt) + '</span><span class="fbased">' + based + '</span></li>'; }).join('')
      : '<li class="empty">' + (lv ? 'No findings in this assessment.' : 'Findings appear with the live HQ.') + '</li>');
    // 4 · provenance, collapsed: one summary line
    const tools = A.tools || [], cnt = (n) => tools.filter((t) => t.name === n).length, su = A.sources_used || [];
    const tg = {}; su.forEach((x) => { const k = srcTag(x).replace(/\s\d+$/, (m) => m); tg[k] = (tg[k] || 0) + 1; });
    const parts = [cnt('posts_overview') ? 'posts overview' : '', cnt('trend') ? cnt('trend') + ' trends' : '', cnt('cases_in_area') ? cnt('cases_in_area') + ' map areas' : '', cnt('team_status') ? 'teams' : '', cnt('data_age') ? 'data age' : '',
      su.length ? su.length + ' sources (' + Object.entries(tg).map(([k, v]) => v + ' ' + k).join(', ') + ')' : '', (A.searches || []).length ? (A.searches || []).length + ' own search' + (A.searches.length > 1 ? 'es' : '') : ''].filter(Boolean);
    setH($('readline'), lv ? '<b>Neon read:</b> ' + esc(parts.join(' · ') || 'nothing recorded') + ' ▸' : 'Neon read ▸');
    const chips = [];
    tools.forEach((t) => { if (t.name === 'cases_in_area' || t.name === 'search_official_sources') return; chips.push('<span class="ichip" title="' + esc(TOOLN[t.name] || t.name) + '">' + esc(noCoords(plain(t.brief))) + '</span>'); });
    su.forEach((x) => chips.push('<span class="ichip src" title="' + esc(srcTitle(x)) + '">' + fn(x.id) + ' ' + esc(short(srcTitle(x), 52)) + ' <span class="tg">' + esc(srcTag(x)) + '</span></span>'));
    (A.searches || []).forEach((x) => chips.push('<span class="ichip search">searched “' + esc(x.query) + '” → ' + (x.found || []).length + ' pages</span>'));
    setH($('inputs'), chips.join(''));
    setH($('sources'), '');
    // how: real tool calls per round, sources attached / filtered out, validator rejections
    const byRound = {}; tools.forEach((t) => { (byRound[t.round] = byRound[t.round] || []).push(t); });
    setH($('howbody'), lv ? '<ol>' + Object.keys(byRound).map((k) => '<li>Round ' + (+k + 1) + ': ' + byRound[k].map((t) => esc(TOOLN[t.name] || t.name) + (t.name === 'search_official_sources' ? ' “' + esc(t.args.query) + '”' : '')).join(', ') + '</li>').join('') +
      '<li>Then ' + Object.keys(F).length + ' findings, ' + open.length + ' proposals and a summary, checked by HQ’s validator · ' + (A.rounds || 0) + ' rounds with ' + esc(A.model || 'Gemini') + '</li></ol>' +
      ((A.filtered || []).length ? '<p class="muted">Filtered out before Neon saw them (off-topic or outdated): ' + A.filtered.map((x) => esc(short(x.title, 60))).join(' · ') + '</p>' : '') +
      ((A.rejected || []).length ? '<p class="muted">Rejected by the validator and retried: ' + A.rejected.map((x) => esc(x.name + ' (' + String(x.verdict).replace('rejected:', '').replace(/_/g, ' ') + ')')).join(' · ') + '</p>' : '') : '');
    health(S);
  }
  // hover: a finding highlights the proposals that cite it, and vice versa
  document.addEventListener('mouseover', (e) => {
    const f = e.target.closest && e.target.closest('#findings li[data-fid]'), p = e.target.closest && e.target.closest('#plan li[data-f]');
    document.querySelectorAll('.lnk').forEach((x) => x.classList.remove('lnk'));
    if (f) { f.classList.add('lnk'); document.querySelectorAll('#plan li[data-f]').forEach((x) => { if ((' ' + x.dataset.f + ' ').includes(' ' + f.dataset.fid + ' ')) x.classList.add('lnk'); }); }
    if (p && p.dataset.f) { p.classList.add('lnk'); p.dataset.f.split(' ').forEach((id) => { const el = document.querySelector('#findings li[data-fid="' + id + '"]'); if (el) el.classList.add('lnk'); }); }
  });

  // ---------- map focus: what a proposal / finding concerns (pan + zoom, highlight, route) ----------
  const postLL = (id) => { const p = SIM.POSTS.find((x) => x.id === id); return p ? [p.lat, p.lng] : null; };
  function markFocused(sel) { document.querySelectorAll('.focused').forEach((x) => x.classList.remove('focused')); if (sel) document.querySelectorAll(sel).forEach((x) => x.classList.add('focused')); }
  function showMap() { const m = document.querySelector('.mapwrap'), r = m.getBoundingClientRect(); if (r.top > innerHeight - 200 || r.bottom < 120) m.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
  function resetFocus() { if (window.CAIRN_RESETVIEW) CAIRN_RESETVIEW(); markFocused(null); }
  function focusProposal(pid) {
    const p = ((HQ.data || {}).proposals || []).find((x) => x.id === pid); if (!p || !window.CAIRN_FOCUS) return;
    const a = p.args || {}, key = 'p:' + pid;
    if (p.type === 'risk_zone') { const z = (HQ.data.risk_zones || []).find((x) => x.proposal_id === pid || x.id === a.zone_id); const poly = z ? z.polygon : a.polygon;
      if (z) HQ.hl = { id: z.id, t: performance.now() }; CAIRN_FOCUS(poly, { key }); }
    else if (p.type === 'reprioritise') { const cs = cloudCases().filter((c) => c.post === a.post && (a.case_ids || []).includes(c.id));
      CAIRN_FOCUS(cs.length ? cs.map((c) => [c.lat, c.lng]) : [postLL(a.post)], { key, ids: cs.map((c) => c.post + '/' + c.id), maxZoom: 15 }); }
    else if (p.type === 'preposition') { const A = postLL(a.from_post), B = postLL(a.to_post); if (A && B) CAIRN_FOCUS([A, B], { key, route: [A, B] }); }
    else if (p.type === 'blind_spot') { CAIRN_FOCUS(a.area || [postLL(a.post)], { key, maxZoom: 14 }); }
    markFocused('#plan li[data-pid="' + pid + '"]'); showMap();
  }
  function focusFinding(fid) {
    const f = (((HQ.data || {}).assessment || {}).findings || {})[fid]; if (!f || !window.CAIRN_FOCUS) return;
    // a finding names posts in its text: fit to those posts and their open cases (what it is based on), else the whole valley
    const posts = SIM.POSTS.filter((p) => f.text.includes(p.name) || f.text.includes(p.name.split('-')[0]));
    const cs = cloudCases().filter((c) => c.open && posts.some((p) => p.id === c.post) && (/life-threatening|P1/.test(f.text) ? c.priority === 1 : true));
    const pts = posts.map((p) => [p.lat, p.lng]).concat(cs.map((c) => [c.lat, c.lng]));
    if (pts.length) CAIRN_FOCUS(pts, { key: 'f:' + fid, ids: cs.map((c) => c.post + '/' + c.id), maxZoom: 15 }); else resetFocus();
    markFocused('#findings li[data-fid="' + fid + '"]'); showMap();
  }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && SIM.FOCUS.on) resetFocus(); });

  // ---------- proposal detail drawer ----------
  const drawerEl = () => document.getElementById('drawer');
  function valleyPost(id) { return ((SIM.VAL.data || {}).posts || []).find((p) => p.post === id) || {}; }
  function costLine(p) {
    const a = p.args || {}; if (p.type !== 'preposition') return '';
    let g = valleyPost(a.from_post);
    if (a.from_post === SIM.POSTS[SIM.LIVE_IDX].id && SIM.LIVE.data) { const D = SIM.liveDerived(SIM.LIVE.data); g = { teams_free: D.free, p1_open: D.p1 }; }
    const free = g.teams_free == null ? null : Math.max(0, g.teams_free - (a.resource === 'rescue_team' ? 1 : 0));
    if (free == null) return '';
    return 'Cost: ' + PLACE(a.from_post) + ' keeps ' + free + ' free team' + (free === 1 ? '' : 's') + ' for ' + (g.p1_open || 0) + ' life-threatening case' + ((g.p1_open || 0) === 1 ? '' : 's');
  }
  const APPROVE = {
    risk_zone: (a) => 'Marks this ' + a.hazard + ' danger zone on the HQ map and lists it for relay to the posts it touches. Nothing changes at a post until its operator confirms.',
    reprioritise: (a) => 'Sends an HQ request asking Post ' + PLACE(a.post) + ' to raise ' + (a.case_ids || []).length + ' case(s) to ' + (a.to_priority === 1 ? 'life-threatening (P1)' : 'urgent (P2)') + '. The post operator confirms each case; HQ cannot change a post\u2019s priorities.',
    preposition: (a) => PLACE(a.from_post) + ' gives ' + (RESN[a.resource] || 'resources') + ' → ' + PLACE(a.to_post) + ' receives. ' + (a.from_post === SIM.POSTS[SIM.LIVE_IDX].id || a.to_post === SIM.POSTS[SIM.LIVE_IDX].id ? 'Sent as an HQ request to Post Sinzig\u2019s command-centre screen; Sinzig approves or declines and HQ sees the answer.' : 'Both are simulated posts: relayed by radio (concept).'),
    blind_spot: (a) => 'Logs the gap and asks for contact with ' + (a.post ? 'Post ' + PLACE(a.post) : 'this area') + ' to be restored' + (a.suggestion ? ': ' + a.suggestion : '') + '.',
  };
  function caseChip(post, id) {
    const c = cloudCases().find((x) => x.post === post && x.id === id); if (!c) return '';
    const bits = [];
    if (c.trapped === 'yes') bits.push('trapped'); if ((c.injury || []).length) bits.push('injury: ' + c.injury.join('/'));
    if ((c.hazards || []).length) bits.push(c.hazards.join('/') + ' hazard'); if (c.body_state === 'still_long') bits.push('no movement ' + c.still_min + ' min');
    if (c.needs_human) bits.push('awaiting a decision');
    const why = bits.length ? bits.slice(0, 2).join(', ') : (PRL[c.priority] || '').toLowerCase();
    return '<span class="chip" data-case="' + esc(id) + '" data-post="' + esc(post) + '">' + prTag(c.priority) + ' ' + esc(PLACE(post)) + ' · ' + esc(why) + '</span>';
  }
  function openProposal(pid) {
    const p = ((HQ.data || {}).proposals || []).find((x) => x.id === pid); if (!p) return;
    const a = p.args || {}, src = sources(), fnIds = [];
    const fn = (id) => { let k = fnIds.indexOf(id); if (k < 0) { fnIds.push(id); k = fnIds.length - 1; } return ' <span class="fnm">[' + (k + 1) + ']</span>'; };
    (a.sources || p.sources || []).forEach((id) => fn(id));
    const full = plain(p.type === 'preposition' ? a.reason : (a.rationale || a.reason || p.rationale || ''), fn);
    const cw = confWord(p.confidence) || 'Confidence: not given';
    const chips = p.type === 'reprioritise' ? (a.case_ids || []).map((id) => caseChip(a.post, id)).join(' ') : '';
    const zone = p.type === 'risk_zone' ? ((HQ.data.risk_zones || []).find((z) => z.proposal_id === pid || z.id === a.zone_id)) : null;
    const srcs = fnIds.map((id) => src.find((x) => x.id === id)).map((x, i) => x ? '<li>' + (x.url ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' : '') + esc(srcTitle(x)) + (x.url ? '</a>' : '') + ' · ' + esc(x.time) + (x.simulated && !/simulated/i.test(srcTitle(x)) ? ' · simulated' : '') + '</li>' : '<li class="muted">source no longer listed</li>').join('');
    const drawer = drawerEl();
    drawer.innerHTML = '<div class="pd-head"><span class="pd-kind t-' + esc(p.type) + '">' + (ICON[p.type] || '') + ' ' + esc(TYPE[p.type] || p.type) + ' · AI proposal' + (p.status === 'approved' ? ' · approved' : '') + '</span>' +
      '<button class="btn" data-hq="closedrawer" type="button">Close</button></div>' +
      '<h2 class="pd-title">' + esc(plain(actText(p))) + '</h2>' +
      (p.type === 'preposition' && costLine(p) ? '<p class="pd-cost">' + esc(costLine(p)) + '</p>' : '') +
      '<h4>Why</h4><p class="pd-txt">' + full + '</p>' +
      (a.expected_effect ? '<h4>Expected effect</h4><p class="pd-txt">' + esc(plain(a.expected_effect)) + '</p>' : '') +
      (APPROVE[p.type] ? '<h4>What Approve does</h4><p class="pd-txt">' + esc(APPROVE[p.type](a)) + '</p>' : '') +
      '<p class="pd-meta">' + esc(cw) + ' · proposed ' + hm(p.created_ts) + (a.dropped_case_ids && a.dropped_case_ids.length ? ' · ' + a.dropped_case_ids.length + ' case(s) removed: already handled' : '') + '</p>' +
      (chips ? '<h4>Affected cases</h4><div class="chips">' + chips + '</div>' : '') +
      (zone ? '<p><button class="btn" type="button" data-zone="' + esc(zone.id) + '">Show on map</button></p>' : '') +
      (fnIds.length ? '<h4>Sources</h4><ol class="pd-src">' + srcs + '</ol>' : '') +
      (p.status === 'pending' ? '<p class="pd-btns"><button class="btn pri" type="button" data-act="approve" data-id="' + esc(pid) + '">Approve</button> <button class="btn" type="button" data-act="dismiss" data-id="' + esc(pid) + '">Dismiss</button></p>'
        : '<h4>HQ request status</h4><p class="sent" style="text-align:left;max-width:none">' + esc((p.relay && p.relay.text) || ('Approved ' + hm(p.decided_ts))) + '</p>') +
      '<p class="muted" style="font-size:12px">AI proposal (powered by Gemini). A human approves; posts confirm locally.</p>';
    drawer.classList.add('on'); drawer.dataset.pid = pid;
  }
  document.addEventListener('click', (e) => {
    const card = e.target.closest('#plan li.pcard, #handled li.pcard');
    if (card && !e.target.closest('button') && !e.target.closest('.clink')) {
      if (SIM.FOCUS.on && SIM.FOCUS.key === 'p:' + card.dataset.pid) { resetFocus(); drawerEl().classList.remove('on'); return; }   // same row again → overview
      focusProposal(card.dataset.pid); openProposal(card.dataset.pid); return;
    }
    const fr = e.target.closest('#findings li[data-fid]');
    if (fr) { if (SIM.FOCUS.on && SIM.FOCUS.key === 'f:' + fr.dataset.fid) resetFocus(); else focusFinding(fr.dataset.fid); return; }
    if (e.target.closest('#resetview')) { resetFocus(); return; }
    const z = e.target.closest('[data-zone]'); if (z) { const zz = (HQ.data.risk_zones || []).find((x) => x.id === z.dataset.zone); if (zz) { HQ.hl = { id: zz.id, t: performance.now() }; if (window.CAIRN_FIT) CAIRN_FIT(zz.polygon); } }
    const chip = e.target.closest('.chip[data-case]'); if (chip) openCase(chip.dataset.post, chip.dataset.case);
  });
  document.addEventListener('keydown', (e) => { const card = e.target.closest && e.target.closest('#plan li.pcard'); if (card && e.key === 'Enter' && !e.target.closest('button')) openProposal(card.dataset.pid); });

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
    if (b.dataset.act && b.dataset.id && b.dataset.id.startsWith('sim-')) { SIMST[b.dataset.id] = { status: b.dataset.act === 'approve' ? 'approved' : 'dismissed', t: Date.now() / 1000 }; rerender(); return; }
    if (b.dataset.act && b.dataset.id && live()) act(() => post('/api/proposal/' + b.dataset.id, { action: b.dataset.act }), b.dataset.act === 'approve' ? 'approved' : 'dismissed')
      .then(() => { if (b.closest('#drawer')) { if (b.dataset.act === 'approve') openProposal(b.dataset.id); else $('drawer').classList.remove('on'); } });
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
      return lv ? { id: p.name.replace('Bad Neuenahr-Ahrweiler', 'Bad Neuenahr'), ag: a ? a.agreement_pct : null, fl: a ? a.flagged : 0, co: a ? a.confirmed : 0, mv: a && a.model_label ? a.model_label : '—', live: true, n: a ? (a.sample_n != null ? a.sample_n : a.audited) : 0 }
        : { id: p.name.replace('Bad Neuenahr-Ahrweiler', 'Bad Neuenahr'), ag: s[0] - (t + i) % 3, fl: s[1] + (t % 2), co: s[2], mv: 'simulated post · Coordinator (simulated)', live: false };
    });
    const topup = lv ? HQ.data.audit.next_topup_rows : rows.reduce((a, r) => a + r.co, 0);
    setH($('healthmode'), lv ? 'AI re-checks a sample of each post\'s decisions · last 2 h' : 'HQ review of post decisions · last 2 h · simulated');
    setH($('health'), '<table><colgroup><col style="width:38%"><col style="width:36%"><col style="width:26%"></colgroup><tr><th>Post</th><th title="Share of sampled decisions where the HQ AI agreed with the post’s AI">Agrees with HQ</th><th title="Mistakes confirmed by a human reviewer">Confirmed errors</th></tr>' +
      rows.map((r) => '<tr' + (r.live ? ' class="live"' : '') + ' title="Post AI version ' + esc(r.mv) + '"><td>' + r.id + '</td><td>' + (r.ag == null ? '<span class="muted">' + (r.n ? 'sample of ' + r.n + ' · too few to rate' : 'not checked yet') + '</span>' : '<i class="bar" style="width:' + Math.max(2, Math.round((r.ag - 50) * 0.6)) + 'px"></i>' + r.ag + '%') +
        '</td><td>' + r.co + '</td></tr>').join('') +
      '</table><p class="topup">' + topup + ' confirmed error' + (topup === 1 ? '' : 's') + ' → used to retrain the post AI' +
      (lv ? ' · <button class="btn" data-hq="review" type="button">' + (HQ.data.audit.pending_review || 0) + ' decisions to review</button> <button class="btn" data-hq="auditrun" type="button">Audit now</button>' : '') + '</p>');
  }
  const rv = document.createElement('div'); rv.id = 'review'; rv.className = 'review'; document.body.appendChild(rv);
  const callsTxt = (cs) => (cs || []).map((c) => c.name + '(' + Object.entries(c.arguments || {}).map(([k, v]) => k + '=' + JSON.stringify(v)).join(', ') + ')').join('\n') || 'NO_ACTION';
  async function openReview() {
    let items = [];
    try { items = (await (await fetch(API + '/api/audit?status=pending', { cache: 'no-store' })).json()).items || []; } catch (e) { /* offline */ }
    rv.innerHTML = '<h3>Audit-and-teach · review queue <span class="muted">edge 4B decision vs Gemini re-decision on the same §7.1 input</span>' +
      '<button class="btn pri" data-hq="export" type="button">Export confirmed → Distil top-up</button><button class="btn" data-hq="closereview" type="button">Close</button></h3>' +
      (items.length ? items.map((it) => '<div class="ritem"><div class="hd"><b>' + esc(it.post) + ' · case ' + esc(it.case_id) + '</b> · ' + hm(it.decision_ts) + ' · ' + esc(it.post === 'cc-5' ? 'CAIRN Coordinator 2B (distilled)' : 'simulated post · Coordinator (simulated)') +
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
      } else if (p.type === 'reprioritise' && valley && SIM.expanded()) {
        const ids = new Set(a.case_ids || []);
        valley.cases.forEach((cs) => { if (cs.post !== a.post || !ids.has(cs.id)) return; const [x, y] = project(cs.lat, cs.lng);
          c.strokeStyle = appr ? P1 : '#78a9ff'; c.lineWidth = 1.5; c.setLineDash([3, 3]); c.lineDashOffset = -now / 60;
          c.beginPath(); c.arc(x, y, 9, 0, 6.283); c.stroke(); c.setLineDash([]); });
      } else if (p.type === 'blind_spot' && a.post) {
        const A = postXY(a.post, project); if (!A) return; const r = 26 + 4 * Math.sin(now / 700);
        c.strokeStyle = '#8d8d8d'; c.lineWidth = 1; c.setLineDash([2, 4]); c.beginPath(); c.arc(A[0], A[1], r, 0, 6.283); c.stroke(); c.setLineDash([]);
      }
    });
    // ticker: a new Gemini assessment
    const ts = (HQ.data.model || {}).last_assessed_ts;
    if (ts && ts !== HQ.lastTs) { if (HQ.lastTs && window.CAIRN_TICK) CAIRN_TICK('Gemini · new assessment, ' + (HQ.data.proposals || []).filter((p) => p.status === 'pending').length + ' proposals', 'ai'); HQ.lastTs = ts; }
  }
  // ---------- case lookup: search + drawer (post case list, case timeline) ----------
  const drawer = $('drawer');
  const prTag = (p) => '<span class="prtag p' + p + '">P' + p + '</span>';
  const PRL = { 1: 'Life-threatening', 2: 'Urgent', 3: 'Stable' };
  function cloudCases() { return (SIM.VAL && SIM.VAL.data && SIM.VAL.data.cases) || []; }
  function openCases(post, ids) {
    const set = new Set(ids), cs = cloudCases().filter((c) => c.post === post && set.has(c.id));
    drawer.innerHTML = '<h3>' + cs.length + ' cases to raise · ' + esc(PLACE(post)) + '<button class="btn" data-hq="closedrawer" type="button">Close</button></h3><div class="clist">' +
      cs.map((c) => '<div data-case="' + esc(c.id) + '" data-post="' + post + '"><span>' + prTag(c.priority) + '</span><span>' + esc(c.id) + (c.body_state === 'still_long' ? ' · no movement ' + c.still_min + ' min' : '') + (c.needs_human ? ' · awaiting a decision' : '') + '</span><span class="muted">›</span></div>').join('') + '</div>';
    drawer.classList.add('on');
  }
  document.addEventListener('click', (e) => { const l = e.target.closest('.clink'); if (l) openCases(l.dataset.post, l.dataset.ids.split(','));
    if (drawer.classList.contains('on') && !e.target.closest('#drawer') && !e.target.closest('.clink') && !e.target.closest('#postlist') && !e.target.closest('#plan') && !e.target.closest('.mapwrap') && !e.target.closest('.search')) drawer.classList.remove('on'); });
  function feedTimeline(id) {
    const f = SIM.LIVE.data, c = f && (f.cases || []).find((x) => x.id === id); if (!c) return null;
    const now = Date.now() / 1000, ev = [];
    ev.push({ t: null, kind: 'reported', text: 'Known to the post (live feed)' });
    if (c.first_contact_s != null) ev.push({ t: null, kind: 'contact', text: 'First contact ' + Math.round(c.first_contact_s / 6) / 10 + ' min after it was found' });
    else ev.push({ t: null, kind: 'warn', text: 'No contact with the victim yet' });
    ev.push({ t: null, kind: c.priority === 1 ? 'triage' : 'team', text: 'Now ' + PRL[c.priority].toLowerCase() + ' (P' + c.priority + ')' + (c.needs_human ? ' · awaiting a decision' : '') });
    ev.push({ t: now - (c.last_seen_s || 0), kind: c.state === 'closed' || c.state === 'reached' ? 'ok' : 'team', text: 'State: ' + ({ open: 'open', assigned: 'team assigned', reached: 'reached by a team', closed: 'closed' }[c.state] || c.state) + ' · last signal ' + (c.last_seen_s || 0) + ' s ago' });
    return { case: { priority: c.priority, open: c.state !== 'closed' && c.state !== 'reached', needs_human: c.needs_human, simulated: c.channel === 'sim' }, timeline: ev, feed: true };
  }
  function openPost(id) {
    const p = SIM.POSTS.find((x) => x.id === id), S = SIM.last(), st = S.per[SIM.POSTS.indexOf(p)], ps = SIM.postState(st);
    let cs = cloudCases().filter((c) => c.post === id && c.open);
    if (st.live && st.liveOk && SIM.LIVE.data) cs = SIM.liveDerived(SIM.LIVE.data).open.map((c) => ({ id: c.id, post: id, priority: c.priority, needs_human: c.needs_human, still_min: 0, body_state: null, live: true }));
    cs.sort((a, b) => a.priority - b.priority || (b.still_min || 0) - (a.still_min || 0));
    drawer.innerHTML = '<h3>Post ' + esc(p.name) + (st.sim ? ' <span class="simtag">Simulated</span>' : st.live ? ' <span class="livetag">LIVE</span>' : '') + '<button class="btn" data-hq="closedrawer" type="button">Close</button></h3>' +
      '<p class="facts">' + esc(ps.text) + ' · ' + st.p1 + ' life-threatening · ' + cs.length + ' open · free teams ' + (st.nteams ? st.free + ' of ' + st.nteams : '–') + '</p>' +
      '<div class="clist">' + (cs.length ? cs.map((c) => '<div data-case="' + esc(c.id) + '" data-post="' + id + '"><span>' + prTag(c.priority) + '</span><span>' + esc(c.id) +
        (c.needs_human ? ' · awaiting a decision' : '') + (c.body_state === 'still_long' ? ' · no movement ' + c.still_min + ' min' : '') + '</span><span class="muted">›</span></div>').join('') : '<p class="muted">No open cases.</p>') + '</div>';
    drawer.classList.add('on');
  }
  async function openCase(post, id) {
    drawer.innerHTML = '<h3>Case ' + esc(id) + '<button class="btn" data-hq="closedrawer" type="button">Close</button></h3><p class="muted">Loading…</p>'; drawer.classList.add('on');
    let d = post === SIM.POSTS[SIM.LIVE_IDX].id ? feedTimeline(id) : null;
    if (!d) try { const r = await fetch(API + '/api/case?post=' + encodeURIComponent(post) + '&id=' + encodeURIComponent(id)); if (!r.ok) throw 0; d = await r.json(); }
    catch (e) { d = null; }
    if (!d) { drawer.innerHTML = '<h3>Case ' + esc(id) + '<button class="btn" data-hq="closedrawer" type="button">Close</button></h3><p class="muted">No timeline available for this case' + (post === 'cc-5' ? ' (the live post\'s timeline appears once it syncs to HQ).' : '.') + '</p>'; return; }
    const c = d.case || {}, f = [];
    if (c.priority) f.push(PRL[c.priority] + ' ' + prTag(c.priority));
    f.push(c.open ? 'open' : 'reached by a team');
    if (c.trapped === 'yes') f.push('trapped'); if ((c.injury || []).length) f.push('injury: ' + c.injury.join(', '));
    if (c.body_state === 'still_long') f.push('no movement for ' + c.still_min + ' min'); if (c.needs_human && c.open) f.push('awaiting a decision');
    if ((c.hazards || []).length) f.push('hazards: ' + c.hazards.join(', '));
    drawer.innerHTML = '<h3>Case ' + esc(id) + (c.simulated ? ' <span class="simtag">Simulated</span>' : '') + '<button class="btn" data-hq="post" data-post="' + esc(post) + '" type="button">‹ Post ' + esc(PLACE(post)) + '</button><button class="btn" data-hq="closedrawer" type="button">Close</button></h3>' +
      '<p class="facts">' + f.join(' · ') + '</p>' + (d.feed ? '<p class="muted" style="font-size:12px">Live post: the full timeline arrives when Sinzig syncs to HQ; this is its live summary.</p>' : '') +
      '<ol>' + (d.timeline || []).map((e) => '<li class="' + esc(e.kind) + '"><b>' + (e.t ? hm(e.t) : '') + '</b>' + esc(e.text) + '</li>').join('') + '</ol>' +
      '<p class="muted" style="font-size:12px;margin-top:12px">Structured facts only: no names, voice or transcripts leave the post.</p>';
  }
  drawer.addEventListener('click', (e) => { const row = e.target.closest('[data-case]'); if (row) openCase(row.dataset.post, row.dataset.case); });
  document.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (b && b.dataset.hq === 'closedrawer') drawer.classList.remove('on');
    if (b && b.dataset.hq === 'post') openPost(b.dataset.post);
    const row = e.target.closest('#postlist .post.row'); if (row) openPost(row.dataset.post);
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { drawer.classList.remove('on'); $('qres').classList.remove('on'); }
    const row = e.target.closest && e.target.closest('#postlist .post.row'); if (row && e.key === 'Enter') openPost(row.dataset.post); });
  // search: case id or place
  const q = $('q'), qres = $('qres');
  function results(t) {
    t = t.trim().toLowerCase(); if (!t) return [];
    const out = SIM.POSTS.filter((p) => p.name.toLowerCase().includes(t)).map((p) => ({ label: 'Post ' + p.name, go: () => openPost(p.id) }));
    cloudCases().filter((c) => c.id.toLowerCase().startsWith(t)).slice(0, 8).forEach((c) => out.push({ label: 'Case ' + c.id + ' · ' + PRL[c.priority] + ' · ' + PLACE(c.post) + (c.open ? '' : ' · reached'), go: () => openCase(c.post, c.id) }));
    return out.slice(0, 9);
  }
  let rs = [];
  q.addEventListener('input', () => { rs = results(q.value); qres.innerHTML = rs.length ? rs.map((x, i) => '<div data-i="' + i + '"' + (i ? '' : ' class="sel"') + '>' + esc(x.label) + '</div>').join('') : (q.value ? '<div>No match</div>' : ''); qres.classList.toggle('on', !!q.value); });
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter' && rs[0]) { rs[0].go(); qres.classList.remove('on'); } });
  qres.addEventListener('click', (e) => { const d = e.target.closest('[data-i]'); if (d) { rs[+d.dataset.i].go(); qres.classList.remove('on'); } });
  document.addEventListener('click', (e) => { if (!e.target.closest('.search')) qres.classList.remove('on'); });

  // ---------- the live case: one real case traced watch → phone → Sinzig command post → HQ ----------
  const CC_BASE = (window.CAIRN_LIVE_FEED_URL || 'http://localhost:8001/api/hq_feed').replace(/\/api\/hq_feed$/, '');
  function liveCase() {
    const f = SIM.LIVE.raw; if (!f) return null;
    const cs = (f.cases || []).filter((c) => c.channel !== 'sim' && !c.simulated);
    // the demo case is the real watch case; judge devices (virtual) only if there is no watch case
    return cs.sort((a, b) => (a.state === 'closed') - (b.state === 'closed') || (a.channel !== 'watch') - (b.channel !== 'watch') || a.priority - b.priority)[0] || null;
  }
  const STATE = { open: 'open', assigned: 'team assigned', reached: 'reached by a team', closed: 'closed' };
  function liveBar() {
    let el = $('livecase'); if (!el) return;
    const c = liveCase();
    if (!c) { setH(el, ''); el.style.display = 'none'; return; }
    el.style.display = '';
    const link = SIM.LIVE.link === 'on' ? 'Sinzig link on' : 'Sinzig link off · HQ shows the last data it received';
    setH(el, '<b>LIVE ' + esc((c.label || ('Case ' + c.id + ' · Sinzig')).toUpperCase()) + '</b> · ' + prTag(c.priority) + ' ' + esc(PRL[c.priority]) + ' · ' + esc(STATE[c.state] || c.state) +
      (c.needs_human ? ' · awaiting a decision at Sinzig' : '') + ' · last signal ' + (c.last_seen_s != null ? c.last_seen_s + ' s ago' : '–') + ' · <span class="muted">' + esc(link) + '</span>' +
      ' <button class="btn pri" type="button" data-journey="' + esc(c.id) + '">Case journey ▸</button>' +
      ((SIM.LIVE.raw.cases || []).filter((x) => x.channel !== 'sim' && !x.simulated && x.id !== c.id && x.state !== 'closed')
        .map((x) => ' <button class="btn" type="button" data-journey="' + esc(x.id) + '">' + esc(x.id) + (x.channel === 'virtual' ? ' (judge device)' : '') + ' ▸</button>').join('')));
  }
  setInterval(liveBar, 2000);
  const LANE = (by) => /watch/i.test(by || '') ? 'Watch' : /phone|street|rescuer|team/i.test(by || '') ? 'Rescuer phone / team' : /HQ/.test(by || '') ? 'HQ' : 'Sinzig command post';
  async function openJourney(id) {
    const drawer = drawerEl();
    drawer.innerHTML = '<h3>Case journey · ' + esc(id) + '<button class="btn" data-hq="closedrawer" type="button">Close</button></h3><p class="muted">Loading…</p>'; drawer.classList.add('on');
    let cc = null, hq = { hops: [] };
    try { const r = await fetch(CC_BASE + '/api/hq_case/' + encodeURIComponent(id), { cache: 'no-store' }); if (r.ok) cc = await r.json(); } catch (e) { /* CC unreachable */ }
    try { hq = await (await fetch(API + '/api/live_case/' + encodeURIComponent(id), { cache: 'no-store' })).json(); } catch (e) { /* ignore */ }
    // the command centre's journey travels in its feed (journey:[{step,ts,by}]); a separate endpoint is used if present
    const fc = ((SIM.LIVE.raw || {}).cases || []).find((c) => c.id === id);
    const STEP = { found: 'Found', triaged: 'Triaged by the local AI', escalated: 'Escalated to a human', hq_request: 'HQ request received at Sinzig',
      decision: 'Sinzig operator decided', task: 'Team assigned', accepted: 'Team accepted · on the way', declined: 'Declined', done: 'Reached by the team · done', sos: 'SOS pressed on the watch' };
    const toHop = (j) => ({ t: j.ts, hop: j.step, by: j.by || '', text: (STEP[j.step] || j.step) + (j.text ? ': ' + j.text : '') + (j.by ? ' · ' + j.by : '') });
    // current incident only: the post sends earlier incidents in previous_journeys; older feeds keep them inline, so split at the last 'found'
    let cur = fc && fc.journey ? fc.journey.slice().sort((a, b) => (a.ts || 0) - (b.ts || 0)) : [];
    const prev = (fc && fc.previous_journeys ? fc.previous_journeys.slice() : []);
    const cut = cur.map((h) => h.step).lastIndexOf('found');
    if (cut > 0) { prev.push({ closed_ts: cur[cut - 1].ts, journey: cur.slice(0, cut) }); cur = cur.slice(cut); }
    const t0 = cur.length ? cur[0].ts : 0;
    const ccHops = cc && cc.hops ? cc.hops.filter((h) => !t0 || (h.t || 0) >= t0) : cur.map(toHop);
    if (ccHops.length) cc = cc || { hops: ccHops };
    const hops = ccHops.concat((hq.hops || []).filter((h) => !t0 || (h.t || 0) >= t0)).sort((a, b) => (a.t || 0) - (b.t || 0));
    const earlier = prev.map((p) => '<details class="earlier"><summary class="muted">Earlier incident · closed ' + (p.closed_ts ? hm(p.closed_ts) : '–') + ' ▸</summary><ol class="journey">' +
      (p.journey || []).map(toHop).map((h) => '<li class="' + esc(h.hop || '') + '"><b>' + (h.t ? hm(h.t) : '') + '</b><span class="lane">' + esc(LANE(h.by)) + '</span>' + esc(h.text) + '</li>').join('') + '</ol></details>').join('');
    const fb = !ccHops.length ? feedTimeline(id) : null;
    const rows = hops.length ? hops.map((h) => '<li class="' + esc(h.hop || '') + '"><b>' + (h.t ? hm(h.t) : '') + '</b><span class="lane">' + esc(LANE(h.by)) + '</span>' + esc(h.text) + '</li>').join('') : '';
    drawer.innerHTML = '<h3>Case journey · ' + esc(id) + ' <span class="livetag">LIVE</span><button class="btn" data-hq="closedrawer" type="button">Close</button></h3>' +
      '<p class="facts">One real case, traced from the victim\u2019s watch to the rescuer\u2019s phone, the Sinzig command post and HQ. Real local time.</p>' +
      '<ol class="journey">' + rows + (fb ? fb.timeline.map((e) => '<li class="' + esc(e.kind) + '"><b>' + (e.t ? hm(e.t) : '') + '</b><span class="lane">Sinzig command post</span>' + esc(e.text) + '</li>').join('') : '') + '</ol>' + earlier +
      (!cc ? '<p class="muted" style="font-size:12px">The command post\u2019s detailed hops appear here once its case-journey endpoint answers.</p>' : '') +
      '<p class="muted" style="font-size:12px">Structured facts only: no names, voice or transcripts leave the post.</p>';
  }
  document.addEventListener('click', (e) => { const j = e.target.closest('[data-journey]'); if (j) openJourney(j.dataset.journey); });

  window.CAIRN_HQ = { drawZones, panel, drawProposals, openPost, openCase, openJourney, liveCase };
  panel(SIM.getSim());
})();
