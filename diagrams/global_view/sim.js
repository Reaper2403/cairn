/* CAIRN Global View - SIMULATED DATA. Deterministic seed, self-contained, no live services.
   Palette A "Control Room Graphite" (ISA-101 grey-first: colour only for abnormal states). */
(function () {
  'use strict';
  const C = { bg: '#161616', s1: '#1f1f1f', s2: '#2a2a2a', border: '#393939', fg: '#f4f4f4', fg2: '#c6c6c6', muted: '#8d8d8d',
    accent: '#78a9ff', land: '#1c1c1c', water: '#2b3440', labels: '#8d8d8d', p1: '#ff5c5c', p2: '#f1c21b', p3: '#42be65', team: '#4589ff', off: '#6f6f6f',
    series: ['#78a9ff', '#be95ff', '#3ddbd9', '#ff7eb6'] };
  const FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif';

  // ---------- seeded RNG ----------
  let seed = 20210714;
  const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  const expo = (m) => -Math.log(1 - rnd()) * m;

  const T_END = 360, T0 = 6 * 60, START = 235;
  const HQ = { name: 'Kreis Ahrweiler', lat: 50.5745, lng: 7.0950 };
  const POSTS = [
    { id: 'cc-1', name: 'Altenahr', lat: 50.5160, lng: 6.9880, n: 88, teams: ['A', 'B'], rate: 140, on: [[0, 22], [95, 140], [250, 360]], lab: [-10, 44] },
    { id: 'cc-2', name: 'Mayschoß', lat: 50.5195, lng: 7.0130, n: 64, teams: ['C'], rate: 95, on: [[0, 60], [182, 360]], lab: [-70, -38] },
    { id: 'cc-3', name: 'Dernau', lat: 50.5355, lng: 7.0450, n: 102, teams: ['D', 'E', 'F'], rate: 190, on: [[38, 120], [200, 240], [300, 360]], lab: [16, -38] },
    { id: 'cc-4', name: 'Bad Neuenahr-Ahrweiler', lat: 50.5440, lng: 7.1130, n: 118, teams: ['G', 'H', 'J'], rate: 240, on: [[0, 150], [176, 360]], lab: [-70, -38] },
    { id: 'cc-5', name: 'Sinzig', lat: 50.5440, lng: 7.2470, n: 46, teams: ['K', 'L'], rate: 70, on: [[0, 30], [130, 360]], lab: [-40, 36] },
  ];
  const RIVER = [[50.509, 6.958], [50.512, 6.975], [50.516, 6.988], [50.512, 7.000], [50.519, 7.013], [50.527, 7.024], [50.535, 7.045], [50.539, 7.068], [50.545, 7.090], [50.544, 7.113], [50.547, 7.140], [50.551, 7.170], [50.548, 7.200], [50.545, 7.225], [50.544, 7.247], [50.549, 7.266], [50.556, 7.284]];
  // Rhine: SSE -> NNW past Sinzig / Remagen
  const RHINE = [[50.490, 7.345], [50.512, 7.322], [50.535, 7.301], [50.556, 7.286], [50.573, 7.262], [50.586, 7.236], [50.600, 7.214]];
  const TOWNS = [['Remagen', 50.574, 7.232], ['Grafschaft', 50.585, 7.075], ['Rech', 50.519, 7.040]];
  const BASE_ROWS = 1184212;

  // ---------- generate victims ----------
  const victims = [];
  POSTS.forEach((p, pi) => {
    for (let i = 0; i < p.n; i++) {
      const r = rnd(), pr = r < 0.2 ? 1 : r < 0.55 ? 2 : 3;
      const tl = Math.pow(rnd(), 0.8) * 340;
      const ang = rnd() * 6.283, d = 0.0015 + Math.pow(rnd(), 0.7) * 0.011;
      victims.push({ post: pi, pr, tl, lat: p.lat + Math.sin(ang) * d * 0.55, lng: p.lng + Math.cos(ang) * d,
        contact: Math.min(18, expo(pr === 1 ? 2.6 : 4.2)), resolve: tl + 25 + expo(pr === 1 ? 45 : 75),
        dec: rnd() < 0.58 ? 'A0' : rnd() < 0.7 ? 'A1' : 'A2' });
    }
    p.teamPos = p.teams.map(() => ({ a: rnd() * 6.28, s: 0.3 + rnd() * 0.5 }));
  });

  // ---------- live post (cc-5 Sinzig): real feed per COMMAND §14.6, cairn.hq.v1 ----------
  const LIVE_IDX = 4;
  const ANCHOR = window.CAIRN_LIVE_ANCHOR || { lat: 50.5445, lng: 7.2470, label: 'Care home (scenario)' };
  const MOCK = /[?&]mockfeed=1/.test(location.search);
  const FEED_URL = MOCK ? 'mock_feed.json' : (window.CAIRN_LIVE_FEED_URL || 'http://localhost:8001/api/hq_feed');
  const LIVE = { status: 'pending', data: null, err: '' };
  function hashId(id) { let h = 2166136261; for (const ch of String(id)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  // ONE definition of the live post's numbers, used by every panel (same rule as laptop/hq/tools_ch.py → Gemini input)
  const liveOpen = (c) => c.state !== 'closed' && c.state !== 'reached';
  // Each live case reduced to its CURRENT incident (same rule as laptop/hq/tools_ch.py _current_incident): earlier
  // incidents go to previous_journeys, contact comes from this incident only, a case with a team on the way needs no decision,
  // and a team named in such a case's task hop is busy. Every panel and the Gemini input then read the same state.
  const TEAM_STATES = ['assigned', 'accepted', 'en_route', 'on_way', 'on_scene'], TEAM_STEPS = ['task', 'approved', 'assigned', 'accepted', 'on_way', 'en_route'];
  const CONTACT_STEPS = ['contact', 'answered', 'answer', 'reply', 'contacted'];
  function normFeed(f) {
    if (!f || !f.cases) return f;
    const now = f.ts || Date.now() / 1000, onTask = new Set();
    const cases = f.cases.map((c0) => {
      const c = Object.assign({}, c0);
      let j = (c.journey || []).slice().sort((a, b) => (a.ts || 0) - (b.ts || 0));
      const prev = (c.previous_journeys || []).slice(), cut = j.map((h) => h.step).lastIndexOf('found');
      if (cut > 0) { prev.push({ closed_ts: j[cut - 1].ts, journey: j.slice(0, cut) }); j = j.slice(cut); }
      c.journey = j; c.previous_journeys = prev;
      const start = j.length ? j[0].ts : null, ch = j.filter((h) => CONTACT_STEPS.includes(h.step));
      if (ch.length && start) c.first_contact_s = ch[0].ts - start;
      else if (start && c.first_contact_s != null && now - c.first_contact_s < start - 5 && c.last_answer_s == null) c.first_contact_s = null;
      const team = TEAM_STATES.includes(c.state) || j.some((h) => TEAM_STEPS.includes(h.step));
      c.team_on_way = team; c.needs_human = !!c.needs_human && !team;
      if (team && liveOpen(c)) j.filter((h) => TEAM_STEPS.includes(h.step)).forEach((h) => ((h.text || '') + ' ' + (h.by || '')).replace(/team\s*(\w+)/gi, (m, id) => onTask.add(String(id))));
      return c;
    });
    const teams = (f.teams || []).map((t) => (onTask.has(String(t.id)) && t.status !== 'busy' ? Object.assign({}, t, { status: 'busy' }) : t));
    const o = cases.filter(liveOpen), kpis = Object.assign({}, f.kpis || {}, { needs_human: o.filter((c) => c.needs_human).length,
      p1_waiting_no_team: o.filter((c) => c.priority === 1 && !c.team_on_way).length, teams_free: teams.filter((t) => t.status === 'free').length });
    return Object.assign({}, f, { cases, teams, kpis, needs_human: kpis.needs_human, p1_waiting_no_team: kpis.p1_waiting_no_team });
  }
  function liveDerived(L) {
    if (!L) return null;
    const cs = L.cases || [], o = cs.filter(liveOpen), tm = L.teams || [], K = L.kpis || {};
    const pick = (k) => (L[k] != null ? L[k] : K[k] != null ? K[k] : null);   // CC puts these in kpis
    return { cases: cs, open: o, p1: o.filter((c) => c.priority === 1).length, free: tm.filter((t) => t.status === 'free').length, nteams: tm.length,
      busy: tm.filter((t) => t.status === 'busy').length, needs: pick('needs_human') != null ? pick('needs_human') : o.filter((c) => c.needs_human).length,
      p1wait: pick('p1_waiting_no_team') };
  }
  function liveCases() {
    if (LIVE.status !== 'ok') return [];
    const cs = (LIVE.data.cases || []).slice();
    const rank = (c) => c.priority * 10 - (c.needs_human ? 2 : 0) - (c.channel === 'watch' ? 1 : 0);
    const first = cs.filter(liveOpen).sort((a, b) => rank(a) - rank(b))[0];
    return cs.map((c) => {
      let lat = ANCHOR.lat, lng = ANCHOR.lng;
      if (c !== first) { const h = hashId(c.id), ang = (h % 360) * Math.PI / 180, d = 40 + (h >>> 9) % 110; // metres, <= 150
        lat += Math.sin(ang) * d / 111320; lng += Math.cos(ang) * d / (111320 * Math.cos(lat * Math.PI / 180)); }
      return { live: true, sim: c.channel === 'sim' || !!c.simulated, id: c.id, post: LIVE_IDX, pr: c.priority, lat, lng, open: liveOpen(c),
        contact: (c.first_contact_s || 0) / 60, needs: !!c.needs_human };
    });
  }
  function diffLive(prev, cur) {
    if (!prev || !window.CAIRN_TICK) return;
    const pm = new Map((prev.cases || []).map((c) => [c.id, c])); let nw = 0, p1 = 0, up = 0, done = 0;
    (cur.cases || []).forEach((c) => { const p = pm.get(c.id);
      if (!p) { if (liveOpen(c)) { nw++; if (c.priority === 1) p1++; } } else if (liveOpen(p) && !liveOpen(c)) done++; else if (c.priority < p.priority) up++; });
    if (p1) CAIRN_TICK('+' + p1 + ' life-threatening at Sinzig (live)', 'p1');
    if (nw - p1 > 0) CAIRN_TICK('+' + (nw - p1) + ' newly found at Sinzig (live)', '');
    if (up) CAIRN_TICK(up + ' case' + (up > 1 ? 's' : '') + ' at Sinzig now more urgent (live)', 'p1');
    if (done) CAIRN_TICK(done + ' reached by a team at Sinzig (live)', 'ok');
  }
  async function pollFeed() {
    try {
      const r = await fetch(FEED_URL, { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      let j = await r.json();
      if (j.schema !== 'cairn.hq.v1') throw new Error('schema ' + j.schema);
      // offline-first: HQ only "receives" the post's data while the post's HQ link (uplink) is on; otherwise it keeps the last copy
      j = normFeed(j);
      LIVE.raw = j; LIVE.reach = true; LIVE.link = j.uplink ? 'on' : 'off'; LIVE.at = Date.now();
      if (j.uplink) { diffLive(LIVE.data, j); LIVE.data = j; LIVE.upAt = Date.now(); }
      LIVE.status = LIVE.data ? 'ok' : 'offline';
    } catch (e) { LIVE.reach = false; LIVE.link = 'unknown'; LIVE.err = String(e.message || e); LIVE.status = LIVE.data ? 'ok' : 'offline'; }
  }
  pollFeed(); setInterval(pollFeed, 5000);

  // ---------- real HQ valley (GLOBAL §6; laptop/hq /api/valley from ClickHouse Cloud). cc-1..cc-4 there are SIMULATED posts ----------
  const VALLEY_URL = window.CAIRN_VALLEY_URL || (window.CAIRN_HQ_URL || 'http://localhost:8010/api/hq_state').replace(/hq_state$/, 'valley');
  const FORCE_SIM = /[?&]sim=1/.test(location.search);
  const VAL = { status: 'pending', data: null, t0: null };
  async function pollValley() {
    if (FORCE_SIM) { VAL.status = 'off'; return; }
    try {
      const r = await fetch(VALLEY_URL, { cache: 'no-store' }); if (!r.ok) throw 0;
      const j = await r.json();
      if (j.schema !== 'cairn.hqvalley.v1' || !j.uplink || !(j.posts || []).some((p) => p.has_data)) throw 0;
      diffValley(j); VAL.data = j; VAL.status = 'ok';
    } catch (e) { VAL.status = 'offline'; VAL.data = null; }
  }
  // ---------- live change detection → map effects + event ticker (every effect = a real change in the synced data) ----------
  const FX = [], TICK = [];
  let prevCases = null;
  const hhmm = () => { const d = new Date(); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
  function tick(text, kind) {
    TICK.unshift({ text: hhmm() + '  ' + text, kind }); TICK.length = Math.min(TICK.length, 7);
    const el = document.getElementById('ticker'); if (!el) return;
    el.innerHTML = TICK.map((t) => '<div class="tk ' + t.kind + '">' + t.text.replace(/[&<>]/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[ch])) + '</div>').join('');
  }
  window.CAIRN_TICK = tick;
  function diffValley(j) {
    const now = performance.now(), cur = new Map(j.cases.map((c) => [c.post + '/' + c.id, c]));
    if (prevCases) {
      const per = {};
      cur.forEach((c, k) => {
        const p = prevCases.get(k), b = per[c.post] = per[c.post] || { n: 0, p1: 0, up: [], done: [] };
        if (!p) { if (c.open) { b.n++; if (c.priority === 1) b.p1++; if (FX.length < 80) FX.push({ k: 'new', lat: c.lat, lng: c.lng, pr: c.priority, start: now + Math.random() * 1500 }); } }
        else if (p.open && !c.open) { b.done.push(c.id); FX.push({ k: 'reached', lat: c.lat, lng: c.lng, start: now + Math.random() * 1500 }); }
        else if (c.open && c.priority < p.priority) { b.up.push(c.id + '→P' + c.priority); FX.push({ k: 'up', lat: c.lat, lng: c.lng, pr: c.priority, start: now + Math.random() * 1500 }); }
      });
      Object.entries(per).forEach(([post, b]) => {
        const sim = (j.posts.find((x) => x.post === post) || {}).simulated ? ' (simulated)' : '';
        const nm = placeOf(post) + sim;
        if (b.p1) tick('+' + b.p1 + ' life-threatening at ' + nm, 'p1');
        if (b.n - b.p1 > 0) tick('+' + (b.n - b.p1) + ' newly found at ' + nm, '');
        if (b.up.length) tick(b.up.length + ' case' + (b.up.length > 1 ? 's' : '') + ' at ' + nm + ' now more urgent', 'p1');
        if (b.done.length) tick(b.done.length + ' reached by a team at ' + nm, 'ok');
      });
    }
    prevCases = cur;
  }
  pollValley(); setInterval(pollValley, 10000);
  const liveMode = () => VAL.status === 'ok';
  let CUR_T0 = null;
  function liveSnapshot() {
    const d = VAL.data, now = Date.now() / 1000, L = LIVE.status === 'ok' ? LIVE.data : null;
    if (!VAL.t0) VAL.t0 = Math.floor(Math.min(now, ...d.cases.map((c) => c.first_ts)) / 900) * 900;
    const T0s = VAL.t0, t = (now - T0s) / 60; CUR_T0 = T0s;
    const lc = liveCases();
    const vs = d.cases.filter((c) => !(L && c.post === 'cc-5')).map((c) => ({ cloud: true, sim: c.simulated, id: c.id, post: POSTS.findIndex((p) => p.id === c.post),
      pr: c.priority, lat: c.lat, lng: c.lng, tl: (c.first_ts - T0s) / 60, resolve: c.open ? Infinity : (c.last_ts - T0s) / 60, open: c.open,
      contact: c.contact_min == null ? null : c.contact_min, needs: c.needs_human })).filter((v) => v.post >= 0);
    const seen = vs.concat(lc), open = seen.filter((v) => v.open);
    const per = POSTS.map((p, i) => {
      const vp = d.posts.find((x) => x.post === p.id) || {};
      if (i === LIVE_IDX && L) {
        const o = lc.filter((v) => v.open), tm = L.teams || [];
        return { live: true, liveOk: true, ...(({ cases, open, ...x }) => x)(liveDerived(L)), open: liveDerived(L).open.length,
          on: LIVE.link === 'on', ago: LIVE.link === 'on' ? 0 : Math.round((Date.now() - (LIVE.upAt || Date.now())) / 60000), linkOff: LIVE.link !== 'on', upAt: LIVE.upAt, rows: vp.rows || 0 };
      }
      const age = vp.last_sync_age_min;
      return { cloud: true, sim: !!vp.simulated, live: i === LIVE_IDX, liveOk: false, p1: vp.p1_open || 0, open: open.filter((v) => v.post === i).length,
        busy: vp.teams_busy || 0, free: vp.teams_free || 0, nteams: (vp.teams || []).length, on: age != null && age < 5, needs: vp.needs_human || 0,
        ago: age == null ? null : Math.round(age), rows: vp.rows || 0, hasData: !!vp.has_data };
    });
    const ev = (d.rows_total || 0) + (L ? (L.kpis && L.kpis.events_total) || 0 : 0);
    return { live: true, t, T0s, ls: POSTS.map(() => 1e9), seen, open, ev, rows: d.rows_total || 0, per, qms: d.query_ms };
  }

  // ---------- state ----------
  const isOn = (p, t) => p === POSTS[4] ? LIVE.status === 'ok' : p.on.some(([a, b]) => t >= a && t < b);
  function lastSync(p, t) { let ls = -1; for (const [a, b] of p.on) { if (t >= b) ls = b; else if (t >= a) ls = t; } return ls; }
  const evAt = (p, ls) => ls < 0 ? 0 : Math.floor(p.rate * ls + 9 * Math.sin(ls / 7) + 40);
  const fmtClock = (m) => { if (CUR_T0) { const d = new Date((CUR_T0 + m * 60) * 1000); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); } const x = T0 + m; return String(Math.floor(x / 60) % 24).padStart(2, '0') + ':' + String(Math.floor(x % 60)).padStart(2, '0'); };
  const fmtN = (n) => n.toLocaleString('en-US');
  const placeOf = (id) => { const p = POSTS.find((x) => x.id === id); return p ? p.name : id; };
  // the ONE status used by the map, the table and the tooltips
  const hhmmOf = (ms) => { const d = new Date(ms); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
  function postState(st) {
    // p1_waiting_no_team = life-threatening cases with no team assigned yet (whether or not a team is free)
    if (st.p1wait) return { k: 'crit', text: st.p1wait + ' life-threatening waiting for a team' + (st.free ? ' · ' + st.free + ' free, awaiting decision' : ' · no free team') };
    if (st.live && st.liveOk) return st.linkOff ? { k: st.ago > 30 ? 'lost' : 'warn', text: 'Link off · last data ' + hhmmOf(st.upAt || Date.now()) }
      : (st.p1 && !st.free) ? { k: 'warn', text: 'Stretched · no free team for ' + st.p1 + ' P1' } : { k: 'ok', text: 'Connected' };
    if (st.live && LIVE.reach && LIVE.link === 'off') return { k: 'lost', text: 'Link off · no data yet' };
    if (st.ago == null) return { k: 'lost', text: 'No contact yet' };
    if (st.ago < 5) return (st.p1 && !st.free) ? { k: 'warn', text: 'Stretched · no free team for ' + st.p1 + ' P1' } : { k: 'ok', text: 'OK' };
    if (st.ago <= 30) return { k: 'warn', text: 'Last contact ' + st.ago + ' min ago' };
    return { k: 'lost', text: 'Out of contact ' + st.ago + ' min' };
  }
  function snapshot(t) {
    if (liveMode()) return liveSnapshot();
    CUR_T0 = null;
    const ls = POSTS.map((p) => lastSync(p, t));
    const lc = liveCases(), L = LIVE.status === 'ok' ? LIVE.data : null;
    const seen = victims.filter((v) => v.post !== LIVE_IDX && ls[v.post] >= v.tl).concat(lc);
    const open = seen.filter((v) => v.live ? v.open : v.resolve > ls[v.post]);
    const ev = POSTS.reduce((s, p, i) => s + (i === LIVE_IDX ? 0 : evAt(p, ls[i])), 0) + (L ? (L.kpis && L.kpis.events_total) || 0 : 0);
    const per = POSTS.map((p, i) => {
      if (i === LIVE_IDX) {
        const o = lc.filter((v) => v.open), tm = L ? L.teams || [] : [];
        const D = liveDerived(L) || { p1: 0, free: 0, nteams: 0, busy: 0, needs: 0, p1wait: null, open: [] };
        return { live: true, liveOk: !!L, p1: D.p1, open: D.open.length, busy: D.busy, free: D.free, nteams: D.nteams, needs: D.needs, p1wait: D.p1wait,
          on: !!L && LIVE.link === 'on', ago: L ? 0 : null, linkOff: LIVE.link !== 'on', upAt: LIVE.upAt };
      }
      const o = open.filter((v) => v.post === i), p1 = o.filter((v) => v.pr === 1).length;
      const busy = Math.min(p.teams.length, Math.ceil((p1 + o.filter((v) => v.pr === 2).length * 0.4) / 3));
      return { p1, open: o.length, busy, free: p.teams.length - busy, nteams: p.teams.length, on: isOn(p, t), ago: ls[i] < 0 ? null : Math.round(t - ls[i]) };
    });
    return { t, ls, seen, open, ev, rows: BASE_ROWS + ev, per };
  }

  // ---------- projection ----------
  const $ = (id) => document.getElementById(id);
  const overlay = $('overlay'), base = $('base'), octx = overlay.getContext('2d'), bctx = base.getContext('2d');
  let W = 0, H = 0; const DPR = window.devicePixelRatio || 1;
  const BB = { lat0: 50.497, lat1: 50.588, lng0: 6.968, lng1: 7.305 };
  const KLNG = Math.cos(50.54 * Math.PI / 180);
  let gproj = null, scale = 1;
  function project(lat, lng) {
    if (gproj) { const pt = gproj.fromLatLngToContainerPixel(new google.maps.LatLng(lat, lng)); return pt ? [pt.x, pt.y] : [-99, -99]; }
    const s = Math.min(W / ((BB.lng1 - BB.lng0) * KLNG), H / (BB.lat1 - BB.lat0)); scale = s;
    const ox = (W - (BB.lng1 - BB.lng0) * KLNG * s) / 2, oy = (H - (BB.lat1 - BB.lat0) * s) / 2;
    return [ox + (lng - BB.lng0) * KLNG * s, oy + (BB.lat1 - lat) * s];
  }
  function resize() {
    const r = overlay.getBoundingClientRect(); W = r.width; H = r.height;
    [overlay, base].forEach((c) => { c.width = W * DPR; c.height = H * DPR; c.getContext('2d').setTransform(DPR, 0, 0, DPR, 0, 0); });
    if (!gproj) drawBase();
  }
  function path(ctx, pts) { ctx.beginPath(); pts.forEach(([la, ln], i) => { const [x, y] = project(la, ln); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); }
  function drawBase() {
    const c = bctx; c.fillStyle = C.land; c.fillRect(0, 0, W, H);
    c.lineCap = c.lineJoin = 'round';
    // valley floor (slightly lighter land along the river)
    path(c, RIVER); c.strokeStyle = '#212121'; c.lineWidth = 46; c.stroke();
    // roads (B267 along the Ahr, B9 along the Rhine) as quiet grey lines
    path(c, RIVER.map(([a, b]) => [a + 0.0025, b])); c.strokeStyle = '#2e2e2e'; c.lineWidth = 2; c.stroke();
    path(c, RHINE.map(([a, b]) => [a, b - 0.012])); c.stroke();
    // water
    path(c, RHINE); c.strokeStyle = C.water; c.lineWidth = 12; c.stroke();
    path(c, RIVER); c.lineWidth = 4; c.stroke();
    // labels
    c.fillStyle = C.labels; c.font = 'italic 13px ' + FONT;
    let [x, y] = project(50.552, 7.168); c.fillText('Ahr', x, y - 10);
    [x, y] = project(50.522, 7.312); c.fillText('Rhein', x - 70, y - 30);
    c.font = '13px ' + FONT;
    TOWNS.forEach(([n, la, ln]) => { const [tx, ty] = project(la, ln); c.fillStyle = '#5a5a5a'; c.fillRect(tx - 2, ty - 2, 4, 4); c.fillStyle = C.labels; c.fillText(n, tx + 6, ty + 4); });
    // north arrow
    const nx = W - 32, ny = 40; c.fillStyle = C.fg2; c.beginPath(); c.moveTo(nx, ny - 14); c.lineTo(nx + 7, ny + 6); c.lineTo(nx, ny + 2); c.lineTo(nx - 7, ny + 6); c.closePath(); c.fill();
    c.font = '600 13px ' + FONT; c.textAlign = 'center'; c.fillText('N', nx, ny + 22); c.textAlign = 'left';
    // scale bar (2 km)
    const km = scale * (1 / 111.32), bx = W - 24 - km * 2, by = H - 34;
    c.strokeStyle = C.fg2; c.lineWidth = 1; c.beginPath(); c.moveTo(bx, by - 5); c.lineTo(bx, by); c.lineTo(bx + km * 2, by); c.lineTo(bx + km * 2, by - 5); c.moveTo(bx + km, by); c.lineTo(bx + km, by - 3); c.stroke();
    c.fillStyle = C.fg2; c.font = '13px ' + FONT; c.fillText('0', bx - 3, by - 8); c.fillText('2 km', bx + km * 2 - 14, by - 8);
    c.fillStyle = '#6f6f6f'; c.fillText('Stylised basemap · positions approximate · live positions illustrative', 12, 22);
  }

  // ---------- markers ----------
  function marker(c, pr, x, y, alpha) {
    c.globalAlpha = alpha;
    if (pr === 1) { c.fillStyle = C.p1; c.beginPath(); c.moveTo(x, y - 5); c.lineTo(x + 5, y + 4); c.lineTo(x - 5, y + 4); c.closePath(); c.fill(); }
    else if (pr === 2) { c.fillStyle = C.p2; c.beginPath(); c.moveTo(x, y - 4); c.lineTo(x + 4, y); c.lineTo(x, y + 4); c.lineTo(x - 4, y); c.closePath(); c.fill(); }
    else { c.fillStyle = C.p3; c.beginPath(); c.arc(x, y, 2.2, 0, 6.283); c.fill(); }
    c.globalAlpha = 1;
  }
  function markerLive(c, pr, x, y, real) {
    const k = 1.6; c.beginPath();
    if (pr === 1) { c.moveTo(x, y - 5 * k); c.lineTo(x + 5 * k, y + 4 * k); c.lineTo(x - 5 * k, y + 4 * k); c.closePath(); c.fillStyle = C.p1; }
    else if (pr === 2) { c.moveTo(x, y - 4 * k); c.lineTo(x + 4 * k, y); c.lineTo(x, y + 4 * k); c.lineTo(x - 4 * k, y); c.closePath(); c.fillStyle = C.p2; }
    else { c.arc(x, y, 3.2, 0, 6.283); c.fillStyle = C.p3; }
    c.fill(); if (real) { c.strokeStyle = '#ffffff'; c.lineWidth = 1.25; c.stroke(); }
  }
  const pulses = [];
  let gmapRef = null;
  const FOCUS = { on: false, ids: null, route: null, t: 0, key: null };
  const expanded = () => (!!gmapRef && gmapRef.getZoom() >= 13) || (FOCUS.on && !!FOCUS.ids);   // individual cases only when zoomed in; clusters per post otherwise
  function boxHit(b, list) { return list.some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]); }
  function drawFX(c, S, now) {
    // P1 urgency: a slow breathing halo on every open P1 case (only P1: grey-first rule)
    if (S.live && expanded()) S.open.forEach((v) => { if (v.pr !== 1 || v.live) return;
      const ph = ((now / 1800) + (hashId(v.id) % 100) / 100) % 1, [x, y] = project(v.lat, v.lng);
      c.globalAlpha = 0.5 * (1 - ph); c.strokeStyle = C.p1; c.lineWidth = 1; c.beginPath(); c.arc(x, y, 6 + ph * 9, 0, 6.283); c.stroke(); });
    c.globalAlpha = 1;
    for (let i = FX.length - 1; i >= 0; i--) {
      const f = FX[i], k = (now - f.start) / 2200; if (k < 0) continue; if (k > 1) { FX.splice(i, 1); continue; }
      const [x, y] = project(f.lat, f.lng), col = f.k === 'reached' ? C.p3 : f.pr === 1 ? C.p1 : f.pr === 2 ? C.p2 : C.fg2;
      c.strokeStyle = col; c.lineWidth = 2; c.globalAlpha = 1 - k;
      if (f.k === 'new') { c.beginPath(); c.arc(x, y, 4 + k * 26, 0, 6.283); c.stroke(); }
      else if (f.k === 'up') { [0, 0.35].forEach((o) => { const kk = Math.max(0, k - o); c.beginPath(); c.arc(x, y, 5 + kk * 22, 0, 6.283); c.stroke(); }); }
      else { c.beginPath(); c.arc(x, y, 24 - k * 18, 0, 6.283); c.stroke(); c.beginPath(); c.moveTo(x - 4, y); c.lineTo(x - 1, y + 3); c.lineTo(x + 5, y - 4); c.stroke(); }
    }
    c.globalAlpha = 1;
  }
  const LIVE_MARK = [];
  function c2(x, y, ph, cs) {
    const c = octx; c.strokeStyle = '#ffffff'; c.globalAlpha = 1 - ph; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 9 + ph * 16, 0, 6.283); c.stroke(); c.globalAlpha = 1;
    markerLive(c, cs.priority, x, y, true);
    c.font = '600 12px ' + FONT; const t = 'LIVE ' + cs.id, w = c.measureText(t).width;
    c.fillStyle = 'rgba(22,22,22,0.85)'; c.fillRect(x - w / 2 - 4, y - 30, w + 8, 16); c.fillStyle = '#ffffff'; c.textAlign = 'center'; c.fillText(t, x, y - 18); c.textAlign = 'left';
  }
  function drawOverlay(S, now) {
    const c = octx; c.clearRect(0, 0, W, H);
    const [hx, hy] = project(HQ.lat, HQ.lng);
    // closed cases faint, then open P3, P2, P1 on top
    const ord = [3, 2, 1];
    S.seen.forEach((v) => { if (!v.live && v.resolve <= S.ls[v.post]) { const [x, y] = project(v.lat, v.lng); c.fillStyle = '#3a3a3a'; c.fillRect(x - 1, y - 1, 2, 2); } });
    if (window.CAIRN_HQ) CAIRN_HQ.drawZones(c, project);
    const occupied = [];   // screen boxes already used (markers, bubbles, labels) for label collision handling
    const foc = FOCUS.on && FOCUS.ids, inF = (v) => foc && FOCUS.ids.has(POSTS[v.post].id + '/' + v.id);
    if (expanded() || !S.live) ord.forEach((pr) => S.open.forEach((v) => { if (v.pr === pr && !v.live) { const [x, y] = project(v.lat, v.lng); marker(c, pr, x, y, foc && !inF(v) ? 0.18 : 1); } }));
    if (foc) S.seen.forEach((v) => { if (!inF(v)) return; const [x, y] = project(v.lat, v.lng), ph = (now / 900) % 1;   // the focused cases: white rings
      marker(c, v.pr, x, y, 1); c.strokeStyle = '#ffffff'; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 8, 0, 6.283); c.stroke();
      c.globalAlpha = 1 - ph; c.beginPath(); c.arc(x, y, 8 + ph * 12, 0, 6.283); c.stroke(); c.globalAlpha = 1; });
    if (FOCUS.on && FOCUS.route) { const [a, b] = FOCUS.route.map(([la, ln]) => project(la, ln)), mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2 - 40;
      c.strokeStyle = '#be95ff'; c.lineWidth = 3; c.setLineDash([8, 6]); c.lineDashOffset = -now / 30; c.beginPath(); c.moveTo(a[0], a[1]); c.quadraticCurveTo(mx, my, b[0], b[1]); c.stroke(); c.setLineDash([]); }
    else POSTS.forEach((p, i) => {   // one count bubble per post: open cases, red arc = share life-threatening
      if (i === LIVE_IDX && LIVE.status === 'ok') return;
      const os = S.open.filter((v) => v.post === i && !v.live), n = os.length; if (!n) return;
      const p1 = os.filter((v) => v.pr === 1).length, [px, py] = project(p.lat, p.lng), r = 10 + Math.min(10, Math.sqrt(n) * 1.6);
      if (!occupied.posts) { occupied.posts = true; POSTS.forEach((q) => { const [qx, qy] = project(q.lat, q.lng); occupied.push([qx - 13, qy - 13, qx + 13, qy + 13]); }); }
      let x = px + 22, y = py - 18;
      for (const [dx, dy] of [[22, -18], [-22, -18], [22, 18], [-22, 18], [0, -32], [0, 32], [34, 0], [-34, 0]]) { const b = [px + dx - r, py + dy - r, px + dx + r, py + dy + r];
        if (!boxHit(b, occupied)) { x = px + dx; y = py + dy; break; } }
      c.fillStyle = 'rgba(31,31,31,0.92)'; c.beginPath(); c.arc(x, y, r, 0, 6.283); c.fill();
      c.lineWidth = 2; c.strokeStyle = '#525252'; c.beginPath(); c.arc(x, y, r, 0, 6.283); c.stroke();
      if (p1) { c.strokeStyle = C.p1; c.lineWidth = 3; c.beginPath(); c.arc(x, y, r, -Math.PI / 2, -Math.PI / 2 + 6.283 * p1 / n); c.stroke(); }
      c.fillStyle = C.fg; c.font = '600 12px ' + FONT; c.textAlign = 'center'; c.fillText(String(n), x, y + 4); c.textAlign = 'left';
      occupied.push([x - r - 2, y - r - 2, x + r + 2, y + r + 2]); p.bubble = { x, y, r, n, p1 };
    });
    if (window.CAIRN_HQ && CAIRN_HQ.drawProposals) CAIRN_HQ.drawProposals(c, project, now, S.live ? VAL.data : null);
    drawFX(c, S, now);
    // live post anchor + live cases (white outline = real; channel sim = plain)
    if (LIVE.status === 'ok' && document.getElementById('insettg') && document.getElementById('insettg').checked) {
      // inset: the live cases sit within 150 m of the anchor, too small at valley scale
      const [ax, ay] = project(ANCHOR.lat, ANCHOR.lng), bw = 230, bh = 170, bx = W - bw - 56, by = 24;
      c.strokeStyle = C.border; c.lineWidth = 1; c.beginPath(); c.moveTo(ax, ay - 12); c.lineTo(bx + bw / 2, by + bh); c.stroke();
      c.fillStyle = C.s1; c.fillRect(bx, by, bw, bh); c.strokeRect(bx + 0.5, by + 0.5, bw, bh);
      const cx = bx + bw / 2, cy = by + 96, mpp = 150 / 62; // 150 m -> 62 px
      c.strokeStyle = C.border; c.setLineDash([2, 3]); c.beginPath(); c.arc(cx, cy, 62, 0, 6.283); c.stroke(); c.setLineDash([]);
      c.fillStyle = '#333'; c.fillRect(cx - 10, cy - 7, 20, 14);
      c.fillStyle = C.fg; c.font = '600 13px ' + FONT; c.fillText(ANCHOR.label, bx + 10, by + 20);
      c.fillStyle = C.muted; c.font = '13px ' + FONT; c.fillText('cc-5 · 150 m ring', bx + 10, by + 37);
      ord.forEach((pr) => S.open.forEach((v) => { if (v.live && v.pr === pr) {
        const dx = (v.lng - ANCHOR.lng) * 111320 * Math.cos(ANCHOR.lat * Math.PI / 180) / mpp, dy = -(v.lat - ANCHOR.lat) * 111320 / mpp;
        markerLive(c, pr, cx + dx, cy + dy, !v.sim); } }));
    }
    // the live case(s): real watch/virtual cases at Sinzig, always visible, white ring + label (data HQ actually received)
    LIVE_MARK.length = 0;
    if (LIVE.data) (LIVE.data.cases || []).filter((c) => c.channel !== 'sim' && !c.simulated && c.state !== 'closed')
      .sort((a, b) => (a.channel !== 'watch') - (b.channel !== 'watch')).slice(0, 4).forEach((c, k) => {   // every real case; the watch case first
      const [ax, ay] = project(ANCHOR.lat, ANCHOR.lng), x = ax - 26 - k * 58, y = ay - 26 - (k % 2) * 30, ph = (now / 1400) % 1;
      c.__xy = [x, y]; LIVE_MARK.push({ id: c.id, x, y });
      c2(x, y, ph, c);
    });
    // teams (illustrative positions): only when zoomed in
    if (expanded() || !S.live) POSTS.forEach((p, pi) => (pi === LIVE_IDX ? (S.per[pi].liveOk ? p.teamPos.slice(0, S.per[pi].nteams) : []) : p.teamPos).forEach((tp) => {
      const a = tp.a + S.t * 0.02 * tp.s, d = 0.005;
      const [x, y] = project(p.lat + Math.sin(a) * d * 0.55, p.lng + Math.cos(a) * d);
      c.fillStyle = C.team; c.fillRect(x - 3.5, y - 3.5, 7, 7);
    }));
    // sync pulses: thin accent line post -> HQ, fading
    for (let i = pulses.length - 1; i >= 0; i--) {
      const pl = pulses[i], k = (now - pl.start) / 1600; if (k > 1.6) { pulses.splice(i, 1); continue; }
      const p = POSTS[pl.post], [x, y] = project(p.lat, p.lng), e = Math.min(1, k), fade = k > 1 ? 1 - (k - 1) / 0.6 : 1;
      c.globalAlpha = fade * 0.5; c.strokeStyle = C.accent; c.lineWidth = 1;
      c.beginPath(); c.moveTo(x, y); c.lineTo(x + (hx - x) * e, y + (hy - y) * e); c.stroke();
      c.globalAlpha = fade; c.fillStyle = C.accent;   // data packets: more rows = more packets
      const np = Math.min(8, 2 + Math.round(Math.log10(1 + pl.n) * 2));
      for (let q = 0; q < np; q++) { const u = (k * 1.25 - q * 0.09); if (u < 0 || u > 1) continue; c.beginPath(); c.arc(x + (hx - x) * u, y + (hy - y) * u, 2.6, 0, 6.283); c.fill(); }
      c.fillStyle = C.accent; c.font = '13px ' + FONT; c.fillText('+' + fmtN(pl.n) + ' events', (x + hx) / 2 + 8, (y + hy) / 2 - 4);
      c.globalAlpha = 1;
    }
    // posts
    POSTS.forEach((p, i) => {
      const [x, y] = project(p.lat, p.lng), st = S.per[i];
      c.fillStyle = C.s1; c.beginPath(); c.arc(x, y, 10, 0, 6.283); c.fill();
      const ps = postState(st); st.on = ps.k !== 'lost' && (st.ago != null && st.ago < 5 || (st.live && st.liveOk));
      c.lineWidth = 2; c.strokeStyle = st.live && st.on ? '#ffffff' : st.on ? C.fg2 : C.off; c.setLineDash(st.on ? [] : [3, 3]);
      c.beginPath(); c.arc(x, y, 10, 0, 6.283); c.stroke(); c.setLineDash([]);
      if (!st.on && st.ago != null) { const f = Math.min(1, st.ago / 30); c.strokeStyle = f >= 1 ? C.p2 : C.muted; c.lineWidth = 3;
        c.globalAlpha = f >= 1 ? 0.55 + 0.45 * Math.sin(now / 500) : 1; c.beginPath(); c.arc(x, y, 15, -Math.PI / 2, -Math.PI / 2 + f * 6.283); c.stroke(); c.globalAlpha = 1; }
      c.fillStyle = st.on ? C.fg : C.muted; c.font = '600 12px ' + FONT; c.textAlign = 'center'; c.fillText(String(i + 1), x, y + 4); c.textAlign = 'left';
      POSTS[i].screen = [x, y]; occupied.push([x - 16, y - 16, x + 16, y + 16]);
    });
    // HQ: icon only (details on hover)
    c.fillStyle = C.fg; c.fillRect(hx - 6, hy - 6, 12, 12); c.fillStyle = C.bg; c.fillRect(hx - 2, hy - 2, 4, 4);
    occupied.push([hx - 9, hy - 9, hx + 9, hy + 9]);
    // post names: one short line, placed where it collides with nothing, else dropped
    c.font = '600 13px ' + FONT;
    POSTS.map((p, i) => i).sort((a, b) => S.per[b].p1 - S.per[a].p1).forEach((i) => {
      const p = POSTS[i], st = S.per[i], [x, y] = p.screen, w = c.measureText(p.name).width, h = 14;
      const cands = [[x - w / 2, y + 30], [x - w / 2, y - 22], [x + 18, y + 18], [x - w - 18, y + 5], [x + 18, y - 8], [x - w - 18, y - 12]];
      for (const [lx, ly] of cands) { const bx = [lx - 3, ly - h + 1, lx + w + 3, ly + 4];
        if (boxHit(bx, occupied) || lx < 4 || lx + w > W - 4) continue;
        c.fillStyle = 'rgba(22,22,22,0.75)'; c.fillRect(bx[0], bx[1], bx[2] - bx[0], bx[3] - bx[1]);
        c.fillStyle = st.on ? C.fg : C.muted; c.fillText(p.name, lx, ly); occupied.push(bx); break; }
    });
  }

  // ---------- panels ----------
  const hist = [];
  $('sql').textContent = "-- ClickHouse Cloud, schema per COMMAND §13 + site\nCREATE TABLE cairn.events (\n  site String, event_id String, ts DateTime64(3),\n  node String, case_id String, kind String,\n  payload String, source String,\n  model_version String, version UInt64\n) ENGINE = SharedReplacingMergeTree(version)\nORDER BY (site, event_id);\n\n-- open P1 per post\nSELECT site, countIf(pr = 1) AS p1_open\nFROM (\n  SELECT site, case_id,\n    argMax(JSONExtractInt(payload,'priority'), version) AS pr\n  FROM cairn.events FINAL\n  WHERE kind IN ('facts','update')\n  GROUP BY site, case_id)\nGROUP BY site;\n\n-- last sync per post\nSELECT site, max(ts) FROM cairn.events FINAL\nWHERE kind = 'sync' GROUP BY site;";
  function delta(cur, key, t, fmt) {
    let ref = null; for (let i = hist.length - 1; i >= 0; i--) if (t - hist[i].t >= 30) { ref = hist[i][key]; break; }
    if (ref === null) return '';
    const d = cur - ref; return (d > 0 ? '+' : d < 0 ? '−' : '±') + fmt(Math.abs(d)) + ' in 30 min';
  }
  function updatePanels(S) {
    $('simclock').textContent = fmtClock(S.t);
    const withC = S.seen.filter((v) => v.contact != null);
    const c5 = withC.length ? Math.round(withC.filter((v) => v.contact < 5).length / withC.length * 100) : 0;
    const liveTxt = LIVE.status === 'ok' ? 'Sinzig is the live post' + (MOCK ? ' (mock feed)' : '') : 'Sinzig is the live post (feed offline right now)';
    $('banner').textContent = (S.live ? 'EXERCISE · 4 of 5 posts are simulated · ' + liveTxt : 'EXERCISE REPLAY · all figures simulated · ' + liveTxt);
    document.querySelector('.badge').textContent = S.live ? 'Updating every 10 s' : 'Replay · 60× speed';
    document.querySelector('.clock .muted').textContent = S.live ? 'local time' : 'replay time';
    document.querySelector('.tl').style.display = S.live ? 'none' : '';
    $('foot').textContent = 'Case positions are approximate (area of the street team that found them).';
    const p1 = S.per.reduce((a, x, i) => a + (i === LIVE_IDX ? x.p1 : 0), 0) + S.open.filter((v) => v.pr === 1 && !v.live).length, inContact = S.per.filter((x) => x.on).length;
    const cur = { t: S.t, loc: S.seen.length, p1, c5 };
    if (hist.length && (S.t < hist[hist.length - 1].t || hist[hist.length - 1].live !== !!S.live)) hist.length = 0;  // never mix sim and live history
    cur.live = !!S.live;
    if (!hist.length || S.t - hist[hist.length - 1].t > 1) hist.push(cur);
    const oldest = Math.max(0, ...S.per.filter((x) => x.ago != null && !(x.live && x.liveOk)).map((x) => x.ago));
    $('k-loc').textContent = fmtN(cur.loc); $('d-loc').textContent = S.live ? 'as of last sync · oldest post ' + oldest + ' min' : delta(cur.loc, 'loc', S.t, fmtN);
    $('k-p1').textContent = p1; $('d-p1').textContent = delta(p1, 'p1', S.t, String);
    $('k-c5').textContent = c5 + '%'; $('d-c5').textContent = withC.length + ' victims contacted so far';
    // changes in the last 15 min: newly found + reached by a team (from the synced case times)
    const t15 = S.t - 15, nNew = S.seen.filter((v) => v.tl >= t15).length, nDone = S.seen.filter((v) => !v.open && v.resolve >= t15 && v.resolve <= S.t).length;
    $('k-ev').textContent = fmtN(nNew + nDone); $('d-ev').textContent = nNew + ' newly found · ' + nDone + ' reached';
    $('k-posts').textContent = inContact + ' of ' + POSTS.length; $('d-posts').textContent = '';
    $('rows').textContent = fmtN(S.rows);
    $('qms').textContent = S.live ? S.qms + ' ms' : (38 + (S.rows % 23)) + ' ms';
    const order = POSTS.map((p, i) => i).sort((a, b) => { const A = S.per[a], B = S.per[b], ka = postState(A).k, kb = postState(B).k;
      return ((kb === 'crit') - (ka === 'crit')) || (B.p1 - A.p1) || ((kb === 'lost') - (ka === 'lost')) || ((B.ago || 0) - (A.ago || 0)); });
    const html = '<div class="post hdr"><span>Post</span><span>Status</span><span class="p" title="Life-threatening (P1) cases still open">Life-threatening</span><span class="p">Free teams</span><span class="p" title="Cases where the post’s AI asked a human operator to decide (e.g. a child, an unclear answer, no response)">Awaiting decision ⓘ</span></div>' + order.map((i) => {
      const p = POSTS[i], st = S.per[i], ps = postState(st);
      const tag = st.live ? (st.liveOk ? ' <span class="livetag">LIVE</span>' : ' <span class="simtag">live post</span>') : st.sim ? ' <span class="simtag">Simulated</span>' : '';
      return '<div class="post row ' + ps.k + '" data-post="' + p.id + '" tabindex="0"><span class="nm">' + p.name + tag + '</span><span class="ls">' + ps.text + '</span><span class="p' + (st.p1 ? ' hot' : '') + '">' + st.p1 +
        '</span><span class="p">' + (st.nteams ? st.free + ' of ' + st.nteams : '–') + '</span><span class="p">' + (st.needs || 0) + '</span></div>';
    }).join('');
    if ($('postlist').__h !== html) { $('postlist').innerHTML = html; $('postlist').__h = html; }
  }

  // ---------- HQ plan (simulated Gemini proposals from a template) ----------
  function plan(S) {
    const per = S.per.map((x, i) => Object.assign({ i, p: POSTS[i] }, x));
    const need = per.slice().sort((a, b) => (b.p1 - b.free * 3) - (a.p1 - a.free * 3));
    const give = per.slice().sort((a, b) => (b.free - b.p1 * 0.3) - (a.free - a.p1 * 0.3));
    const p1 = S.open.filter((v) => v.pr === 1).length, offl = per.filter((x) => !x.on);
    $('situation').textContent = fmtClock(S.t) + ' — ' + fmtN(S.seen.length) + ' people located, ' + p1 + ' P1 open; ' +
      (offl.length ? offl.length + ' post' + (offl.length > 1 ? 's' : '') + ' offline, figures there may be stale.' : 'all posts synced.');
    const a = need[0], b = give.find((x) => x.i !== a.i && x.free > 0) || give.find((x) => x.i !== a.i);
    const team = b.live ? (LIVE.data && (LIVE.data.teams.find((t) => t.status === 'free') || {}).id || '1') : b.p.teams[b.p.teams.length - 1];
    const stale = per.filter((x) => !x.live && !x.on && x.ago !== null).sort((x, y) => y.ago - x.ago)[0];
    const c2 = need[1];
    const nm = (x) => (x.live ? '' : '') + x.p.id + ' ' + x.p.name.replace('Bad Neuenahr-Ahrweiler', 'Bad Neuenahr');
    const ago = (x) => x.live ? (x.on ? 'live feed' : 'live feed offline') : x.on ? 'synced live' : x.ago === null ? 'never synced' : 'last sync ' + x.ago + ' min';
    const items = [
      { act: 'Move team ' + team + ' from ' + nm(b) + ' to ' + nm(a),
        why: a.p.id + ': ' + a.p1 + ' P1 open, ' + a.free + ' free team' + (a.free === 1 ? '' : 's') + ', ' + ago(a),
        eff: 'Expected: +' + Math.max(1, Math.round(a.p1 / 3)) + ' P1 reached per hour', conf: 0.74 },
      stale ? { act: 'Send satellite terminal to ' + nm(stale),
        why: 'No sync for ' + stale.ago + ' min; last known ' + stale.p1 + ' P1, ' + stale.open + ' open',
        eff: 'Expected: fresh picture in ~20 min', conf: 0.66 }
        : { act: 'Keep the uplink schedule unchanged', why: 'All posts syncing, backlog < 1 min', eff: 'Expected: no change', conf: 0.81 },
      { act: 'Next free team at ' + nm(c2) + ' → P1 queue',
        why: c2.p.id + ': ' + c2.p1 + ' P1 open, ' + c2.busy + '/' + c2.p.teams.length + ' teams busy',
        eff: 'Expected: −3 min to first P1 contact', conf: 0.58 },
    ];
    $('plan').innerHTML = items.map((it) => '<li><span class="act">' + it.act + '</span><span class="btns"><button class="btn pri" type="button">Approve</button><button class="btn" type="button">Dismiss</button></span>' +
      '<span class="why">Why: ' + it.why + '</span><span class="eff">' + it.eff + '</span></li>').join('');
  }

  // ---------- Google Charts (series hues only, never alarm colours) ----------
  let chartsReady = false; const CH = {};
  const AX = { textStyle: { color: C.muted, fontSize: 13, fontName: FONT }, gridlines: { color: '#2a2a2a' }, baselineColor: C.border, minorGridlines: { count: 0 } };
  const CB = { backgroundColor: 'transparent', fontName: FONT, chartArea: { left: 40, top: 8, right: 8, bottom: 26 }, legend: 'none',
    hAxis: Object.assign({}, AX, { gridlines: { color: 'transparent' } }), vAxis: AX, tooltip: { textStyle: { fontSize: 13 } } };
  const M = (o) => Object.assign({}, CB, o);
  function drawCharts(S) {
    if (!chartsReady) return;
    const G = google.visualization, rows = [];
    for (let b = 0; b <= Math.max(15, S.t); b += 15) {
      const located = S.seen.filter((v) => v.tl <= b).length, open = S.seen.filter((v) => v.tl <= b && v.resolve > b).length;
      rows.push([fmtClock(b), located, open]);
    }
    { const lc = S.seen.filter((v) => v.live), last = rows[rows.length - 1]; last[1] += lc.length; last[2] += lc.filter((v) => v.open).length;
    }
    CH.area.draw(G.arrayToDataTable([['t', 'Located (total)', 'Open now'], ...rows]), M({ colors: [C.series[0], C.series[1]], areaOpacity: 0.15, lineWidth: 1.5,
      legend: { position: 'top', alignment: 'end', textStyle: { color: C.fg2, fontSize: 13 } }, chartArea: { left: 40, top: 22, right: 8, bottom: 26 }, hAxis: Object.assign({}, CB.hAxis, { showTextEvery: 4 }) }));
    const bins = Array(10).fill(0); S.seen.forEach((v) => { if (v.contact != null) bins[Math.min(9, Math.floor(v.contact))]++; });
    CH.hist.draw(G.arrayToDataTable([['min', 'people', { role: 'style' }], ...bins.map((n, i) => [i === 9 ? '9+' : String(i), n, i < 5 ? C.series[0] : '#525252'])]),
      M({ bar: { groupWidth: '82%' }, vAxis: Object.assign({}, CB.vAxis, { title: 'cases', titleTextStyle: { color: C.muted, fontSize: 12, italic: false } }), hAxis: Object.assign({}, CB.hAxis, { title: 'minutes to first contact (target < 5)', titleTextStyle: { color: C.muted, fontSize: 13, italic: false } }), chartArea: { left: 56, top: 8, right: 8, bottom: 40 } }));
    const dc = { A0: 0, A1: 0, A2: 0 }; S.seen.forEach((v) => { if (v.dec) dc[v.dec]++; });
    if (LIVE.status === 'ok' && LIVE.data.decisions) ['A0', 'A1', 'A2'].forEach((k) => dc[k] += LIVE.data.decisions[k] || 0);
    if (CH.donut) CH.donut.draw(G.arrayToDataTable([['level', 'n'], ['A0 model alone', dc.A0], ['A1 human confirms', dc.A1], ['A2 human decides', dc.A2]]),
      Object.assign({}, CB, { pieHole: 0.62, colors: [C.series[0], C.series[1], C.series[2]], pieSliceBorderColor: C.s1, pieSliceText: 'none',
        chartArea: { left: 8, top: 4, right: 8, bottom: 4 }, legend: { position: 'right', alignment: 'center', textStyle: { color: C.fg2, fontSize: 13 } } }));
  }
  if (window.google && google.charts) {
    google.charts.load('current', { packages: ['corechart'] });
    google.charts.setOnLoadCallback(() => {
      const G = google.visualization;
      CH.area = new G.AreaChart($('c-area')); CH.hist = new G.ColumnChart($('c-hist')); if ($('c-donut')) CH.donut = new G.PieChart($('c-donut'));
      chartsReady = true; drawCharts(snapshot(simT));
    });
  } else ['c-area', 'c-hist'].forEach((id) => { $(id).innerHTML = '<div class="nochart">Google Charts unavailable (offline)</div>'; });

  // ---------- sparkline + schedule ----------
  const spark = [], sctx = $('spark').getContext('2d');
  function drawSpark() {
    const c = sctx, w = 160, h = 28; c.clearRect(0, 0, w, h);
    const mx = Math.max(10, ...spark); c.beginPath();
    spark.forEach((v, i) => { const x = i / 119 * w, y = h - 2 - v / mx * (h - 4); i ? c.lineTo(x, y) : c.moveTo(x, y); });
    c.strokeStyle = C.series[0]; c.lineWidth = 1.25; c.stroke();
  }
  const sched = $('sched'), schx = sched.getContext('2d');
  function drawSched(t) {
    const r = sched.getBoundingClientRect(), w = r.width, h = r.height;
    if (sched.width !== Math.round(w * DPR)) { sched.width = w * DPR; sched.height = h * DPR; }
    const c = schx; c.setTransform(DPR, 0, 0, DPR, 0, 0); c.clearRect(0, 0, w, h);
    const rh = h / POSTS.length;
    POSTS.forEach((p, i) => {
      const y = i * rh; c.fillStyle = C.s2; c.fillRect(0, y + 1, w, rh - 2);
      p.on.forEach(([a, b]) => { c.fillStyle = '#6f6f6f'; c.fillRect(a / T_END * w, y + 1, (b - a) / T_END * w, rh - 2); });
    });
    c.fillStyle = C.fg; c.fillRect(t / T_END * w - 1, 0, 2, h);
  }

  // ---------- loop ----------
  let lastS = null;
  const prevRows = POSTS.map(() => null), prevState = POSTS.map(() => null);
  let lastPanelWall = 0, lastLive = '', simT = START, playing = true, last = performance.now(), prevLs = POSTS.map((p) => lastSync(p, START)), prevEv = snapshot(START).ev, lastChart = 0, lastPlan = -99, sparkAcc = 0;
  const scrub = $('scrub');
  $('play').onclick = () => { playing = !playing; $('play').textContent = playing ? '❚❚' : '▶'; };
  scrub.oninput = () => { simT = +scrub.value; prevLs = POSTS.map((p) => lastSync(p, simT)); prevEv = snapshot(simT).ev; lastChart = 0; lastPlan = -99; };
  function frame(now) {
    const dt = Math.max(0, Math.min(0.1, (now - last) / 1000)); last = now;
    if (playing) { simT += dt; if (simT >= T_END) { simT = 0; prevLs = POSTS.map(() => -1); prevEv = 0; } scrub.value = simT; }
    const S = snapshot(simT); lastS = S;
    let jumped = false;
    if (S.live) POSTS.forEach((p, i) => { const r = S.per[i].rows || 0; if (prevRows[i] != null && r > prevRows[i]) { pulses.push({ post: i, start: now, n: r - prevRows[i] }); jumped = true; if (r - prevRows[i] > 200) tick(p.name + ' back in contact · ' + fmtN(r - prevRows[i]) + ' updates received', 'sync'); }
      const k = postState(S.per[i]).k; if (prevState[i] && prevState[i] !== 'lost' && k === 'lost') tick(p.name + ' lost contact (over 30 min)', 'p1'); prevState[i] = k; prevRows[i] = r; });
    else POSTS.forEach((p, i) => {
      if (S.ls[i] - prevLs[i] > 1.5) { pulses.push({ post: i, start: now, n: evAt(p, S.ls[i]) - evAt(p, prevLs[i]) }); jumped = true; }
      prevLs[i] = S.ls[i];
    });
    sparkAcc += dt;
    if (sparkAcc > 0.25) { spark.push(Math.max(0, (S.ev - prevEv) / sparkAcc)); if (spark.length > 120) spark.shift(); prevEv = S.ev; $('ingestnow').textContent = fmtN(Math.round(spark[spark.length - 1])) + ' rows/s'; sparkAcc = 0; drawSpark(); }
    updatePanels(S); drawOverlay(S, now); if (!S.live) drawSched(simT);
    if (jumped || now - lastChart > 3000) { drawCharts(S); lastChart = now; }
    if (jumped || Math.abs(simT - lastPlan) > 5 || LIVE.status !== lastLive || (S.live && now - lastPanelWall > 3000)) { (window.CAIRN_HQ ? CAIRN_HQ.panel(S) : plan(S)); lastPlan = simT; lastLive = LIVE.status; lastPanelWall = now; }
    requestAnimationFrame(frame);
  }

  // ---------- Google Maps (optional, only with a key in config.js) ----------
  const STYLE = [{ elementType: 'geometry', stylers: [{ color: C.land }] }, { elementType: 'labels.icon', stylers: [{ visibility: 'off' }] },
    { elementType: 'labels.text.fill', stylers: [{ color: C.labels }] }, { elementType: 'labels.text.stroke', stylers: [{ color: C.bg }] },
    { featureType: 'administrative', elementType: 'geometry.stroke', stylers: [{ color: '#393939' }] },
    { featureType: 'administrative.locality', elementType: 'labels.text.fill', stylers: [{ color: C.fg2 }] },
    { featureType: 'landscape.natural.terrain', elementType: 'geometry', stylers: [{ color: '#202020' }] },
    { featureType: 'landscape.man_made', elementType: 'geometry', stylers: [{ color: '#232323' }] },
    { featureType: 'poi', stylers: [{ visibility: 'off' }] }, { featureType: 'transit', stylers: [{ visibility: 'off' }] },
    { featureType: 'road', elementType: 'geometry', stylers: [{ color: '#2a2a2a' }] }, { featureType: 'road.highway', elementType: 'geometry', stylers: [{ color: '#333333' }] },
    { featureType: 'road', elementType: 'labels.text.fill', stylers: [{ color: '#6f6f6f' }] }, { featureType: 'road.local', elementType: 'labels', stylers: [{ visibility: 'off' }] },
    { featureType: 'water', elementType: 'geometry', stylers: [{ color: C.water }] }, { featureType: 'water', elementType: 'labels.text.fill', stylers: [{ color: '#5a6b80' }] },
    // keep the base map quiet: only town names, dim; no states, districts, neighbourhoods, road names
    { featureType: 'administrative.province', elementType: 'labels', stylers: [{ visibility: 'off' }] }, { featureType: 'administrative.neighborhood', stylers: [{ visibility: 'off' }] },
    { featureType: 'administrative.land_parcel', stylers: [{ visibility: 'off' }] }, { featureType: 'road', elementType: 'labels', stylers: [{ visibility: 'off' }] },
    { featureType: 'administrative.locality', elementType: 'labels.text.fill', stylers: [{ color: '#5f5f5f' }] }, { featureType: 'administrative.locality', elementType: 'labels.text.stroke', stylers: [{ color: '#161616' }, { weight: 3 }] }];
  window.__cairnMapsReady = function () {
    const el = $('map'); el.style.display = 'block'; base.style.display = 'none';
    const gmap = new google.maps.Map(el, { center: { lat: 50.540, lng: 7.115 }, zoom: 12, styles: STYLE, disableDefaultUI: true, zoomControl: true, scaleControl: true, mapTypeControl: true,
      mapTypeControlOptions: { mapTypeIds: ['roadmap', 'terrain', 'hybrid'], style: google.maps.MapTypeControlStyle.HORIZONTAL_BAR, position: google.maps.ControlPosition.TOP_LEFT }, backgroundColor: C.land, gestureHandling: 'greedy' });
    gmapRef = gmap;
    window.CAIRN_FIT = (poly) => { const b = new google.maps.LatLngBounds(); poly.forEach(([la, ln]) => b.extend({ lat: la, lng: ln })); gmap.fitBounds(b, 60); };
    // smooth focus: pan first, then zoom one step at a time (no jump cuts), padded so markers stay off the edges
    let anim = null;
    window.CAIRN_FOCUS = (pts, opts) => {
      opts = opts || {}; if (!pts || !pts.length) return;
      FOCUS.on = true; FOCUS.ids = opts.ids ? new Set(opts.ids) : null; FOCUS.route = opts.route || null; FOCUS.key = opts.key || null; FOCUS.t = performance.now();
      const b = new google.maps.LatLngBounds(); pts.forEach(([la, ln]) => b.extend({ lat: la, lng: ln }));
      if (pts.length === 1) { b.extend({ lat: pts[0][0] + 0.004, lng: pts[0][1] + 0.006 }); b.extend({ lat: pts[0][0] - 0.004, lng: pts[0][1] - 0.006 }); }
      smoothFit(b, Math.min(opts.maxZoom || 16, 16));
      const rb = document.getElementById('resetview'); if (rb) rb.hidden = false;
    };
    function smoothFit(b, maxZoom) {
      clearInterval(anim);
      const el = document.getElementById('map'), w = el.clientWidth - 160, h = el.clientHeight - 160, ne = b.getNorthEast(), sw = b.getSouthWest();
      const latF = (Math.log(Math.tan(Math.PI / 4 + ne.lat() * Math.PI / 360)) - Math.log(Math.tan(Math.PI / 4 + sw.lat() * Math.PI / 360))) / Math.PI;
      const lngF = (ne.lng() - sw.lng()) / 360, zLat = Math.log2(h / 256 / Math.max(latF, 1e-6)), zLng = Math.log2(w / 256 / Math.max(lngF, 1e-6));
      const target = Math.max(10, Math.min(maxZoom, Math.floor(Math.min(zLat, zLng))));
      gmap.panTo(b.getCenter());
      anim = setInterval(() => { const z = gmap.getZoom(); if (z === target) { clearInterval(anim); gmap.panTo(b.getCenter()); return; } gmap.setZoom(z + (target > z ? 1 : -1)); }, 260);
    }
    window.CAIRN_RESETVIEW = () => { FOCUS.on = false; FOCUS.ids = null; FOCUS.route = null; FOCUS.key = null; smoothFit(new google.maps.LatLngBounds({ lat: 50.508, lng: 6.975 }, { lat: 50.562, lng: 7.262 }), 12);
      const rb = document.getElementById('resetview'); if (rb) rb.hidden = true; };
    const fit = () => { gmap.fitBounds({ south: 50.508, west: 6.975, north: 50.562, east: 7.262 }, 12);
      google.maps.event.addListenerOnce(gmap, 'idle', () => { if (gmap.getZoom() < 11) { gmap.setZoom(11); gmap.setCenter({ lat: 50.535, lng: 7.09 }); } }); };
    fit(); let userMoved = false; gmap.addListener('dragstart', () => { userMoved = true; });
    window.addEventListener('resize', () => { if (!userMoved) fit(); });
    const ov = new google.maps.OverlayView(); ov.onAdd = () => {}; ov.onRemove = () => {}; ov.draw = () => { gproj = ov.getProjection(); }; ov.setMap(gmap);
  };
  window.CAIRN_SIM = { FOCUS, liveDerived, liveOpen, LIVE_MARK, POSTS, LIVE, LIVE_IDX, VAL, postState, placeOf, expanded, HQPOS: HQ, last: () => lastS, fmtClock, project, ANCHOR, getSim: () => snapshot(simT), redraw: () => { gproj && 0; } };
  window.addEventListener('resize', resize); resize();
  if (window.CAIRN_MAPS_KEY) {
    const s = document.createElement('script');
    s.src = 'https://maps.googleapis.com/maps/api/js?key=' + encodeURIComponent(window.CAIRN_MAPS_KEY) + '&language=en&region=DE&loading=async&callback=__cairnMapsReady';
    s.async = true; document.head.appendChild(s);
  }
  requestAnimationFrame(frame);
})();
