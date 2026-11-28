# CAIRN — project context

**CAIRN = Coordinating Aid In Radio-silent Networks.** Built at Big Berlin Hack (Tech: Europe), Berlin, 28–29 Nov 2026. Submission deadline **Sun 29 Nov, 14:00**.

## One-line pitch
An offline rescue buddy: a cheap wristband finds and talks to trapped people, and a small AI model on the rescuers' laptop and phone triages everyone and coordinates rescuers, with no internet or cell towers.

Hook: *"Satellite SOS helps people who can see the sky. CAIRN is for people who can't."*
Tavily line: *"While online, CAIRN gathers official information. Offline, the rescuers' phones carry it street by street."*
More lines: `docs/pitch_lines.md`.

## The real problem (use in pitch and video)
- **Ahr valley flood, Germany, 14–15 July 2021.** Phone networks failed, and 112 calls often didn't get through. The Koblenz dispatch centre was so overloaded it had to prioritise calls by hand (16 desks staffed instead of 9). In **Sinzig**, 12 residents of a Lebenshilfe care home drowned on the ground floor; rescuers reached the upper floor about 3 h later. The state inquiry found "massive failures".
- **Valencia DANA flood, 29 Oct 2024.** Networks collapsed, then 112 collapsed, leaving thousands of calls unanswered. The public alert went out at 20:11 after being considered from 18:35. About 220–230 dead.
- Sources and footage rules: `docs/video_script_draft.md`. Verify the exact numbers before putting them on screen. Never show victims' faces or names.

## Insight
The bottleneck isn't detecting people; it's **coordinating many victims with too few humans, offline**. CAIRN's agent handles routine contact with victims (reassurance, check-ins, yes/no triage) and passes to a human only the cases that need one. One rescuer can oversee about 12 victims: "9 on autopilot, 3 need you".

## What exists vs. what is planned
See `docs/PLAN.md` for live status. In short: watch firmware, emergency UI, sensors, Garmin heart rate and the BLE→Wi-Fi handover **work**. The models, agent, dashboard and phone pages are **to build**.

## Tracks and judging (full text: `docs/challenge_briefs.md`)
- **Main track: Distil Labs "Going Offline" (€2,500).** Fine-tune a small model with Distil, run it locally, show it holds up against a big cloud model. Judging: **technical execution 40% (working demo + measured improvement over the base model on held-out examples)**, real-world usefulness 30%, creativity 30%, bonus "vibes".
- **Finalist stage:** creativity and technical complexity, bonus for partner tech. €10k first prize, 5-minute live pitch.
- **Rules:** max 5 people; **at least 4 partner technologies**; built new this weekend; **public GitHub repo** with README, setup and docs of every API used; **2-minute video**.
- **Side challenges we target:** Gradium voice, Tavily, Gemini (Neon in the live path), ClickHouse, Aikido (repo scan screenshot), Vonage 2FA (later).

## Key decisions (don't re-litigate without the user)
- Name **CAIRN** (not ECHO or Lifeline; Lifeline was the working name, still used in firmware identifiers).
- **No voice streaming as the default to victims:** pre-recorded phrase clips stored on the watch, picked by phrase ID. Live rescuer voice over Wi-Fi only on request.
- Watch: **BLE beacon by default, switches to Wi-Fi when contacted**, and stays on Wi-Fi for the demo (switching back is not shown).
- Two distilled models: the **Coordinator** (4B on the laptop command centre, 2B copy on the phone) and the **Interpreter** (phone, ~0.8B). Spec in `docs/MODELS.md`.
- The rescuer phone is a **native Android app** (street node `P1`, team `2`; `docs/layers/PHONE.md`, FROZEN). It does all Bluetooth, hosts the hotspot and the watch HTTP server (:8000), and talks `cairn.street.v1` to the laptop command centre (ws :8001). **Judges' phones as extra victims** use the virtual-watch page `/v/<code>` served by the laptop (:8001).
- The command centre (`docs/layers/COMMAND.md`, DRAFT) is the **only component that goes online**, and only while the dashboard **uplink switch** is on. Its open decisions C-D1…C-D6 are pending the user.
- Speech-to-text and text-to-speech are off-the-shelf (VAD + Distil-Whisper / whisper.cpp; Gradium Phonon or Piper). Distil only trains **text** models.
- The demo uses **one real watch** (the ESP32 board + Garmin as one device) plus judges' phones as extra victims via QR.
- **Honest claims only:** say "matches its teacher on our task", never "beats frontier models" in general. Label simulated victims as simulated.
