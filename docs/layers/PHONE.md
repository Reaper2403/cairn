# Layer 1b — Rescuer phone (street node) · SCOPE: FROZEN

> Audience: an AI or human engineer building the Android app with no prior context.
> Read with: `CLAUDE.md` (rules), `docs/layers/WATCH.md` (**FROZEN**; the phone implements the street-node side of it), `docs/MODELS.md`, `docs/layers/PHONE_UI.md` + `diagrams/phone_ui/flows.png` (screens).
> Status: **FROZEN (2026-11-28)**. Interface changes need the user's OK and go in the change log (§17).

---

## 1. Role
The phone is the **rescuer's street node**: *it finds victims near me, talks to them, and relays between the watches and the command centre.* It works fully offline and keeps working if the command centre is out of reach (store-and-forward, local decisions).

**It does:**
- **Discover:** scan beacons, rank nearby victims, run the warmer/colder finder.
- **Activate:** wake dormant watches.
- **Link:** BLE GATT, a local-only hotspot, `JOIN`, an HTTP server for clips, history and phrases.
- **Talk:** ask fixed questions, play phrases, push-to-talk, show answers.
- **Hear and speak:** on-device speech-to-text and text-to-speech.
- **Understand:** the Interpreter model, rule-based fallback first.
- **Decide locally:** a mini-coordinator (rules now, 2B model later), same output shape as the laptop Coordinator.
- **Relay:** to and from the command centre.
- **Rebroadcast:** approved official updates to watches.

**It does NOT:**
- Rank the *whole* incident (that's the command centre).
- Run the 4B model.
- Talk to cloud services. Only the command centre goes online.

## 2. Decisions (approved by the user, 2026-11-28)
| # | Decision | Why |
|---|---|---|
| D1 | **Native Android app**, Kotlin + Jetpack Compose (Material 3, dark) | Browsers can't scan or advertise BLE continuously, or host a hotspot |
| D2 | **The phone hosts a local-only hotspot**; the watch **and the command laptop** join it for the demo | One offline network. The phone also supports STA+AP concurrency (verified), so it can join the laptop's network later instead |
| D3 | **Android on-device speech-to-text and text-to-speech** for rescuer speech and briefings | Offline, almost free to build. Gradium voice stays for victim phrase clips |
| D4 | **NDK installed only at task S12** (Interpreter in-app) | Saves ~1–2 GB of internal disk until it's needed |
| D5 | **Judges' phones as extra victims = a web page served by the laptop**, not this app | Separate concern (command centre layer) |
| D6 | **One rescuer phone** in the demo (node id `P1`) | One device available |

## 3. Device and toolchain (verified 2026-11-28)
**Phone:** Nothing A059 (Phone 3a series), Android **17** (SDK 37), arm64-v8a, Snapdragon 7s Gen 3, 7.6 GB RAM (~2 GB free in typical use), 65 GB free.
- **Radios:** BLE 5 incl. extended advertising; Wi-Fi Direct/Aware; **STA+AP concurrency: yes** (bridged AP: no).
- **Google TTS and speech packages present.** On-device recognition needs the language pack downloaded: Settings → System → Languages → on-device speech, en + de. **Do this before the event**, while online.
- **adb:** authorised, serial `001623529000179`.

**Mac:**
- Android SDK in `~/Library/Android/sdk` (platforms 36/36.1, build-tools 35/36.1/37).
- Android Studio installed.
- **No system Java.** Use `export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"` (Java 21).
- **Gradle is not installed.** Create the project from Android Studio's "Empty Activity (Compose)" template, which generates the Gradle wrapper. If that isn't possible, ask the user to approve `brew install gradle`, then run `gradle wrapper`.
- **NDK and CMake are not installed** (needed only for S12; install with the user's OK via Android Studio's SDK Manager or `sdkmanager "ndk;27.*" "cmake;3.22.1"`).

**Build loop:**
```bash
cd android
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb logcat -s CAIRN
```

**Project settings:** location `android/` in the repo; package `org.cairn.street`; `minSdk 33`, `targetSdk 36`, compileSdk 36. Log tag: `CAIRN`.

## 4. Inputs from the watch (exact shapes; source of truth: WATCH.md)
The phone must parse **all** of these. If WATCH.md and this section ever disagree, WATCH.md wins; fix this doc.

### 4.1 Beacon v1 (BLE advertisement, 1 Hz in RESCUE/LINKED)
Manufacturer data: Android's `ScanRecord.getManufacturerSpecificData(0xFFFF)` returns the bytes **after** the company ID. Below, the offset `o` is relative to that array; the `b` column is the byte in WATCH.md §7.
| o | b | Field | Type | Decode |
|---|---|---|---|---|
| 0 | 2 | magic | u8 | must be `0x43` |
| 1 | 3 | version | u8 | must be `1` (ignore other versions, count them in diagnostics) |
| 2–5 | 4–7 | device_id | u32 LE | `id4` = low 16 bits as 4 uppercase hex chars |
| 6 | 8 | seq | u8 | changes when the payload changes |
| 7 | 9 | mode | u8 | 0 DORMANT, 1 RESCUE, 2 LINKED |
| 8 | 10 | body_state | u8 | 0 ok, 1 moving, 2 still_long, 3 fall, 4 impact, 5 shaking, 6 sos |
| 9 | 11 | body_conf | u8 | /100 |
| 10 | 12 | hr_bpm | u8 | 0 = unknown |
| 11 | 13 | hr_trend | i8 | −1/0/+1 |
| 12 | 14 | still_min | u8 | minutes |
| 13 | 15 | flags | u8 | bit0 vad, 1 sos_active, 2 fall_recent, 3 answered_recent, 4 low_battery, 5 hr_external, 6 needs_attention |
| 14 | 16 | motion_level | u8 | 0–15 |
| 15 | 17 | sos_count | u8 | |
| 16 | 18 | battery_pct | u8 | 255 = unknown (the demo watch is on a power bank) |
| 17 | 19 | last_answer | u8 | 0 none, 1 yes, 2 no, 3 unclear |
| 18 | 20 | missed_checkins | u8 | |
| 19 | 21 | tx_power_1m | i8 | calibrated RSSI at 1 m (default −59) |

- **Scan response:** name `CAIRN-<id4>` (RESCUE/LINKED) or `CAIRN-D<id4>` (DORMANT, connectable, no manufacturer data), plus service UUID `4c494645-0000-4000-8000-00000000aa00`.
- **Golden vector** (WATCH App. K), full payload including the company ID: `ff ff 43 01 d0 4d 46 46 07 01 03 3c 76 01 0c 42 01 01 40 01 02 c5`. Android gives it without the `ff ff`. The unit test must decode it to: id4 `4DD0`, seq 7, RESCUE, fall/60, HR 118 ↑, still 12, sos_active + needs_attention, motion 1, sos 1, battery 64, last yes, missed 2, tx −59.
- **Legacy:** the current firmware advertises the name `Lifeline-17` with no manufacturer data. Show it as "legacy watch" (id `17`, fields unknown) until W3 ships.

### 4.2 GATT service `4c494645-0000-4000-8000-00000000aa00`
| Char | UUID suffix | Phone action |
|---|---|---|
| `cmd` | `…aa01` | **write** (with response) UTF-8 commands (§4.4) |
| `evt` | `…aa02` | **enable notifications** (write CCCD `0x2902` = `01 00`); receive `EVT,...`, `SNAP,<json>`, `PART,<n>/<N>,<chunk>` |
| `info` | `…aa03` | **read** once after connecting: `{"schema":"cairn.watch.info.v1","device_id":"46464DD0","fw":"...","lang":"en","phrases":[...]}` |

**Connect sequence:**
1. `connectGatt(autoConnect=false, TRANSPORT_LE)`.
2. `requestMtu(247)`.
3. `discoverServices`.
4. Enable `evt` notifications.
5. Read `info`.
6. Write `HELLO,P1`, then `TIME,<unix>`.
7. Write `PING` every 5 s while linked.

**PART reassembly:** concatenate the chunks in order; parse when `n==N`; drop the partial buffer if a new `PART,1/…` arrives.

### 4.3 Snapshot `cairn.watch.v1` (every 2 s over `evt` and UDP)
```json
{
  "schema": "cairn.watch.v1",
  "device_id": "4DD0", "seq": 812, "uptime_s": 5321, "mode": "LINKED",
  "body_state": {"label": "still_long", "confidence": 0.6, "source": "rule", "model_version": "rule-v1"},
  "gesture":    {"label": "none", "confidence": 1.0, "source": "rule", "model_version": "rule-v1"},
  "audio_class":{"label": "silence", "confidence": 0.7, "source": "rule", "model_version": "rule-v1"},
  "vitals": {"hr_bpm": 118, "hr_trend": 1, "hr_source": "garmin"},
  "motion": {"still_s": 742, "motion_rms": 0.01, "impact_g_max_60s": 1.1, "fall_recent": false},
  "audio":  {"vad": false, "rms": 21},
  "proximity": {"band": "near", "rssi": -68, "trend": 1, "source": "ble"},
  "interaction": {"screen": "SOS", "sos_active": true, "sos_count": 1, "last_answer": "yes",
                  "last_answer_mode": "wrist", "last_question_id": "ARE_YOU_TRAPPED",
                  "missed_checkins": 2, "lang": "de"},
  "device": {"battery_pct": null, "fw": "cairn-watch-0.2.0"}
}
```
- **Enums:**
  - `body_state`: ok, moving, still_long, fall, impact, shaking, sos
  - `gesture`: none, wrist_yes, wrist_no, wrist_unclear, shake_sos
  - `audio_class`: silence, speech, shout, knock, water_noise, other
  - `answer`: none, yes, no, unclear
  - `answer_mode`: touch, wrist, voice, button
  - `proximity.band`: very_close, near, in_range, unknown
- **Parse leniently:** keep unknown keys; `null` is allowed everywhere. Keep the raw JSON in the log.

### 4.4 Events and commands
**Events from the watch:** `EVT,<name>[,args]`, with names `mode, prox, screen, answer, played, msg_read, check, sos, sos_cancel, impact, fall, still_long, link, linkState, wifi_ip, wifi_fail, rescuer, clip_uploaded, history_uploaded, phrases_synced, lang, battery, time, status, error`.
- **Key formats:**
  - `EVT,answer,<question_id>,<yes|no|unclear>,<answer_mode>`
  - `EVT,prox,<band>,<rssi>,<trend>,<source>`
  - `EVT,mode,<MODE>,<reason>`
  - `EVT,wifi_ip,<ip>,gw,<gw>`
  - `EVT,clip_uploaded,<clip_id>`
  - `EVT,error,<code>`

**Commands the phone sends** (one line; the last field takes the rest of the line):
- Link and time: `HELLO,P1`, `PING`, `TIME,<unix>`.
- Activation: `ACTIVATE,<area hex4>,<nonce hex8>,<ts>,<tag hex8>` and `DISARM,...` (App. F of WATCH.md).
- Talking to the victim: `ASK,<question_id>,<mask>`, `PLAY,<phrase_id>`, `SHOW,TEAM|OFFICIAL,<text>`, `CHECKIN`.
- Settings and proximity: `LANG,en`, `PROX,<band>`.
- Wi-Fi and media: `JOIN\n<ssid>\n<pass>`, `RECORD,8`, `PLAYURL,<url>`, `HISTORY,<since_s>`, `SYNCPHRASES,<base_url>`.
- Info: `SNAP`, `STATUS`.

**Question IDs** (fixed): `ARE_YOU_OK, ARE_YOU_TRAPPED, ARE_YOU_HURT, CAN_YOU_MOVE, ANYONE_WITH_YOU, BREATHING_OK, MOVE_IF_HEAR`.

**Phrase IDs:** the WATCH.md §10 list.

### 4.5 Wi-Fi side (the phone is the hotspot and the HTTP server)
- **Hotspot:** `WifiManager.startLocalOnlyHotspot`. It returns a random SSID/passphrase (an app can't choose them on non-privileged builds). The phone sends `JOIN\n<ssid>\n<pass>` over GATT.
  - Show the SSID/pass plus a QR code on the Start screen so the **laptop can join the same network** (D2).
  - Re-send `JOIN` if the hotspot restarts.
  - The hotspot must be **2.4 GHz**. `SoftApConfiguration` band can't be forced for local-only hotspots on all devices. **Check at S5** that the watch can join it. If it can't, fall back to the user's normal hotspot with the SSID/pass typed once in Settings and stored in app-private storage.
- **UDP 4210:**
  - After joining, the watch broadcasts `HELLO,<id4>,<ip>` every 1.5 s. The phone replies `ACK` to that IP, which makes the watch LINKED and sets `rescuer_ip` = the phone.
  - Events and snapshots then arrive over UDP **as well as** GATT. **De-duplicate by (`id4`, `seq`)** for snapshots, and by (`id4`, event line, 1 s window) for events.
- **HTTP server on the phone, port 8000** (NanoHTTPD). Endpoints exactly as in WATCH.md §8.4:
  - `POST /api/watch/<id4>/clip` (`audio/wav`, 16 kHz mono 16-bit, ≤ 8 s) → `{"clip_id":"<id4>-<unix>"}`
  - `POST /api/watch/<id4>/history` (NDJSON) → `{"n":<records>}`
  - `GET /api/clips/<clip_id>.wav`: rescuer clips for `PLAYURL`
  - `GET /api/phrases/<lang>/<phrase_id>.wav`: served from app assets `assets/phrases/<lang>/` (16 kHz mono 16-bit WAV).
  - **Phrase source:** `laptop/tools/gen_phrases.py` (to write; Gradium TTS, key from `.env`, texts from WATCH.md §10) writes `assets/phrases/en/<ID>.wav`, resampled to 16 kHz mono 16-bit. The en files are committed (~2 MB).
  - **Until the script exists, S6 ships placeholder WAVs** (a 0.5 s tone + silence) generated by `gen_phrases.py --placeholder`.

## 5. Outputs to the command centre (`cairn.street.v1`)
**Transport:** WebSocket `ws://<cc_host>:8001/ws/street/P1`. `cc_host` is set in Settings and remembered. For the demo it's the laptop's IP on the phone hotspot.

**Envelope** (every message, both directions):
```json
{"schema":"cairn.street.v1","type":"<type>","id":"<uuid4>","ts":1795867200123,"node":"P1","payload":{}}
```
**Protocol rules:**
- **Every** message (including `ack`) uses the envelope. The receiver acks every non-`ack` message, in both directions: `{"type":"ack","payload":{"id":"<acked id>"}}`.
- **Ordering:** each sender stamps a per-connection `seq` (integer, starts at 1 after each `hello`) in the envelope. Messages are pipelined. Receivers process in `seq` order, buffering gaps for up to 5 s.
- **Not queued while offline:** `beacon` and `snapshot` are latest-only. Keep only the newest per watch, and send it on reconnect.
- **Outbox:** everything else is queued. Cap 1000 messages; when full, drop the oldest `watch_event` of type `screen`/`prox` first, never `report`, `facts` or `task_ack`.
- **Times:** envelope `ts` is unix **milliseconds**; payload times are unix **seconds** unless the field name says `_ms`.

**Delivery:**
- At least once. The receiver replies `{"type":"ack","payload":{"id":"<id>"}}`.
- Unacked messages stay in an **outbox** (Room DB) and are re-sent on reconnect, oldest first. Retry with exponential backoff (1, 2, 4 … max 30 s).
- Receivers de-duplicate by `id`.

| Up (phone → command centre) | `payload` |
|---|---|
| `hello` | `{"app":"cairn-street","version":"0.1.0","outbox":<n>}` |
| `beacon` | Decoded §4.1 + `{"rssi":-71,"seen_ts":...}`. Rate-limited: 1 per watch per 5 s, or immediately on a seq change that affects mode/body_state/flags/last_answer |
| `snapshot` | A §4.3 snapshot, verbatim, as `{"watch":"4DD0","snapshot":{...}}` |
| `watch_event` | `{"watch":"4DD0","line":"EVT,answer,ARE_YOU_TRAPPED,yes,wrist"}` plus a parsed `{"name","args":[...]}` |
| `facts` | Interpreter output (§7.1), with `{"watch":"4DD0"\|null,"speaker":"victim"\|"rescuer","transcript":"...","source":"rule"\|"model","model_version":"..."}` |
| `report` | A rescuer voice report: transcript + Interpreter output (§7.2) + `{"near_watches":["4DD0","7A1C"]}` (watches in `near`/`very_close` at the time) |
| `clip` | `{"watch":"4DD0","clip_id":"...","dir":"victim"\|"rescuer","duration_s":5.2}`. Audio stays on the phone until the command centre `GET`s it from `http://<phone>:8000/api/clips/<id>.wav` |
| `local_decision` | Mini-coordinator tool calls made while offline (§7.3): `{"watch":"4DD0","calls":[...],"source":"rule"\|"model"}` |
| `tool_result` | `{"in_reply_to":"<tool_calls msg id>","call_index":0,"status":"done"\|"failed"\|"skipped","detail":"no_link\|no_clip\|..."}`: one per executed call |
| `task_ack` | `{"task_id":"...","status":"accepted"\|"declined"\|"done","note":"..."}` |

| Down (command centre → phone) | `payload` → phone behaviour |
|---|---|
| `hello_ack` | `{"time":<unix seconds>}` → set clock; forward `TIME` to linked watches |
| `case_view` | `{"cases":[{"watch":"4DD0","priority":1,"reason":"...","needs_human":true,"autopilot":false,"facts":{...}}]}`: the Coordinator's ranking for this node's area. **Replaces** the local ranking while fresh (≤ 60 s) |
| `tool_calls` | `{"watch":"4DD0","calls":[{"name":"ask_victim","arguments":{...}},...]}` → execute the watch-directed calls (§6.2), show the rest |
| `task` | `{"task_id":"...","team":"2","watch":"4DD0","brief":"...","priority":1}` → MY TASK screen + TTS read-out |
| `update` | `{"update_id":"...","kind":"OFFICIAL","text":"...","source":"dwd.de","approved_by":"...","expires_ts":...}` → rebroadcast `SHOW,OFFICIAL,<text>` to each watch once when linked or nearby |

## 6. Behaviour
### 6.1 Discovery and ranking
- **Scanning:** a foreground service scans continuously (`SCAN_MODE_LOW_LATENCY` while the app is open, `BALANCED` in the background). Use `ScanFilter`s (OR'ed):
  1. Manufacturer ID 0xFFFF with data `43 01` (mask `FF FF`).
  2. Service UUID `…aa00` (in every CAIRN scan response, including DORMANT `CAIRN-D…`).
  3. Exact device name `Lifeline-17` (legacy).

  `ScanFilter` can't match name prefixes; check `CAIRN-` prefixes in code after the filter.
  - Android throttles **> 5 scan starts per 30 s**, so keep one long-running scan.
- **Per watch:**
  - Last beacon, smoothed RSSI (median of 7) and trend (WATCH.md §6.5 rules).
  - Band from the phone's RSSI, using thresholds shifted by `tx_power_1m − (−59)`.
  - Mark the watch *lost* when no beacon is heard for 60 s.
- **Ranking:** when a fresh `case_view` exists, use the Coordinator's order. Otherwise use the **local rule ranking** (§7.3) and show "local ranking" in the header.

### 6.2 Executing tool calls (from the command centre or the local mini-coordinator)
| Tool call | Phone action |
|---|---|
| `play_phrase(id, phrase_id, lang)` | Link (if needed), send `LANG,<lang>` if different, then `PLAY,<phrase_id>` |
| `ask_victim(id, question_id)` | `ASK,<question_id>,7` (touch+wrist+voice). On `EVT,answer` → send `watch_event` up; if `answer_mode=voice`, see §7.1 |
| `set_checkin(id, minutes)` | Local timer → `CHECKIN` when due, if linked; otherwise flag the case "check-in due" |
| `request_human(id, reason)` | Victim gets the **needs you** badge plus an alert sound and notification |
| `brief_team(team, text, priority)` | If `team` is this phone's team: MY TASK + TTS |
| `update_case(id, fields, priority, reason)` | Update the local case view |
| `resume_autopilot(id, summary)` | Clear the needs-you badge; append the summary to the timeline |
| `show_update(id, update_id)` | `SHOW,OFFICIAL,<text>` |

### 6.3 Linking a watch
Triggered by: rescuer taps **Link** on a victim, **or** a `tool_call` targets an unlinked watch that's `near`/`very_close`.
1. GATT connect sequence (§4.2).
2. If voice or clips are needed: `JOIN` (§4.5).
3. Wait for UDP `HELLO` → `ACK`.

Linked state is shown per watch. **Max 2 simultaneously linked watches** (BLE connection budget), the oldest idle one is dropped.

### 6.4 Activation (wake dormant watches)
- **Target path:** a legacy, non-connectable BLE advert with manufacturer data `0xFFFF` → `43 01` + the 11-byte message + 4-byte tag (WATCH.md App. F). Area = `0001` for the demo; nonce random; ts = phone time. Advertise for 30 s.
  - Android `AdvertiseData.addManufacturerData(0xFFFF, bytes)` takes the bytes **without** the company ID.
- **Demo path** (what the current watch firmware supports): for each `CAIRN-D<id4>` seen, connect and write `ACTIVATE,0001,<nonce>,<ts>,<tag>` to `cmd`, then disconnect.
- **The button does both.**
- **Key:** `CAIRN_ACT_KEY`, 16 bytes, from a git-ignored `android/secrets.properties` → `BuildConfig`. Commit `secrets.properties.example`.
- **HMAC scope:** the tag covers **only the 11-byte message** `A1|area|nonce|ts` (WATCH App. F), never the `43 01` prefix.
- **Unit test:** reproduce the WATCH App. F vector (tag `87d107ff`), plus the full advert bytes passed to Android: `43 01 a1 01 00 ef be ad de 40 c2 0a 6b 87 d1 07 ff`.

### 6.5 Push-to-talk and clips
- **Rescuer → victim:** record (16 kHz mono 16-bit PCM WAV, ≤ 8 s, `AudioRecord`) → store as `clip_id` → `PLAYURL,http://<phone_ip>:8000/api/clips/<clip_id>.wav`.
- **Victim → rescuer:** send `RECORD,8`; the clip arrives at `POST /clip` → play it and run speech-to-text (§7.1) → `facts`.

### 6.6 Speech
- **Speech-to-text:**
  - `SpeechRecognizer.createOnDeviceSpeechRecognizer` (API 31+). Language: the victim's `lang` (from the snapshot) or the rescuer's app language.
  - For victim clips: pipe WAV → recognizer, using the `EXTRA_AUDIO_SOURCE` input if supported. Otherwise play the clip on the phone speaker and use the mic (acceptable for the demo; note it in the PR).
  - If on-device recognition is unavailable: show "voice not understood offline" and keep the audio.
- **Text-to-speech:** `TextToSpeech`, offline voices; read MY TASK briefs and alerts aloud. Allow switching it off.

### 6.7 Offline and out of command range
- When the WebSocket is down: banner "Offline: N queued".
- The **local mini-coordinator** (§7.3) runs on every watch event, with its tool calls tagged `source:"rule"`.
- Official updates already received keep rebroadcasting until they expire.
- On reconnect: flush the outbox, then accept `case_view`.

## 7. Models on the phone (same output shapes as the final models)
### 7.1 Interpreter: victim utterance → facts (`docs/MODELS.md` Model B)
- **Input:** `{"asked":"<question_id>|null","speaker":"victim","transcript":"...","lang_hint":"de|en|ar|null"}`
- **Output** (fixed keys, enums only):
```json
{"answer":"yes|no|unclear","trapped":"yes|no|unknown","injury":["head|leg|arm|bleeding|breathing|other"],
 "others_present":0,"conscious":"yes|no|unknown","distress":"low|med|high","lang":"de|en|ar|other","needs_human":false,
 "source":"rule|model","model_version":"rule-v1|<id>"}
```
- **Rule-v1 now (S9):**
  - A keyword lexicon per language (en/de): yes/no words, body parts → injury, number words → others_present, "child/kind/baby" → `needs_human=true`.
  - Anything ambiguous → `unclear` / `needs_human=true`.
- **Model later (S12):** Qwen3.5-0.8B GGUF via llama.cpp in the app (NDK), with the **same JSON**.

### 7.2 Interpreter: rescuer voice report → structured report
- **Input:** `{"speaker":"rescuer","transcript":"Found two people in the basement of Linden 4, one unconscious, water to the knees"}`
- **Output:**
```json
{"people":2,"location_text":"basement of Linden 4","conscious":["no","yes"],"injury":[],"hazards":["water"],
 "needs":["medical"],"urgency":"high","mentions_watch":null,"needs_human":false,
 "source":"rule|model","model_version":"..."}
```
- **Enums:**
  - `hazards`: water, fire, gas, structural, electrical, other
  - `needs`: medical, cutting_tools, boat, lifting, more_people, other
  - `urgency`: low, med, high
- `mentions_watch`: an `id4` if the transcript says "#4DD0" or "watch 4DD0".
- This is the **second task family** for the Interpreter (rescuer reports), now in `docs/MODELS.md` Model B (test set ~70 victim + ~50 rescuer rows).

### 7.3 Mini-coordinator: local decisions when the command centre is unreachable
- **Input** (per watch event): `{"event":{...},"case":{...latest snapshot + facts + history summary...},"team":{"self":"2","busy":false}}`
- **Output:** a list of tool calls in **exactly** the Coordinator format (`docs/MODELS.md` Model A), e.g. `[{"name":"play_phrase","arguments":{"id":"4DD0","phrase_id":"HELP_COMING","lang":"de"}}]`.

**Rule-v1 policy** (deterministic, conservative):
| Condition | Calls |
|---|---|
| `sos_active` or `needs_attention` and not linked | `update_case(priority=1)`, `request_human("SOS, not yet contacted")` |
| Linked, no answer in 3 min | `ask_victim(MOVE_IF_HEAR)`; on `no`/none → `set_checkin(1)` + `request_human("not responding")` |
| Answer `ARE_YOU_TRAPPED=yes` | `update_case(trapped=yes, priority=1)` (P1 is the highest; never lower urgency), `play_phrase(HELP_COMING)`, `ask_victim(ARE_YOU_HURT)` |
| `hr_trend=+1` and HR > 110, or `fall_recent` | `update_case(priority=1, reason="vitals")` |
| Facts with `needs_human=true` | `request_human(reason)` |
| Otherwise linked and calm | `play_phrase(SAVE_ENERGY)` every 5 min, `set_checkin(5)` |

**Local priority:** P1 = sos_active, needs_attention, fall_recent or `missed_checkins ≥ 2`; P2 = still_long or unanswered; P3 = else. Ties: weaker trend first, then longer `still_min`.

**Model later (P3, S13):** a Qwen3.5-2B Coordinator (the same Distil model as the laptop's 2B) with the same output.

## 8. Screens
Layout and visuals: `docs/layers/PHONE_UI.md` + `diagrams/phone_ui/flows.png` (authoritative for layout). Behaviour: this doc.

Screens: START, NEAR ME, FINDER, VICTIM DETAIL, TALK, REPORT, MY TASK, OFFLINE state, LINKING, ALERTS.

Every model-derived element is visibly tagged: purple = Coordinator, green = Interpreter, with `source` shown on long-press for transparency.

## 9. Android permissions (manifest + runtime)
- **Manifest:**
  - Bluetooth: `BLUETOOTH_SCAN` (with `usesPermissionFlags="neverForLocation"`), `BLUETOOTH_CONNECT`, `BLUETOOTH_ADVERTISE`.
  - Wi-Fi and network: `NEARBY_WIFI_DEVICES` (`neverForLocation`), `ACCESS_WIFI_STATE`, `CHANGE_WIFI_STATE`, `INTERNET`, `ACCESS_NETWORK_STATE`.
  - Audio and notifications: `RECORD_AUDIO`, `POST_NOTIFICATIONS`.
  - Foreground service: `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `FOREGROUND_SERVICE_MICROPHONE`; `WAKE_LOCK`.
- **Runtime:** request at START with one explanation screen. Location permission is not needed with `neverForLocation` on API 33+. **If** `startLocalOnlyHotspot` fails with a security exception, also request `ACCESS_FINE_LOCATION`.
- **Foreground service** type `connectedDevice|microphone`, with an ongoing notification: "CAIRN active: N victims nearby".
- **Cleartext HTTP/WS:** `network_security_config` can't limit cleartext to IP ranges, so use `<base-config cleartextTrafficPermitted="true"/>`. This is acceptable because the app only talks to the local network. NanoHTTPD (the server) is unaffected.

## 10. Architecture and libraries
**Modules (single app module, packages):**
| Package | Responsibility |
|---|---|
| `ble` | scanner, advertiser, GATT link |
| `wifi` | hotspot, UDP |
| `http` | NanoHTTPD server |
| `net` | WebSocket, outbox |
| `model` | data classes for §4/§5/§7 |
| `logic` | case store, mini-coordinator, interpreter rules |
| `speech` | speech-to-text, text-to-speech |
| `ui` | Compose screens |

**Libraries (no others without asking):**
- Kotlin, coroutines/Flow, Jetpack Compose + Material 3, Navigation Compose.
- `kotlinx-serialization-json`.
- OkHttp (WebSocket client).
- NanoHTTPD 2.3.1.
- Room (outbox, cases).
- ZXing core (QR on START).
- S12 only: llama.cpp (vendored as a git submodule or source in `android/llama/`), via NDK + CMake.

**State:** a `CaseStore` (StateFlow) is the single source of truth for the UI. Radio callbacks post to a coroutine channel; nothing blocks the main thread.

## 11. Implementation tasks (in order, each with acceptance)
| # | Task | Done when |
|---|---|---|
| S1 | Project skeleton (Android Studio template), permissions flow, foreground service, START screen | App installs via adb; permissions granted; notification visible |
| S2 | Beacon scanner + v1 decoder + legacy `Lifeline` support + NEAR ME list with RSSI band/trend | Unit test passes the golden vector; the real watch appears with live HR |
| S3 | FINDER screen (warmer/colder) | Walking with the phone changes the band and trend arrow as expected (human check) |
| S4 | GATT link + `evt` notify + `info` read + `HELLO`/`PING`/`TIME` + PART reassembly + command sending | `ASK,ARE_YOU_TRAPPED,7` shows on the watch; answering YES on the watch shows in VICTIM DETAIL |
| S5 | Local-only hotspot + `JOIN` + UDP HELLO/ACK + de-duplication | The watch gets an IP on the phone hotspot; `EVT,mode,LINKED` arrives; a 2.4 GHz check is recorded in the PR |
| S6 | HTTP server (clip, history, clips GET, phrases GET) + phrases in assets | `SYNCPHRASES` from the watch downloads all phrases (needs W6); `HISTORY,60` arrives |
| S7 | Command-centre WebSocket + outbox + all §5 message types + protocol rules (with a tiny Python mock server `laptop/mock_cc.py` for testing) | Kill the server → messages queue; restart → all delivered once, in `seq` order. The mock drops every 3rd ack → resends de-duplicated by `id`. No `case_view` for 60 s → header shows "local ranking". Offline banner shows the queued count |
| S8 | Mini-coordinator rule-v1 (§7.3) + tool-call executor (§6.2) | Scripted scenario: SOS watch → P1 + needs-you; trapped=yes → HELP_COMING played |
| S9 | Interpreter rule-v1 (§7.1, §7.2) + REPORT screen + on-device speech-to-text | Saying the example report gives people=2, hazards=[water], conscious=[no,yes] |
| S10 | TALK (push-to-talk both ways) + text-to-speech for tasks/alerts | Rescuer clip plays on the watch; victim clip plays and transcribes on the phone |
| S11 | Activation (target + demo path) + HMAC unit test | Test vector passes; a DORMANT watch switches to RESCUE after tapping Activate |
| S12 (P2) | NDK + llama.cpp + Interpreter 0.8B GGUF (same JSON); `source:"model"` | Same tests as S9 pass with `source=model`; latency logged |
| S13 (P3) | 2B mini-coordinator model (same tool-call format) | Same scenario as S8 passes with `source=model` |
| S14 | Rebroadcast official updates; alerts (stopped responding, very close) | An `update` reaches each watch **once per (watch, update_id)**, persisted in Room across app restarts, and not after `expires_ts` |

## 11b. Android realities and resolved details (normative)
- **Hotspot go/no-go at S5.** LocalOnlyHotspot picks a random SSID/passphrase/band/security. Log the band and security (never the passphrase).
  - If the watch can't join (5 GHz or WPA3-only), use the **fallback setting**, present from S1: "Use my normal hotspot". The SSID/pass are entered once and stored in app-private storage, and the user turns the phone's tethering hotspot on manually.
  - Get the phone's own hotspot IP (for `PLAYURL` and `SYNCPHRASES`) from the hotspot network interface (`NetworkInterface` whose IPv4 matches the hotspot subnet, usually `192.168.x.1`). If there are several, take the one on the same /24 as the watch's `wifi_ip`.
- **UDP:** hold a `WifiManager.MulticastLock` while listening for broadcasts on 4210. **`laptop/rescuer.py` must not run while the phone is linking** (it could win the `ACK` race).
- **Laptop on the phone hotspot has no internet.** The command centre does its cloud work (Tavily, Gemini, ClickHouse Cloud, Vonage) over a **second uplink** (USB tethering or venue Wi-Fi on another interface), or before/after the field phase. The command-centre spec owns this.
- **Speech:**
  - Check `SpeechRecognizer.isOnDeviceRecognitionAvailable()` at S1, and show the result on START.
  - Create and use the recognizer on the main thread.
  - Feeding a WAV (`EXTRA_AUDIO_SOURCE`) is best effort. The speaker-to-mic fallback is acceptable.
- **Foreground service:** start it as `connectedDevice` only. Add the `microphone` type with `startForeground(…, CONNECTED_DEVICE|MICROPHONE)` only while recording (TALK/REPORT, app in the foreground, `RECORD_AUDIO` granted), then drop back.
- **"Linked" means:** a **GATT link** (counts toward the max of 2) **or** a **UDP link** (ACK done, packets within 15 s; doesn't count). When a third GATT link is needed, drop the least-recently-used GATT link that has no open ASK/TALK. If none qualifies, queue the request and show "link busy".
- **`PROX`:** the phone sends `PROX,<band>` to a GATT-linked watch when the band **it** computes from that watch's beacon changes (at most every 5 s). It doesn't send it otherwise.
- **Band thresholds on the phone:** `very_close` ≥ −60 + Δ, `near` ≥ −75 + Δ, where Δ = `tx_power_1m − (−59)` (a weaker-transmitting watch lowers the thresholds). Use the same hysteresis as WATCH §6.5 (5 s).
- **UDP lines** from the watch use the same text as GATT, including the `SNAP,` prefix. The watch's `HELLO` repeats every 1.5 s until `ACK`.
- **Timers in §7.3:** "no answer in 3 min" counts from the last `ASK` sent. A case is "unanswered" if its last ASK ended `unclear`/`none`.
- **`show_update`** is a phone-only executor action (from `update` messages), **not** a model tool.
- **DISARM:** a long-press on a victim card → "Disarm watch (debug)", behind a confirm dialog.
- **Demo defaults:** team id `2`; TTS on for MY TASK and alerts, off for the rest (§14).

## 11c. Watch dependencies per task (interim acceptance on today's firmware)
| Task | Needs watch task | Interim acceptance with today's legacy firmware (`Lifeline-17`, JOIN over GATT + UDP text) |
|---|---|---|
| S2 | W3 | The legacy name is listed with RSSI band; fields unknown |
| S4 | W1, W5 | GATT `JOIN` write works; `ASK <text>` over UDP shows on the watch, and the answer arrives as an `EVT` line |
| S5 | none | Full acceptance possible now (the watch already does JOIN/HELLO/ACK) |
| S6 | W6, W9, W11 | The HTTP server answers `curl` from the laptop |
| S10 | W9 | Phone-side recording and playback only |
| S11 | W2, W10 | HMAC unit tests only |

## 12. Testing
- **JVM unit tests** (`./gradlew :app:testDebugUnitTest`):
  - Beacon decoder (golden vector).
  - HMAC vector.
  - PART reassembly.
  - Command formatting.
  - Snapshot parsing with nulls/unknown keys.
  - Interpreter rules (fixtures `android/app/src/test/resources/interpreter_cases.json`).
  - Mini-coordinator table.
- **Fixtures shared with the watch/laptop:** `laptop/fixtures/beacon_v1.hex`, `laptop/fixtures/snapshot_v1.json` (create them if missing, from WATCH App. K).
- **Device tests:** need the real watch (`firmware/lifeline_watch_ui`) and a human. List the human checks in each PR. Logs: `adb logcat -s CAIRN`.
- **Fixtures:** S2 creates `laptop/fixtures/beacon_v1.hex` and `snapshot_v1.json` from WATCH App. K if missing.
- **Interpreter cases:** S9 writes `interpreter_cases.json` with 40 cases (20 victim replies en/de, 20 rescuer reports) **for the user to review before use**.
- **Mock command centre:** `laptop/mock_cc.py` (Python `websockets` library, approved), which acks everything, prints messages, and can push `case_view`/`task`/`update` from a JSON script.
- **Regression:** the watch's serial protocol and `laptop/rescuer.py` keep working (the phone doesn't replace them for development).

## 13. Constraints and conventions
- No secrets in git (`secrets.properties` git-ignored). The hotspot SSID/pass are never logged.
- **Never display metres or ETAs.**
- Every model-derived value carries `source` and `model_version` end to end.
- Large model files (S12/S13) follow the **SD-card rule** in `CLAUDE.md` for conversion. The final GGUF is pushed to the phone with `adb push` into app-specific storage, never committed.
- Keep the app usable with the command centre absent (the default during development).

## 14. Decisions (were open questions; approved 2026-11-28)
1. D1–D6 approved. PROJECT.md updated (the phone is a native Android app).
4. Python `websockets` is **approved** for `laptop/mock_cc.py`.
2. Team id for the demo phone: **`2`**.
3. TTS read-outs: **on for MY TASK and alerts only** by default.

## 15. Out of scope
iOS; multi-phone mesh between rescuers; maps/GPS positioning; encryption beyond the activation HMAC; cloud calls from the phone.

## 16. Dependencies on other layers
- **Watch:** W3 (beacon v1), W5 (GATT evt/info), W5b, W6 (phrases), W9 (clips), W10 (ACTIVATE). Until then use legacy name scan + UDP.
- **Command centre:** implements §5 (`cairn.street.v1`) on the laptop (port 8001), consumes `report`/`facts` and sends `case_view`/`tool_calls`/`task`/`update`. **That layer's spec must adopt §5 verbatim or update both docs.** Spec: `docs/layers/COMMAND.md` (adopts §5 verbatim; its `tools.json` keeps §6.2 names and arguments).

## 17. Change log
- 2026-11-28: integration pass (command) — no interface change; §16 points to `docs/layers/COMMAND.md`.
- 2026-11-28: integration pass (no interface change): title marked FROZEN; §7.2 note now points at MODELS.md Model B.
- 2026-11-28: **FROZEN.** D1–D6, team 2, TTS defaults and the `websockets` dependency approved by the user.
- 2026-11-28: initial draft (reviewer chat).
- 2026-11-28: fresh-agent review fixes: HMAC scope, scan filters, cleartext config, priority bug, protocol rules (envelope ack, seq, outbox policy, units, `case_view` shape, `tool_result`), phrase source, Android realities (§11b), watch dependencies (§11c), test gaps.
