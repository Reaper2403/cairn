# CAIRN — agent entry point (read this first, every session)

CAIRN (Coordinating Aid In Radio-silent Networks) is an offline rescue buddy built at **Big Berlin Hack, 28–29 Nov 2026**. **Deadline: Sun 29 Nov 14:00.** Main track: **Distil Labs "Going Offline"**.

## Read before working
| File | When |
|---|---|
| `docs/PLAN.md` | **Always.** What's done, priorities P0–P3, submission checklist. **Update the checkboxes when you finish something.** |
| `docs/PROJECT.md` | Pitch, real case (Ahr 2021), judging criteria, **key decisions not to re-litigate** |
| `docs/ARCHITECTURE.md` | Tiers, data flow, the **implemented BLE/UDP/serial protocols**, planned components |
| `docs/MODELS.md` | The two Distil models (Coordinator, Interpreter), evaluation, speech stack, local inference |
| `docs/layers/PHONE.md` | **Rescuer phone (street node) spec** (FROZEN; native Android app): watch inputs, `cairn.street.v1` protocol, models on phone, tasks S1–S14. UI: `PHONE_UI.md` + `diagrams/phone_ui/flows.png` |
| `docs/layers/COMMAND.md` | **Command centre (hub) + global services spec** (FROZEN; C-D1…C-D6 approved): implements PHONE §5 server side, case store, Coordinator 4B runner + validator + rule fallback, autonomy A0–A2, dashboard, judges' virtual watches, simulated victims, chDB, uplink switch, Tavily/Gemini/ClickHouse Cloud/Vonage, tasks C1–C15. Scope: `diagrams/command_scope.png` |
| `docs/layers/GLOBAL.md` | **Global HQ layer** (FROZEN): Gemini Neon situation fusion (hero), audit-and-teach loop to Distil, missing-persons concept; HQ API :8010; dashboard `diagrams/global_view/` (simulated + live cc-5) |
| `docs/layers/WATCH.md` | **Watch (edge node) build spec** (FROZEN): modes, beacon v1, link protocol, frozen schemas/enums, phrases, tasks W1–W12, tests. Any watch work follows it. |
| `docs/layers/WATCH_UI.md` | Watch screens to the pixel (+ `diagrams/watch_ui/flows.png`). WATCH.md wins on behaviour, WATCH_UI.md on layout. |
| `docs/layers/PHONE_UI.md` | Phone screens S1–S10 for Jetpack Compose (+ `diagrams/phone_ui/flows.png`). PHONE.md wins on behaviour. |
| `docs/HARDWARE.md` | Board quirks (**CO5300 display**), pins, build/flash commands, gotchas |
| `docs/PARTNERS.md` | Each partner tech: role, env var names, status |
| `docs/challenge_briefs.md`, `docs/video_script_draft.md`, `docs/pitch_lines.md` | Event rules, video, pitch |

## Roles
- **Builder chats** implement work from `docs/PLAN.md`. Keep changes small and scoped to one priority item; commit with clear messages on a branch per feature (`feat/<thing>`), and say what you didn't verify.
- **Reviewer chat** (the original planning session) reviews diffs and plans against these docs, the judging criteria and the rules below. Ask it for review before merging to `main`.
- **The user decides scope.** Don't add new partner tech, change the name, or change the architecture decisions in `docs/PROJECT.md` without asking.

## Hard rules
1. **Secrets:** keys live only in `.env` (git-ignored). Never print, read into the conversation, commit or paste key values. To test a key, load `.env` in a subshell and print only status codes. To add a slot, append to `.env` and `.env.example`. The repo will be **public**.
2. **Storage: large model files go on the SD card.** Work folder `/Volumes/Ashu's SD/cairn-models/`; `HF_HOME` is set to its `hf-cache` in `.claude/settings.json` (export it in manual shells too). SD card: base-model downloads, `distil slm download` output, merged models, f16 GGUF, llama.cpp source used only for conversion. Internal disk: final quantised GGUF, venvs, code. **If the card isn't mounted, stop and ask;** never fall back to the internal disk (only ~18 GB free). Don't unplug during merge/convert; delete merged and f16 files after the quantised file is verified. The card is slow (~30 MB/s); that's fine.
3. **Distil credits** ($200): price every generation/training with `--dry-run`, say the price, check `distil billing balance`.
4. **Hardware:** the board uses the **CO5300** display driver, not SH8601. Board on `/dev/cu.usbmodem101`. If flashing fails, ask the user to hold BOOT and replug. Don't hold the serial port while uploading.
5. **Bluetooth on the Mac** doesn't work from the Claude app (no permission, exit 134). Bluetooth scripts run in the macOS Terminal app (the user runs them), or use the ESP32 as scanner.
6. **Honest claims:** no invented numbers in the README, slides or video. Simulated victims are labelled as simulated. Say "matches its teacher on our task", never "beats frontier models".
7. **No outward actions without the user:** pushing to GitHub, making the repo public, sending SMS, posting on Slack/Discord, accepting terms, creating accounts or keys.

## Layout
```
firmware/   ESP32 sketches (lifeline_watch_ui = main; lifeline_sensor_test; display_probe)
laptop/     rescuer.py (legacy BLE wake + UDP dev tool); cc/ command centre (COMMAND.md: :8001 ws + dashboard + /v/ virtual watches; tools.json);
            mock_cc.py (fake command centre for the phone), street_server.py (watch-side HTTP test stub),
            tools/gen_phrases.py (Gradium phrase WAVs → phone app assets)
android/    native Android street node (PHONE.md; hosts the hotspot, BLE, HTTP :8000)
docs/       context docs (above)
diagrams/   partner_map.html/.png, command_scope.html/.png, phone_ui/, watch_ui/
.claude/    settings.json (HF_HOME), skills/distil-hackathon
distil-hackathon/  Distil's reference repo (git-ignored; examples/tools/merge.py etc.)
```
