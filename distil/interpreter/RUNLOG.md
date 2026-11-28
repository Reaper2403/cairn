# Interpreter run log

Budget: $200 Distil credits (balance $200.00 on 2026-11-28, before any job).

## 2026-11-28: benchmark harness (no credits spent)
- `bench.py` is the **master benchmark**: the same system prompt (`job_description.json` task_description), the same test rows, temperature 0 and the same **deterministic** field scorer for every model (base / student via llama-server, Gemini via its OpenAI-compatible endpoint, teacher via saved predictions). No LLM judge, so the numbers are comparable across models and reproducible.
  - Metrics: mean field score, exact-row rate, valid JSON, needs_human recall (costly miss), rows with an invented value, per field, per family, latency.
  - `bench.py selftest`: 11/11 scorer checks pass (fences, extra keys, forced yes/no, invented injury, Jaccard lists, location paraphrase, conscious order).
- Gemini fix: `gemini-4-neon` thinks before answering; with 400 max tokens 5/6 answers were cut off. Gemini now gets 8192 tokens; every run logs `finish_reason` and warns on cut-offs.
- Harness smoke on the **6 seed rows** (training seeds, not the test set; only proves the pipeline):

| model | score | exact | valid JSON | NH recall | rows w/ invention |
|---|---|---|---|---|---|
| Qwen3.5-0.8B base Q8_0 (local llama-server) | 0.447 | 0.00 | 0.67 | 1.0 | 0.67 |
| gemini-4-neon | 0.942 | 0.50 | 1.00 | 1.0 | 0.00 |

- Base 0.8B: 2/6 answers ran past 400 tokens (rambling, no JSON).
