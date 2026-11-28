# Models

**Distil Labs only distils text language models.** Speech-to-text, text-to-speech and the watch's tiny models are separate.
Workflow: follow the **distil-hackathon** skill (`.claude/skills/distil-hackathon/SKILL.md`), which sits on top of the **distil-cli** skill (installed globally via `distil skill install`). CLI 0.43.0 is logged in; **balance $200** (check with `distil billing balance`; price every job with `--dry-run` first).

## Model A: Coordinator (laptop 4B, plus a 2B copy for phone/fallback). Priority P1
- **Job:** given **one event + that victim's case + team status** (short structured JSON), choose the next actions. One call per event. The coordinator code (not the model) holds the state.
- **Distil setup:** `base.task: chat-completion`, metric `tool_call_equivalence`, students **Qwen3.5-4B** and **Qwen3.5-2B** trained in parallel, teacher `zai.glm-5.3-low-thinking`, `llm_num_parallel_requests: 32`, batch 4×4, lr 2e-4, 3 epochs. Closest example: `distil-hackathon/examples/personal-agent`.
- **Tools:**
  - `update_case(id, fields, priority, reason)`
  - `play_phrase(id, phrase_id, lang)`
  - `ask_victim(id, question_id)`
  - `set_checkin(id, minutes)`
  - `request_human(id, reason)`
  - `brief_team(team, text, priority)`
  - `resume_autopilot(id, summary)`
  - optional `merge_reports(a, b)`
- **Phrase and question IDs come from a fixed list.** The model must not invent free text to victims.
- **Hard cases (mutators):**
  - New SOS
  - No response ×1 / ×2
  - YES/NO answer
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

## Model B: Interpreter (phone, ~0.8B; also try 1.7B). Priority P2
- **Job:** one transcribed utterance (+ the question asked) becomes a JSON object with fixed values.
- **Output example:** `{"answer":"yes|no|unclear","trapped":"yes|no|unknown","injury":[head|leg|arm|bleeding|breathing|other],"others_present":int,"conscious":"yes|no|unknown","distress":"low|med|high","lang":"de|en|ar|...","needs_human":bool}`
- **Distil setup:** `question-answering`, JSON (`synthgen.output_is_json: true`), judge-graded, student **Qwen3.5-0.8B**, 2 epochs.
- **Noise robustness (key, backed by literature):** train on **speech-recognition-style noisy transcripts**, not clean text. Noise mutator values: clean; 1–2 misheard words + fillers; fragmentary or panicked; DE/EN code-switching; near-empty or garbled. Validator: reject any field not supported by the transcript; garbled input → `unclear` / `needs_human`.
- Add about 20 **real** transcripts (record in the hall, run through the same speech recogniser) to the test set.
- If time runs out, the tap/YES-NO path works without it.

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
- Motion: still_long / fall / tap_sos / walking / shaking. Audio: voice/shout / knocking / water-noise / silence.
- Built from Amber/KnockKey pipelines (int8 TFLite Micro). Record your own data with `firmware/lifeline_sensor_test` CSV output.

## Running locally (follow `CLAUDE.md` storage rule: big files on the SD card)
`distil slm download` → extract → `merge.py` → `convert_hf_to_gguf.py` (llama.cpp source checkout **matching build 12774**) → `llama-quantize Q4_K_M` (Q8_0 under 1B) → `llama-server -m <gguf> --jinja --port 8080 --chat-template-kwargs '{"enable_thinking": false}'`.
- Rough peak disk for a 4B: about 25 GB (on the SD card). Kept: Q4 ~2.5 GB, 2B ~1.2 GB, 0.8B ~0.8 GB.
- Do a dry run with the first trained model **Saturday evening**.
- The tools `merge.py`, `score_local.py` and `agent_loop.py` are in the Distil hackathon repo: `git clone https://github.com/distil-labs/hackathon distil-hackathon` (local copy exists, git-ignored).
