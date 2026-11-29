# Layer 2 — Command centre (local node) + global services · SCOPE: FROZEN

> Audience: an AI or human engineer building the command centre with no prior context.
> Read with:
> - `CLAUDE.md` (rules)
> - `docs/layers/PHONE.md` (FROZEN). **§5 `cairn.street.v1` is the wire protocol this layer implements verbatim.**
> - `docs/layers/WATCH.md` (FROZEN; snapshot and phrase IDs)
> - `docs/MODELS.md` (Coordinator model)
> - `diagrams/command_scope.png` (base vs extended scope)
>
> Status: **FROZEN (2026-11-28)**. Interface changes need the user's OK and a line in the change log (§20).

---

## 1. Role
*The incident's on-site brain.* It sees every victim and every team at once, triages continuously, runs routine contact with victims autonomously (within strict limits), escalates to humans for anything that matters, and keeps the record. It works **fully offline**. When a network link exists, it also syncs and talks to the outside world (the global services, §14).

**It does NOT:**
- Talk to watches directly. The phones are its hands.
- Send free text to victims without a human.
- Dispatch people without a human.

## 2. Decisions (approved by the user, 2026-11-28)
| # | Decision | Default proposed |
|---|---|---|
| C-D1 | Autonomy levels | A0 / A1 / A2 exactly as in §8 |
| C-D2 | Gemini role | **Base:** scoring baseline (§16). **Overlap (on by default when the uplink is on):** live second opinion on P1 decisions (§14.3), so Gemini is in the live path for its side prize. **Extended:** HQ summary |
| C-D3 | Local ClickHouse | **chDB** (embedded ClickHouse in Python), so no server process |
| C-D4 | Dashboard tech | Server-rendered HTML + plain JS over a WebSocket (no build step, no CDN; everything served locally) |
| C-D5 | Global layer | A section of this doc (§14), not a separate doc. The command centre is the only component that goes online |
| C-D6 | Teams in the demo | Team `2` = the real phone `P1`; Team `1` = **simulated** (labelled), to show team choice |

## 3. Scope (from `diagrams/command_scope.png`)
- **Base (must ship):**
  - Street link (§5).
  - Case store (§6).
  - Coordinator runner with validator, executor and rule fallback (§7–§10).
  - Autonomy levels (§8) and scheduler (§11).
  - Operator dashboard (§12) and team dispatch with human approval.
  - Local event log, chDB (§13).
  - Judges' virtual-watch page (§5.3) and simulated victims (§5.4).
  - Scoring harness (§16).
- **Overlap (base version now, upgrade later):**
  - Uplink switch → ClickHouse Cloud sync (§14.1).
  - Tavily official updates (§14.2).
  - Gradium phrase clips, English (§15).
  - Briefing read-outs (browser voice now, Gradium later).
  - Scripted simulated victims.
  - Gemini second opinion (§14.3, per C-D2).
- **Extended:**
  - Gemini HQ summary.
  - Vonage console 2FA and SMS (§14.4).
  - Gradium realtime operator voice.
  - Fleet view across several command centres.
  - Cross-incident analytics.
  - Auto-merging of duplicate reports.
  - Map.
  - Retraining from decision traces.

## 4. Runtime topology (demo)
```
                 field LAN (phone P1 hotspot, 2.4 GHz)            uplink (USB tether / venue Wi-Fi) — toggled
 watch ──BLE/Wi-Fi── phone P1 (:8000 HTTP, BLE) ──ws──► LAPTOP ───────────────────────────────► internet
                                                         ├─ cc server  :8001 (FastAPI: ws + dashboard + virtual watches)
                                                         ├─ llama-server :8080 (Coordinator 4B GGUF, OpenAI API)
                                                         └─ chDB file  laptop/data/events.chdb
```
- The laptop joins the **phone's hotspot** for the field LAN. Read the hotspot SSID/pass from the phone's START screen QR.
- The **uplink** is a second interface (USB tethering from another phone, or venue Wi-Fi via a USB adapter or the built-in card if the field LAN uses Ethernet). In the demo, the **uplink state is a manual switch on the dashboard** (`uplink: on/off`). Global services run only while it's on, even if the OS has internet. This keeps the "network comes back" moment controllable on stage.
- The judges' phones reach the virtual-watch page at `http://<laptop-ip>:8001/v/<code>`. For that they **join the field LAN**: show its QR on the dashboard. Cap at 4 judge devices.
- **Ports:**
  - `:8001`: cc server (WebSocket `/ws/street/<node>`, `/ws/virtual/<id4>`, `/ws/dash`; HTTP dashboard and `/v/...`).
  - `:8080`: llama-server.
  - `:8000` belongs to the **phone**. The laptop never uses `:8000`, except for `laptop/street_server.py`, the watch test stub (dev only, never at the same time as the phone).

## 5. Inputs
### 5.1 Phones: `cairn.street.v1` (PHONE.md §5, verbatim)
- Implement the **server side** of PHONE.md §5 exactly: the envelope, per-connection `seq`, ack every non-ack message, de-duplicate by `id`, the up and down types and the protocol rules.
- On `hello`: reply `hello_ack {"time":<unix s>}`, then push the current `case_view` for that node.

| Up message | What the command centre does |
|---|---|
| `beacon` / `snapshot` | Update the case's watch state |
| `watch_event` | Event → coordinator |
| `facts` / `report` | Merge into the case's facts → coordinator (`report` may create a new case: §6.3) |
| `clip` | Store metadata; fetch audio lazily from `http://<phone>:8000/api/clips/<id>.wav` for the dashboard |
| `local_decision` | Log it; treat as already executed; re-run the coordinator once the phone reconnects (results may differ, and the newer one wins) |
| `tool_result` | Mark the call done/failed; on `failed:no_link` re-plan |
| `task_ack` | Update the team/task state |

### 5.2 Watch data shapes
Snapshot `cairn.watch.v1`, the beacon fields, events and IDs are defined in WATCH.md §6.3/§7/§9 and mirrored in PHONE.md §4. **Never redefine them here.** Parse leniently: unknown keys are kept and `null` is allowed.

### 5.3 Judges' virtual watches (base)
- **Page:** `/v/<code>` (code = a 4-char id the dashboard generates, e.g. `J1A2`). It's a phone-browser page that mimics the watch UI (WATCH_UI.md style, simplified): big SOS hold button, ASK with YES/NO, MSG, the comfort phrase played as text-to-speech in the browser.
- **Transport:** WebSocket `/ws/virtual/<id4>` (`id4` = `V` + 3 hex digits, e.g. `V01A`). It sends a **`cairn.watch.v1` snapshot** every 2 s (`hr_bpm`/`motion` are `null`; `body_state` comes from buttons) plus `EVT,...` lines in the same text format. It receives the same commands as a watch (`ASK`, `PLAY`, `SHOW`, `CHECKIN`).
- **Framing on `/ws/virtual`:** JSON frames `{"t":"snap","data":<cairn.watch.v1>}`, `{"t":"evt","data":"EVT,answer,ARE_YOU_OK,yes,touch"}`, `{"t":"cmd","data":"ASK,ARE_YOU_OK,7"}`. No envelope, seq or ack (single local socket; on reconnect the page re-sends a snapshot).
- **Codes:** the dashboard creates pairs code `J1A2` ↔ id4 `V01A` and stores the mapping in SQLite. The QR encodes `/v/J1A2`. `proximity.band` is always `unknown` for virtual cases.
- **Speech:** the page tries `speechSynthesis`; if no voice is available offline, it shows the phrase text large instead.
- **Internally** a virtual watch is just a case with `channel:"virtual"`; the coordinator treats it identically.
- **Labelling:** the dashboard labels these as **"judge device"**.

### 5.4 Simulated victims (base, clearly labelled)
- `laptop/cc/sim.py` runs scenario files `laptop/cc/scenarios/*.json`. Each is a timeline of snapshots/events for `S..`-prefixed ids (e.g. `S01`), with `channel:"sim"`.
- A start/stop switch on the dashboard; **every simulated case shows a "SIM" badge.**
- **Scenario schema:** a JSON array of `{"t_s":<seconds from start>,"id":"S01","kind":"snapshot"|"event"|"answer_policy","data":...}`.
  - `snapshot`: a full `cairn.watch.v1` object.
  - `event`: an `EVT,...` line.
  - `answer_policy`: `{"default":"yes"|"no"|"none","delay_s":4,"per_question":{"ARE_YOU_TRAPPED":"yes"}}` decides how that victim answers ASKs.
- **Commands to sim victims** go to `sim.py`, which answers per its policy.
- **Simulated Team 1:** auto-accepts a task after 5 s, reports `done` after 60 s.
- **Default scenario `ahr_street.json`:** 5 victims, one of them a "care-home ground floor, not responding" P1.

## 6. Data model (SQLite `laptop/data/cc.sqlite`, stdlib `sqlite3`)
### 6.1 Case
| Field | Type | Notes |
|---|---|---|
| `case_id` | text | = watch `id4`, or `R-<n>` for report-created cases |
| `channel` | text | `watch` \| `virtual` \| `sim` \| `report` |
| `node` | text | Last phone that saw it (e.g. `P1`) |
| `priority` | int | 1–3 (1 = most urgent) |
| `reason` | text | ≤ 90 chars |
| `needs_human` | bool | |
| `autopilot` | bool | false while a human owns the case |
| `owner` | text \| null | Operator or team that took it |
| `state` | text | `open` \| `assigned` \| `reached` \| `closed` |
| `facts` | json | Merged Interpreter facts (PHONE §7.1 keys) + report facts (§7.2) |
| `watch` | json | Latest `cairn.watch.v1` snapshot |
| `beacon` | json | Latest decoded beacon + `rssi` + `band` |
| `open_question` | json \| null | `{qid, sent_ts}` |
| `questions_10min` | int | For the rate limit |
| `last_checkin_ts`, `next_checkin_ts` | int | |
| `missed_checkins` | int | |
| `quiet_until_ts` | int | Rescuer TALK quiet window |
| `created_ts`, `updated_ts` | int | |

### 6.2 Other tables
- **`team`:** `team_id`, `node`, `status` (`free`\|`busy`\|`offline`), `task_id`, `simulated`.
- **`task`:** `task_id`, `team_id`, `case_id`, `brief`, `priority`, `status` (`proposed`\|`approved`\|`sent`\|`accepted`\|`declined`\|`done`).
- **`decision`** (one per coordinator call): `decision_id`, `case_id`, `event` json, `input` json, `raw_output` text, `calls` json, `source` (`model`\|`rule`), `model_version`, `latency_ms`, `validator` json (per-call verdicts), `executed` json.
- **`approval`:** `approval_id`, `decision_id`, `call` json, `status` (`pending`\|`approved`\|`declined`\|`expired`), `by`, `ts`.
- **`update`** (official): `update_id`, `text`, `source_url`, `fetched_ts`, `status` (`pending`\|`approved`\|`rejected`), `expires_ts`.

### 6.3 Case creation and merging
- A watch/virtual/sim case is created on its first beacon or snapshot.
- A `report` with `mentions_watch` updates that case.
- A `report` without it creates `R-<n>` with `channel:"report"`, linked to the `near_watches` list as a hint.
- **Merging is A2 only:** the model may propose `merge_reports(a,b)`; a human approves.

## 7. Coordinator runner
**One call per event per case**, serialised **per case** and run in parallel across cases (2 slots, matching `llama-server -np 2`).

**Events that trigger a call:**
- A snapshot change of `body_state`/`sos_active`/`needs_attention`/proximity band.
- `watch_event` names `answer`, `check`, `sos`, `sos_cancel`, `fall`, `impact`, `still_long`.
- `facts`, `report`.
- A check-in due (§11).
- A team becoming free.
- An approval decided.
- `tool_result` failed.

**Coalescing:** at most 1 queued event per case (the newest wins, with merged flags).

### 7.1 Model input (the Coordinator's user message: a JSON object, compact)
```json
{"event":{"type":"answer","detail":{"question_id":"ARE_YOU_TRAPPED","answer":"yes","mode":"wrist"}},
 "case":{"id":"4DD0","channel":"watch","priority":2,"needs_human":false,"autopilot":true,
   "watch":{"mode":"LINKED","body_state":"still_long","hr_bpm":118,"hr_trend":1,"still_min":12,"sos_active":true,
            "proximity":"near","battery":null,"lang":"de"},
   "facts":{"trapped":"yes","injury":["leg"],"others_present":1,"conscious":"yes","distress":"high"},
   "history":["14:02 ask ARE_YOU_HURT -> yes (wrist)","14:03 play HELP_COMING"],
   "open_question":null,"questions_10min":2,"missed_checkins":0,"minutes_since_contact":1,"quiet":false},
 "teams":[{"id":"2","status":"free","near":true},{"id":"1","status":"busy","near":false,"simulated":true}],
 "others":{"open_p1":1,"cases_total":7}}
```
- `history`: the last 6 entries, newest last, ≤ 80 chars each. Times are local HH:MM.
- **Never** include raw transcripts longer than 200 chars; send the Interpreter's facts instead.

### 7.1a Event types for `event` (FROZEN: the Distil Coordinator dataset uses these)
| `type` | `detail` |
|---|---|
| `snapshot_change` | `{"changed":["body_state"\|"sos_active"\|"needs_attention"\|"proximity"],"from":{...},"to":{...}}` |
| `answer` | `{"question_id","answer":"yes\|no\|unclear","mode":"touch\|wrist\|voice\|button\|none"}` |
| `sos` / `sos_cancel` / `fall` / `impact` / `still_long` | `{}` |
| `check` | `{"result":"ok\|no_response"}` |
| `facts` | Interpreter output (PHONE §7.1) without `source` |
| `report` | Interpreter report (PHONE §7.2) without `source` |
| `checkin_due` | `{"missed_checkins":n}` |
| `team_free` | `{"team":"2"}` |
| `approval` | `{"tool":"brief_team\|update_case\|merge_reports","status":"approved\|declined\|expired"}` |
| `tool_failed` | `{"tool":"...","detail":"no_link\|no_clip\|..."}` |
| `released` | `{}` (after an operator release) |

**`history` entries** come from `answer`, executed `play_phrase`/`ask_victim`, `sos`, `fall`, `check`, `report` and `approval` events, formatted as `HH:MM <short text>`.

### 7.2 Tools (OpenAI function format, given to the model and to Distil training: **single source of truth**, `laptop/cc/tools.json`)
| Tool | Arguments (all required unless noted) | Autonomy |
|---|---|---|
| `update_case` | `id` str, `priority` int 1–3, `reason` str ≤ 90 (**optional**; the PHONE §7.3 rule-v1 may omit it, and the dashboard then shows "(no reason)"), `fields` obj (optional, keys from the facts schema) | A0 (raising priority); **A2 when lowering priority** |
| `play_phrase` | `id` str, `phrase_id` enum (WATCH §10 IDs except `CHIME`: `HELP_COMING, STAY_STILL, MOVE_IF_HEAR, ARE_YOU_OK, ARE_YOU_TRAPPED, ARE_YOU_HURT, CAN_YOU_MOVE, ANYONE_WITH_YOU, BREATHING_OK, RESCUERS_CLOSE, RESCUERS_MINUTES, COVER_MOUTH, GO_UP, SAVE_ENERGY, WE_HEARD_YOU, SPEAK_NOW, CHECKING_AGAIN`), `lang` enum `en\|de\|ar` (WATCH `LANG`) | A0 |
| `ask_victim` | `id` str, `question_id` enum (`ARE_YOU_OK, ARE_YOU_TRAPPED, ARE_YOU_HURT, CAN_YOU_MOVE, ANYONE_WITH_YOU, BREATHING_OK, MOVE_IF_HEAR`: the WATCH §10 question IDs) | A0 |
| `set_checkin` | `id` str, `minutes` int 1–30 | A0 |
| `request_human` | `id` str, `reason` str ≤ 90 | A1 |
| `brief_team` | `team` str, `text` str ≤ 160, `priority` int 1–3, `id` str (case, **optional**; compatible with PHONE §6.2's `(team,text,priority)`) | **A2** (it becomes a `task` once approved) |
| `resume_autopilot` | `id` str, `summary` str ≤ 120 | A0, only after a human released the case |
| `merge_reports` | `a` str, `b` str, `reason` str (optional) | **A2** |

- **Compatibility:** every name and positional argument matches MODELS.md Model A and PHONE §6.2 (`update_case(id, fields, priority, reason)`, `brief_team(team, text, priority)`, `merge_reports(a, b)`); the extras (`brief_team.id`, `merge_reports.reason`) are optional so PHONE's rule-v1 output still validates. `id` = watch `id4` (or `R-<n>`/`V…`/`S…` case id); `team` = team id string.
- `show_update` is **not** a model tool. It's executed from approved official updates (§14.2).
- The **same `tools.json`** is used by the Distil Coordinator dataset (MODELS.md Model A), the phone mini-coordinator (PHONE §7.3) and the rule fallback. Changing it means changing all three.

### 7.3 Calling the model
- `POST http://127.0.0.1:8080/v1/chat/completions`, with `{"model":"coordinator","messages":[system,user],"tools":<tools.json>,"tool_choice":"auto","temperature":0,"max_tokens":400}`.
- **System prompt:** the frozen `task_description` from the Distil Coordinator dataset (`distil/coordinator/job_description.json`, owned by the Coordinator distillation work). **Until it exists**, use `laptop/cc/prompts/coordinator_v0.txt` (§7.4).
- **llama-server requirements:** start with `--jinja` (tool calling needs it), `-np 2` and `-c 8192` (each slot gets half), and `--chat-template-kwargs '{"enable_thinking": false}'`. The request includes `"parallel_tool_calls": true`. **Test the Qwen3.5 template's multi-call output early (C5).**
- **Timeout:** 6 s. On timeout or parse error → rule fallback (§10), `source:"rule"`, `fallback_reason` logged.
- **`model_version`:** the GGUF file name.

### 7.4 Draft system prompt (`coordinator_v0.txt`; to be replaced by the frozen Distil prompt)
> You are CAIRN's triage coordinator for ONE disaster victim per request. Given the event, the case and the teams, call tools to decide the next steps. Rules:
> - P1 = most urgent (SOS, not responding, worsening vitals, trapped and hurt, child); P3 = stable and answering.
> - Ask at most one question at a time, starting with what the case doesn't know yet, in this order: responsive (`MOVE_IF_HEAR`/`ARE_YOU_OK`) → `BREATHING_OK` → `ARE_YOU_TRAPPED` → `ARE_YOU_HURT` → `CAN_YOU_MOVE` → `ANYONE_WITH_YOU`. Skip questions already answered.
> - Reassure with `HELP_COMING` or `SAVE_ENERGY` after answers. Never promise a time.
> - Call `request_human` for: a child, ambiguous speech, no answer twice, worsening vitals, or anything you are unsure about.
> - Propose `brief_team` to a free, near team for P1 cases, with a ≤ 160-character actionable brief.
> - Use only the given IDs and facts. Don't invent values.
> - If `quiet` is true, only `update_case` and `request_human`.

## 8. Autonomy levels (C-D1)
| Level | Meaning | Tools / actions |
|---|---|---|
| **A0** | Executed immediately, logged | `play_phrase`, `ask_victim`, `set_checkin`, `update_case` raising or keeping priority, `resume_autopilot` (only if the case was released) |
| **A1** | Executed immediately + operator alert (sound + needs-you queue) | `request_human`; any change to P1; the "stopped responding" detection (§11) |
| **A2** | Becomes an **approval** in the dashboard; nothing happens until a human approves | `brief_team` (→ task), `update_case` lowering priority, `merge_reports`, closing a case, any free text to a victim (`SHOW,TEAM,...` is typed by a human only), official update broadcast |

**Approvals expire after 10 min** (→ `expired`; re-plan).

**Auto-dispatch option (A1 for `brief_team`, user-approved 2026-11-29).** Setting "Auto-dispatch (A1)" (Setup toggle, persisted in kv `auto_dispatch`; env `CAIRN_AUTO_DISPATCH=1` turns it on at start; default off). When on, a `brief_team` that passed the validator runs immediately at A1 (task created and sent to the team's phone, operator told) only if **all** hold: case is P1; the case has no task; no other pending `brief_team` approval for the case; the operator has not cancelled an auto-dispatch for this case in the last 10 min. The validator gates still apply (team free; real team for a real victim / simulated team for an exercise case; brief states only reported facts; no ETA). Anything else stays A2. The dashboard shows "AI dispatched Team N to <case> · auto (A1)" with **Cancel** for 60 s; Cancel recalls the task (`task_cancel` to the phone), frees the team and re-plans (proposals then need the operator's OK). Journey hop: "dispatched by local AI (auto)". Default for the demo: on.

### 8.1 Routing, outbox and case lifecycle (normative)
- **Where executed calls go:**
  - A0/A1 victim-directed calls for `channel:watch` cases → **one** `tool_calls` message (PHONE §5) to `case.node`, with all of that decision's executable calls in order.
  - `channel:virtual` → the command centre converts them **itself** into watch commands, using the PHONE §6.2 mapping (`ASK,<qid>,7`, `PLAY,<phrase_id>`, `SHOW,...`, `CHECKIN`), and sends them on `/ws/virtual`.
  - `channel:sim` → to `sim.py`, never to phones.
  - `update_case`, `request_human` and `resume_autopilot` are applied internally, and reach phones through `case_view`.
  - **A2 calls never go down.** An approved `brief_team` becomes a `task` message to the team's node; for a simulated team it goes to `sim.py`.
- **Per-node down outbox:** the same retry/ack rules as PHONE §5.
  - Drop `tool_calls` older than 60 s when the phone is offline, and re-plan the case on reconnect.
  - **Never drop** `task` or `update`.
  - `case_view` is latest-only.
- **`tool_result` matching:** the `decision` table stores `out_msg_id` (the `tool_calls` message id) and its call list; `tool_result.in_reply_to` + `call_index` resolve to the call. Re-plan on `failed` **at most once per call**.
- **Take over / release / close (dashboard buttons):**
  - **Take over:** `owner=operator`, `autopilot=false` (also set when a rescuer TALK starts; PHONE sends it as a `watch_event` `screen,TALK`).
  - **Release:** `owner=null`, `autopilot` stays false; a re-plan follows, and only `resume_autopilot` is allowed (§9 rule 6).
  - **Close** (A2, human only): `state=closed`, removed from `case_view`.
  - `task_ack status=done` → `state=reached`; the operator then confirms close.
- **Laptop model size:** the command centre runs the **4B** Coordinator. The 2B is the phone's fallback copy (PHONE §7.3); both are trained from the same Distil dataset.

## 9. Validator (runs on every model or rule output before execution)
Each call gets a verdict `ok` | `rejected:<reason>`. Rejected calls are logged and skipped. **If every call is rejected → rule fallback.**
1. **Schema:** tool exists; arguments match `tools.json` (types, enums, lengths).
2. **Grounding (per tool):**
   - `id` equals the current case's id (optional for `brief_team`).
   - `merge_reports`: `a` = the current case, `b` = an existing case id.
   - `team` exists.
   - `lang` is the case's `watch.lang`, else `facts.lang`, else `en` (clarified 2026-11-28 after the integration check).
   - **Victim-directed tools** (`play_phrase`, `ask_victim`, `set_checkin`) are rejected on `channel:report` cases.
3. **Rate limits:**
   - ≤ 1 `play_phrase` per case per 60 s.
   - ≤ 1 open question per case (`ask_victim` rejected if `open_question` is younger than 60 s).
   - ≤ 6 questions per case per 10 min.
4. **Quiet window:** if `now < quiet_until_ts` (a rescuer is talking), only `update_case` and `request_human` are allowed.
5. **Safety:** reject `update_case` that lowers priority unless routed to A2; reject `resume_autopilot` unless `owner` is null; no ETAs in **victim-facing text**: reject `resume_autopilot.summary` if it contains a future-time phrase (`in <n> min`, `<n> minutes away`, `in <n> Minuten`, `gleich da`, `arriving`). `brief_team.text` may contain **durations and counts taken from the facts** ("trapped 3 h", "Linden 4: 2 people") but not arrival promises (`ETA`, `arriving in`). Phrase/question IDs contain no times by construction (WATCH §10).
6. **Ownership:** if `autopilot=false`, victim-directed tools are rejected. The **only** victim-related tool allowed then is `resume_autopilot`, and only when `owner` is null (the case was **released**, §8.1). It sets `autopilot=true`.

Constants live in `laptop/cc/config.py` (§17).

## 10. Rule-based fallback coordinator
The same tool-call output. It extends PHONE §7.3 with team logic:
| Condition | Calls |
|---|---|
| `sos_active` or `needs_attention`, not contacted | `update_case(1,"SOS, not yet contacted")`, `request_human`, + `brief_team` (A2) to a free near team |
| `missed_checkins ≥ 2` or no answer to 2 questions | `update_case(1,"not responding")`, `request_human`, `set_checkin(1)` |
| Answer `ARE_YOU_TRAPPED=yes` | `update_case(1,"trapped")`, `play_phrase(HELP_COMING)`, `ask_victim(ARE_YOU_HURT)` |
| Next unknown in the §7.4 order | `ask_victim(<next>)` |
| `hr_trend=+1` & HR > 110, or `fall_recent` | `update_case(1,"vitals")`, `request_human` |
| Facts `needs_human` | `request_human(reason)` |
| Calm and answered | `play_phrase(SAVE_ENERGY)`, `set_checkin(5)` |

**Combining rows:** take the union of all matching rows **in table order**, keep the first call per tool name, and on conflicting priorities keep the most urgent (lowest number). Definitions:
- **"Not contacted":** no `answer` event since the SOS began.
- **"No answer to 2 questions":** counter `unanswered_q` on the case, +1 when an open question expires (`QUESTION_TTL_S`), reset on any answer.
- **"Near" team:** `team.node == case.node`.

**Priority when the rules are silent:** the same P1/P2/P3 definition as PHONE §7.3.

## 11. Scheduler (1 s tick)
- **Check-ins:** when `next_checkin_ts` is due, emit a `checkin_due` event. If the previous question is unanswered, `missed_checkins += 1`.
- **Open questions:** `open_question` is cleared by an `answer` for that qid or after `QUESTION_TTL_S`; expiry counts toward `unanswered_q` (§10). `questions_10min` is a sliding window of send timestamps.
- **Seq gaps (PHONE §5):** after the 5 s buffer, skip the gap, log `seq_gap`, and continue.
- **"Stopped responding" (A1):** `missed_checkins ≥ 2` → raise to P1, alert, `request_human`.
- **Re-alert:** an unacknowledged P1 needs-you item is re-alerted after `REALERT_S` (120 s).
- **`case_view`:** push to each connected phone on any change of its cases, at most every 2 s, and a full refresh every 10 s. Cases sent to a node: those whose `node` equals that phone, or with no node and `channel` `report`/`sim`.
- **Lost watch:** no beacon or snapshot for 120 s → mark `lost` (dashboard grey); never auto-close.

## 12. Operator dashboard (`http://localhost:8001/`)
Server-rendered HTML + plain JS on `/ws/dash`. Everything is served locally; no CDN.

**Panels:**
1. **Ranked cases:** priority, id, channel badge (WATCH/VIRTUAL/SIM/REPORT), band, one-line reason, needs-you badge, owner.
2. **Needs you:** approvals (approve/decline buttons) and A1 alerts (acknowledge).
3. **Buddy log:** live stream of `event → calls → verdict → reason`. A **side-by-side** view of the victim-facing action (phrase/question) and the rescuer-facing action (brief) for the same event.
4. **Teams:** status, current task, simulated badge.
5. **Case detail:** watch vitals, facts, timeline, clips (play), and a "take over" button (sets `autopilot=false`, `owner=operator`).
6. **Global strip:**
   - Uplink switch.
   - Last sync.
   - Pending official updates (approve/reject).
   - Gemini second-opinion flags.
   - Field-LAN QR and judge-page QR codes.
   - Sim start/stop.

**Briefings:** read aloud with the browser's built-in speech (`speechSynthesis`, offline voices), toggled per panel.

**Layout:** the user said no UI design is needed for now. A builder may lay it out simply (dark theme, the source-colour dots from PHONE_UI.md: purple = Coordinator, green = Interpreter). A later design pass can restyle it.

## 13. Event log and traces (chDB, local)
- File `laptop/data/events.chdb`. **One table:**
```sql
CREATE TABLE IF NOT EXISTS events (
  event_id String, ts DateTime64(3), node String, case_id String, kind String,
  payload String, source String, model_version String, version UInt64
) ENGINE = ReplacingMergeTree(version) ORDER BY (event_id);
```
- `kind` ∈ `beacon, snapshot, watch_event, facts, report, decision, approval, task, update, sync`.
- Write every inbound message and every decision. `version` = a **monotonic counter** persisted in SQLite (not a timestamp, so a row written during a sync can't be skipped).
- **One writer:** a single `chdb.session.Session("laptop/data/events.chdb")` owned by one writer thread fed by a queue (chDB isn't safe for concurrent access).
- **Queries** that must not show duplicates use `FINAL`, locally and in the Cloud.
- **Traces for retraining:** `decision` rows hold the model input, output, verdicts and the later human action. Export with `laptop/cc/export_traces.py` → JSONL in the Distil "traces" format (extended scope).

## 14. Global services (run only while `uplink: on`)
### 14.1 ClickHouse Cloud sync (overlap)
- Cloud table: same schema as §13 plus a `site` String (`'cc-1'`), ORDER BY `(site, event_id)`.
- Every 30 s while the uplink is on, and immediately when it turns on: read local rows with `version > last_synced_version` and insert them with `clickhouse-connect` (`CLICKHOUSE_HOST/PORT/USER/PASSWORD` from `.env`, HTTPS 8443). Then store `last_synced_version` in SQLite. **Idempotent** thanks to `ReplacingMergeTree` (the Cloud table is `SharedReplacingMergeTree`); the C11 check counts with `FINAL`.
- Dashboard: "synced N events, last 14:22". This is the **cruise-ship hint** (sync in port).
- **Demo moment:** the uplink switch goes on → the sync counter jumps.

### 14.2 Official updates (Tavily, overlap)
- On uplink-on, then every 10 min: `TavilyClient().search(q, include_domains=[...], max_results=5)` for each of 3 query templates (`"Hochwasser Warnung <area>"`, `"Notunterkunft <area>"`, `"flood warning <area>"`).
  - Allowed domains: `dwd.de`, `warnung.bund.de`, `bbk.bund.de`, `<local authority domain from config>`.
  - `<area>` comes from config (demo: `Ahrweiler`).
- Each result → the coordinator model is **not** used. A tiny rule turns the title plus the first sentence into ≤ 140 chars → an `update` row `pending`.
- **The operator approves** → `update` message (PHONE §5) to all phones (`expires_ts` = +6 h). Never auto-approved.

### 14.3 Gemini (`gemini-4-neon`; overlap per C-D2)
- **Second opinion:** for every model decision that sets or keeps a case at P1, or proposes `brief_team`, send the **same** §7.1 input plus `tools.json` to Gemini (Google GenAI SDK, `GEMINI_API_KEY`, `GEMINI_MODEL`). Convert `tools.json` to GenAI `FunctionDeclaration`s, and **turn automatic function calling off**. Cap it at 1 request per 5 s (queue the rest, drop if older than 60 s). If `gemini-4-neon` is unavailable, log it and disable the feature (the API key was tested with this model on 2026-11-28). Compare tool names and priorities.
  - On disagreement → a dashboard flag "Gemini suggests: …" next to the case.
  - **Never** auto-executes Gemini output.
  - Logged as kind `decision` with `source:"gemini"`.
- **HQ summary (extended):** on demand, a summary of the cases (no raw transcripts or voice) → shown on the dashboard.

### 14.4 Vonage (extended)
- **2FA:** dashboard login at shift start (Verify API: phone number → code → verify) while the uplink is on; afterwards the session works offline.
- **SMS:** on uplink-on, one summary SMS to the configured HQ number.
- `VONAGE_*` keys from `.env`. **The secret is still missing in `.env`.**

### 14.6 HQ live feed (for the global HQ view; added 2026-11-28 at the user's request)
`GET /api/hq_feed` on the cc server (:8001). Read-only, **aggregates and case summaries only, no transcripts, facts text or voice**. Sends `Access-Control-Allow-Origin: *` so the standalone HQ dashboard (`diagrams/global_view/`) can poll it every 5 s. It is served regardless of the uplink switch, because it's the demo bridge on the local network.
```json
{"schema":"cairn.hq.v1","site":"cc-5","ts":1795867200,"uplink":true,
 "kpis":{"located":7,"p1_open":2,"reached_5min_pct":71,"events_total":1840,"teams_free":1,"needs_human":2,"p1_waiting_no_team":1},
 "post":{"site":"cc-5","name":"Sinzig"},
 "hq_requests":[{"hq_id":"p-6c94c2bb4e","status":"accepted","reason":null,"team":"1","case_id":null,"ts":1795867100}],
 "cases":[{"id":"4DD0","label":"Case 4DD0 · Sinzig","simulated":false,
           "journey":[{"step":"found","ts":1795867000,"by":"rescuer phone P1","text":"watch heard"},
                      {"step":"triaged","ts":1795867001,"by":"local AI","text":"Life-threatening (P1): SOS, not yet contacted"}],
           "channel":"watch","priority":1,"state":"open","needs_human":true,"autopilot":true,
           "band":"near","last_seen_s":4,"first_contact_s":95}],
 "teams":[{"id":"2","status":"busy","simulated":false},{"id":"1","status":"free","simulated":true}],
 "decisions":{"A0":31,"A1":6,"A2":3},
 "events_per_min":42}
```
- `channel` is `watch|virtual|sim|report`. The HQ view draws `sim` cases from this feed too, but labels them as simulated.
- `teams_free` counts `status=free` only (offline is not free). `p1_waiting_no_team` = open P1 cases with no task.
- `label` is the one identity shown on every screen (phone, post, HQ). `journey` steps: `found|triaged|escalated|hq_request|decision|task|accepted|done|declined`, each `{step,ts,by,text[,hq_id]}`, oldest first, max 30.
- `hq_requests` reports the post's answer to each HQ item (§14.7): `accepted|declined|done` (done = the team's `task_ack done`, or the priority raise applied). Pending items are not listed.
- **No coordinates:** the HQ view places live cases at illustrative positions from its own config (the demo narrative, Sinzig).

### 14.7 HQ relay loop (user-approved 2026-11-28)
- `laptop/cc/hqlink.py` polls HQ `GET {CAIRN_HQ_URL}/api/hq_outbox?post=<SITE>` every `HQ_POLL_S` (10 s), **only while the uplink is on**. Items `{id,type,args,rationale,approved_ts}` are stored once by id (kv `hq_requests`).
- Each new item becomes a **From HQ** card at the top of Decide now, styled apart from the local AI's proposals. HQ asks; the section leader decides:
  - `preposition` with `from_post=SITE`: "HQ request: send 1 rescue team to <post>. Why: … You'd keep N free teams for M life-threatening (P1)." **Approve** = pick a free team → a normal task (`task` down to the team, `hq_id` on the task). **Decline** with a reason chip: `need it here | team offline | not possible`.
  - `reprioritise` for this post: Approve → `update_case` on the named cases (A2, a human decided).
  - anything else (`risk_zone`, …): info card, **Acknowledge**.
- Log line: "22:11 HQ request → Team 1 briefed (approved by operator)". The case journey gets `hq_request` and `decision` steps when an item names its cases.
- Shared vocabulary with HQ: header "Post Sinzig (cc-5)", Approve/Decline, "Life-threatening (P1)", one local HH:MM clock.

## 15. Phrase clips (build time, overlap)
`laptop/tools/gen_phrases.py`:
- Reads the WATCH.md §10 phrase table (copy the IDs and English texts into `laptop/tools/phrases_en.json` as the single source).
- Calls Gradium TTS (`POST https://api.gradium.ai/api/post/speech/tts`, header `x-api-key: $GRADIUM_API_KEY`, body `{"text","voice_id","output_format":"wav","only_audio":true}`; pick a calm catalogue voice and record the `voice_id` in the JSON).
- Resamples to 16 kHz mono 16-bit.
- Writes `android/app/src/main/assets/phrases/en/<ID>.wav`.
- `--placeholder` writes tones instead (no API).

## 16. Scoring harness (base; the Distil score slide)
`laptop/eval/score.py --model {base|student|teacher|gemini} --set <test.jsonl>`:
- **base/student:** run against llama-server with the matching GGUF (base = untuned Qwen3.5-4B GGUF; student = the trained one).
- **gemini:** via the API.
- **teacher:** the teacher score comes from the Distil platform evaluation (copy its number into the report; don't re-run).
- **Metrics:** tool-call equivalence (exact tool and argument match per call, order-insensitive), priority accuracy, and a validator rejection rate.
- **Output:** `laptop/eval/results.md` table + JSON.

Test sets are owned by the distillation work (`distil/coordinator/`, `distil/interpreter/`).

## 17. Constants (`laptop/cc/config.py`)
| Name | Value |
|---|---|
| `MODEL_TIMEOUT_S` | 6 |
| `LLAMA_SLOTS` | 2 |
| `PHRASE_MIN_GAP_S` | 60 |
| `QUESTION_TTL_S` | 60 |
| `MAX_Q_PER_10MIN` | 6 |
| `REALERT_S` | 120 |
| `APPROVAL_TTL_S` | 600 |
| `LOST_S` | 120 |
| `CASEVIEW_MIN_GAP_S` / `CASEVIEW_FULL_S` | 2 / 10 |
| `SYNC_EVERY_S` | 30 |
| `TAVILY_EVERY_S` | 600 |
| `JUDGE_MAX` | 4 |
| `AREA` | `Ahrweiler` |
| `SITE` | `cc-5` (HQ's id for the real post, Sinzig; was `cc-1`, which collided with HQ's simulated Altenahr) |

## 18. Implementation tasks (ordered, with acceptance)
| # | Task | Done when |
|---|---|---|
| C1 | `laptop/cc/` FastAPI app skeleton, config, SQLite schema, `/ws/street/<node>` with the full PHONE §5 protocol (envelope, seq, ack, de-dup) | `laptop/mock_street.py` (a fake phone replaying a JSON script) connects; every message is acked; duplicates are ignored |
| C2 | Case store + case creation/merge rules (§6) + `case_view` push (§11) | The replay creates cases; `case_view` arrives at the fake phone ≤ 2 s after a change |
| C3 | `tools.json` + validator (§9) with unit tests for every rule | `pytest laptop/cc/tests` covers each rejection reason |
| C4 | Rule fallback (§10) + executor (A0/A1/A2 → `tool_calls`, alerts, approvals) | Scenario: SOS → P1 + needs-you + brief proposal in approvals |
| C5 | Model runner against llama-server (§7) with timeout and fallback | With llama-server off → `source:"rule"`; with the base model on → valid calls or graceful fallback |
| C6 | Scheduler (§11): check-ins, stopped-responding, re-alert, lost | A simulated victim that doesn't answer twice becomes P1 with an alert |
| C7 | Dashboard (§12) incl. approvals, buddy log, take-over, QR codes | An operator approves a brief → the fake phone receives `task` |
| C8 | Virtual watch page + `/ws/virtual` (§5.3) | A browser phone presses SOS → a case appears; an ASK arrives; YES returns |
| C9 | Simulated victims + `ahr_street.json` (§5.4) | 5 SIM cases appear and evolve; SIM badges are visible |
| C10 | chDB event log (§13) | Every inbound message and decision is queryable |
| C11 | Uplink switch + ClickHouse Cloud sync (§14.1) | Switch on → rows appear in the cloud; switching twice doesn't duplicate |
| C12 | Tavily updates (§14.2) + approval → `update` | Approved update reaches the fake phone with `expires_ts` |
| C13 | Gemini second opinion (§14.3) + scoring harness (§16) | A disagreement flag shows; `results.md` has 4 rows |
| C14 | `gen_phrases.py` (§15) | English WAVs written in the right format; `--placeholder` works offline |
| C15 (ext) | Vonage 2FA + SMS; HQ summary; trace export | Per §14.3–§14.4, §13 |

**Integration with real devices**, after the phone's S7 and the watch's W-tasks: the real phone P1 replaces `mock_street.py`; check the full demo flow in PLAN.md.

## 19. Testing, libraries, layout, open items
- **Tests:** `pytest` unit tests:
  - Validator: each rejection reason, **including that an honest brief like "trapped 3 h" passes**.
  - Rules: union semantics.
  - Protocol: seq reordering, duplicate ids, acks.
  - Model-input builder against golden fixtures `laptop/cc/tests/fixtures/model_input_*.json`.
  - chDB idempotence with `FINAL`.
  - Virtual watch: a scripted websocket client.

  Plus replay scenarios via `mock_street.py`, and the end-to-end checklist `laptop/cc/demo_check.md`.
- **Runtime notes:**
  - One uvicorn worker (state is in memory).
  - A per-socket send lock.
  - SQLite and chDB calls run in a threadpool.
  - QR codes use `qrcode`'s **SVG** factory (no Pillow).
  - `/healthz` reports llama-server, chDB and uplink status.
  - Shared pydantic models for `case_view` etc. live in `laptop/cc/protocol.py` and are reused by `mock_street.py`.
- **Scoring:** `score.py` restarts llama-server per GGUF (base vs student) automatically.
- **Libraries (Python 3.12 venv `laptop/.venv`; install only these without asking):** `fastapi`, `pydantic`, `uvicorn[standard]`, `websockets`, `httpx`, `chdb`, `clickhouse-connect`, `tavily-python`, `google-genai`, `pytest`, `qrcode`. Extended: `vonage`.
- **Layout:** `laptop/cc/{app.py, protocol.py, store.py, coordinator.py, validator.py, rules.py, executor.py, scheduler.py, globalsvc.py, sim.py, config.py, tools.json, prompts/, scenarios/, static/, templates/, tests/}`, `laptop/eval/`, `laptop/tools/`, `laptop/mock_street.py`, `laptop/data/` (git-ignored).
- **Secrets:** only via env vars loaded from `.env`; never logged.
- **Decisions:** C-D1…C-D6 approved (§2).

## 20. Change log
- 2026-11-28: clarification (no interface change): `lang` grounding falls back to `facts.lang` before `en`, matching the Coordinator dataset.
- 2026-11-29: auto-dispatch A1 option for P1 with checker pass (§8), user-approved 2026-11-29; default on for the demo, operator can cancel. Also: `task_cancel` down message (case closed/reopened/cancelled), reopen on a new SOS/fall, team-fit and fact-grounding checks for `brief_team`.
- 2026-11-28: **HQ relay loop, user-approved 2026-11-28** (G8): §14.7 poller of HQ `/api/hq_outbox` with From HQ cards; §14.6 feed gains `post`, `hq_requests`, case `label`/`simulated`/`journey`, kpis `teams_free`/`needs_human`/`p1_waiting_no_team`; `SITE` = `cc-5`.
- 2026-11-28: added §14.6 `GET /api/hq_feed` (user-requested addition, read-only, no change to existing interfaces) for the HQ global view's live post.
- 2026-11-28: **FROZEN.** C-D1…C-D6 approved by the user.
- 2026-11-28: `update_case.reason` optional (compatible with PHONE §7.3 rule-v1 without a frozen-spec change). Judges' page confirmed as base scope. Both mocks kept: `mock_cc.py` (fake command centre for phone tests) and `mock_street.py` (fake phone for command-centre tests).
- 2026-11-28: initial draft (reviewer chat).
- 2026-11-28: integration pass (command): header points to §20 change log; `merge_reports.reason` made optional (MODELS/PHONE use `(a,b)`); phrase/question enums spelled out from WATCH §10; compatibility note in §7.2.
- 2026-11-28: fresh-agent review fixes: routing/outbox/lifecycle (§8.1), frozen event types (§7.1a), virtual-watch framing, sim schema, rule union, validator per-tool grounding, ETA rule scoped to victim text, release/close, chDB writer/FINAL/monotonic version, llama-server `--jinja`/parallel tool calls, Gemini notes, test list.
