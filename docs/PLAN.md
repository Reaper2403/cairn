# Plan and status (keep this file current: update the checkboxes when you finish something)

Deadline **Sun 29 Nov 14:00**. Finalist pitches 15:30.

## Done
- [x] Watch firmware: emergency UI (5 screens), IMU/mic/touch, Garmin HR over BLE, BLE beacon + JOIN, Wi-Fi/UDP link, serial protocol
- [x] BLE → Wi-Fi → laptop handover tested end to end (`laptop/rescuer.py`)
- [x] Partner keys: Gemini, Gradium, Tavily, ClickHouse tested; Distil $200
- [x] llama.cpp installed; SD-card storage rule set up
- [x] Diagram, challenge briefs, video script draft, pitch lines

## Priority order (if time runs short, cut from the bottom)
**P0: the core concept works without ML**
- [ ] `laptop/` backend: case store, event queue, check-in scheduler, **rule-based stub coordinator**, tool-call validation
- [ ] `/dashboard` (ranked list, map sketch, **buddy log** showing event → tool call → one-line reason, victim vs. rescuer messages side by side) and `/team` rescuer page (text input first)
- [ ] Watch wired in as a victim channel (reuse the `rescuer.py` UDP logic); flow: escalation → Contact → "Are you trapped?" → YES → brief

**P1: main track**
- [ ] Coordinator Distil task: tools JSON, system prompt, 3 seed conversations, test set (~120) → teacher rounds → train 4B + 2B (start early; train during breaks)
- [ ] Swap the stub for `llama-server`; scores: base vs. student vs. teacher vs. Gemini Neon
- [ ] First model running locally Saturday evening (dry run of merge/convert)

**P2: wow**
- [ ] Phrase clips (Gradium) on watch flash + `PLAY <id>`
- [ ] Push-to-talk on `/team` (whisper.cpp) + spoken briefings
- [ ] `/victim` page for judges' phones via QR (cap 3–4 phones: hotspot limit)
- [ ] Interpreter model (0.8B) trained on noisy transcripts
- [ ] ClickHouse local log + "uplink restored" sync to Cloud
- [ ] Tavily sync → approved update → shown on watch/phones

**P3: extras**
- [ ] Watch TinyML model (fall/still/tap) replacing thresholds
- [ ] Vonage 2FA on console + SMS
- [ ] 2B model on a phone, airplane-mode clip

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
