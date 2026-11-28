# Plan and status (keep this file current: update the checkboxes when you finish something)

Deadline **Sun 29 Nov 14:00**. Finalist pitches 15:30.

## Done
- [x] Watch firmware: emergency UI (5 screens), IMU/mic/touch, Garmin HR over BLE, BLE beacon + JOIN, Wi-Fi/UDP link, serial protocol
- [x] BLE → Wi-Fi → laptop handover tested end to end (`laptop/rescuer.py`)
- [x] Partner keys: Gemini, Gradium, Tavily, ClickHouse tested; Distil $200
- [x] llama.cpp installed; SD-card storage rule set up
- [x] Diagram, challenge briefs, video script draft, pitch lines

## Priority order (if time runs short, cut from the bottom)
**Watch (edge node): spec `docs/layers/WATCH.md` (FROZEN), UI `docs/layers/WATCH_UI.md` + `diagrams/watch_ui/flows.png`. Full scope, no cuts:**
- [x] W1 unified command parser · [x] W2 modes + DORMANT · [x] W3 beacon v1 + `laptop/cairn_beacon.py` (golden vector + serial check pass; live BLE scan by the user pending) · [x] W4 classifiers + snapshot · [x] W5 GATT evt/info + LINKED (bleak: info, HELLO→LINKED, SNAP every 2 s with PART chunks, ASK answered by touch; back to RESCUE after disconnect) · [ ] W5b proximity bands (`PROX` passes; BLE RSSI in_range→near after 5 s hold seen in the GATT test; 1 m calibration + very_close walk pending)
- [x] W6 speaker + phrases (PLAY + SYNCPHRASES bench-tested with placeholder tones; real Gradium clips + volume check pending) · [x] W7 wrist gestures (calibrated: twist=y, up-down=x, frozen rule unchanged; twists 10/10 yes, up-downs 8/10 no, below the 9/10 target, accepted by the user; small up-downs mix with twist; 30 s no-ASK check not run yet) · [x] W8 scripted autonomy (CHECK timeout → SOS bench-tested; 3/5 min loops not run) · [x] W9 voice clips (TALK): RECORD → 3.6 s clip uploaded to street_server; PLAYURL plays it on the watch; voice confirmed clear after moving the mic read to its own core-0 task (phone hotspot; open venue Wi-Fi dropped the watch) · [x] W10 signed ACTIVATE · [x] W11 history (60 s → 59 records to street_server stub) · [ ] W12 (P3) TinyML swap-in
- [ ] UI rebuilt to WATCH_UI.md (built; screen look needs a human check) · [ ] Test early: speaker volume, BLE + Wi-Fi + Garmin stress (App. H)

**Phone (street node): spec `docs/layers/PHONE.md` (FROZEN), UI `docs/layers/PHONE_UI.md` + `diagrams/phone_ui/flows.png`. Watch dependencies in PHONE §11c:**
- [ ] S1 skeleton + START · [ ] S2 beacon scanner + NEAR ME (needs W3; legacy name until then) · [ ] S3 FINDER (W5b) · [ ] S4 GATT link (W1, W5) · [ ] S5 hotspot + JOIN + UDP (go/no-go for 2.4 GHz) · [ ] S6 HTTP :8000 + phrases (W6, W9, W11; `laptop/tools/gen_phrases.py`)
- [ ] S7 `cairn.street.v1` WebSocket + outbox (`laptop/mock_cc.py`) · [ ] S8 mini-coordinator rule-v1 + executor · [ ] S9 Interpreter rule-v1 + REPORT + speech-to-text · [ ] S10 TALK (W9) · [ ] S11 activation (W2, W10) · [ ] S14 updates rebroadcast + alerts
- [ ] S12 (P2) Interpreter 0.8B on the phone · [ ] S13 (P3) 2B mini-coordinator on the phone

**P0: the core concept works without ML**
- [ ] `laptop/` command centre: `cairn.street.v1` on ws :8001, case store, event queue, check-in scheduler, **rule-based stub coordinator**, tool-call validation
- [ ] `/dashboard` (ranked list, map sketch, **buddy log** showing event → tool call → one-line reason, victim vs. rescuer messages side by side) (the rescuer UI is the phone app, S1–S9)
- [ ] Watch wired in as a victim channel **via the phone** (S2, S4, S5, S7, S8; `rescuer.py` only for bench tests); flow: escalation → Link → `ASK,ARE_YOU_TRAPPED` → wrist/touch YES → `brief_team`

**P1: main track**
- [ ] Coordinator Distil task: tools JSON, system prompt, 3 seed conversations, test set (~120) → teacher rounds → train 4B + 2B (start early; train during breaks)
- [ ] Swap the stub for `llama-server`; scores: base vs. student vs. teacher vs. Gemini Neon
- [ ] First model running locally Saturday evening (dry run of merge/convert)

**P2: wow**
- [ ] Phrase clips (Gradium, `gen_phrases.py`) → phone assets → `SYNCPHRASES` → watch flash + `PLAY,<id>` (W6, S6)
- [ ] Push-to-talk on the phone (S10) + spoken briefings
- [ ] `/victim` page for judges' phones via QR (cap 3–4 phones: hotspot limit)
- [ ] Interpreter model (0.8B; victim replies + rescuer reports) trained on noisy transcripts, on the phone (S12)
- [ ] ClickHouse local log + "uplink restored" sync to Cloud
- [ ] Tavily sync → approved update → shown on watch/phones

**P3: extras**
- [ ] Watch TinyML model (fall/still/wrist gestures, W12) replacing thresholds
- [ ] Vonage 2FA on console + SMS
- [ ] 2B mini-coordinator on the phone (S13), airplane-mode clip

## Submission checklist
- [ ] Public GitHub repo, full source, **README with setup + docs of every API/tool used**, `.env.example`, no secrets (check `git log -p` for keys before pushing)
- [ ] Aikido scan + fixes + dashboard screenshot
- [ ] 2-minute video (script: `docs/video_script_draft.md`); record Act 1 Saturday night, Act 2 Sunday morning
- [ ] Project description; track: Distil "Going Offline"; list partner tech
- [ ] 5-minute finalist pitch; replay mode as a backup for flaky radios

## Risks
- Laptop load (4B + voice + backend): benchmark Saturday night.
- Hotspot device limit; noisy hall breaking speech-to-text (keep a typed fallback).
- Agent mistakes live: validate every tool call against the case store; keep the stub fallback.
- Disk: internal ~18 GB free; big files on the SD card (`CLAUDE.md`).
