# Architecture

Diagram: `diagrams/partner_map.png` (source `diagrams/partner_map.html`; re-render command in that section of `docs/PARTNERS.md`).

## Three tiers (each keeps working if the one above disappears)
| Tier | Device | Runs |
|---|---|---|
| Edge | **Victim watch**: Waveshare ESP32-S3-Touch-AMOLED-1.8 + Garmin Forerunner 165 heart rate (one device in the story) | Sensors, tiny on-device body-state model (planned), emergency UI, SOS/check logic, BLE beacon, Wi-Fi link on request, phrase clip playback (planned) |
| Near | **Rescuer phone** (browser page served by the laptop) | Push-to-talk, ranked victim cards, contact/assign buttons. Later: Interpreter 0.8B, 2B fallback, BLE relay, rebroadcasting Tavily updates |
| Hub | **Command laptop** (MacBook Air M4, 16 GB) | Coordinator 4B via `llama-server`, case store, check-in scheduler, dashboard + "buddy log", local ClickHouse event log, speech in/out |
| Online only | Cloud | Vonage (2FA, SMS), Gemini Neon (baseline + online mode), Tavily (official updates), ClickHouse Cloud (incident log sync) |

## Data flow
```
watch sensors → on-watch state (1 byte) → BLE beacon ──► rescuer phone / laptop
rescuer "Contact" → BLE write JOIN → watch joins hotspot Wi-Fi → UDP 4210 two-way
victim speech → VAD → Distil-Whisper → Interpreter (facts JSON) ─┐
beacon state + facts + team status ─────────────────────────────┴► Coordinator (tool calls)
Coordinator → play_phrase / ask_victim → watch;  brief_team → rescuer phone (TTS)
every event → local ClickHouse → (uplink) → ClickHouse Cloud
```

## Implemented protocols (firmware `firmware/lifeline_watch_ui/`): CURRENT CODE
> **The target watch protocol is `docs/layers/WATCH.md` (FROZEN): beacon v1, `CAIRN-<id4>` naming, GATT `cmd/evt/info`, snapshot `cairn.watch.v1`.** This section describes what the code does *today*; the W tasks migrate it while keeping these legacy commands working.
**BLE (NimBLE 2.5):**
- The watch advertises as `Lifeline-17`, service `4c494645-0000-4000-8000-00000000aa00`.
- Write characteristic `…aa01` accepts `JOIN\n<ssid>\n<password>`. Credentials are kept in RAM only.
- The watch is **also a BLE central**: it connects to the Garmin HR service `0x180D` / characteristic `0x2A37` (heart rate only, no RR intervals).

**Wi-Fi/UDP (port 4210):**
- After joining, the watch broadcasts `HELLO,17,<ip>` every 1.5 s until any packet arrives. The sender becomes the "rescuer" (reply `ACK`).
- Watch → rescuer: `EVT,...` lines, plus `D,<screen>,hr=..,still_s=..,mic=..` once a second.
- Rescuer → watch: the same commands as serial.

**Serial (USB CDC, 115200):**
- In: `ASK <text>`, `MSG <text>`, `SOS`, `CHECK`, `CLEAR`, `STATUS`.
- Out:
  - `D,<ms>,ax,ay,az,gx,gy,gz,mic_rms,mic_peak,hr,screen,still_s` every 100 ms.
  - `EVT,<name>,...` on changes (screen, answer, impact, still_long, sos, link state, wifi_ip, wifi_fail, rescuer, status).

**Watch screens:**
- HOME: HR, motion, hold-SOS button.
- CHECK: "Are you OK?" plus a 20 s countdown that auto-triggers SOS.
- SOS: red pulse; hold 3 s to cancel.
- ASK: YES/NO.
- MSG: tap to close.
- Holding the BOOT button for 2 s also triggers SOS.
- Placeholder thresholds: still for 30 s triggers CHECK; more than 2.8 g triggers an impact CHECK.

**Laptop link script:** `laptop/rescuer.py` (bleak). Scans for `Lifeline*`, writes JOIN with `LIFELINE_SSID`/`LIFELINE_PASS`, then a UDP prompt. Use `--skip-ble` if the watch is already on Wi-Fi. **The Mac and the watch must be on the same hotspot** (2.4 GHz; iPhone: "Maximize Compatibility" on).

## Planned components (not built)
- `laptop/` backend (FastAPI): case store, event queue, check-in scheduler, Coordinator calls through `llama-server` (OpenAI-compatible API on :8080), validation of tool calls against the case store, a rule-based stub fallback, WebSocket pages `/dashboard`, `/team` (rescuer phone), `/victim` (judges' phones via QR).
- Phrase clip library on the watch flash (generated with Gradium TTS; IDs such as `HELP_COMING`, `TAP_IF_HEAR`, `ARE_YOU_TRAPPED`, `RESCUERS_CLOSE`), plus a `PLAY <id>` command.
- ClickHouse local → Cloud sync: `INSERT INTO FUNCTION remoteSecure(...) SELECT ... WHERE ts > last_sync`, with a `ReplacingMergeTree` keyed on event ID. This matches the judges' "cruise ship syncs on shore" hint.
- Tavily sync: allowlisted official domains only (dwd.de, warnung.bund.de, local authority). Human approves an update before it's broadcast.
