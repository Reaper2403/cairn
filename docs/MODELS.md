# Models

**Distil Labs only distils text language models.** Speech-to-text, text-to-speech and the watch's tiny models are separate.
Workflow: follow the **distil-hackathon** skill (`.claude/skills/distil-hackathon/SKILL.md`), which sits on top of the **distil-cli** skill (installed globally via `distil skill install`). CLI 0.43.0 is logged in; **balance $200** (check with `distil billing balance`; price every job with `--dry-run` first).

## Model A: Coordinator (laptop **4B** in the command centre; **2B** copy on the phone as fallback). Priority P1
- **Job:** given **one event + that victim's case + team status** (short structured JSON), choose the next actions. One call per event. The coordinator code (not the model) holds the state.
- **Input and event schema (dataset must use exactly this):** `docs/layers/COMMAND.md` §7.1 (model input object) and §7.1a (frozen `event.type` / `detail` list). Runtime: COMMAND §7.3 (llama-server, `--jinja`, `-np 2`).
- **Distil setup:** `base.task: chat-completion`, metric `tool_call_equivalence`, students **Qwen3.5-4B** and **Qwen3.5-2B** trained in parallel, teacher `zai.glm-5.3-low-thinking`, `llm_num_parallel_requests: 32`, batch 4×4, lr 2e-4, 3 epochs. Closest example: `distil-hackathon/examples/personal-agent`.
- **Tools:** single source of truth is **`laptop/cc/tools.json`** (OpenAI function format; table in COMMAND §7.2, with enums and limits). The Distil dataset, the command centre, its rule fallback and the phone mini-coordinator (PHONE §7.3) all use that file. Summary:
  - `update_case(id, fields, priority, reason)`
  - `play_phrase(id, phrase_id, lang)`
  - `ask_victim(id, question_id)`
  - `set_checkin(id, minutes)`
  - `request_human(id, reason)`
  - `brief_team(team, text, priority)` (+ optional case `id`)
  - `resume_autopilot(id, summary)`
  - optional `merge_reports(a, b)` (+ optional `reason`)
  - Enums: `phrase_id` = WATCH §10 IDs (not `CHIME`), `question_id` = `ARE_YOU_OK, ARE_YOU_TRAPPED, ARE_YOU_HURT, CAN_YOU_MOVE, ANYONE_WITH_YOU, BREATHING_OK, MOVE_IF_HEAR`, `lang` = `en|de|ar`, `priority` 1–3, `minutes` 1–30.
- **Output format** (shared by the 4B/2B Coordinator, the phone's mini-coordinator rule-v1 and its 2B model, PHONE §7.3): a list `[{"name":"play_phrase","arguments":{"id":"4DD0","phrase_id":"HELP_COMING","lang":"de"}}]`. `id` is the watch `id4`; `team` is a team id such as `"2"`.
- `show_update` is a **phone executor action** for approved official updates (PHONE §6.2), **not** a model tool.
- **Phrase and question IDs come from the frozen list in `docs/layers/WATCH.md` §10** (questions: `ARE_*`, `CAN_*`, `ANYONE_*`, `BREATHING_*`, `MOVE_IF_HEAR`). The model must not invent free text to victims. Answers arrive as `EVT,answer,<question_id>,<yes|no|unclear>,<touch|wrist|voice|button>`.
- **Hard cases (mutators):**
  - New SOS
  - No response ×1 / ×2
  - YES/NO answer (wrist gesture, touch or voice)
  - Transcribed speech in DE/EN/AR
  - Panic (reassure first)
  - HR worsening
  - Team becomes free
  - Rescuer busy (don't interrupt)
  - Duplicate report
  - Possible child
  - Victim reached, so close the case

  Weight rare-but-costly cases up.
- **Validator reject rules:**
  - Promises a time or ETA not in the input.
  - Doesn't `request_human` on ambiguous speech or a child.
  - Ranks a responsive victim above an unresponsive one with worse vitals.
  - Any tool argument not grounded in the input.

### Results (Distil platform-trained; full log in `distil/coordinator/RUNLOG.md`)
**The Distil platform-trained 4B matches or exceeds its teacher on every metric of our frozen 136-row task test set. We deploy the 2B on the laptop for speed.**
- **2B speed:** measured ~6–13 s per decision on the M4 laptop (~14 s for the first live command-centre decision).
- **4B speed:** about twice the size, so an estimated ~2× slower. Not measured locally.

| Model (frozen test, n = 136) | Platform judge | Exact calls | Right tools | Priority | `request_human` recall | Hard-rule errors |
|---|---|---|---|---|---|---|
| Base Qwen3.5-2B (untrained) | 0.015 | 0.06 | 0.10 | 0.51 | 0.10 | 10% |
| Base Qwen3.5-4B (untrained) | 0.074 | 0.08 | 0.08 | 0.77 | 0.09 | 16% |
| Teacher `zai.glm-5.3-low-thinking` | 0.52 | 0.47 | 0.60 | 0.93 | 0.78 | 2.2% |
| gemini-4-neon (cloud, same prompt; median 16.0 s, p90 34.9 s) | — | 0.75 | 0.77 | 0.85 | 0.80 | 0% |
| **Distil 2B** (`ce4003a0`, live on the laptop) | 0.69 | 0.69 | 0.73 | 0.90 | 0.91 | 0.7% |
| **Distil 4B** (`84226151`) | 0.81 | 0.80 | 0.83 | 0.96 | 0.95 | 0.7% |

Notes:
- The 2B matches or exceeds its teacher on all metrics except priority (0.90 vs 0.93).
- **Cloud baseline:**
  - Gemini is ahead of the 2B on exact calls and tool choice, and has 0 hard-rule errors (a real strength).
  - The 2B is ahead on priority and on `request_human` recall, and runs offline.
  - The 4B leads Gemini on every metric except hard-rule errors (0.7% vs 0%).
  - Gemini ran through its OpenAI-compatible API with `max_tokens` 4096, because its thinking counts against the limit. There's no platform judge for it.
- Platform judge = the Distil evaluation with the rubric in `distil/coordinator/job_description.json`. The other columns come from `distil/coordinator/score_coord.py`.
- Teacher figures are the means of its runs.
- The test set has no `released` events, so `resume_autopilot` is not measured.
- Untrained bases were run locally with Q4_K_M. The students' scores come from the platform's predictions; a local Q4_K_M check of the 2B (llama-server, the first 36 rows) gave exact 0.78, priority 0.94, `request_human` recall 0.96, but **2.8% hard-rule errors (1 of 36) vs 0.7% on the platform's 136**. 36 rows are too few to separate a quantisation effect from the sample.

## Model B: Interpreter (phone, ~0.8B; also try 1.7B). Priority P2 (phone task S12; rule-v1 in S9 has the same JSON)
- **Job:** one transcribed utterance becomes a JSON object with fixed values. **Two task families** (one model, selected by `speaker`):
  1. **Victim reply** (PHONE §7.1). Input `{"asked":"<question_id>|null","speaker":"victim","transcript":"...","lang_hint":"de|en|ar|null"}`. Output `{"answer":"yes|no|unclear","trapped":"yes|no|unknown","injury":["head|leg|arm|bleeding|breathing|other"],"others_present":0,"conscious":"yes|no|unknown","distress":"low|med|high","lang":"de|en|ar|other","needs_human":false}`
  2. **Rescuer report** (PHONE §7.2). Input `{"speaker":"rescuer","transcript":"..."}`. Output `{"people":2,"location_text":"...","conscious":["no","yes"],"injury":[],"hazards":["water|fire|gas|structural|electrical|other"],"needs":["medical|cutting_tools|boat|lifting|more_people|other"],"urgency":"low|med|high","mentions_watch":"<id4>|null","needs_human":false}`
  - The phone adds `source` / `model_version`; the model doesn't output them.
- **Test set:** ~120 rows, about **70 victim replies + 50 rescuer reports**.
- **Distil setup:** `question-answering`, JSON (`synthgen.output_is_json: true`), judge-graded, student **Qwen3.5-0.8B**, 2 epochs.
- **Noise robustness (key, backed by literature):** train on **speech-recognition-style noisy transcripts**, not clean text. Noise mutator values: clean; 1–2 misheard words + fillers; fragmentary or panicked; DE/EN code-switching; near-empty or garbled. Validator: reject any field not supported by the transcript; garbled input → `unclear` / `needs_human`.
- Add about 20 **real** transcripts (record in the hall, run through the same speech recogniser) to the test set.
- If time runs out, the wrist/touch YES-NO path and the rule-v1 Interpreter work without it.

## Evaluation (this is 40% of the Distil score)
- About 100–150 held-out test rows per model, reviewed with the user (15–20 rows) before freezing.
- Report on the same test set:
  1. **Base model (untuned)**
  2. **Fine-tuned student** (4B and 2B)
  3. **Teacher**
  4. **Gemini 4 Neon** (`gemini-4-neon`, key in `.env`)
- Show one iteration that worked and one that didn't (Distil wants both).

## Speech (off-the-shelf, lowest overhead)
- **Speech-to-text:** VAD gate (Silero) → **Distil-Whisper** via whisper.cpp + a domain prompt (street names, "trapped", "basement") + a language hint. A VAD is required because Whisper hallucinates on silence.
- **Text-to-speech:**
  - **Victims:** pre-recorded phrase clips (Gradium TTS offline generation, or Gemini `gemini-3.8-flash-tts` for many languages), stored on the watch.
  - **Rescuer briefings:** Gradium Phonon on-device, or Piper as fallback.

## Watch models (TinyML, not Distil). Priority P3
- Motion: `body_state` and `gesture` enums from WATCH §6.3 (still_long, fall, impact, wrist_yes/wrist_no, shake_sos; `shaking` reserved). Audio: voice/shout / knocking / water-noise / silence.
- Built from Amber/KnockKey pipelines (int8 TFLite Micro). Record your own data with `firmware/lifeline_sensor_test` CSV output.

## Running locally (follow `CLAUDE.md` storage rule: big files on the SD card)
`distil slm download` → extract → `merge.py` → `convert_hf_to_gguf.py` (llama.cpp source checkout **matching build 12774**) → `llama-quantize Q4_K_M` (Q8_0 under 1B) → `llama-server -m <gguf> --jinja --port 8080 --chat-template-kwargs '{"enable_thinking": false}'`.
- Rough peak disk for a 4B: about 25 GB (on the SD card). Kept: Q4 ~2.5 GB, 2B ~1.2 GB, 0.8B ~0.8 GB.
- Do a dry run with the first trained model **Saturday evening**.
- The tools `merge.py`, `score_local.py` and `agent_loop.py` are in the Distil hackathon repo: `git clone https://github.com/distil-labs/hackathon distil-hackathon` (local copy exists, git-ignored).
