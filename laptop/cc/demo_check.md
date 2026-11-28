# Command centre end-to-end checklist (COMMAND §19)

Start: `cd laptop && .venv/bin/uvicorn cc.app:app --app-dir . --host 0.0.0.0 --port 8001` (optional: llama-server on :8080, see `cc/README.md`).

- [ ] `curl localhost:8001/healthz` → chdb ok; llama_server true/false as expected
- [ ] `python laptop/mock_street.py --script laptop/cc/scenarios/street_replay.json` → exit 0 (every message acked); dashboard shows 4DD0 P1 + R-1
- [ ] Dashboard: SOS case → P1, NEEDS YOU badge, alert beep, brief_team approval
- [ ] Approve the brief → mock phone prints `<- task`
- [ ] Sim start → 5 SIM cases (S01–S05), SIM badges; S01 (care home) becomes "not responding" within ~3 min
- [ ] "+ judge device" → QR → phone browser `/v/<code>`: hold SOS 3 s → case appears; ASK arrives; YES returns
- [ ] Take over / release a case → resume_autopilot in the buddy log
- [ ] `curl 'localhost:8001/api/events?kind=decision&limit=5'` → rows (chDB, FINAL)
- [ ] Uplink ON → "synced N events" jumps; OFF/ON again → cloud `count() FINAL` unchanged (no duplicates)
- [ ] Uplink ON → official updates pending → approve → phone receives `update` with `expires_ts`
- [ ] With the Coordinator GGUF on llama-server: buddy log shows `model` (purple) decisions; Gemini flags appear on P1 disagreements
