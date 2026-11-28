# CAIRN Coordinator: run log

Entry: C (no data) · Backend: CLI · Task: chat-completion (tool calls)
Teacher/judge: zai.glm-5.3-low-thinking · Students: Qwen3.5-4B, Qwen3.5-2B
Metric: llm-as-a-judge (primary), tool_call_equivalence (secondary)
Budget: shared $200 balance with the Interpreter (balance 2026-11-28: $200.00). Spent: $0
Run sizes: smoke 128, first train 1500, top-ups 300–700, test ~120
Skipped for speed (hackathon skill): blind review of smokes (I read them myself), memory smoke before training.

## Decisions
- 2026-11-28: tools.json written per COMMAND §7.2 (fields keys = PHONE §7.1 facts schema; additionalProperties false).
- 2026-11-28: single-turn rows (user = §7.1 JSON, assistant = tool_calls only). Fixed call order and canonical reason strings so the positional tool_call_equivalence means something.
- 2026-11-28: draft prompt v1 = task_description.txt. Pending user review.

## Lineage / jobs
(none yet)
