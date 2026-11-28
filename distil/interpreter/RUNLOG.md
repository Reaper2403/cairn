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

## 2026-11-28: root dataset + data QC
- Root dataset `eca0746d-568b-42f3-b09b-fb40cb1e4f62` (6 seeds, config.yaml, job_description.json). Free.
- `qc.py`: checks generated rows for structure, ungrounded labels (keyword lexicon), missed needs_human (child/garbled), rescuer list/location/watch-id consistency, mix vs mutators, duplicates, clean-looking text; `--gemini` relabels each input with Gemini and reports agreement + disagreement file.
- 128-row smoke priced: **$0.27** (dry run). Not started yet.

## 2026-11-28: data smokes (skipped: blind review of smokes, per hackathon rules; I read rows myself)
**Smoke 1** `a385eec3` ($0.27): 164 rows, filter kept 158/219. QC: 41 flagged, of which ~20 real:
- 15 victim inputs without `lang_hint` (wrong input shape); 1 ARE_YOU_HURT "my leg is broken" labelled `unclear` (should be yes); location_text reordered/merged (3).
- The rest were checker false positives (`son` matched "person", `...` counted as garbled) → checker fixed.
- Mix: victim 73% vs target 60%.
- Gemini relabel agreement 0.949 (exact rows 0.67). Main disagreement `needs_human`: Gemini sets it for any danger. **User decision: keep needs_human narrow** (garbled/child/unconscious/contradiction/odd request); prompt now says danger alone does not set it.
**Fixes → smoke 2** `3baf4680` ($0.27): rule "injury described to ARE_YOU_HURT = yes", location_text one span in transcript order, generation prompt + validator require exact input keys, rescuer weight up.
- 178 rows, 7% flagged (from 25%). lang_hint and ARE_YOU_HURT problems gone. Still 72% victim → `method: adaptive` on the family mutator.
- My own seed #6 broke the location rule → relabelled "Ahrweg twelve, under the stairs"; rule: street and spot said apart are joined in transcript order with ", ".
**Smoke 3** `668feb18` ($0.27): running.
- Smoke 3 result: 177 rows, 6% flagged, ~5 real (one 5-char watch id "4DC20"; 2 location_text reordered by my own "street, spot" example; 3 partly garbled with needs_human false, left as borderline). Mix still 72% victim with adaptive; accepted (≈420 rescuer rows at 1500; rescuer scored separately).
- Fixes: watch id must be exactly 4 hex chars (prompt + validator); location rule reworded "in the order they are said".
- **Data verdict: good enough for the first full generation.**

## 2026-11-28: test sets
- 6 hand-written gold test rows in `test.jsonl` (separate from the 6 train seeds): ARE_YOU_HURT with 3 injuries, hedged BREATHING_OK, grandmother not waking (needs_human), electrical+water, empty garage (people 0), garbled rescuer.
- Root v4 `79c49bbb-172e-40f7-a38a-07a2e5eb2532`. Priced: dev test set 120 rows **$0.24**; sealed set 60 rows **$0.12**. Not started.
- Dev `18b9e192` ($0.24): 177 rows (171 generated + 6 hand), QC 5% flagged, mix 66/34. Sealed `1804572d` ($0.12): 106 rows, 3% flagged.
- **Review of 18 dev rows with the user:** 15 correct; fixed #13 (location reordered) and #7 (partly inaudible → needs_human true) by hand; #16 kept.
- **User decision:** victim `injury` lists injuries of anyone mentioned ("my husband is bleeding" → bleeding). Added to the prompt.
- Root v5 `390e2add-ae96-4a40-9ec2-00e3e8d9d359` = seeds + 177-row dev test + current prompt.
- Sealed draft: 98 rows after removing any transcript also in dev (incl. the 6 hand rows) → 60 sampled (36 victim / 24 rescuer) in `sealed/sealed_draft.jsonl`. To be labelled by the user and hashed before training.
- Teacher evaluation priced: **$1.90 per run**.

## 2026-11-28: teacher round 1 (root v5, $1.90 x 2)
| model on dev (177) | bench score | exact | NH recall | invent | platform judge |
|---|---|---|---|---|---|
| base Qwen3.5-0.8B (untuned, local Q8_0) | 0.561 | 0.000 | 0.56 | 0.80 | – |
| teacher run 1 | 0.951 | 0.661 | 0.89 | 0.10 | 0.915 |
| teacher run 2 | 0.951 | 0.661 | 0.87 | 0.11 | 0.911 |
- Noise: judge 0.004, bench < 0.001.
- Weakest fields: urgency 0.82, distress 0.90, location 0.90, needs 0.93, injury 0.94, needs_human 0.94.
- Wrong in both runs, sorted: 4 **test labels wrong** under rules set earlier today (husband bleeding → injury; danger alone ≠ needs_human x2; "maybe it's hard" → breathing) → corrected in test.jsonl (round-1 files kept in runs/). Conventions never stated → **round 2 rules**: smoke/cough alone ≠ breathing; distress anchors (bleeding/pinned high, small injury med); rescuer urgency (garbled → med, injured ≥ med, live electricity high); rescuer needs_human for "not breathing". Left alone: mixed-language lang, hedged injury, conscious on partly inaudible.
- Bug fixed in bench.py: a list where a scalar belongs crashed the scorer (base model output).
- Root v6 `7526971d-a2d1-4621-8e6c-5a1a6daa1399` (round-2 prompt + corrected dev). Teacher eval priced $2.00/run.

## 2026-11-28: teacher round 2 (root v6, $2.00 x 2) → FROZEN
- Round 2 judge 0.933 / 0.941 (round 1: 0.915 / 0.911). Bench 0.959 / 0.961.
- Distress dropped (0.86 vs 0.89) because 7 dev labels predated the round-2 rules → corrected (3 pinned → distress high; husband bleeding, wife+kids+head bleeding → high; 2 garbled rescuer reports urgency low → med). Ambiguous rows left (smoke/gas without injury; "water all around").
- Final scores on the frozen dev set (all rescored against the same labels):

| model | bench | exact | NH recall | invent |
|---|---|---|---|---|
| base Qwen3.5-0.8B | 0.565 | 0.000 | 0.56 | 0.80 |
| teacher round 1 (mean of 2) | 0.949 | 0.64 | 0.91 | 0.09 |
| **teacher round 2 (mean of 2)** | **0.965** | **0.75** | **0.97** | **0.07** |

- **Kept round 2. Prompt, judge and dev test set frozen** (`FROZEN.sha256`). Root frozen `91458b50-72e3-440a-bcd6-8881649f2ef9`.
- Iteration that worked (slide): stating 4 conventions (smoke ≠ breathing, distress anchors, rescuer urgency floor, not-breathing → human) raised the teacher 0.949 → 0.965 and needs_human recall 0.91 → 0.97.
- Full generation 1500 rows priced **$3.10**.

## 2026-11-28: full generation 1 (root frozen, $3.10)
- `baef6ca9`: 1526 rows, filter kept ~66%. Mix victim 778 / rescuer 747 (adaptive worked at this size), de 397 / en 313 / ar 66, 3 near-duplicates.
- QC 9% flagged; read samples: most are checker false positives (no Arabic lexicon, "cut"/"blutet", "no, but my daughter is bleeding" to ARE_YOU_HURT is correctly "no"). Real: 51 victim inputs without lang_hint (repaired with `"lang_hint": null`, a value the phone sends), 12 reordered location_text + 3 bad watch/JSON rows (dropped).
- Clean train set: **1511 rows** → dataset `5f9ce10c-7abe-4c07-b316-73d432c1b7f0` (+ frozen dev test).
- Note: one hash check of test.jsonl read an empty file (transient); re-check matched the frozen hash and the commit. No change.
- Training priced: Qwen3.5-0.8B **$0.04**, Qwen3-1.7B **$0.09** (dry run; platform balance still shows $200.00, so my running "spent" total is my own sum of dry-run prices).
- Gemini dev baseline: first run died on a network timeout; restarted.
- **Data correction after freeze (reviewer audit):** 1 dev victim row (`ARE_YOU_TRAPPED`, "ich äh [inaudible] nein... irgendwas kracht") had no `lang_hint` key → added `"lang_hint": null` (spec: key always present). Labels unchanged. Re-hashed `FROZEN.sha256`; train dataset re-uploaded as `f09e549c-0f0a-4eae-bae6-124485b4c568` with the corrected test split. Generation prompt + validator already require the key; clean train set has 0 victim rows without it; sealed draft 0.
- **Gemini baseline on frozen dev:** gemini-4-neon (default thinking, 8192 tokens) **0.942**, exact 0.667, NH recall 0.95, invent 0.10, victim 0.928 / rescuer 0.968. 2/177 rows did not finish cleanly (scored as failures). Run started before the lang_hint fix (that one row had no lang_hint in its input).
- Trainings started on `f09e549c`: Qwen3.5-0.8B `3b2fad72-0206-4035-8ad9-eecff1b471f8`, Qwen3-1.7B `c8ed43b5-c260-49a6-951e-87156133baf5`.

## 2026-11-28: training 1 (1511 rows, 2 epochs, batch 4x4, lr 2e-4)
| model on frozen dev (177) | bench | exact | NH recall | invent | platform judge |
|---|---|---|---|---|---|
| Qwen3.5-0.8B untuned | 0.565 | 0.00 | 0.56 | 0.80 | 0.150 |
| Qwen3-1.7B untuned | – | – | – | – | 0.396 |
| **student Qwen3.5-0.8B** `3b2fad72` | **0.936** | 0.61 | 0.92 | 0.08 | 0.908 |
| student Qwen3-1.7B `c8ed43b5` | 0.935 | 0.54 | 0.93 | 0.09 | 0.904 |
| gemini-4-neon | 0.942 | 0.67 | 0.95 | 0.10 | – |
| teacher round 2 (mean) | 0.965 | 0.75 | 0.97 | 0.07 | 0.937 |
- 1.7B gives nothing over 0.8B → keep 0.8B (phone target).
- Error analysis (0.8B wrong where the teacher is right in both runs): distress 12, needs_human 10, answer 9, injury 6 (invented: leg for "water to the hip", bleeding for "smoke scratches my throat"), trapped 5. Concentrated in Arabic replies (only 66 Arabic train rows), hedged replies, calm child mentions.
- Planned top-up 1 (one change): +500 rows from a `hard_case` mutator (Arabic yes/no replies, hedged/contradicting, no-injury danger talk, calm child mention, pinned/bleeding distress, partial rescuer conditions).
- **Storage warning:** the repo is in iCloud-synced ~/Documents with 11 GB free; macOS evicts files ("dataless"), and reads can come back empty (seen twice: test.jsonl, a preds file). Scripts now assert files are non-empty where it matters.

## 2026-11-28: top-up 1 ($1.14) → training 2
- `5ae753ba`: +567 rows (2078 total). Arabic victim rows 66 → 155; ~300 more hard victim replies. QC 5% flagged (same kinds as before). Clean: 8 lang_hint repaired, 2 dropped → **2076 rows**, dataset `ff79e7cd-21da-4bd8-afa5-aa11d5d26025`.
- Training 2 (Qwen3.5-0.8B, same settings, $0.05): `4e2e38b3-2eb4-4364-b851-46f3391176e8`, running.

## Where the data lives (canonical, committed)
- `train.jsonl` = the **6 seed rows** only (root input; by design, not the training set).
- `test.jsonl` = frozen dev test set (177), hash in `FROZEN.sha256`.
- `data/train-v1-1511.jsonl` = cleaned full generation 1 → platform dataset `f09e549c-0f0a-4eae-bae6-124485b4c568` → students `3b2fad72` (0.8B), `c8ed43b5` (1.7B).
- `data/train-v2-2076.jsonl` = v1 + top-up 1, cleaned → dataset `ff79e7cd-21da-4bd8-afa5-aa11d5d26025` → student `4e2e38b3` (0.8B).
- `data/SHA256` hashes both. Raw platform downloads stay in `runs/` (git-ignored).
- `sealed/sealed_draft.jsonl` = sealed set draft (60), not yet labelled by the user.

## 2026-11-28: training 2 result (top-up 1, 2076 rows)
| model on frozen dev (177) | bench | exact | NH recall | invent | platform judge |
|---|---|---|---|---|---|
| student 1 Qwen3.5-0.8B (1511 rows) | 0.936 | 0.61 | 0.92 | 0.08 | 0.908 |
| **student 2 Qwen3.5-0.8B (2076 rows)** `4e2e38b3` | **0.942** | 0.63 | 0.93 | **0.06** | 0.918 |
| gemini-4-neon | 0.942 | 0.67 | 0.95 | 0.10 | – |
| teacher round 2 | 0.965 | 0.75 | 0.97 | 0.07 | 0.937 |
- Top-up helped modestly (+0.006 bench, +0.010 judge); victim 0.937 → 0.945. Student 2 now matches Gemini and invents values less often than Gemini.
- Infra: at 18:48 iCloud moved the project into iCloud Drive and broke all worktrees; the project now lives at ~/Developer/BBH 2026 (~/Documents/BBH 2026 is a link). No commits lost; git-ignored runs/ and .venv were rebuilt.

## 2026-11-28: local run (student 2 → Q8_0 on the laptop)
- `distil slm download` → merge.py → convert_hf_to_gguf (llama.cpp v1.1.0 / build 12774) → `llama-quantize Q8_0`, intermediates on the SD card (`interp-s2/`). Final file `models/cairn-interpreter-0.8b-s2-q8_0.gguf`, **812 MB** (git-ignored).
- llama-server (`--jinja`, thinking off), bench.py, temperature 0, frozen dev (177): **0.957**, exact 0.72, valid JSON 1.00, NH recall 0.97, rows with an invented value 0.05; victim 0.961 / rescuer 0.948. Median latency 1.1 s per utterance on the Mac (M-series, CPU/Metal default).
- Higher than bench on the platform's predictions (0.942). Not explained yet: same weights family, but the platform's decoding settings for its eval are unknown to us (we decode greedily at temperature 0, quantised Q8_0). Report both; the laptop number is what the phone/demo will see.

## 2026-11-28: prepared top-up 2 (NOT submitted; needs the user's OK)
Reviewer ran the phone's 20 S9 rescuer cases against the local Q8_0 student 2 and found two misses; I checked the 757 rescuer rows in `data/train-v2-2076.jsonl`:
- `#7A1C` watch-id form: **0 rows** (105 compact "7A1C", 129 spelled out, 11 "Uhr …"). Real coverage gap.
- One of n people unconscious, others unmentioned: 12 rows correct (`[no, unknown…]`), 1 wrong (`[no, no]`). Too rare.
- "Everyone fine, no hazard/injury": urgency 44 low / 8 med / 4 high → 12 rows break the low rule.
- Structural hazard only, nobody hurt: 29 med / 14 low / 7 high → the frozen prompt has no rule. **User decision: med** (nobody found at all stays low). Enforced via generation prompt + validator, not the frozen system prompt.
- Config `config-topup2.yaml`: `hard_case` mutator (#-id 3, id inside longer report / Uhr / lowercase 2, one-of-n unconscious 3, all fine → low 1, structural-only → med 1.5), rescuer-only, validator rules (12) urgency conventions, (13) no "no" for unmentioned people. Target 400 rows, dry run **$0.91** (balance $198.40).
- When we next train: also drop/relabel the 12 inconsistent "all fine" rows in v2 before building v3.

## 2026-11-28: top-up 2 (/bin/zsh.91) → training 3
- `fb1bccb9`: +400 rows (2476). New rows: #-watch-id 53 (all 53 ids correct), id inside sentence / Uhr / lowercase 68 (67 with id), one-of-n unconscious 80 (74 others unknown), structural-only nobody hurt 23 (all med), all fine 30 low / 4 not.
- v3 clean: 36 lang_hint repaired, 3 dropped (structure), 5 dropped (one unconscious + others "yes" not supported by transcript), urgency relabelled under the user's conventions (5 → low, 2 → med; rows mentioning a child, water, smoke, bleeding left alone) → **`data/train-v3-2468.jsonl`** → dataset `20586b84-9ff0-4632-b73d-2fb9b354a6c0`.
- Training 3 (Qwen3.5-0.8B, same settings, $0.06): `91adb4de-46cc-4e39-a1c8-7ce7d0050b91`, running.
- **Training 3 result** (`91adb4de`, v3 2468 rows): platform judge **0.939** (teacher round 2: 0.937); bench **0.953**, exact 0.68, NH recall 0.95, rows with an invented value **0.04** (lowest of all models). Up from student 2 (judge 0.918, bench 0.942).
- Second iteration that worked: aimed rows at the phone-test misses (#-watch ids, one-of-n unconscious) + consistent urgency labels.
- **Student 3 local** (Q8_0, `models/cairn-interpreter-0.8b-s3-q8_0.gguf`, 812 MB; merged + f16 deleted from SD): bench **0.963** on frozen dev (exact 0.76, NH recall 0.95, invent 0.05; victim 0.965 / rescuer 0.959). Teacher round 2: 0.965.
- Reviewer's S9 cases, local, temperature 0: "#7A1C" → `7A1C` ✓ (was null); "Zwei Personen im Keller, eine bewusstlos" → `["no","unknown"]` ✓ (was ["no","no"]); "4 people, all fine" → low ✓; "wall cracked, keep away" → people 0, structural, low ✓ (nobody found = low). Remaining nits: "man with head bleeding" → conscious ["yes"] although unstated (should be unknown); "eine bewusstlos" → needs_human true (rule only asks for urgency high).
