# Layer 3 — Global coordination (HQ) · SCOPE: FROZEN

> Audience: an AI or human engineer building the HQ layer with no prior context.
> Read with:
> - `CLAUDE.md` (rules)
> - `docs/layers/COMMAND.md` (FROZEN). Especially §13 event log, §14 global services, §14.6 `hq_feed`, §7 Coordinator input/tools.
> - `docs/MODELS.md` (Distil models)
> - `diagrams/global_view/` (the HQ dashboard)
>
> Status: **FROZEN (2026-11-28, approved by the user)**. Interface changes need the user's OK and a line in the change log (§12).

---

## 1. Role
Every command post triages **its own streets** with a small offline model. **HQ sees the whole valley** whenever posts sync, and runs the one job that needs a frontier model: **reasoning across posts, documents and images**. HQ uses **Gemini 4 Neon** (`gemini-4-neon`). Its outputs are always **proposals that a human approves**. Posts never depend on HQ: lose HQ and nothing breaks on the street.

**Pitch line:** *"Each post thinks locally with a small offline model; HQ thinks globally with Gemini, the moment a link appears."*

## 2. Scope (approved by the user, 2026-11-28)
| # | Capability | Role in the demo | Build level this weekend |
|---|---|---|---|
| G-A | **Situation fusion:** official documents/images + synced cases → risk zones, re-prioritisation and pre-positioning proposals | **Hero.** Visual (risk zones on the map); Gemini in the live core path | **Real** call path (G1–G5) + simulated version in the dashboard |
| G-B | **Audit-and-teach:** Neon re-checks a sample of the posts' 4B decisions after each sync → a human confirms mistakes → Distil top-up rows → a better edge model ships at the next sync | **Pitch story** (Gemini + ClickHouse + Distil in one loop); a dashboard tile + one slide | **Real** audit + export (G6–G7); retraining shown as the existing Distil top-up flow |
| G-C | **Missing-persons reconciliation:** match family inquiries to located cases across posts | **Future work:** a slide, or a mock panel in the dashboard clearly marked as a concept | **Mock only.** Not built, because of privacy risk (§8) |

**Unchanged from COMMAND §14** (and kept): the ClickHouse Cloud sync (§14.1), Tavily official updates (§14.2), Gemini second opinion on P1 decisions (§14.3), Vonage (§14.4, extended). GLOBAL **adds** G-A and G-B on top.

## 3. Runtime and data
- **Where it runs:** `laptop/hq/` (Python), as a separate process from the command centre. In the demo it runs on the same laptop **only while the uplink is on**, because it needs Gemini, Tavily and ClickHouse Cloud. In reality it would sit at a regional HQ.
- **Data source:** ClickHouse Cloud, table `events` (COMMAND §13 schema + `site`), filled by each post's sync. **HQ never reads a post's local database directly.**
- **Credentials:** `CLICKHOUSE_*`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `TAVILY_API_KEY` from `.env` (env vars only; never printed).
- **HQ state:** SQLite `laptop/hq/data/hq.sqlite` (git-ignored). Tables: `proposal`, `risk_zone`, `audit_item`, `doc` (fetched official documents/images and their metadata).
- **Dashboard:**
  - `diagrams/global_view/` stays **standalone and simulated**, except cc-5 Sinzig, which is live via COMMAND §14.6.
  - **Real** HQ outputs are exposed by a read-only `GET http://localhost:8010/api/hq_state` (§6). When it's reachable, the dashboard overlays them on top of the simulation, labelled "live HQ".
  - Otherwise the dashboard shows its simulated versions, labelled "simulated".

## 4. G-A Situation fusion (hero)
**Trigger:** each sync burst (new rows from any post), every 10 min while the uplink is on, or "Re-assess" on the dashboard.

**Inputs to Neon** (one request; multimodal):
1. **Valley state** via **query tools** (function calls that HQ executes against ClickHouse with `FINAL`; Neon never writes SQL):
   - `posts_overview()` → per post: open cases by priority, P1 open, needs-human count, free/busy teams, last sync age, events/min.
   - `cases_in_area(lat_min, lat_max, lng_min, lng_max)` → anonymised case summaries: id, post, priority, body_state, still_min, trapped, injury categories. **No names, transcripts or voice.**
   - `trend(post, minutes)` → P1 and new cases over time.
   - `team_status()`.
   - `data_age()` → staleness per post.
2. **Official documents/images:**
   - Documents from the Tavily sync (COMMAND §14.2), including **PDFs** such as warning bulletins and gauge reports, passed to Gemini as file/URL parts.
   - Optional **images:** a Copernicus EMS flood-extent map or a drone photo uploaded on the dashboard ("Add source").
   - Each source keeps its URL, fetch time and publisher.
3. **Static context:** post locations, `AREA` config, approved risk zones still active.

**Outputs (function calling; strict schemas; anything else is rejected):**
| Function | Arguments | What it means |
|---|---|---|
| `risk_zone` | `polygon` [[lat,lng],…] (3–20 points, inside the valley bounding box), `hazard` enum `water\|structural\|fire\|gas\|electrical\|access\|other`, `level` `low\|medium\|high`, `outlook` `now\|next_hour\|next_6h`, `rationale` ≤ 200 chars, `sources` [source ids] (≥ 1 required for `water`/`fire`/`gas`), `confidence` 0–1 | A danger area to show and act on |
| `reprioritise` | `post`, `case_ids` [ids], `to_priority` 1–2, `reason` ≤ 160, `zone_id` (optional) | Suggest raising cases inside a zone (never lowering) |
| `preposition` | `resource` enum `rescue_team\|boat\|medic\|satellite_terminal\|generator\|other`, `from_post`, `to_post`, `reason` ≤ 160, `expected_effect` ≤ 120, `confidence` 0–1 | Move a resource between posts |
| `blind_spot` | `post` or `area` polygon, `reason` ≤ 160, `suggestion` ≤ 120 | Stale data, or reports without beacons |
| `situation_summary` | `text` ≤ 400 | The head-of-operations summary |
| `finding` | `text` ≤ 160, `based_on` [source ids and/or query-tool names] | One key finding, stated before proposing (2–4 per run). Proposals may carry `because` [finding ids f1…] (added 2026-11-28) |

**Rules for HQ to enforce** (validator, like COMMAND §9):
- Every proposal cites numbers from tool results, or a source id.
- A post with `data_age` above 30 min **must** be described as stale in the rationale.
- `outlook` is about hazards only. **Nothing promises a rescue time to victims.**
- Polygons must be valid (non-self-intersecting, inside the bounding box), else rejected.
- Proposals never lower a priority.
- At most 5 proposals per run, ranked by Neon. Duplicates of open proposals are merged.

**Human loop:** every output is an `A2` proposal on the HQ dashboard (Approve / Dismiss, with the rationale and its sources one click away).
- **Approved `risk_zone`:** drawn on the HQ map, and queued as an official update to the affected posts (see delivery below).
- **Approved `reprioritise`/`preposition`:** queued for the target post. **The post's operator confirms again locally** (COMMAND A2 approvals); HQ cannot override a post.
- **Delivery to posts: HQ relay loop (user-approved 2026-11-28):**
  - **Words:** an *AI proposal* becomes an *HQ request* once the HQ duty officer approves it. The post operator answers with **Approve/Decline**.
  - **Down:** while its HQ link (uplink) is on, the live post's command centre polls `GET :8010/api/hq_outbox?post=cc-5` every 10 s and shows each item as a pending approval.
  - **Up:** the answer travels back in the post's `/api/hq_feed` as `hq_requests: [{request_id, status: received|accepted|declined|done, ts, by, note, team, case_id}]`. HQ only takes it while the link is on (offline-first); with the link off HQ keeps the last copy and shows "Link off · last data hh:mm".
  - **HQ card lifecycle:** "Sent to Post Sinzig · waiting for the post" → "Sinzig accepted hh:mm → Team 1 en route" / "Sinzig declined: <note>" / "Done hh:mm". Accepted-and-done or declined requests leave the outbox.
  - **Simulated posts** have no operator. Their requests show "Approved (simulated) · sent to Post X", then "accepted (simulated)". Moves between simulated posts are labelled "relay by radio (concept)". Nothing sits at "awaiting confirmation" forever.
  - **Escalation:** the feed's `p1_waiting_no_team` gives a red "Life-threatening waiting, no free team" status, and that post sorts first. Teams count as free only with status `free`. The validator rejects moves that take from such a post, and moves out of the live post that are not one of its free teams.
  - **One live case:** HQ highlights the live post's real (non-simulated) case. Its *case journey* merges the command centre's `GET :8001/api/hq_case/<id>` hops (SOS → found by phone/team → triaged by the local AI → team assigned/en route → reached) with HQ's own hops from `GET :8010/api/live_case/<id>` ("reached HQ", "HQ request sent", "accepted/declined"). Real local time; structured facts only.

**Model call:** Google GenAI SDK with function declarations converted from the schemas above, `automatic_function_calling` **off**, tool loop driven by HQ code (max 6 tool rounds), temperature 0.2, timeout 60 s. Log every request and response (minus secrets) to `hq.sqlite` and to ClickHouse kind `hq_decision`.

## 5. G-B Audit-and-teach (pitch story)
**Trigger:** after each sync, at most every 15 min per post.
1. **Sample:** from ClickHouse, the post's `decision` rows since the last audit with `source="model"`. Take up to 20 per post: **all P1 decisions + random others**.
2. **Re-decide:** send Neon the **same COMMAND §7.1 input + `laptop/cc/tools.json`** (identical to what the 4B saw) and get its calls.
3. **Compare:** tool-call equivalence, the same metric as the Distil evaluation (COMMAND §16): same tool set and same key arguments. Priority mismatches and safety-rule violations (re-checked with the COMMAND §9 validator logic) are always flagged.
4. **Review queue on the HQ dashboard:** for each disagreement, show both decisions side by side. The human marks **edge right / Neon right / both acceptable** and, when Neon is right, may edit the corrected calls.
5. **Teach:**
   - Confirmed edge mistakes become rows in the Distil chat-completion format (same system prompt as the frozen Coordinator dataset), written to `distil/coordinator/topups/hq_audit_<YYYYMMDD-HHMM>.jsonl`.
   - The Coordinator distillation work uses them as an **aimed top-up** (300–700 rows max per the Distil skill). Real rows are few, so they also seed **mutator values** for synthetic generation.
   - A retrained GGUF ships to posts at their next sync. A post's `model_version` is visible in its decisions.
6. **Privacy:** audit rows contain only the structured COMMAND §7.1 input (no transcripts; facts are categories). The export runs through a scrubber that drops any free-text field longer than 90 chars.

**Dashboard tile "Edge model health":** per post, the agreement rate with HQ review over the last 2 h, flagged/confirmed mistakes, and the current `model_version`. Plus one line: "N confirmed mistakes → next Distil top-up".

**Honesty:** the weekend shows the loop working on real decisions from the live post (cc-5) plus simulated posts. Retraining within the weekend is optional; the pitch says "the loop is wired; retraining runs through the same Distil top-up we used to build the model".

## 6. HQ API (`laptop/hq/app.py`, FastAPI on `:8010`, read-mostly)
- `GET /api/hq_state` → `{"schema":"cairn.hqstate.v1","ts":…,"uplink":true,"summary":"…","risk_zones":[{id,polygon,hazard,level,outlook,rationale,sources,confidence,status}],"proposals":[{id,type,args,rationale,confidence,status}],"audit":{"posts":[{post,agreement_pct,flagged,confirmed,model_version}],"next_topup_rows":n},"sources":[{id,title,publisher,url,fetched_ts,kind:"pdf|html|image"}]}`. Sends `Access-Control-Allow-Origin: *` for the standalone dashboard.
- `POST /api/proposal/<id>` `{"action":"approve|dismiss"}`, `POST /api/audit/<id>` `{"verdict":"edge|neon|both","corrected_calls":[…]}`, `POST /api/source` (upload an image/PDF), `POST /api/reassess`.
- **Accepted additions (2026-11-28, integration check):** `GET /api/valley` (map/state for the front-end), `GET /api/audit`, `POST /api/audit_run`, `POST /api/export_topups`, `POST /api/source/tavily`, `POST /api/source/demo_flood_map`, `POST /api/uplink`. These are extras on top of the §6 contract, which is unchanged.
- `GET /api/hq_outbox?post=cc-N` → `{"post","items":[{request_id,kind,title,detail,case_ids,resource,from_post,to_post,approved_ts,approved_by}]}`: HQ requests for that post that are not yet done or declined (§4 relay loop). The live command centre may still sync as `cc-1`; the outbox treats it as cc-5.
- `GET /api/live_case/<id>` → HQ-side hops of a live-post case (`{id, hops:[{t,hop,text,by}]}`).
- Each approved proposal in `/api/hq_state` carries `relay: {status, text, ts, note, team, simulated}`.

## 7. Dashboard additions (`diagrams/global_view/`)
- **Risk zones on the map:** hatched polygons in a neutral style (palette A: grey hatching; the outline turns P2 yellow / P1 red **only for high-level zones**, per the grey-first rule), labelled with the hazard + outlook ("Water · next hour"). Clicking shows the rationale and sources.
- **"Situation · Gemini" card** (replaces the simulated proposal text when the real HQ is live): the summary, the sources list (publisher + time), and the proposals with Approve/Dismiss.
- **"Edge model health" tile** (G-B).
- **Missing persons (G-C):** one collapsed card, "Missing-person matching · concept", with 2 mock matches and a privacy note; **visibly marked as concept, not running**.
- Everything stays simulated unless `:8010` (HQ) or `:8001/api/hq_feed` (live post) answer. Each live element carries a small "live" label.

## 8. G-C Missing persons (future work; mock only)
- **Why not built:** it would process health data and identities of identifiable people (special-category data under GDPR Art. 9) in the cloud. Doing it properly needs a legal basis, consent and data minimisation, plus a human confirming before any family is contacted.
- **Concept for the slide:**
  - Family inquiries via a hotline web form: minimal fields (age band, mobility aids, last known address area, language).
  - HQ matches against **anonymised** located cases (post, area, age band, facts categories).
  - A human verifies before any contact, and messages are sent only by humans.
  - Matches are proposals with evidence and a confidence.
- **Mock:** 2 example matches with obviously fictional data, labelled "concept".

## 9. Tasks (ordered; acceptance)
| # | Task | Done when |
|---|---|---|
| G0 | Dashboard: risk zones (simulated), Situation card, Edge model health tile, G-C concept card (§7) | Screenshot shows all four, labelled simulated/concept; no clutter |
| G1 | `laptop/hq/` FastAPI skeleton, SQLite, config, `/api/hq_state` with an empty state | Dashboard detects HQ and shows "live HQ · empty" |
| G2 | ClickHouse query tools (§4) with `FINAL` + unit tests against a fixture table | Each tool returns the documented shape from Cloud data |
| G3 | Neon call loop (function declarations, tool rounds, validator §4, logging) | A run produces 1–5 valid proposals from real synced data; invalid outputs are rejected and logged |
| G4 | Sources: pull Tavily results (COMMAND §14.2) into `doc`, PDF/image parts, `POST /api/source` upload | A Copernicus-style map image or PDF bulletin uploaded → cited in a `risk_zone.sources` |
| G5 | Approve/Dismiss + dashboard overlay of real zones/proposals | Approved zone appears on the dashboard map labelled "live HQ" |
| G6 | Audit sampler + Neon re-decision + comparison (§5) | Disagreements listed with side-by-side calls for cc-5 decisions |
| G7 | Review UI + export to `distil/coordinator/topups/` (Distil format, scrubbed) | Confirming 3 mistakes writes 3 valid rows; the Coordinator dataset validator accepts them |
| G8 | HQ relay loop: `hq_outbox` + command-centre poller + `hq_requests` statuses + live case journey (user-approved 2026-11-28) | An approved HQ request appears as a pending approval on the cc dashboard; its Approve/Decline shows on the HQ card; the live case journey shows the hops from watch to HQ |

## 10. Libraries and layout
- **Libraries:** `fastapi`, `uvicorn[standard]`, `pydantic`, `httpx`, `clickhouse-connect`, `google-genai`, `tavily-python`, `pytest`, `shapely` (polygon validity). **Ask before adding others.**
- **Layout:** `laptop/hq/{app.py, tools_ch.py, neon.py, validator.py, audit.py, sources.py, config.py, schemas/, tests/, data/}` (`data/` git-ignored).

## 11. Risks
- **Gemini latency and cost:** cap at 1 fusion run per 2 min and 20 audits per post per hour. Show "last assessed" on the dashboard.
- **`gemini-4-neon` availability:** the key was tested with it (2026-11-28). If it fails, show "HQ model unavailable" and keep the simulation running.
- **The polygon quality of an LLM is limited:** treat zones as *proposals* drawn over sources the human can inspect. Prefer zones derived from an uploaded flood-extent map over invented shapes.
- **Demo connectivity:** HQ needs the uplink; rehearse with the uplink switch on.

## 12. Change log
- 2026-11-28: accepted 7 additional HQ endpoints (§6); no change to the existing ones.
- 2026-11-28: **Neon as the HQ hero** (user direction via the reviewer chat): new output function `finding` and optional `because` on proposals; a query tool `search_official_sources` (Tavily, allowlisted, ≤ 3/run) that Neon calls at its own discretion; the dashboard shows a full-width "AI situation assessment" panel (inputs → findings → proposals) and "How Neon reached this", built only from the recorded tool calls, attached/filtered sources and validator verdicts.
- 2026-11-28: **HQ relay loop, user-approved** (via the reviewer chat): §4 delivery rewritten (outbox → post Approve/Decline → `hq_requests` back up, offline-first link state, simulated-post states, escalation, one live case journey); §6 adds the `hq_outbox` shape, `/api/live_case/<id>` and `relay` on proposals; G8 is no longer optional.
- 2026-11-28: **FROZEN.** The user approved the scope and the dashboard design.
- 2026-11-28: initial draft (reviewer chat). Scope: G-A hero, G-B pitch story, G-C concept only, per the user.
