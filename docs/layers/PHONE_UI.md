# Layer 2a — Rescuer phone (street node) UI · build spec for Jetpack Compose

Mockup: `diagrams/phone_ui/flows.html` (generator `diagrams/phone_ui/gen.py`). Target: Nothing Phone, Android 17, frames 393 × 852 dp.
Behaviour: `docs/layers/PHONE.md` (FROZEN; native Android app, as decided in `PROJECT.md`). If ever needed, the same layout maps 1:1 to a web page (dp → CSS px).

## 0. Rationale (short)
- **Glanceable while walking:** one ranked list, one number pair at the top ("3 need you · 5 on autopilot"), colour = priority, nothing else competes.
- **Gloved / wet hands:** every target ≥ 64 dp tall (primary ≥ 80 dp), 12 dp gaps, primary action always in the bottom thumb zone; no swipes required for anything critical (swipe is only a shortcut).
- **Night / outdoor:** true-dark background, high-contrast text (≥ 7:1 for body), saturated status colours only for meaning.
- **Trust:** every element shows where it came from (sensor, rule, Coordinator, Interpreter). Model output is suggestion, never auto-sent to a human without a rule allowing it.
- **Honesty:** proximity is bands + trend only (rubble/water make RSSI→metres misleading). No ETAs or minutes anywhere; never promise time to a victim.

## 1. Design tokens
| Token | Hex | Use |
|---|---|---|
| bg | `#0E1114` | screen background |
| surface | `#1A1F24` | cards, boxes |
| surfaceHi | `#263238` | chips, secondary buttons (`#37474F`) |
| text | `#E8EAED` | primary text |
| textDim | `#9AA0A6` | secondary text |
| p1 | `#FF5252` | priority 1, NEEDS YOU, alerts |
| p2 | `#FFB300` | priority 2, Activate dormant |
| p3 | `#66BB6A` | priority 3 |
| ok / go | `#00C853` | Start, Accept, Linked, Take over |
| radio | `#4FC3F7` / `#1E88E5` | bars, trend, finder |
| coord | `#AB47BC` (bg `#2A1236`, text `#E1BEE7`) | Coordinator content |
| interp | `#43A047` (chip bg `#1B5E20`, text `#81C784`) | Interpreter facts |
| offline | `#FFB74D` (bg `#3E2723`) | offline banner |
| talk | `#00ACC1` | TALK button |
| report | bg `#1C1E2B`, 2 dp outline `#9FA8DA`, text `#E8EAED` | REPORT button and mic (calm, not an alarm) |
| talkRec | fill `#123A40`, ring `#00ACC1` | Talk recording circle |

**Red (`#FF5252`) is reserved** for P1, NEEDS YOU and the stopped-responding alert. Nothing else is red.

**Source tag:** 6 dp dot at the start of a data value line, 8 dp gap to text. Only on data values, never on buttons, headers or labels. Hidden by a setting in field use; the purple/green tints stay. Blue `#2196F3` = sensor/radio, grey `#9E9E9E` = rule/timer, purple `#AB47BC` = Coordinator, green `#43A047` = Interpreter.

**Type (sp):** screen title 24/800 · victim id 22/800 monospace · alert id 64/900 monospace · big button 22–24/900 · card reason 15/400 · body 15 · meta 12–13 · section label 12/700 letter-spacing 1.
**Spacing:** 8 dp grid. Screen gutter 16 dp. Gap between cards 8 dp. One card style: `surface`, radius 16 dp, padding 12 × 16 dp. Section headers 12 sp caps, 12 dp above / 6 dp below.

## 2. Persistent chrome (identical on every screen)
- **Top app bar (72 dp):** optional back (32 dp), title 22 sp/800 left with a 13 sp subtitle under it; status chips right: `CMD` (green, `link.cmd.state`) or `OFFLINE` (amber), `HOTSPOT` (`hotspot.on`), phone battery. 1 dp divider `#1F262C`.
- **Bottom action area:** padding 16 dp, solid `bg`. One primary button 72 dp, radius 16, 22 sp/800. Optional secondary above it: 56 dp `surfaceHi`, 8 dp gap. **Exactly one primary action per screen.**
- Content scrolls between the two; nothing may sit under the bottom area (add bottom padding = area height).
- Haptics: long press start = 1 tick; alert = 3 × 300 ms; recording start/stop = tick.

## 3. Screens

### S1 START
- Header "CAIRN Street Node", sub `rescuer.id · team`.
- Box "Shift not started".
- System check list (each row 32 dp): `link.cmd.state` + `link.cmd.peer`, `hotspot.ssid/on`, `ble.scanner.ready`, `models.interpreter.loaded`, `phrases.langs`, `queue.size`.
- Info box: offline fallback explanation.
- Primary: **START SHIFT** (go, 80 dp). Disabled (surfaceHi) until BLE + hotspot ready; cmd link not required.
- States: checking (spinners) · ready · degraded (row amber, still startable).

### S2 NEAR ME (home)
- **Split header** (2 × 48 dp tiles): `count(cases where coordinator.needs_human || request_human open)` red tint / `count(autopilot)` grey. Tap filters list.
- Meta row: `scanner.heard_count`, `scanner.last_scan_age_s`; `sync.state`, `queue.size`.
- **Victim card** (3 lines only; secondary info lives in S4; LazyColumn, sorted by `coordinator.priority` then `snapshot.interaction.missed_checkins` desc, then band):
  - line 1: 6 dp left stripe + priority chip 18 sp (`coordinator.priority`) · `#id4` 26 sp monospace (`beacon.device_id`) · right: `NEEDS YOU` red badge (`coordinator.request_human` or rule `missed_checkins ≥ 2`) or outline `AUTOPILOT`
  - line 2: signal bars (`proximity.rssi` → 1–4) · band word 20 sp/800 (`proximity.band`) · trend ▲▶▼ 20 sp (`proximity.trend`)
  - line 3: `coordinator.reason`, 15 sp, one line, purple tint
  - Heart rate, battery etc. are NOT on the card (moved to S4).
  - optional footer: "NEW · from your report" (rule)
- Bottom: **Hold to report** (report style, outlined). Tap card → S9 if not linked, else S4. Tap band row → S3. Long-press → quick menu (Find, Ask, Mute 5 min).
- Collapsed "+ n more on autopilot".
- Animation: reorder with `animateItemPlacement` 300 ms; new NEEDS YOU card flashes border 2× 400 ms.

### S3 FINDER (one victim)
- Three plain concentric rings (r 150 / 104 / 58 dp, 3 dp `#2C3E50`); the ring for the current band is 6 dp `#4FC3F7` with a 12 dp dot that pulses (2.0 / 1.2 / 0.6 s per band).
- Centred: band word 44 sp/900 (`proximity.band`), trend line 30 sp `▲ warmer` / `▼ colder` / `▶ steady` (`proximity.trend`).
- One instruction line 17 sp: "Walk toward the stronger signal."
- One button: **Activate dormant watches** (p2 amber) → activation broadcast (WATCH §8.2). "Play chime" moved to S4 overflow and S10.
- Band rules = WATCH §6.5 (5 s hold). Send `PROX,<band>` to the watch when linked.

### S4 VICTIM DETAIL + conversation
- Header `#id4`, sub `P# · link.transport (BLE/Wi-Fi) · snapshot.interaction.lang`.
- **request_human banner** (purple, 2 dp border `#CE93D8`): `coordinator.request_human.reason`. Dismiss only by acting (Ask/Talk/Take over).
- Content in 3 sections with 12 sp caps headers:
  - **VITALS:** 3 equal tiles (8 dp gap): Heart `snapshot.vitals.hr_bpm`+`hr_trend`, Still `snapshot.motion.still_s`, Battery `snapshot.device.battery_pct`. Label 12 sp, value 20 sp/800.
  - **FACTS:** short green chips, 14 sp: `interp.trapped` ("Trapped"), `interp.injury[]` ("Leg injury"), `interp.others_present` ("+1 person"), `interp.distress`, `interp.conscious`, `interp.lang`. Tap → edit (rescuer override wins, logged).
  - **CONVERSATION:** last 3 messages (tap to expand full timeline): CAIRN (`coordinator` `ask_victim`/`play_phrase`), Victim (`EVT,answer` + `answer_mode`, or a clip with transcript), You.
- **Suggested next** card (purple stripe): `coordinator.next_question_id` as text; **Ask** (2/3, 56 dp) sends `ASK,<id>`; **Skip** logs and asks coordinator again.
- **QUICK PHRASES:** 2 × 2 grid, 48 dp cells, full labels: Help is coming (HELP_COMING), Stay where you are (STAY_STILL), Go upstairs (GO_UP), Knock or shout (RESCUERS_CLOSE). Fixed IDs only.
- Primary: **Hold to talk** (talk teal) → S5.

### S5 TALK
- Incoming clip card: waveform (played part teal), `0:03 / 0:05`, transcript (STT), Interpreter fields line (green).
- Last sent message.
- Record circle 220 dp: teal ring `#00ACC1`, fill `#123A40` (not red) with ring progress (max 8 s, `TALK_MAX_S`); slide left to cancel; release to send over Wi-Fi (§8.4). If BLE only: button disabled with "needs Wi-Fi link".

### S6 RESCUER VOICE REPORT (3 states)
1. Listening: 240 dp mic circle in report style (outline `#9FA8DA`, not red) + live partial transcript.
2. Confirm: raw transcript (dim), list of extracted fields (`interp.*`, 52 dp rows, green stripe, tap to edit with enum picker), coordinator hint (`coordinator.merge_reports` candidate / new case id). Primary **SEND REPORT**.
3. Back on NEAR ME with green toast "Report sent · relayed" (or "queued" offline); new case appears ranked.

### S7 MY TASK
- Full-screen interrupt (bg `#1a0f22`): label "NEW TASK FROM COMMAND", title from `task.brief` first line (COMMAND §8.1: an approved `brief_team` arrives as a `task` message; a local mini-coordinator `brief_team` for this team uses its `text`), brief box (`task.brief`, purple), band of target, priority.
- **ACCEPT** (go, 84 dp) / **CAN'T — busy / blocked** (64 dp) → reply `task_ack` `status` `accepted` / `declined`.
- Accepted: pinned task card above list; buttons FIND, Mark reached ✓ (→ `task_ack` `status:"done"`; the command centre sets the case `reached`, an operator closes it: COMMAND §8.1). While on task, autopilot cases don't raise alerts except S10.

### S8 OFFLINE
- Same NEAR ME; status pill amber; banner: "OUT OF COMMAND RANGE", `queue.size` items queued, "Local coordinator (2B + rules) running".
- Reasons prefixed `[local]`; footer "re-checked by command on sync". On reconnect: banner turns green "Synced n" for 3 s.

### S9 LINKING
- Stepper (4 rows): BLE connect → send hotspot creds → watch joins Wi-Fi (`EVT,wifi_ip`) → linked (snapshots every 2 s). Timeout 15 s/step → retry or stay on BLE (still usable, no TALK).
- Success: 140 dp green check, "#id4 LINKED", 2 s, then S4.

### S10 ALERTS (full-screen, override everything)
- **Stopped responding:** rule `missed_checkins ≥ 2 && still_s > 120` or `coordinator.request_human`. Red bg `#4A0000`, id 64 sp, cause line from snapshot, purple "Raised to P1 · request_human". **GO · FIND** → S3; secondary "Tell command, I can't".
- **Very close takeover:** `proximity.band == very_close` for 5 s. Green bg `#0B3D1E`, "CALL OUT · LISTEN", autopilot paused for this victim, watch plays RESCUERS_CLOSE. **I'M TAKING OVER** → S4 in manual mode.
- Max one alert at a time; queue others; sound + vibrate even in silent mode (alarm channel).

### S11 Attribution overlay (demo / judge view)
Debug toggle draws a 60 % black scrim over NEAR ME or VICTIM DETAIL with dashed outlines and callouts: purple = Coordinator (need-you split, priority + reason, request_human, next question), green = Interpreter (facts), blue = radio/sensors, grey = rules. Not shown in field use.

## 4. Navigation
| From | Trigger | To |
|---|---|---|
| S1 | START SHIFT | S2 |
| S2 | tap card | S9 (if not linked) → S4 |
| S2 | tap band row | S3 |
| S2 | hold REPORT | S6 |
| S3 | very_close 5 s | S10 takeover |
| S4 | hold TALK | S5 (release → S4) |
| S4/S5 | back | S2 |
| any | `task` received (or local `brief_team` for own team) | S7 |
| S7 | ACCEPT | S2 with pinned task |
| any | cmd link lost | S8 banner (same screen) |
| any | stopped-responding rule | S10 → GO → S3 |

## 5. Data contract (names used above)
- `beacon.*` (WATCH §7), `snapshot.*` = `cairn.watch.v1` (WATCH §9.1), events `EVT,*` (§9.3).
- `proximity.{band,trend,rssi}` computed on phone with WATCH §6.5 rules.
- `coordinator.{priority,reason,next_question_id,request_human{reason},brief_team{text,priority},merge_reports}` from Coordinator tool calls (MODELS A).
- `interp.{answer,trapped,injury,others_present,conscious,distress,lang,needs_human}` (MODELS B).
- `queue.size`, `sync.state`, `link.cmd.state`, `hotspot.on` app state.

## Change log
- 2026-11-28: integration pass (command) — MY TASK reads `task.brief`; ACCEPT/CAN'T/Mark reached send `task_ack` (accepted/declined/done) per PHONE §5 and COMMAND §8.1.
