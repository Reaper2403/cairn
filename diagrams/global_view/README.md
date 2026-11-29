# Global HQ dashboard: demo checklist

Served by the HQ API at http://localhost:8010/hq/. Spec: `docs/layers/GLOBAL.md`.

## One-command reset (demo day)
From `laptop/`, in its own terminal, and leave it running:

```bash
hq/.venv/bin/python -m hq.synth.replay --reset
```

This wipes the simulated rows (`source='sim'`) and old HQ proposals, then replays the **simulated** posts cc-1…cc-4
in real time from scenario minute 235. When the timeline ends (minute 360) it resets and starts again on its own,
so the simulated posts never go stale. A failed ClickHouse insert is retried. `--no-loop` exits at the end instead.

## Before the demo
1. Command centre running on :8001 (`/api/hq_feed` answers, uplink on).
2. HQ API: from `laptop/`, `hq/.venv/bin/uvicorn hq.app:app --port 8010`.
3. Replay running (above). The simulated posts' "last sync" should be under 5 min.
4. Open http://localhost:8010/hq/. The live Sinzig case shows only its **current** incident. Earlier incidents
   are collapsed as "Earlier incident · closed hh:mm ▸".

## How the live post's state is derived
HQ (`laptop/hq/tools_ch.py` `_current_incident`) and the dashboard (`sim.js` `normFeed`) use the same rule, and
Gemini Neon reads the HQ side. So the table, the KPIs and the summary agree:
- Current incident = `journey` (hops before its last `found` hop are moved to `previous_journeys`).
- Contact time comes only from the current incident: `first_contact_s` is the post's time from found to first answer (it resets on reopen); `last_answer_s` < 10 min means the victim is answering.
- A case whose team is assigned or on the way is not "awaiting a decision" and not "P1 waiting for a team".
- A team named in such a case's task or accept hop counts as busy.
