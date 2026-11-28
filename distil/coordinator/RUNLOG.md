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
- 2026-11-28 15:41 root Dataset r1 07daefb9-0633-4760-b31c-d5d8bfb6ff6a (prompt v1, 3 seed rows). User approved prompt + open decisions (NO_ACTION, owner/state, near_watches).
- 2026-11-28 15:42 test synthgen full-1 (120 rows, dry-run $0.83) → 3e6d44fc-a75e-4a8d-96ab-9d2fd7d5b28f. Spent: $0.83
- test full-1 output: 136 rows. Local fixes (script inline, logged): cut each row to [user, first assistant] (47 rows had invented tool results/follow-ups); open_question set null on 14 answer events (CC clears it on answer, §11). check_rules.py: 1 order error (row 90). My review of 19 sampled rows: ~5 label errors (3: skipped BREATHING_OK; 13: WE_HEARD_YOU/set_checkin before contact; 40: MOVE_IF_HEAR instead of BREATHING_OK; 61: ANYONE_WITH_YOU not asked; 90: merge before brief). Sheet: test_review_r1.md.
- TODO generation prompt + validator: "the row ends after the first assistant turn; no tool results"; answer events have open_question null.
- 2026-11-28 test-r1 Dataset b2935cac-7437-47e0-ad65-dcc8e98e473a (136 test rows). Teacher eval round 1 ×2 (dry-run $2.99 each): f2f11301-e480-4393-b1cd-9e895eed4271, b37d2979-ab09-4e78-9c61-193dbde357ae. Spent: $6.81
- Round 1 teacher (prompt v1): judge 0.478 / 0.463 (noise ±0.015), tool_call_equivalence 0.243 / 0.301, ref-free judge 0.625 / 0.691. Error sort (diff_preds.py): fields added freely or {} (34), ask_victim/set_checkin dropped (44), brief_team missing (9), request_human missing (10). All conventions the prompt left loose.
- Prompt v2: fields only on ARE_YOU_TRAPPED answers + facts events (never {}); every autopilot non-quiet victim decision has ask_victim or set_checkin; brief_team "always" for P1 incl. report cases. Generation prompt: rows end after one assistant turn; open_question null on answers.
- Test labels: test inputs re-labelled under v2 instead of hand-fixing (keeps labels consistent with the prompt). root-r2 ffba426e-0bed-43b9-816b-b2204547eaf5 (136 test inputs as traces). relabel-traces-test (dry-run $0.62) → 84a3d870-4d15-4717-a9a3-446441bd9245. Spent: $7.43
- test-r2 a9418e39-e8a6-4869-9805-00c55ee0d40d (136 rows, v2 labels, local fix: 1 row cut, 1 row reordered). Round 2 teacher ×2 ($3.06 each): c6e516de-3649-41f7-a74f-a3f45d6bde5f, 8ba83c7d-237d-4460-966d-19c016605179. Spent: $13.55
- Round 2 teacher (v2): judge 0.456 / 0.500 (mean 0.478 vs r1 0.471: within noise), tce 0.309 / 0.301. Remaining errors are teacher sloppiness (reasoning names calls then omits them; fields:{} despite rule) and judge strictness on fields:{}. Per skill: within noise → freeze. **Prompt v2 FROZEN.**
- Judge v2 (pre-freeze): "an empty fields object counts the same as no fields; argument key order doesn't matter".
- FROZEN Dataset b3b54d33-1493-4bad-a878-d667754b0727 (prompt v2, judge v2, test 136 rows, 3 seeds). Teacher re-eval with judge v2: a8be5f56-ae46-4025-a83b-8d0702efe67c ($3.06).
- Train smoke-1 128 rows (dry-run $0.89) → 5d2771e9-3287-4794-a633-1fcc8affca17. Spent: $17.50
- Reviewer audit: "dust" isn't in the hazards enum → prompt v2.1: "structural hazard (collapse, dust) -> COVER_MOUTH". No test label uses COVER_MOUTH (0/136), so the labels and teacher scores stay valid. FROZEN Dataset v2.1: 423b75ab-d694-4b5f-9a17-ac280ceb9673 (supersedes b3b54d33). tools.json not regenerated.
- Teacher re-eval with judge v2 (a8be5f56): judge 0.522, tce 0.301. **Teacher target ≈ 0.49–0.52.**
- User reviewed the 18 test rows (test_review_v2.md): "looks right". **Test set agreed.**
- Smoke-1 (144 rows): all single-turn, 3 bad-JSON inputs, 2 re-asks; mix short on facts (1), released (0), approval (2). Event weights raised: facts 6/5, approval 3, tool_failed 3, released 4, report 2.
- Train full-1: 1500 rows on FROZEN v2.1 423b75ab (dry-run $10.35) → 5a962359-f8c6-4cf7-bb4f-3c638eded6e4. Spent: $31.77
- Reviewer: the frozen test set has 0 `released` events and 0 `resume_autopilot` calls, so **the test score doesn't measure them**. Training full-1 already weights `released` at 4/52 (about 115 rows); I'll count them in the output. Canonical test set: `distil/coordinator/test.jsonl` (= dataset-uploads/test-r2-frozen/test.jsonl, 136 rows, prompt v2.1).
- Train full-1 output (5a962359): 1516 rows. Local filter (check_rules.py + inline script): dropped 34 bad-JSON inputs, 22 re-asks, 1 ETA, 2 victim calls on quiet. Normalised: fields:{} → omitted, string arguments → objects, calls sorted into prompt order. Kept 1457 (released 58, resume_autopilot 58, facts 33, team_free 27), + 3 seeds = 1460.
- train-1 Dataset fb74b942-d7bf-4978-bb23-6d604e4922f3 (upload, no platform parent; frozen test 136). Copy re-downloaded into dataset-uploads/train-1 after the iCloud move.
- Training iter 1 (dry-run $0.36 each): 4B 2b0b549f-239c-45ad-91ee-8edd9d433914 · 2B 0f1e3487-0b15-4de9-b8fe-e2e4c52efb91. Spent: $32.49
- 2026-11-28 ~19:00: the iCloud Desktop & Documents move took the repo away; it's now at ~/Developer/BBH 2026. Platform jobs unaffected.
- score_coord.py (deterministic metrics, same for every model). Teacher on the frozen test: exact 0.441/0.500, tools 0.596/0.610, priority 0.934, request_human recall 0.769/0.782, rule errors 2.2%.
- Base Qwen3.5-2B (untrained, Q4_K_M, llama-server, thinking off) on the frozen test: exact 0.059, tools 0.096, priority 0.507, request_human recall 0.103, rule errors 10.3%.
- Base Qwen3.5-4B (untrained, Q4_K_M): exact 0.081, tools 0.081, priority 0.765, request_human recall 0.090, rule errors 16.2%.
- 20:10Z: platform outage (SkyPilot API server lost ~19:05Z, then a loop of InvalidSkyPilotConfigError 'max_launching_jobs_per_user'). Both iter-1 trainings were stuck with no training steps, so I cancelled 2b0b549f and 0f1e3487 (the user OK'd a restart). Resubmitted the same Dataset and configs (dry-run $0.36 each, balance $199.11): 4B 62ae4361-4ec6-4c14-ac63-80699ca556fa · 2B d11fc584-42fa-4cab-a2fe-f02f0159f7d6. Spent: $33.21
- 20:36Z: the platform said it's fixed; jobs 62ae4361/d11fc584 were stuck at 'Launching managed job', so I cancelled them. Resubmit #3 (dry-run $0.36 each): 4B e4b30401-5bba-44f7-a6f7-556fc1b4c25f · 2B 2af0a792-d00f-4169-ad8a-347dcfd7b3d7. Spent: $33.93
- 20:54Z Distil (Maciej, Slack): the config bug is fixed, but the cluster is short of GPUs, so 'Launching managed job' = queued for a GPU. Keeping e4b30401 / 2af0a792; no more resubmits.
- 20:57Z: the user cancelled both (e4b30401, 2af0a792) while they waited for GPUs. No Coordinator training is running now.
- 21:01Z: the user confirmed a resubmit (#4), same Dataset and configs (dry-run $0.36 each): 4B 184db6d0-8b31-4e73-a2f8-1ac4e25ea658 · 2B ce4003a0-8042-4a1e-902f-153533846a80. Leave them in the GPU queue; no more cancels. Spent: $34.65
- 2026-11-28 ~21:15Z **Backup run on the user's university HPC cluster (hpc2, Slurm), user-approved, because of the Distil platform GPU shortage.** Same Distil Labs-generated train set (fb74b942, 1460 rows), same base models, LoRA r64 / 3 epochs / lr 2e-4 / batch 4x4 / linear schedule, thinking off. The test set was NOT copied. Scripts: hpc/{setup,train}.sbatch, hpc/train_coord.py. Jobs: setup 6799907, 4B 6799908, 2B 6799909 (afterok setup; 1×A100 each, 2 h limit). Label for any numbers: "fine-tuned on our university cluster from the Distil Labs-generated data (platform GPU shortage)". Distil jobs 184db6d0 / ce4003a0 stay queued.
- 21:37Z Distil 4B 184db6d0 **FAILED: CUDA OOM** (rows ~3.4k tokens). Per the skill: batch 2×8 + memory_optimized_training 1 (config-4b-mem.yaml), dry-run $0.36 → 84226151-87e7-4e7b-8531-5b600c84177d. Distil 2B ce4003a0 still running.
- HPC: first trainings 6799908/6799909 died on node u009 (broken NVIDIA driver; the cluster forbids --exclude). The user approved 1×H100 each on u011 instead: 4B 6799927, 2B 6799928. The 4B was too slow for the 2 h limit (full-vocab logits over ~3.4k-token rows) → cancelled, and train_coord.py now computes the loss only on the answer tail (logits_to_keep); 4B resubmitted with batch 1×16 (no padding): 6799930. 2B 6799928 continues on the original code (~75 min).
- HPC 4B 6799930 ran at ~39 s/step (3 h for 276 steps, past the 2 h limit; users can't extend a running job). The user approved 4 h → resubmitted as 6799938 (--time 04:00, batch 1×16, gradient checkpointing off). 6799930 cancelled.
- **22:32Z Distil 2B ce4003a0 SUCCESS (Distil platform-trained).** Platform scores on the frozen test (136): judge 0.691 (base 0.015; teacher 0.522 judge-v2, 0.478 judge-v1), tool_call_equivalence 0.397 (base 0.007; teacher 0.30), ref-free judge 0.838. score_coord.py: exact 0.691, tools 0.728, priority 0.897, request_human recall 0.910, rule errors 0.7% (teacher 0.47 / 0.60 / 0.934 / 0.78 / 2.2%). **Wording for any claim:** the Distil platform-trained 2B "matches or exceeds its teacher on our frozen 136-row task test set (exact 0.69 vs 0.47; request_human recall 0.91 vs 0.78; priority 0.90 vs 0.93)". Always quote n and the priority dip; never "beats frontier models".
- 2026-11-29 ~00:00 Berlin: Distil 2B → merge_local.py → f16 → Q4_K_M: models/cairn-coordinator-2b-distil-Q4_K_M.gguf (1.29 GB). Local check on the first 33 test rows via llama-server (--jinja, thinking off, parallel_tool_calls): 0 failures, multi-call output parses; exact 0.758, priority 0.939, request_human recall 0.958 (partial, consistent with the platform's 136-row scores). SD merged/f16 deleted.
- **Live on :8080** (PID 56488, alias "coordinator"), replacing the untrained base 0.8B (PID 35802). **Latency on this M4 (16 GB, other apps busy): prefill ~120 tok/s with prompt cache hits (~300 new tokens/request), decode ~12 tok/s → 6–13 s per decision (first call 46 s cold).** That exceeds COMMAND MODEL_TIMEOUT_S = 6 → rule fallback on most calls unless the timeout is raised (cc-hero's call).
- HPC 2B 6799928 COMPLETED (GGUF on the cluster, 1.29 GB; not scored yet).
