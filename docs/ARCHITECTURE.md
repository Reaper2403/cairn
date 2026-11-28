# Architecture

Diagram: `diagrams/partner_map.png` (source `diagrams/partner_map.html`; re-render command in that section of `docs/PARTNERS.md`).

## Three tiers (each keeps working if the one above disappears)
| Tier | Device | Runs |
|---|---|---|
| Edge | **Victim watch**: Waveshare ESP32-S3-Touch-AMOLED-1.8 + Garmin Forerunner 165 heart rate (one device in the story) | Sensors, tiny on-device body-state model (planned), emergency UI, SOS/check logic, BLE beacon, Wi-Fi link on request, phrase clip playback (planned) |
| Near | **Rescuer phone = street node** (native Android app, `docs/layers/PHONE.md`, node `P1`, team `2`) | **All Bluetooth** (beacon scan, GATT link, activation), **hosts the 2.4 GHz hotspot**, UDP 4210 to watches, **HTTP :8000** for watch clips/history/phrases, ranked NEAR ME list, finder, push-to-talk, voice reports, rule-v1 Interpreter + mini-coordinator (later 0.8B / 2B models), store-and-forward to the command centre, rebroadcast of approved updates |
| Hub | **Command centre laptop** (MacBook Air M4, 16 GB; joins the phone's hotspot). **Spec: `docs/layers/COMMAND.md` (DRAFT)** + `diagrams/command_scope.png` | cc server **:8001** (FastAPI: `cairn.street.v1` `/ws/street/<node>`, dashboard `/` + `/ws/dash`, judges' virtual watches `/v/<code>` + `/ws/virtual/<id4>`), Coordinator **4B** via `llama-server` **:8080**, validator + rule fallback, autonomy A0/A1/A2 + approvals, case store (SQLite), scheduler, buddy log, local event log in **chDB** (embedded ClickHouse), **simulated victims/Team 1 (labelled SIM)**, manual **uplink switch** |
| Online only (global services, COMMAND §14; only the laptop goes online, only while the uplink switch is on) | Cloud | ClickHouse Cloud sync, Tavily official updates (allowlisted domains, human approval), Gemini `gemini-4-neon` (scoring baseline + live second opinion on P1; HQ summary ext), Vonage 2FA/SMS (ext) |

## Data flow
```
watch sensors → beacon v1 (BLE adverts) ──► rescuer phone (scan, RSSI band + trend)
rescuer "Link" → phone GATT HELLO + JOIN → watch joins the PHONE's hotspot → UDP 4210 two-way (watch ↔ phone)
watch clips/history → HTTP POST to phone :8000;  rescuer clips/phrases → watch GETs from phone :8000
victim/rescuer speech → VAD → speech-to-text (phone) → Interpreter (facts / report JSON)
phone ──cairn.street.v1 over ws://<laptop>:8001/ws/street/P1──► command centre (watch_event, snapshot, facts, report, clip …)
command centre → Coordinator 4B (tool calls) → tool_calls / case_view / task / update ──► phone
phone executes: play_phrase / ask_victim / set_checkin → watch commands; brief_team → MY TASK + TTS; update → show_update (SHOW,OFFICIAL)
command centre unreachable → phone's local mini-coordinator (rule-v1, later 2B), same tool-call format
every event → local chDB (laptop) → (uplink switch on) → ClickHouse Cloud
judge phone (field LAN) → http://<laptop>:8001/v/<code> → /ws/virtual/<id4> → same coordinator (channel virtual)
```

**Ports (no overlap in the demo):** the **phone** serves HTTP **:8000** to the watches (WATCH §8.4); the **laptop** serves the command centre on **ws :8001** and `llama-server` on **:8080**. `laptop/street_server.py` is only a stand-in for the phone's :8000 server when testing a watch without the phone. The laptop dashboard (`/`) and judges' virtual-watch page (`/v/<code>`, formerly "`/victim`") use the command-centre server (:8001), not :8000.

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

**Laptop link script (legacy dev tool; the phone replaces it in the demo):** `laptop/rescuer.py` (bleak). Scans for `Lifeline*`, writes JOIN with `LIFELINE_SSID`/`LIFELINE_PASS`, then a UDP prompt. Use `--skip-ble` if the watch is already on Wi-Fi. **The Mac and the watch must be on the same hotspot** (2.4 GHz; iPhone: "Maximize Compatibility" on).

## Planned components (not built)
- `laptop/cc/` command centre: **spec `docs/layers/COMMAND.md`** (tasks C1–C15). Summary: FastAPI on :8001, `cairn.street.v1` (PHONE.md §5, verbatim), case store, scheduler, Coordinator via `llama-server` :8080 with validator and rule fallback, dashboard `/`, judges' virtual watches `/v/<code>` (labelled "judge device"), simulated victims (labelled SIM). The rescuer UI is the native phone app, not a `/team` page.
- Phrase clip library on the watch flash (frozen IDs in WATCH §10, e.g. `HELP_COMING`, `MOVE_IF_HEAR`, `ARE_YOU_TRAPPED`, `RESCUERS_CLOSE`), generated by `laptop/tools/gen_phrases.py` (Gradium TTS) into the phone app's assets and pulled by the watch with `SYNCPHRASES`; played with `PLAY,<id>`.
- ClickHouse local (chDB) → Cloud sync (COMMAND §14.1): rows with `version > last_synced_version` inserted via `clickhouse-connect`, `ReplacingMergeTree` keyed on event ID, read with `FINAL`. This matches the judges' "cruise ship syncs on shore" hint.
- Tavily sync (COMMAND §14.2): allowlisted official domains only (dwd.de, warnung.bund.de, bbk.bund.de, local authority). Human approves an update before it's broadcast.
