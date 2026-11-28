# Layer 1a — Victim watch (edge node) · SCOPE: FROZEN

> Audience: an AI or human engineer implementing the watch firmware with no prior context.
> Read with: `CLAUDE.md` (rules), `docs/HARDWARE.md` (pins, build, gotchas), `docs/ARCHITECTURE.md` (system view).
> Status of this doc: **FROZEN (2026-11-28)**. Full scope W1–W12 is kept; the user scopes down only if we struggle. After that, change interfaces only with the user's approval, and log every change in §16 (change log).

---

## 1. Role in the system
The watch is the **victim's edge node**. It does three things and nothing else:
1. **Sense and signal:** turn motion, heart rate and sound into a compact body state and broadcast it.
2. **Keep the person responsive and reassured:** calm UI, scripted check-ins, recorded phrases. It works **with nobody in range**.
3. **Be a terminal for rescuers:** once a street node (rescuer phone/laptop) links, carry questions, answers, phrases and short voice clips both ways, and publish richer data.

**It does NOT:** make triage decisions (no LLM, no priorities), store other people's data, locate itself, or need internet.

Autonomy on the watch is **scripted and deterministic** (check-in countdown, comfort phrases, SOS escalation). Model-driven autonomy (prioritising, choosing questions) lives on the street node or command centre.

## 2. Core design rule: stable, model-ready output schema
Every classification the watch emits uses its **final shape now**, even while a simple rule produces it:
```json
{"label": "<enum value>", "confidence": 0.0-1.0, "source": "rule" | "model", "model_version": "rule-v1" | "<model id>"}
```
- Enums (§6.3) are the **final label sets** planned for the edge ML models. Rules emit a subset; never add ad-hoc labels.
- Replacing a rule with a TinyML model changes only `source`, `confidence` and `model_version`. Downstream consumers (street node, command centre, the Distil models) **must not change**.
- Rules must still report a sensible `confidence` (e.g. 0.6 for threshold detections, 1.0 for explicit user actions such as a button press).

## 3. Hardware (summary; details in `docs/HARDWARE.md`)
Waveshare ESP32-S3-Touch-AMOLED-1.8:
- **Core:** ESP32-S3R8, 8 MB PSRAM, 16 MB flash.
- **Display:** 368×448 AMOLED, **CO5300** driver, QSPI.
- **Touch:** FT3168.
- **IMU:** QMI8658.
- **Audio:** ES8311 codec, 1 mic, speaker with amp enable on GPIO46.
- **Other:** AXP2101 PMU, PCF85063 RTC, microSD slot, BOOT button GPIO0. **No vibration motor.**
- **Heart rate:** from a **Garmin Forerunner 165** over the standard BLE HR service (0x180D/0x2A37), connected **by the watch as a BLE central**. In the product story these are one device.
- **Partition scheme:** `app3M_fat9M_16MB` gives a **9 MB FFat partition** for phrase clips and history.

## 4. Modes (state machine)
```
          self-trigger / ACTIVATE / serial "ARM"
DORMANT ───────────────────────────────────────► RESCUE ──(street node GATT connect)──► LINKED
   ▲                                               │  ▲                                   │
   └──── DISARM (serial, or authenticated write, App. F) ────────┘  └──── link lost (timeout 15 s) ─────┘
```
| Mode | Screen | Radio | Sensing | Purpose |
|---|---|---|---|---|
| **DORMANT** | **Off** (backlight 0, panel sleep) | Slow connectable advert named `CAIRN-D<id4>` (e.g. `CAIRN-D4DD0`) every ~2 s (demo path, §8.2) **and/or** scan 100 ms every 5 s for activation adverts (target path) | IMU at low rate for fall/impact; BOOT button | Normal life; minimal power |
| **RESCUE** | On, calm UI | **Beacon v1** advert every 1 s (§7) + connectable | Full: IMU 62.5 Hz, mic RMS/VAD, Garmin HR, touch | Make the person findable; scripted self-care loop |
| **LINKED** | On; shows "Rescue team connected" | GATT connection kept; Wi-Fi joined on request for voice/history | Full | Two-way comms, rich data publish |

Every transition emits `EVT,mode,<MODE>,<reason>`. Reasons: `self_fall`, `self_sos`, `self_still` (RESCUE/LINKED only: **DORMANT never self-triggers on stillness**, only on impact, shake_sos or BOOT), `activate`, `serial`, `link`, `link_lost`, `disarm`.

### 4.1 Entering RESCUE (three triggers)
1. **Self-trigger (always armed, no radio needed):**
   - Fall/impact: |a| > `IMPACT_G` (2.8 g), then stillness.
   - SOS: wrist shaken hard for ≥ 3 s (`shake_sos`), or BOOT held 2 s.
   - From DORMANT (or HOME), an impact opens CHECK **immediately** (reason `IMPACT DETECTED`). If the CHECK then times out **or** stillness after the impact exceeds 10 s, `body_state` becomes `fall` and `fall_recent` is set. Impact detection is suppressed for 500 ms after each detected wrist gesture, so answers never count as impacts. Exception: SOS input goes **straight to the SOS screen**.
2. **Rescue activation (from a street node):** see §8.2.
3. **Pre-arm (story only):** while networks still work, a paired phone receiving a regional alert could send ARM. **Not implemented**; mention in the pitch only.

## 5. User interface (frozen screens)
Principles: few words, huge targets, strong colours (green = OK, amber = checking, red = help), black background, **language per device** (`lang` setting: `de`, `en`, `ar`; default `en`).

**Every screen shows:**
- The link indicator (top-left: `BEACON` / `RESCUER NEAR` / `RESCUER LINKED`).
- The device number.
- The battery level.

| Screen ID | When | Content | Inputs |
|---|---|---|---|
| `OFF` | DORMANT | Panel off | BOOT 2 s → SOS; impact → CHECK |
| `HOME` | RESCUE/LINKED idle | Heart rate (large), moving/still timer, big red **HOLD FOR HELP** button | Hold 3 s → SOS |
| `CHECK` | Still > `STILL_CHECK_S` or impact | "ARE YOU OK?", reason line (`NO MOVEMENT` / `IMPACT DETECTED`), countdown, huge green **I'M OK** | Touch I'M OK **or `wrist_yes`** → HOME; `wrist_no` → SOS immediately; timeout `CHECK_TIMEOUT_S` → SOS. Wrist detection is active on this screen. |
| `SOS` | SOS triggered | Pulsing red "HELP REQUESTED", time since sent, "Stay where you are" | Hold 3 s anywhere → cancel → HOME |
| `ASK` | Question received | Question text (large, wrapped) + **YES** (left, green) / **NO** (right, red) | Touch, **wrist gestures** (§6.4: twist = YES, up-down = NO), or voice when `answer_mode` allows |
| `MSG` | Message/update received | Header "FROM RESCUE TEAM" or "OFFICIAL UPDATE" + text | Tap to close |
| `TALK` | Push-to-talk | "Hold to talk" big button; plays incoming clip with a waveform | Hold → record (max 8 s) → send |
| `CONNECTING` | Link in progress | "Rescuer nearby. Connecting..." → "Rescue team connected" | none |

**Proximity indicator (base scope)**, shown on HOME, SOS and CHECK whenever a rescuer signal is heard:
- A band label, plus a pulse that speeds up as the trend improves: `RESCUE TEAM IN RANGE` → `RESCUE TEAM NEARBY` → `RESCUERS VERY CLOSE`.
- **Never a number of metres** (§6.5).
- Entering `very_close` for the first time plays `RESCUERS_CLOSE` once.

**Layout and visuals are specified to the pixel in `docs/layers/WATCH_UI.md` and `diagrams/watch_ui/flows.png`; build them as designed. WATCH.md is authoritative for behaviour; WATCH_UI.md is authoritative for layout and drawing.**

**UI behaviour rules:**
- **HOME:** a big `HELP` button with `HOLD 3 s`, a live hold fill and a tick each second, plus the hint `NEED HELP? HOLD BELOW`. Releasing before 3 s does nothing.
- **SOS:** dims to 25 % after 30 s without touch. The **first touch only wakes it** (no action); any motion also wakes it.
- **ASK:**
  - The question clip repeats every 20 s. After 60 s with no answer → `EVT,answer,<qid>,unclear,none` plus the `unanswered` flag, and the watch returns to the base screen.
  - A touch answer counts on **release inside the same button after ≥ 150 ms**.
  - `ANSWER SENT` confirmation is shown for 2 s.
- **TALK:** opened **only** by the rescuer's `RECORD` command, or when an incoming `PLAYURL` arrives. Closed by the X button or after 30 s idle. Recordings under 500 ms are discarded.
- **CONNECTING:** times out after 15 s back to the base screen. `CONNECTED` is shown for 4 s.
- **VERY CLOSE takeover:** full screen for 6 s the first time `very_close` is reached, with the `RESCUERS_CLOSE` phrase.
- **BATTERY LOW notice:** shown once below 10 % (tap or 8 s to close). The icon turns amber at 20 % and red at 10 %.
- **SOS band:** every overlay shown during SOS has a red `SOS ACTIVE m:ss` band at the top. **Closing an overlay never cancels SOS.**
- **Overlay queue:** priority ASK > MSG > notices (battery, very close). **Never stack two overlays**; queue them and show them one at a time.

Overlays (ASK/MSG/TALK) return to the previous base screen (HOME or SOS) when done. **An SOS stays visible underneath; an overlay never cancels it.**

**Audio cues:**
- A gentle chime before every played phrase or incoming message.
- A rising tone when SOS is sent.
- No sound in DORMANT.

## 6. Sensing and edge classification (rule-based now, model later)
### 6.1 Raw/derived signals (computed continuously in RESCUE/LINKED)
| Field | Unit | How (now) |
|---|---|---|
| `accel` / `gyro` | g / dps | QMI8658 at 62.5 Hz |
| `motion_rms` | g | RMS of (‖a‖−1 g) over a 2 s window |
| `still_s` | s | Time since last movement (‖a‖−1 > 0.08 g or ‖g‖ > 15 dps) |
| `impact_g_max_60s` | g | Max ‖a‖ in the last 60 s |
| `hr_bpm` / `hr_trend` | bpm / −1, 0, +1 | Garmin. Trend = slope of 60 s mean vs. previous 60 s (±5 bpm threshold). `0` with `hr_source:"none"` if no data for > 5 s |
| `audio_rms` | raw int16 RMS | ES8311 16 kHz, 16 ms blocks |
| `vad` | bool | Energy VAD: RMS > adaptive floor × 3 for ≥ 300 ms (replace with a model later) |

### 6.2 Classifiers (one object each, schema from §2)
| Classifier | Updated | Rule now (`source:"rule"`, `model_version:"rule-v1"`) | Later model |
|---|---|---|---|
| `body_state` | 1 Hz | `sos` if SOS active; `fall` if impact > 2.8 g followed by > 10 s still; `impact` if impact without stillness; `still_long` if `still_s` > 120 (demo: 30); `moving` if `motion_rms` > 0.05; else `ok` | IMU int8 CNN (Amber pipeline) |
| `gesture` | on event | Gyro rule, §6.4: twist (roll axis) = `wrist_yes`; up-down (pitch axis) = `wrist_no`; movement that's neither = `wrist_unclear`; sustained hard shaking = `shake_sos` | Small IMU gesture model (same labels) |
| `audio_class` | 1 Hz | `silence` if !vad; `speech` if vad and RMS < loud threshold; `shout` if RMS > loud threshold | Audio int8 CNN (Amber pipeline): speech / shout / knock / water_noise / other |

### 6.3 Frozen enums (final label sets)
- `body_state`: `ok`, `moving`, `still_long`, `fall`, `impact`, `shaking`, `sos`. (`shaking` is reserved for the future model, e.g. tremor or hypothermia, and is **never emitted by rule-v1**. It is unrelated to the `shake_sos` gesture.)
- `gesture`: `none`, `wrist_yes`, `wrist_no`, `wrist_unclear`, `shake_sos`
- `audio_class`: `silence`, `speech`, `shout`, `knock`, `water_noise`, `other`
- `answer`: `none`, `yes`, `no`, `unclear`
- `answer_mode` (how a victim answered): `touch`, `wrist`, `voice`, `button`, `none` (`none` = no answer before the ASK timeout; the answer is then `unclear`, matching COMMAND §7.1a)
- `mode`: `DORMANT`, `RESCUE`, `LINKED`

**Wrist answer convention:** shown on screen, and said in every question phrase: "**Twist your wrist for yes. Move your hand up and down for no.**" `wrist_yes` = yes, `wrist_no` = no, `wrist_unclear` = unclear. Why wrist, not taps: a trapped or injured person can often still move one wrist when they can't reach the screen or tap a surface. The movement is large and low-effort, and the gyro separates the two axes well.

### 6.4 Wrist gesture rule (rule-v1)
Answer gestures (`wrist_yes`/`wrist_no`/`wrist_unclear`) are only active while **ASK or CHECK** is shown, or a `MOVE_IF_HEAR` check is running, to avoid false answers. `shake_sos` (step 6) is the exception and is always active.
1. Take the gyro in dps. Two axes matter relative to the forearm: **roll** (twisting the forearm, i.e. pronation/supination) and **pitch** (bending the wrist up and down). Which board axis (x/y/z) and sign is roll or pitch depends on how the board sits on the wrist. Set it in `WRIST_ROLL_AXIS` / `WRIST_PITCH_AXIS` (App. A) after a **calibration step** (task W7): record each gesture 5 times and note which axis carries most of the energy.
2. Detect a **gesture window**: it opens when |gyro| on any axis exceeds `WRIST_PEAK_DPS`, and closes after `WRIST_QUIET_MS` below it, or at `WRIST_WINDOW_MS`.
3. Inside the window, count **direction reversals** on the roll and pitch axes (sign changes with |ω| > `WRIST_PEAK_DPS` on both sides). A gesture needs ≥ `WRIST_MIN_REVERSALS` (= 2, i.e. back-and-forth at least once fully).
4. Energy: E_roll = Σω_roll², E_pitch = Σω_pitch², E_other = Σ of the third axis². If E_roll / max(E_pitch, E_other) ≥ `WRIST_AXIS_RATIO`, the gesture is `wrist_yes`. If E_pitch / max(E_roll, E_other) ≥ the ratio, it's `wrist_no`. Otherwise it's `wrist_unclear`.
5. `confidence = clamp(0.5 + 0.15 × (ratio − WRIST_AXIS_RATIO), 0.5, 0.95)`. Use 0.4 for `wrist_unclear`.
6. **`shake_sos`:** |gyro| > 2 × `WRIST_PEAK_DPS` with ≥ 6 reversals sustained for ≥ 3 s. Active in any mode.
7. After an answer, ignore gestures for `WRIST_REFRACTORY_MS`. An ASK takes the **first** non-unclear gesture. Two `wrist_unclear` in a row → answer `unclear`.

### 6.5 Proximity to the rescuer (rule-based, base scope)
**Signal sources**, in priority order:
1. RSSI of the GATT connection to the street node (NimBLE `getRssi()` on the connected peer).
2. `WiFi.RSSI()` when joined to the street node's hotspot. The hotspot **is** the rescuer device.
3. A `PROX,<band>` command from the street node, which overrides (1)/(2) when the street node has a better estimate.

**Processing:**
- **Sampling and smoothing:** sample every 1 s; smoothed value = median of the last `PROX_MEDIAN_N` readings.
- **Trend:** sign of (mean of the last 5 s − mean of the 5 s before), with a dead-band of `PROX_TREND_DB`.
- **Bands,** with hysteresis (a band changes only after `PROX_HOLD_S` consecutive seconds beyond the threshold):

| Band | Smoothed RSSI | Victim text |
|---|---|---|
| `very_close` | ≥ `PROX_VERY_CLOSE_DBM` (−60) | `RESCUERS VERY CLOSE` |
| `near` | ≥ `PROX_NEAR_DBM` (−75) | `RESCUE TEAM NEARBY` |
| `in_range` | any reading | `RESCUE TEAM IN RANGE` |
| `unknown` | no reading for 10 s | (indicator hidden) |

- **Why bands, not metres:** water, bodies and rubble absorb 2.4 GHz, so metres would mislead. The thresholds are BLE-calibrated; Wi-Fi RSSI uses the same numbers for now, and W5b checks both.
- **Calibration:** measure the median RSSI at 1 m in the open and store it as `tx_power_1m` (beacon byte 21) so the street node can estimate distance from its side. The thresholds may be shifted by (measured 1 m − (−59)).
- **Safety:** `very_close` needs `PROX_HOLD_S` (5 s) of continuous strength, because announcing it too early to a trapped person is harmful.

## 7. Beacon v1 (RESCUE and LINKED modes)
A legacy BLE advertisement, **connectable**, interval 1 s.
- **Advert data:** flags AD (3 B) + manufacturer AD (1 B length + 1 B type 0xFF + the 22 B in the table below, which already include the company ID) = **27 B** of 31 (the payload is 22 B with byte 21 below).
- **Scan response:** complete local name `CAIRN-<id4>` (e.g. `CAIRN-4DD0`: 10 chars → 12 B AD) + 128-bit service UUID AD (18 B) = 30 B. Names must stay ≤ 11 chars; the DORMANT name `CAIRN-D4DD0` is exactly 31 B.
- **Backwards compatibility:** keep the name prefix scan working. `laptop/rescuer.py` matches names starting with `Lifeline` today, so update it to accept `CAIRN-` as well.

Manufacturer data (little-endian):
| Byte | Field | Type | Notes |
|---|---|---|---|
| 0–1 | company_id | u16 | `0xFFFF` (test ID; no assigned ID) |
| 2 | magic | u8 | `0x43` ('C') |
| 3 | version | u8 | `1` |
| 4–7 | device_id | u32 | Lower 4 bytes of the efuse MAC, little-endian. **Text form everywhere else** (`id4`): the low 16 bits as 4 uppercase hex chars, e.g. `4DD0` (App. G) |
| 8 | seq | u8 | Increments every advert payload change |
| 9 | mode | u8 | 0 DORMANT, 1 RESCUE, 2 LINKED |
| 10 | body_state | u8 | Index into the §6.3 enum |
| 11 | body_conf | u8 | 0–100 |
| 12 | hr_bpm | u8 | 0 = unknown |
| 13 | hr_trend | i8 | −1 / 0 / +1 |
| 14 | still_min | u8 | Minutes, capped at 255 |
| 15 | flags | u8 | bit0 vad, bit1 sos_active, bit2 fall_recent (≤ 10 min), bit3 answered_recent (≤ 2 min), bit4 low_battery (< 20 %), bit5 hr_external, bit6 needs_attention (CHECK timed out), bit7 reserved |
| 16 | motion_level | u8 | `min(15, floor(motion_rms / 0.02))` |
| 17 | sos_count | u8 | Since entering RESCUE |
| 18 | battery_pct | u8 | From AXP2101 (255 = unknown) |
| 19 | last_answer | u8 | Index into the `answer` enum |
| 20 | missed_checkins | u8 | CHECK timeouts since RESCUE |
| 21 | tx_power_1m | i8 | Calibrated RSSI at 1 m (default −59). The street node estimates distance from its side with it. |

A reference decoder belongs in `laptop/cairn_beacon.py` (to write). It must round-trip with the firmware encoder and pass the golden vector in App. K.

## 8. Link protocol (street node ↔ watch)
### 8.1 GATT service `…aa00` (exists; extend)
| Char | UUID suffix | Props | Payload |
|---|---|---|---|
| `cmd` | `aa01` | write | UTF-8 text commands (§8.3). **Already implements `JOIN\n<ssid>\n<pass>`.** |
| `evt` | `aa02` | notify | UTF-8 lines: `EVT,...`, plus `SNAP,<json>` (§9.1) every 2 s while connected. MTU: request 247 (macOS often gets ~185). If a line is longer than `mtu−3`, send `PART,<n>/<N>,<chunk>` notifications, each ≤ `mtu−3` bytes including the header; the receiver concatenates the chunks in order and parses when `n==N` |
| `info` | `aa03` | read | `{"schema":"cairn.watch.info.v1","device_id":..,"fw":"..","lang":"en","phrases":["HELP_COMING",...]}` |

**Becoming LINKED:**
- The watch becomes LINKED by **either** (a) a GATT write of `HELLO,<node_id>` to `cmd`, **or** (b) the first UDP packet from a host after the watch's UDP `HELLO`. Option (b) is what today's `rescuer.py` does: JOIN over BLE, disconnect, then UDP.
- The link timer resets on **any** GATT `cmd` write or UDP packet from `rescuer_ip`. With no traffic for 15 s and no GATT connection, the watch drops back to RESCUE (`EVT,mode,RESCUE,link_lost`). A BLE disconnect alone does **not** drop the link while UDP traffic continues.
- Indicator mapping for the old `linkState`: `BLE`→`BEACON`, `JOINING`/`WIFI`→`RESCUER NEAR`, `RESCUER`→`RESCUER LINKED`. Keep emitting `EVT,linkState,...` for compatibility.
- The street node should write `PING` every 5 s.

### 8.2 Activation (DORMANT → RESCUE)
- **Target path (activation advert):** a street node broadcasts manufacturer data `FF FF 43 01 A1 <area u16> <nonce u32> <ts u32> <tag u32>`, where `tag` = the first 4 bytes of HMAC-SHA256(`CAIRN_ACT_KEY`, **the 11-byte message `A1|area|nonce|ts` only**, never `43 01`; see App. F). The watch, scanning 100 ms every 5 s, verifies the tag and checks that the nonce wasn't seen before. **Phones as browser pages can't send adverts.** This needs a native app or a second ESP32, so it's **not required for the demo**.
- **Demo path (works with today's tools):** in DORMANT the watch sends a slow connectable advert named `CAIRN-D<id4>` (e.g. `CAIRN-D4DD0`, ≤ 11 chars) with the same service UUID. A street node (laptop `bleak` script run in macOS Terminal) connects and writes `ACTIVATE,<area>,<nonce>,<ts>,<tag>` to `cmd`. Exact encoding, freshness rule and test vector: App. F.
- **Bench path:** serial `ARM` / `DISARM`.
- **Key:** `CAIRN_ACT_KEY` is a 16-byte shared key, compiled from a git-ignored header `firmware/lifeline_watch_ui/secrets.h`; template `secrets.example.h`. For a hackathon this proves authenticity, not real-world security.

### 8.3 Commands (same parser for serial, GATT `cmd`, and UDP)
Parsing rules:
- One command per line. Fields are comma-separated, and **the last field takes the rest of the line** (so text may contain commas). Names are case-sensitive.
- Legacy space forms stay: `ASK <text>`, `MSG <text>` (= `SHOW,TEAM,<text>`), `CHECK` (= `CHECKIN`). A space immediately after `ASK`/`MSG` means the legacy form.

| Command | Effect | Reply event |
|---|---|---|
| `HELLO,<node_id>` | Mark linked; remember node | `EVT,mode,LINKED,link` |
| `PING` | Keep-alive | none |
| `ARM` / `DISARM` | Mode change. Serial: no auth. Over GATT/UDP: `DISARM,<area>,<nonce>,<ts>,<tag>` (App. F, type byte `0xA0`) | `EVT,mode,...` |
| `ACTIVATE,<area>,<nonce>,<ts>,<tag>` | Authenticated arm (App. F) | `EVT,mode,RESCUE,activate` or `EVT,error,bad_tag` |
| `ASK,<question_id>,<answer_mode_mask>[,<text>]` | Show ASK; play phrase `<question_id>` if stored; mask bits: 1 touch, 2 wrist, 4 voice | `EVT,answer,<question_id>,<yes/no/unclear>,<answer_mode>` |
| `ASKTEXT,<text>` | Legacy free-text YES/NO (keep `ASK <text>` working for the old serial tooling) | as above, with `question_id` = `CUSTOM`. **The old `EVT,answer,YES,<text>` format is dropped**: `rescuer.py` only prints answers, so nothing parses it. |
| `ACK` | Same as `PING`; also sets `rescuer_ip` when it arrives over UDP (what `rescuer.py` sends). No reply. | none |
| `PLAY,<phrase_id>` | Chime + play stored clip in device `lang`; shows the §10 English text (FROM RESCUE TEAM card) while it plays, closing 4 s after the clip ends or on tap (no `msg_read`); it replaces a CONNECTING/CONNECTED/VERY CLOSE screen or an older phrase, otherwise it queues. Added 2026-11-28, user-approved. | `EVT,played,<phrase_id>` or `EVT,error,no_clip` |
| `SHOW,<kind>,<text>` | MSG screen; kind `TEAM` or `OFFICIAL` | `EVT,msg_read` on dismiss |
| `CHECKIN` | Open the CHECK screen now | `EVT,check,ok` / `EVT,sos,no_response` |
| `SOS` / `CLEAR` | Force SOS / reset to HOME | `EVT,screen,...` |
| `CHECK` | Alias of `CHECKIN` (legacy) | as `CHECKIN` |
| `LANG,<de/en/ar>` | Set UI and phrase language | `EVT,lang,<x>` |
| `JOIN\n<ssid>\n<pass>` | Join Wi-Fi (exists) | `EVT,wifi_ip,...` / `EVT,wifi_fail,<code>` |
| `RECORD,<max_s>` | Open TALK, record a victim clip (≤ 8 s), upload (§8.4) | `EVT,clip_uploaded,<clip_id>` |
| `PLAYURL,<url>` | Download and play a rescuer clip (§8.4) | `EVT,played,url` |
| `HISTORY,<since_s>` | Upload history (§9.2) | `EVT,history_uploaded,<n>` |
| `SYNCPHRASES,<base_url>` | Download every §10 phrase for the current `lang` into FFat | `EVT,phrases_synced,<n_ok>,<n_fail>` |
| `TIME,<unix>` | Set the clock (the street node sends it right after `HELLO`) | `EVT,time,<unix>` |
| `PROX,<very_close/near/in_range/unknown>` | Street node's proximity estimate; overrides the watch's own for 15 s | `EVT,prox,<band>,<rssi>,<trend>,<source>` (source `ble`/`wifi`/`rescuer`, same as `proximity.source`) |
| `SIMBATT,<pct>` | Debug only: pretend battery level (`-1` = real reading) for demoing the battery screen | `EVT,battery,<pct>,sim` |
| `STATUS` | One-line status | `EVT,status,...` (exists) |
| `SNAP` | Send one snapshot now | `SNAP,<json>` |

### 8.4 Wi-Fi bulk channel (only for voice clips and history)
The HTTP side is hosted by the **street node (rescuer phone, `docs/layers/PHONE.md` §4.5, port 8000)**. For testing without the phone, the watch builder writes a minimal stub `laptop/street_server.py` (FastAPI, port 8000) with exactly the endpoints below.
- **Join:** via `JOIN` (exists). The watch is a station; the hotspot belongs to the street node or the laptop. **2.4 GHz only.**
- **UDP 4210 (exists):** after joining, the watch broadcasts `HELLO,<id>,<ip>`; the first replying host becomes `rescuer_ip`. **All §8.3 commands are also accepted over UDP.** Events and snapshots are mirrored to `rescuer_ip`.
- **HTTP (new, uses TCP, so reliable):** the street node or laptop runs an HTTP server on `rescuer_ip:8000`.
  - Victim clip: `POST /api/watch/<device_id>/clip` with `audio/wav` body (16 kHz, mono, 16-bit, ≤ 8 s ≈ 256 KB). Response `{"clip_id":"..."}`.
  - History: `POST /api/watch/<device_id>/history` with an NDJSON body (§9.2).
  - Rescuer clip: the watch `GET`s the URL from `PLAYURL` (WAV, same format) and plays it.
  - Phrase provisioning (bench/setup only): `GET /api/phrases/<lang>/<phrase_id>.wav` → stored to FFat `/phrases/<lang>/<phrase_id>.wav`. Triggered by serial/GATT `SYNCPHRASES,<base_url>`.

## 9. Data published after linking
### 9.1 Snapshot `cairn.watch.v1` (every 2 s over GATT `evt` + UDP; on demand via `SNAP`)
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
  "device": {"battery_pct": 64, "fw": "cairn-watch-0.2.0"}
}
```
- **Field names and enums are frozen.** Unknown values use `null`. **Never omit keys.**
- Keep the JSON under 900 bytes.

### 9.2 History (NDJSON, one record per second, ring buffer of 30 min in PSRAM)
`{"t":<uptime_s>,"bs":"still_long","hr":118,"mr":0.01,"vad":0,"scr":"SOS"}` plus event records `{"t":..,"ev":"fall"|"sos"|"check_timeout"|"answer","v":"..."}`.

### 9.3 Events (serial + GATT + UDP), canonical list
`mode, prox, screen, answer, played, msg_read, check, sos, sos_cancel, impact, fall, still_long, link, linkState, join_request, wifi_ip, wifi_fail, rescuer, clip_uploaded, history_uploaded, phrases_synced, lang, battery, time, status, error`. Error codes include `bad_tag`, `replay`, `no_clip`, `bad_wav`, `ffat_full`, `upload_incomplete`. Serial-only `DBG,...` lines are debug output and not part of the interface. The history record value `unanswered` (for an ASK timeout) is a history label, not an `answer` enum value. Format `EVT,<name>[,<args>]`. **Existing names stay** (consumers already parse `EVT,screen`, `EVT,answer`, `EVT,impact`, `EVT,still_long`, `EVT,sos`, `EVT,link...`, `EVT,wifi_ip`, `EVT,rescuer`). Note the current firmware emits `EVT,linkState,...`. Keep it, and add `EVT,mode,...`.

## 10. Phrase library (frozen IDs; text per language)
Stored as WAV, 16 kHz, mono, 16-bit, ≤ 4 s, in FFat `/phrases/<lang>/<ID>.wav`. About 20 IDs × 3 languages × ~100 KB ≈ 6 MB, which fits in 9 MB. Generated offline with Gradium TTS (`docs/PARTNERS.md`), or Gemini `gemini-3.8-flash-tts` for Arabic if needed.
| ID | English text (source of truth) |
|---|---|
| `CHIME` | (tone only) |
| `HELP_COMING` | "Help is coming. You are not alone." |
| `STAY_STILL` | "Stay where you are if it is safe." |
| `MOVE_IF_HEAR` | "If you can hear me, move your wrist." |
| `ARE_YOU_OK` | "Are you okay? Twist your wrist for yes. Move your hand up and down for no." |
| `ARE_YOU_TRAPPED` | "Are you trapped? Twist your wrist for yes. Move your hand up and down for no." |
| `ARE_YOU_HURT` | "Are you hurt? Twist your wrist for yes. Move your hand up and down for no." |
| `CAN_YOU_MOVE` | "Can you move? Twist your wrist for yes. Move your hand up and down for no." |
| `ANYONE_WITH_YOU` | "Is anyone with you? Twist your wrist for yes. Move your hand up and down for no." |
| `BREATHING_OK` | "Are you breathing normally? Twist your wrist for yes. Move your hand up and down for no." |
| `RESCUERS_CLOSE` | "Rescuers are close. Knock or shout when you hear them." |
| `RESCUERS_MINUTES` | "Rescuers are on their way." (no time promised) |
| `COVER_MOUTH` | "Cover your mouth and nose from dust." |
| `GO_UP` | "If water is rising and you can move, go upstairs." |
| `SAVE_ENERGY` | "Rest and save your energy. We are checking on you." |
| `WE_HEARD_YOU` | "We heard you. Help is on the way." |
| `SPEAK_NOW` | "Speak after the tone." |
| `CHECKING_AGAIN` | "We will check on you again soon." |
- **On screen:** `PLAY,<id>` also shows the text above on the MSG card while the clip plays and 4 s after (English, the only on-screen language for now).
- **Never promise a time.** No phrase states minutes or ETAs. The model and command centre use `SHOW,TEAM,<text>` for anything time-specific, after human approval.
- **Questions (`ASK,<question_id>`)** are the IDs starting with `ARE_`, `CAN_`, `ANYONE_`, `BREATHING_`, `MOVE_IF_`. If a clip is missing, the watch shows the text only and still emits answers.

## 11. Scripted autonomy on the watch (no network needed)
| Trigger | Action |
|---|---|
| Entering RESCUE by self-trigger | CHECK screen + `ARE_YOU_OK` |
| CHECK timeout | SOS + `HELP_COMING` + flag `needs_attention` |
| SOS active, every 3 min | `HELP_COMING` or `SAVE_ENERGY` (alternate) |
| `still_long` while in SOS, every 5 min | `MOVE_IF_HEAR`; **any** wrist gesture or movement within 20 s counts as `yes` (`EVT,answer,MOVE_IF_HEAR,...`); none → `no` and `missed_checkins`+1 |
| Linked for the first time | `WE_HEARD_YOU` |
| A rescuer command arrives | Scripted loop pauses for 60 s (no talking over the rescuer) |
All intervals are constants in one config block.

## 12. Implementation status and gap list (ordered)
**Already working** (`firmware/lifeline_watch_ui`):
- 5 screens (HOME, CHECK, SOS, ASK, MSG).
- IMU, mic RMS, touch.
- Garmin HR over BLE.
- Connectable advert `Lifeline-17` + GATT `cmd` JOIN.
- Wi-Fi join, UDP 4210 HELLO/ACK + command mirror.
- Serial protocol; STATUS.
- Thresholds: STILL_CHECK 30 s, impact 2.8 g.

**To build, in this order (each with an acceptance test):**
| # | Task | Done when |
|---|---|---|
| W1 | Unified command parser (§8.3) for serial/GATT/UDP; keep the legacy `ASK <text>`, `MSG <text>` | All commands accepted on serial; old `rescuer.py` still works |
| W2 | Modes + DORMANT (panel off, `CAIRN-D` advert, IMU low rate, BOOT/impact wake) + `ARM`/`DISARM` | Serial `DISARM` turns the screen off; impact or BOOT wakes; `EVT,mode` emitted |
| W3 | Beacon v1 encoder (§7) + `laptop/cairn_beacon.py` decoder + scanner script | Terminal scan shows decoded fields that match serial `SNAP` |
| W4 | Classifier objects + snapshot JSON (§6, §9.1) over serial/GATT `evt`/UDP | `SNAP` validates against §9.1 (all keys present) |
| W5 | GATT `evt` notify + `info` read + LINKED/link_lost logic | bleak script connects, gets `SNAP` every 2 s, link_lost after 15 s silence |
| W5b | Proximity (§6.5): RSSI sampling from the GATT peer / Wi-Fi, median, trend, hysteresis bands, on-screen indicator, `PROX` command, `EVT,prox`, beacon byte 21 | Walk the laptop away from and towards the watch: the band changes no more than once per `PROX_HOLD_S`; `very_close` only within ~1–2 m in the open; the trend arrow follows the direction of the walk. Log the 1 m calibration value in the PR. |
| W6 | Speaker playback (ES8311 DAC + GPIO46) + FFat phrases + `PLAY`, `SYNCPHRASES` | `PLAY,HELP_COMING` is audible; missing clip → `EVT,error,no_clip` |
| W7 | Wrist gestures (§6.4): calibration, then `wrist_yes`/`wrist_no` answers on ASK | After calibration, 10 twists → ≥ 9 `yes` and 10 up-down → ≥ 9 `no`, with the board worn on a wrist; 30 s of ordinary arm movement with no ASK open → 0 answers |
| W8 | Scripted autonomy loop (§11) | Bench run: self-trigger → CHECK → timeout → SOS → periodic phrases |
| W9 | `RECORD` + HTTP clip upload; `PLAYURL` | Clip arrives on laptop and plays; laptop clip plays on watch |
| W10 | `ACTIVATE` with HMAC (demo path) | Wrong tag rejected; right tag arms |
| W11 | History ring buffer + `HISTORY` upload | NDJSON with 30 min of 1 Hz records arrives |
| W12 (P3) | Replace rules with TinyML models (same schema) | Only `source`, `confidence`, `model_version` change |

## 13. Testing
- **Bench harness (to write):** `laptop/watch_bench.py`, run from the project venv using pyserial. It sends commands over serial, asserts on the `EVT`/`SNAP` replies, and runs scripted scenarios (self-trigger → SOS; ASK + touch answer; DORMANT/ARM).
- **Before running, check the board is on `/dev/cu.usbmodem101`.** Never hold the port while uploading.
- **BLE tests:** scripts using `bleak` must be run by the user in the macOS Terminal app (the Claude app lacks Bluetooth permission). Provide exact commands.
- **Hardware checks only a human can confirm:** screen appearance, speaker volume, touch feel. List these explicitly in the PR description.
- **Regression:** `laptop/rescuer.py` (JOIN → UDP → `ASK` → answer) must keep working after every change.

## 14. Constraints and conventions
- One sketch, `firmware/lifeline_watch_ui`. Split into `.h/.cpp` modules when it grows: `modes`, `beacon`, `link`, `ui`, `sense`, `audio`, `phrases`. Arduino build commands are in `docs/HARDWARE.md`.
- **Pitfalls:**
  - Enum params in `.ino` → use `int` and cast.
  - No variable named `link`.
  - CO5300 display; TCA9554 init before display.
  - PSRAM for big buffers (history, clips).
- **Secrets:** `secrets.h` is git-ignored; commit `secrets.example.h` with zero keys.
- **Firmware version:** bump `fw` in the snapshot on every merged change.

## 15. Decisions (were open questions)
1. **Dormant demo path:** the slow connectable `CAIRN-D<id4>` advert is accepted for the demo. A fully silent watch (activation adverts from a native app or a second ESP32) is a **pitch/script point only**.
2. **Screen language:** English only for now (App. B).
3. **Stillness:** `STILL_CHECK_S` = 30 (`DEMO_MODE 1` is the default for the demo build).
4. **How it's worn in the demo:** the board is tied to the user's wrist with a handkerchief in a **fixed orientation**, and powered from a **USB power bank** (no LiPo).
   - The user will provide a **baseline gyro/accel reading** in that orientation. Use it to set `WRIST_ROLL_AXIS` / `WRIST_PITCH_AXIS` and their signs in W7, and record it in App. A.
   - Battery: there's no battery, so the beacon reports `battery_pct = 255` and JSON reports `null`. The battery-low screen is demonstrated with the debug command `SIMBATT,<pct>`.
5. **Scope:** nothing is cut. W1–W12 stay; scope down only if we struggle.

## 16. Change log
- 2026-11-28: cross-branch audit (no interface change): §9.3 lists the events/error codes the firmware already emits (`join_request`, `phrases_synced`, `battery`, `time`, `upload_incomplete`); `answer_mode` documents `none` (already used by COMMAND §7.1a); `DBG` lines are debug only.
- 2026-11-28: PLAY also shows phrase text (user-approved). §8.3 `PLAY` row and §10: the existing MSG card layout (WATCH_UI.md, FROM RESCUE TEAM header) shows the §10 text in `lang` (English fallback) while the clip plays and for 4 s after; it replaces transient link screens (CONNECTING/CONNECTED/VERY CLOSE) or an older phrase, otherwise it queues; no `msg_read`.
- 2026-11-28: integration pass (no interface change): title marked FROZEN; §8.4 says the phone hosts the real HTTP :8000 server and `laptop/street_server.py` is a test stub.
- 2026-11-28: correction (no interface change): §8.2's HMAC scope now matches App. F (only the 11-byte message is signed). Found by the phone-spec review.
- 2026-11-28: **FROZEN.** Decisions recorded (§15: dormant demo path, 30 s stillness, worn with a handkerchief on a power bank, no scope cuts). UI behaviour rules and strings merged from WATCH_UI.md. `SIMBATT` debug command added.
- 2026-11-28: on-screen text is English only for now (user). String keys are kept so `de` can be added later.
- 2026-11-28: initial draft (reviewer chat).
- 2026-11-28: second fresh-agent review fixes (DORMANT name, constant units, ACK, answer format, gesture scope, `shaking` reserved, RIFF parsing, transcripts).
- 2026-11-28: proximity bands (§6.5) added to base scope: beacon byte 21, `PROX` command, snapshot `proximity`, task W5b.
- 2026-11-28: replaced tap gestures with wrist gestures (twist = yes, up-down = no, shake = SOS), at the user's request: more robust for trapped victims.
- 2026-11-28: filled gaps from a fresh-agent review: scan response size, byte maths, LINKED via UDP, legacy aliases, constants, strings, audio, storage, battery, auth test vector, concurrency, fixtures.

## Appendix A. Constants (one config block in firmware, `config.h`)
| Name | Value | Notes |
|---|---|---|
| `IMU_HZ_ACTIVE` / `IMU_HZ_DORMANT` | 62.5 / 15.6 | QMI8658 ODR codes 0x07 / 0x09 |
| `MOVE_ACC_G` / `MOVE_GYRO_DPS` | 0.08 / 15 | Movement definition |
| `IMPACT_G` | 2.8 | |
| `FALL_STILL_S` | 10 | Stillness after an impact |
| `STILL_CHECK_S` | 30 demo / 120 real | `#define DEMO_MODE 1` |
| `CHECK_TIMEOUT_S` | 20 | |
| `HOLD_SOS_MS` / `HOLD_CANCEL_MS` / `BOOT_SOS_MS` | 3000 / 3000 / 2000 | |
| `WRIST_ROLL_AXIS` / `WRIST_PITCH_AXIS` | 1 (y) / 0 (x) | §6.4. W7 calibration (handkerchief mount, screen up; still accel 0.03/0.16/−0.91 g): gentle twists put 20–100× more gyro energy on y than x/z; gentle up-downs 6–10× more on x than y |
| `WRIST_PEAK_DPS` | 60 | Threshold for a deliberate movement |
| `WRIST_QUIET_MS` / `WRIST_WINDOW_MS` | 400 / 2500 | Gesture window |
| `WRIST_MIN_REVERSALS` | 2 | |
| `WRIST_AXIS_RATIO` | 2.0 | Dominant axis vs. others |
| `WRIST_REFRACTORY_MS` | 1500 | After an answer |
| `SHAKE_SOS_S` | 3 | Sustained hard shaking → `shake_sos` |
| `VAD_FLOOR_ALPHA` | 0.01 per 16 ms block | Floor = moving average of RMS while vad is false |
| `VAD_RATIO` / `VAD_MIN_MS` | 3.0 / 300 | |
| `LOUD_RMS` | 4000 | Above → `shout` |
| `HR_STALE_MS` / `HR_TREND_BPM` | 5000 / 5 | |
| `ADV_INTERVAL_RESCUE_MS` / `ADV_INTERVAL_DORMANT_MS` | 1000 / 2000 | |
| `DORMANT_SCAN_WINDOW_MS` / `DORMANT_SCAN_PERIOD_MS` | 100 / 5000 | Target path only |
| `LINK_TIMEOUT_MS` / `SNAP_PERIOD_MS` | 15000 / 2000 | |
| `CLIP_MAX_S` | 8 | 16 kHz mono 16-bit |
| `HISTORY_S` | 1800 | 1 Hz; ~24 B packed per record → ~43 KB in PSRAM |
| `AUTO_PHRASE_SOS_S` / `AUTO_MOVECHECK_S` / `RESCUER_QUIET_S` | 180 / 300 / 60 | §11 |
| `ACT_FRESH_S` / `ACT_NONCE_CACHE` | 600 / 16 | App. F |
| `PROX_MEDIAN_N` / `PROX_TREND_DB` / `PROX_HOLD_S` | 7 / 3 / 5 | §6.5 |
| `PROX_VERY_CLOSE_DBM` / `PROX_NEAR_DBM` / `TX_POWER_1M_DEFAULT` | −60 / −75 / −59 | Calibrate in W5b |

## Appendix B. Screen strings (the only on-screen text; English is the source of truth)
The built-in GFX font is ASCII only.
- **On-screen language: `en` only for now.** All screen text must come from `strings.h` keys (never inline literals), so adding `de` later is a second column plus optionally a font with umlauts. The `de` column below is **not built**; it's kept as a draft for later.
- **Arabic is audio-only** (phrase clips); with `lang=ar`, screen text falls back to `en`.

| Key | en | de (later, not built) |
|---|---|---|
| HOLD_FOR_HELP | HOLD FOR HELP | ZUM HILFERUF HALTEN |
| ARE_YOU_OK | ARE YOU OK? | GEHT ES IHNEN GUT? |
| IM_OK | I'M OK | MIR GEHT ES GUT |
| NO_MOVEMENT | NO MOVEMENT | KEINE BEWEGUNG |
| IMPACT | IMPACT DETECTED | STURZ ERKANNT |
| SENDING_HELP_IN | Sending help in %d | Hilfe in %d |
| HELP_REQUESTED | HELP REQUESTED | HILFE ANGEFORDERT |
| STAY | Stay where you are | Bleiben Sie, wo Sie sind |
| HOLD_CANCEL | hold 3s to cancel | 3s halten zum Abbrechen |
| BEACON | BEACON ON | SIGNAL AKTIV |
| RESCUER_NEAR | RESCUER NEAR | RETTER IN DER NAEHE |
| RESCUER_LINKED | RESCUER LINKED | RETTER VERBUNDEN |
| CONNECTING | Rescuer nearby. Connecting... | Retter in der Naehe. Verbinde... |
| CONNECTED | Rescue team connected | Rettungsteam verbunden |
| YES / NO | YES / NO | JA / NEIN |
| HOLD_TO_TALK | HOLD TO TALK | ZUM SPRECHEN HALTEN |
| FROM_TEAM | FROM RESCUE TEAM | VOM RETTUNGSTEAM |
| OFFICIAL | OFFICIAL UPDATE | OFFIZIELLE MELDUNG |
| PROX_IN_RANGE | RESCUE TEAM IN RANGE | RETTUNGSTEAM IN REICHWEITE |
| PROX_NEAR | RESCUE TEAM NEARBY | RETTUNGSTEAM IN DER NAEHE |
| PROX_VERY_CLOSE | RESCUERS VERY CLOSE | RETTER GANZ NAH |
| YOUR_SIGNAL_ON | YOUR SIGNAL IS ON | – |
| NOT_ALONE | YOU ARE NOT ALONE | – |
| SENT_AGO | SENT %s AGO | – |
| HELP / HOLD_3S | HELP / HOLD 3 s | – |
| NEED_HELP_HINT | NEED HELP? HOLD BELOW | – |
| KEEP_HOLDING | KEEP HOLDING | – |
| TWIST_OK / UPDOWN_HELP | TWIST WRIST = OK / HAND UP-DOWN = HELP | – |
| TAP_CLOSE | TAP TO CLOSE | – |
| ANSWER_SENT | ANSWER SENT | – |
| RECORDING / SENT / PLAYING / HOLD_REPLY | RECORDING / SENT / PLAYING / HOLD TO REPLY | – |
| KNOCK_SHOUT | KNOCK OR SHOUT | – |
| BATTERY_LOW / SIGNAL_STAYS_ON | BATTERY LOW / YOUR SIGNAL STAYS ON | – |
| SOS_ACTIVE | SOS ACTIVE %s | – |
| Q_<question_id> | One screen string per question ID: ARE YOU OK? / ARE YOU TRAPPED? / ARE YOU HURT? / CAN YOU MOVE? / IS ANYONE WITH YOU? / BREATHING NORMALLY? / CAN YOU HEAR ME? | – |
| WRIST_HINT | twist wrist = yes, up-down = no | Handgelenk drehen = ja, hoch-runter = nein |

## Appendix C. Audio recipe (ES8311 + I2S)
- **One I2S port, half duplex.** Record and play are mutually exclusive (an `audioBusy` flag). VAD/RMS sampling pauses during playback, so the speaker doesn't trigger the VAD.
- **Pins:** reuse the existing `i2s.setPins(BCLKPIN, WSPIN, DIPIN, DOPIN, MCLKPIN)` call as-is; it works. Ignore the DIN/DOUT naming confusion in HARDWARE.md.
- **Mic (exists):** `i2s.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)`, `es8311_microphone_config(h, false)`, gain `ES8311_MIC_GAIN_36DB`.
- **Playback:**
  1. Keep the same I2S setup; `es8311_init` already configures the DAC path.
  2. Call `es8311_voice_volume_set(h, 75, NULL)` and `es8311_voice_mute(h, false)`.
  3. Set `PA` (GPIO46) HIGH 10 ms before the first sample, and LOW 50 ms after the last.
  4. Stream the WAV (from FFat or HTTP) in 1024-sample chunks with `i2s.write`.

  Check the exact function names in the sketch's `es8311.h`. If the sound is too quiet, try volume 85–90 and report back to a human.
- **WAV:** walk the RIFF chunks to `data` (TTS files may include a `LIST` chunk, so don't assume 44 bytes); check `fmt`. Anything that isn't 16 kHz mono 16-bit gets `EVT,error,bad_wav`.

## Appendix D. Storage
- `#include <FFat.h>`; `FFat.begin(true)` formats the partition if mounting fails. Partition label `ffat` (from the `app3M_fat9M_16MB` scheme).
- Layout: `/phrases/<lang>/<ID>.wav`, `/cfg.json` (`{"lang":"de"}`).
- Before `SYNCPHRASES`, require `FFat.freeBytes()` > 1.5 MB, else `EVT,error,ffat_full`. A missing file means no clip (text-only fallback).
- History and clip buffers live in PSRAM (`ps_malloc`), never in FFat.

## Appendix E. Battery
XPowersLib 0.3.2 (installed):
```cpp
XPowersAXP2101 pmu;
pmu.begin(Wire, AXP2101_SLAVE_ADDRESS /*0x34*/, IIC_SDA, IIC_SCL);
pmu.getBatteryPercent();
```
If there's no battery or the call fails, report `255` in the beacon and `null` in JSON.

## Appendix F. Activation and DISARM authentication
- `CAIRN_ACT_KEY`: 16 bytes from `secrets.h`.
- **Message** (packed, little-endian, 11 bytes): `type u8 (0xA1 activate / 0xA0 disarm) | area u16 | nonce u32 | ts u32`.
- **Tag:** the first 4 bytes of HMAC-SHA256(key, message), computed with mbedTLS `mbedtls_md_hmac` (included in the ESP32 core).
- **Hex fields are parsed case-insensitively.** DISARM and ACTIVATE share the same 16-entry nonce ring.
- **Text form:** `ACTIVATE,<area hex4>,<nonce hex8>,<ts decimal unix>,<tag hex8>`.
- **Freshness:** the watch has no reliable clock. It ignores `ts` until it has received `TIME,<unix>` once; after that it requires |ts − now| ≤ 600 s.
- **Replay protection:** a nonce already in the 16-entry ring is always rejected with `EVT,error,replay`.
- **Test vector:** key = bytes 0x00..0x0F, type 0xA1, area 0x0001, nonce 0xDEADBEEF, ts 1795867200 → message `a10100efbeadde40c20a6b` → tag **`87d107ff`** → command `ACTIVATE,0001,DEADBEEF,1795867200,87d107ff`.
- **Advert form (target path):** manufacturer data `FFFF 43 01`, then the same 11-byte message, then the 4-byte tag.

## Appendix G. Formatting conventions
| Thing | Format |
|---|---|
| `device_id` in the beacon | u32, little-endian |
| `id4` (name, snapshot, events, URLs, screen `#4DD0`) | Low 16 bits of `device_id` as 4 uppercase hex chars |
| `info.device_id` | Full 8-char uppercase hex string |
| `ASK` answer mask | Decimal text: 1 = touch, 2 = wrist, 4 = voice (e.g. `3` = touch + wrist). Default when omitted: `3` |
| Screen names in `EVT,screen` | `OFF, HOME, CHECK, SOS, ASK, MSG, TALK, CONNECTING` |
| Booleans in events | `0` / `1` |
| Floats in events | 2 decimals |

## Appendix H. Concurrency and radio budget
- **NimBLE connections:** at least 3 (Garmin client + street-node server + one spare). Define `CONFIG_BT_NIMBLE_MAX_CONNECTIONS 3` in NimBLE-Arduino's `nimconfig.h`, or before the include.
- **Garmin:** the HR client is disconnected in DORMANT and reconnects on entering RESCUE.
- **Scanning:** DORMANT target-path scanning stops while Wi-Fi is up.
- **Threading:** BLE callbacks only set flags or push to queues. All state changes, drawing, audio and HTTP happen in `loop()` (Core 1). HTTP transfers are chunked (≤ 4 KB per loop iteration), so the UI and link timer keep running.
- **Stress acceptance:** during a clip upload, HR updates keep arriving with gaps ≤ 5 s, and the UI keeps redrawing at ≥ 5 fps.

## Appendix I. Module layout (when splitting the sketch)
| File | Contents |
|---|---|
| `config.h` | App. A constants |
| `strings.h` | App. B strings |
| `sense.*` | IMU, mic, VAD, classifiers |
| `hr.*` | Garmin client |
| `beacon.*` | Beacon encoder |
| `link.*` | GATT server, UDP, HTTP, command parser |
| `modes.*` | State machine, §11 scripted autonomy |
| `ui.*` | Screens |
| `audio.*` | App. C |
| `store.*` | App. D |
| `power.*` | App. E |
| `auth.*` | App. F |

Keep the `es8311*` files as they are.

## Appendix J. Libraries
- esp32 core 3.3.3 (includes WiFi, HTTPClient, FFat, mbedTLS)
- NimBLE-Arduino 2.5.0
- GFX Library for Arduino 1.6.2 (`--library ~/Documents/Arduino/libraries/GFX_Library_for_Arduino`)
- XPowersLib 0.3.2

**Don't add new libraries without asking.**

## Appendix K. Fixtures and expected transcripts
**Golden beacon:**

| Field | Value |
|---|---|
| id | `0x46464DD0` |
| seq | 7 |
| mode | RESCUE |
| body_state | `fall` (index 3), conf 60 |
| HR / trend | 118 / +1 |
| still | 12 min |
| flags | `0x42` (sos_active + needs_attention) |
| motion_level | 1 |
| sos_count | 1 |
| battery | 64 |
| last_answer | yes (1) |
| missed | 2 |
| tx_power_1m | −59 |

Resulting manufacturer payload: `ff ff 43 01 d0 4d 46 46 07 01 03 3c 76 01 0c 42 01 01 40 01 02 c5`.

Commit `laptop/fixtures/beacon_v1.hex` and `laptop/fixtures/snapshot_v1.json` (the §9.1 example). Both the decoder and the firmware tests use them.

**`watch_bench.py` transcript format:** `> command`, then the expected `< EVT,...` lines, with a timeout per step.
- **W1:** `> STATUS` → `< EVT,status,` (prefix match); `> ASK Are you hurt?` → `< EVT,screen,ASK`
- **W2:** `> DISARM` → `< EVT,mode,DORMANT,serial` and `< EVT,screen,OFF`; `> ARM` → `< EVT,mode,RESCUE,serial`
- **W4:** `> SNAP` → a `SNAP,{...}` line whose JSON has every key in §9.1
- **W6:** `> PLAY,HELP_COMING` → `< EVT,played,HELP_COMING` within 6 s; a human confirms it's audible
- **W5b:** `> PROX,near` → `< EVT,prox,near,` (prefix match), ending in `,rescuer`
- **W8:** `> CHECKIN`, wait 20 s with no input → `< EVT,sos,no_response` and `< EVT,screen,SOS`
- **W11:** `> HISTORY,60` (linked, stub server running) → `< EVT,history_uploaded,` with n ≥ 55
- **W10:** in DORMANT, before any `TIME`: `> ACTIVATE,0001,DEADBEEF,1795867200,87d107ff` → `< EVT,mode,RESCUE,activate`; sending it again → `< EVT,error,replay`
