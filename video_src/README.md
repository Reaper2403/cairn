# Video build sources (2-min submission video)

Media (footage, photos, Gemini frames, music, renders) live in `assets/video/` (git-ignored) and are not committed.
- `map_src/`: four-layer map beat (OSM river geometry in `geo.json`, © OpenStreetMap contributors, ODbL); `mapgen.py` → `map.html`, `cap_map.py` captures frames over CDP.
- `gen/build_flow.py`: flow beat from the Gemini frames + overlays. `build_demo.py`: walk-around + phone footage + end/watch stills. `build_dash.py`: dashboard pans with callouts.
- `spoke_src/`: "which technology runs where", number cards, watch panel, end card (HTML with `render(t)`, captured by `gen/tools/cap_any.py`).
- `gen/tools/`: CDP capture helpers and the hook builder.
Paths in the scripts point at the author's local folders; adjust before re-running.
