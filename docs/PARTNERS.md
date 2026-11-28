# Partner technologies: status, keys, usage

Keys live in `.env` (git-ignored; template `.env.example`). **Never print, commit or paste key values.** To check a key, load `.env` in a subshell and print only HTTP codes. To add a slot, append with `printf >> .env`; don't read `.env` into the conversation.

| Partner | Role in CAIRN | Env vars | Status |
|---|---|---|---|
| **Distil Labs** (main track) | Coordinator + Interpreter models | CLI login (`distil auth`) | ✅ $200 credits, CLI + skills installed |
| **Gemini** (Google DeepMind) | `gemini-4-neon`: cloud baseline in the scores (COMMAND §16) + **live second opinion** on P1/`brief_team` decisions while the uplink is on (flag only, never executed; COMMAND §14.3) + HQ summary (extended). **HQ planner (GLOBAL.md):** situation fusion over ClickHouse data + official PDFs/images → risk zones and proposals (hero); audit-and-teach reviews of edge decisions → Distil top-ups. | `GEMINI_API_KEY`, `GEMINI_MODEL` | ✅ tested. Project "Big Berlin Hack-4323", Tier 3, on a burner Google account (separate Chrome profile) |
| **Gradium** | Voice: phrase clips for victims via `laptop/tools/gen_phrases.py` (English first, COMMAND §15), rescuer briefings later (browser speech now), Phonon/realtime operator voice extended | `GRADIUM_API_KEY` | ✅ key works. No custom voices yet; pick a catalogue `voice_id`. API: `POST https://api.gradium.ai/api/post/speech/tts`, header `x-api-key`, body needs exactly one of `voice` / `voice_id` / `voice_emb` |
| **Tavily** | Official-updates sync when the uplink is on (COMMAND §14.2): allowlist `dwd.de`, `warnung.bund.de`, `bbk.bund.de`, local authority; operator approves before the `update` broadcast | `TAVILY_API_KEY` | ✅ tested. Use `tavily-python` only; **don't** run Tavily's agent-setup skill (global installs, disables built-in search) |
| **ClickHouse** | Local event log in **chDB** (embedded, offline; COMMAND §13) → sync to ClickHouse Cloud when the uplink switch is on (§14.1). Matches the judges' "cruise ship syncs on shore" hint. | `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT` (8443), `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD` | ✅ tested. Service "My first service", GCP London, 1 replica, 8–16 GiB. $300 trial (to 29 Dec); the $400 promo is not applied, so ask ClickHouse staff on site |
| **Vonage** | Extended (COMMAND §14.4): 2FA on the operator dashboard at shift start + summary SMS when the uplink returns (side challenge: trigger → code via Vonage → verify → access) | `VONAGE_API_KEY`, `VONAGE_API_SECRET`, optional `VONAGE_APPLICATION_ID`, `VONAGE_PRIVATE_KEY_PATH` | ⚠️ **secret missing**. Deferred by the user. Event credit code is on the dashboard Resources tab |
| **Aikido** | Security scan of the public repo; screenshot goes in the submission | none (GitHub app) | ⏳ after the repo is on GitHub |

**Minimum rule:** at least 4 partner technologies. Planned: Distil + Gradium + Tavily + Gemini + ClickHouse (+ Vonage + Aikido).

Not partners:
- **Garmin** is only a heart-rate stand-in.
- **ElevenLabs** is plan B for voice clips only.

## Event links
- Dashboard (tracks, rules, credit codes): https://hackathons.techeurope.io/dashboard/hackathons/big-berlin-hack-350-builders-from-all-over-europe?tab=competition (and `?tab=resources`)
- The old form at forms.techeurope.io shows another event's tracks, so don't use it.
- Distil on site: Vineeth, Maciej, Lev (#distil-labs).

## Re-render the diagram
```bash
cd diagrams && "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --force-device-scale-factor=2 --window-size=1600,1000 --screenshot="$PWD/partner_map.png" "file://$PWD/partner_map.html"
```
