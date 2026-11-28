# CAIRN Coordinator: use case (Distil, chat-completion, tool calls)

**Task:** one event for one victim's case (COMMAND §7.1 JSON, §7.1a FROZEN event types) → the next tool calls (COMMAND §7.2, `laptop/cc/tools.json`).

**In:** one compact JSON user message: `event`, `case` (incl. `owner`, `state`), `teams`, `others`.

**Out:** one assistant turn with only `tool_calls`, in a fixed order: update_case → request_human → play_phrase → ask_victim → set_checkin → brief_team → merge_reports → resume_autopilot. At most one call per tool. Or the text `NO_ACTION`.

**Data:** no real data (Entry C). `train.jsonl` holds 3 seed rows written from the spec examples. The test set is generated (make-rows) and reviewed by the user.

**Students:** Qwen3.5-4B (command-centre laptop) and Qwen3.5-2B (phone fallback), trained from the same Dataset. Teacher and judge: `zai.glm-5.3-low-thinking`.

**Policy:** the frozen prompt in `task_description.txt`. It comes from COMMAND §7.4, the §9 validator, the §10 rules and PHONE §7.3.

## Metric
- **Primary: llm-as-a-judge.** The rubric is in `job_description.json`. The prediction must use the same tools with the same key arguments. Free-text arguments (reason, text, summary) may be worded differently. Any safety violation scores bad.
- **Secondary: tool_call_equivalence.** It is an exact, positional match, so free-text arguments make it strict. The canonical reason strings and the fixed call order in the prompt keep it meaningful.
- **Own harness (COMMAND §16):** priority accuracy, request_human recall and validator rejection rate.

## Costly mistakes (weighted up in the mutators, rejected by the validator)
1. Lowering priority. Only a human may do that.
2. Promising a time or an ETA.
3. Missing `request_human` on any of these:
   - a child;
   - facts with needs_human;
   - an unclear answer;
   - not responding (2 missed check-ins, or no answer twice);
   - worsening vitals or a fall;
   - an SOS that hasn't been contacted;
   - an unconscious victim.
4. Asking more than one question, or asking again a question that was already answered.
5. Victim-directed calls (play, ask, check-in) during `quiet`, while a human owns the case, or on a report case.
6. Ids, teams or facts that aren't in the input.

## Open decisions (for the user)
- **`NO_ACTION`:** the text the model returns when nothing should happen. The command centre must treat assistant text as "no calls".
- **`case.owner` and `case.state` in the §7.1 input:** they are case fields in §6.1, and the `released` event needs them.
- **`near_watches` in the `report` detail:** this is the PHONE §5 report field. It makes `merge_reports` groundable.
