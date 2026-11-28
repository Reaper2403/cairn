// Copy to config.js (git-ignored) and fill in. Empty Maps key = built-in stylised valley map.
window.CAIRN_MAPS_KEY = "";
// Live post (cc-5 Sinzig): real CAIRN command-post feed, COMMAND.md §14.6 (schema cairn.hq.v1), polled every 5 s.
window.CAIRN_LIVE_FEED_URL = "http://localhost:8001/api/hq_feed";
// The feed has no coordinates: live cases are drawn around this narrative anchor (illustrative positions).
window.CAIRN_LIVE_ANCHOR = { lat: 50.5445, lng: 7.2470, label: "Care home (scenario)" };
// HQ API (GLOBAL.md §6, schema cairn.hqstate.v1), polled every 10 s. Unreachable = simulated zones/proposals.
window.CAIRN_HQ_URL = "http://localhost:8010/api/hq_state";
