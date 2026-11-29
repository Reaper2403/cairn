<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/cairn_banner_dark.gif">
    <img src="docs/media/cairn_banner.gif" alt="CAIRN: Satellite SOS helps people who can see the sky. CAIRN is for people who can't. Distil Labs, Going Offline, Big Berlin Hack 2026." width="100%">
  </picture>
</p>

<h3 align="center">A small model at the street keeps victims and rescuers connected when the network is gone.</h3>

<p align="center">
  <a href="#the-two-distilled-models"><img alt="Distil Labs" src="https://img.shields.io/badge/Distil%20Labs%20%C2%B7%20Going%20Offline-1c2530?style=flat-square"></a>
  <a href="#results"><img alt="Coordinator 2B" src="https://img.shields.io/badge/Coordinator%202B-%E2%89%A5%20teacher%20on%205%20of%206%20metrics-1c2530?style=flat-square"></a>
  <a href="#results"><img alt="Interpreter 0.8B" src="https://img.shields.io/badge/Interpreter%200.8B-0.963%20vs%20teacher%200.965-1c2530?style=flat-square"></a>
  <a href="#run-it"><img alt="llama.cpp" src="https://img.shields.io/badge/llama.cpp-on%20laptop%20and%20phone-1c2530?style=flat-square"></a>
  <a href="#run-it"><img alt="Android" src="https://img.shields.io/badge/Android-1c2530?style=flat-square&logo=android&logoColor=f3f1ec"></a>
  <a href="#run-it"><img alt="ESP32-S3" src="https://img.shields.io/badge/ESP32--S3-1c2530?style=flat-square&logo=espressif&logoColor=f3f1ec"></a>
  <a href="#honesty-notes"><img alt="Simulated victims labelled" src="https://img.shields.io/badge/Simulated%20victims%20labelled-b4462f?style=flat-square"></a>
</p>

<p align="center">
  <a href="#four-layers-one-case"><strong>Four layers</strong></a> ·
  <a href="#the-two-distilled-models">The models</a> ·
  <a href="#results">Results</a> ·
  <a href="#partners-and-key-contributions"><strong>Partners</strong></a> ·
  <a href="#why-a-global-hq-and-why-gemini-runs-it">Global HQ · Gemini</a> ·
  <a href="#a-small-model-needs-a-safety-net">Safety</a> ·
  <a href="#under-the-hood">Architecture</a> ·
  <a href="#run-it">Run it</a> ·
  <a href="#honesty-notes">Honesty notes</a>
</p>

---

**CAIRN turns a wristband's SOS into a triaged, dispatched rescue, with no internet and no cell towers.** A victim's watch calls for help over Bluetooth. A rescuer's phone understands what people say, using a distilled model running on the phone. A laptop at the street runs a second distilled model that triages every victim, talks to them through their watch, and sends the nearest rescuer, all offline. When a link exists, a regional HQ sees the whole valley and advises; the street still decides.

Built in 30 hours at **Big Berlin Hack 2026** (Tech: Europe, Berlin) for the **Distil Labs "Going Offline"** track.

## Four layers, one case

<p align="center">
  <img src="docs/media/cairn_hero.gif" alt="Map of the Ahr valley: watches, rescuer phones and local posts work offline inside the flood zone; only HQ, outside the zone, goes online" width="820">
  <br><sub>River data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL) · town positions illustrative</sub>
</p>

| Layer | Runs on | What it does | Needs a network? |
| --- | --- | --- | --- |
| **Victim watch** | ESP32-S3 AMOLED wrist board | Calls for help; answers yes/no with a twist of the wrist; plays calm, pre-recorded voice phrases | No |
| **Rescuer phone** | Any Android phone | Finds watches by Bluetooth; the **Interpreter** (0.8B, on the phone) turns speech into structured facts | No |
| **Local post** | A laptop at the street | The **Coordinator** (2B, on the laptop) triages, asks questions, and dispatches the nearest rescuer, with a checker on every action | No |
| **Global HQ** | Any machine with a link | Gemini fuses every post into one valley picture and *advises*; posts accept or decline | Only when a link exists |

### One case, end to end
We ran this with the real watch and phone:

1. A victim holds **HOLD FOR HELP**. Nothing is online, and no one has heard them yet.
2. A rescuer walks into Bluetooth range. Their phone picks the watch up at **FAR**, then **NEAR**.
3. From that first contact, the laptop's Coordinator works the case through the phone. It plays *"We heard you"* and asks *"If you can hear me, move your wrist."*
4. The victim twists their wrist, which means **yes**.
5. The Coordinator triages the case as **life-threatening** and **dispatches the nearest real team itself**, after the checker has verified every word of the brief.
6. The rescuer sees **one** task card and taps **Accept**. They can then ask questions, send a voice note (it plays on the watch) or **take over** (the AI goes quiet until they give it back).
7. When a link exists, HQ shows the same case and its journey: found, triaged, dispatched, on the way.

## The two distilled models

Both models were trained on the **Distil Labs platform** from task descriptions and seed examples we wrote, then run **locally with llama.cpp**. There are no cloud calls in the field.

### The Coordinator decides what happens next
*In: one event, one victim's case, and team status. Out: tool calls.*

- **Student:** Qwen3.5-2B, deployed on the laptop. Qwen3.5-4B is also trained.
- **Teacher:** `zai.glm-5.3-low-thinking`.
- **Tools:** eight, from one shared schema in [`laptop/cc/tools.json`](laptop/cc/tools.json): `update_case`, `play_phrase`, `ask_victim`, `set_checkin`, `request_human`, `brief_team`, `resume_autopilot`, `merge_reports`.
- **Training data covers the hard cases on purpose:**
  - no answer, once and twice
  - panic
  - a worsening heart rate
  - a possible child
  - a duplicate report
  - "rescuer busy, don't interrupt"
  - the victim reached
- **It can't improvise to victims.** It only picks from a frozen list of phrase and question IDs.

### The Interpreter understands what people say
*In: one noisy speech transcript. Out: one strict JSON object.*

- **Student:** Qwen3.5-0.8B, quantised to Q8_0, **812 MB, on an Android phone**.
- **Two tasks in one model:**
  - **A victim's reply:** yes, no or unclear; trapped; injuries; others present; distress; needs a human.
  - **A rescuer's field report:** people, location, conscious, injuries, hazards, needs, urgency, watch ID.
- **Trained on speech-recognition-style noise:** misheard words, fillers ("äh", "uh"), German/English code-switching, fragments, near-empty input.
- **Its first rule is never to invent a value.** If it's unsure, the answer is `unknown`, and a human gets the case.

## Results

Every model was run on the same frozen rows, and none of them were in the training data:
- **Coordinator:** a test set we didn't use for any tuning.
- **Interpreter:** this set was also used to tune the prompt and correct labels, so it's a **dev set**, not an untouched test set. It was never in the training data; the video calls it "held-out" in that sense only.

### The Coordinator matches its teacher, and the 4B exceeds it
*Frozen test set, n = 136*

| Model | Platform judge | Exact calls | Right tools | Priority | Hands to a human (recall) | Hard-rule errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Base Qwen3.5-2B (untrained) | 0.015 | 0.06 | 0.10 | 0.51 | 0.10 | 10% |
| Base Qwen3.5-4B (untrained) | 0.074 | 0.08 | 0.08 | 0.77 | 0.09 | 16% |
| Teacher | 0.52 | 0.47 | 0.60 | 0.93 | 0.78 | 2.2% |
| gemini-4-neon (cloud) | — | 0.75 | 0.77 | 0.85 | 0.80 | **0%** |
| **Distil 2B** (deployed) | 0.69 | 0.69 | 0.73 | 0.90 | 0.91 | 0.7% |
| **Distil 4B** | **0.81** | **0.80** | **0.83** | **0.96** | **0.95** | 0.7% |

*Bold = best in the column. "—": the platform judge only scores Distil models.*

- **The 4B** matches or exceeds its teacher on every metric of our task.
- **The 2B** matches or exceeds it on every metric except priority (0.90 vs 0.93).
- **Against a cloud model (gemini-4-neon, same prompt and rows):**
  - **Gemini is ahead of the 2B** on exact calls (0.75 vs 0.69) and tool choice (0.77 vs 0.73), and it made **no hard-rule errors** (0% vs 0.7%). That is a real strength.
  - **The 2B is ahead** on priority (0.90 vs 0.85) and on handing cases to a human (0.91 vs 0.80). It also runs offline, at about 6–13 s per decision on the laptop, against a 16 s median (p90 35 s) for Gemini over the network.
  - **The 4B leads Gemini on every metric except hard-rule errors** (0.7% vs 0%).
- **We deploy the 2B for speed:** about **6–13 s per decision** on an Apple M4 laptop, fully offline. The 4B, about twice the size, is estimated at about 2× slower; we didn't measure it locally.
- **The deployed file, checked locally:** the 2B's Q4_K_M file, run on the laptop on the first 36 test rows, gave exact 0.78 and handed to a human in 0.96 of the cases that need one. Its hard-rule error rate there was **2.8% (1 of 36 rows)**, against **0.7%** on the platform's full 136 rows.
- **The number that matters most for safety** is recall on handing cases to a human. It rose from 0.10 (untrained) to **0.91** and **0.95**, above the teacher's 0.78.

### The Interpreter matches its teacher, on a phone
*Frozen dev set, n = 177*

| Model | Our score | Exact match | Hands to a human (recall) | Rows with an invented value |
| --- | ---: | ---: | ---: | ---: |
| Base Qwen3.5-0.8B (untrained) | 0.565 | 0.00 | 0.56 | 80% |
| gemini-4-neon (cloud) | 0.942 | 0.67 | 0.95 | 10% |
| Teacher (mean of 2 runs) | 0.965 | 0.75 | 0.97 | 7% |
| **Distil 0.8B** (local, Q8_0) | **0.963** | **0.76** | 0.95 | **5%** |

- **It matches its teacher on our task:** 0.963 vs 0.965, and 0.939 vs 0.937 by Distil's own judge.
- **On this task it's level with a frontier cloud model,** and it invents values half as often (5% vs 10%).
- **On the phone itself:** **39 of 40** device tests pass, at about **5 s per answer**, with no network.

Full run logs: [`distil/coordinator/RUNLOG.md`](distil/coordinator/RUNLOG.md) · [`distil/interpreter/RUNLOG.md`](distil/interpreter/RUNLOG.md) · method: [`docs/MODELS.md`](docs/MODELS.md)

## Partners and key contributions

<p align="center">
  <img src="diagrams/partner_map.png" alt="Which technology runs where: build time (Distil Labs, Gradium, Aikido), the offline field zone (watch, phone with the Interpreter, local post with the Coordinator and chDB), and Global HQ when a link exists (Gemini Neon, Tavily, ClickHouse Cloud)" width="100%">
</p>

| Partner | Where it runs | Key contribution | Without it |
| --- | --- | --- | --- |
| **Distil Labs** | Build time, then offline on the laptop and phone | Trained both models we ship: the **Coordinator 2B**, which triages and dispatches at the post, and the **Interpreter 0.8B**, which understands speech on the phone. A 4B Coordinator too, for comparison | No AI at all once the network is down |
| **Google DeepMind · Gemini** | Global HQ, when a link exists | **Gemini Neon** fuses every post into one valley picture: findings, danger zones, re-prioritisation, moving teams. It calls its own tools and shows each call. Also our cloud baseline in [Results](#results). See [Why a Global HQ](#why-a-global-hq-and-why-gemini-runs-it) | Every post fights alone; scarce teams can't be balanced across the valley |
| **ClickHouse** | chDB at each post (offline) → ClickHouse Cloud | Every beacon, answer and decision is logged at the post with no network, and syncs up when a link returns. HQ's queries for Gemini run on it | No audit trail at the post, and no shared valley state for HQ |
| **Tavily** | Global HQ | A search tool Gemini calls itself, allowlisted to official sources (DWD, BBK, the district authority), so its danger zones cite real bulletins | HQ reasons without the official warnings |
| **Gradium** | Build time, then played offline on the watch | Batch text-to-speech, not a realtime agent: 17 calm voice phrases in English and German ("We heard you", "Are you trapped?"). Generated once, shipped in the app and synced to every watch | Victims get beeps instead of a human voice. Voices and texts: [`android/PHRASES_VOICE.md`](android/PHRASES_VOICE.md) |

Also used: llama.cpp, Google Maps, Arduino-ESP32, NimBLE-Arduino, Arduino_GFX, Jetpack Compose. More diagrams: [command-centre scope](diagrams/command_scope.png) (Saturday planning diagram; Vonage and some items there were not built) · [phone flows](diagrams/phone_ui/flows.png) · [watch flows](diagrams/watch_ui/flows.png)

## Why a Global HQ, and why Gemini runs it

**Every post is blind beyond its own streets.** A post knows its victims and its teams, and nothing else. It can't see that the next village has no free team, that another post went silent, or that the river gauge upstream is rising. In 2021 the Ahr valley had exactly this problem: local crews worked hard, but nobody had the whole picture in time. **That whole-valley picture is the one job a small offline model can't do,** so it is the one job we give to a frontier model.

<p align="center">
  <img src="docs/media/hq_live.png" alt="CAIRN Global HQ dashboard: the Gemini Neon assessment, findings f1 to f3, three proposals with Approve and Dismiss, and a map of five posts" width="100%">
</p>
<p align="center"><sub>HQ running live during our exercise, 05:41. Sinzig is the real post with a real watch and phone; the other four posts are simulated and labelled as such on screen.</sub></p>

In one pass, **Gemini Neon** read the live state of five posts and six sources (in this exercise: one simulated bulletin, four undated, one 2021 archive) and saw what no single post could:

- **The real problem:** *49 life-threatening cases across the valley, 2 free teams, both at Bad Neuenahr-Ahrweiler, 0 free anywhere else.*
- **A blind spot:** Dernau had been out of contact for 45 minutes. Neon flagged it as stale instead of trusting its old numbers.
- **What to do about it:** a water danger zone over Mayschoß, where it overlaps the flood extent; raising 2 cases there that hadn't moved in 30 minutes, one with a head injury; and moving a rescue team to Mayschoß. Each proposal states its cost, for example *Bad Neuenahr keeps 0 free teams for 20 cases*.

**Why Gemini fits this job:**
- **It decides what it needs to know.** Gemini calls our query tools on ClickHouse Cloud itself: posts overview, cases in an area, trends, team status, data age. It also calls Tavily for official bulletins from DWD, BBK and the district authority. We don't hand it one big prompt.
- **It reasons across numbers, documents and maps at once** and gives typed answers only: `finding`, `risk_zone`, `reprioritise`, `preposition`, `blind_spot`. Each answer cites the tool result or source it came from (`f1`, `f3`, `[1]` on screen).
- **You can see how it got there.** "How Neon reached this" lists the recorded tool calls, the sources and the checker's verdicts. Nothing is narrated after the fact.

**It's safe to put a frontier model here because it only advises.** HQ's checker rejects any proposal that cites no data, that lowers a priority, that ignores a stale post, or that has an invalid polygon. A human approves every proposal at HQ, **and the post's operator confirms it again locally.** Only anonymised facts reach HQ. If HQ goes down, nothing breaks on the street. Without HQ, every post fights alone. With HQ, the valley's scarce teams go where the most lives are at risk.

### Where Gemini runs (file by file)
- **Situation fusion at HQ:** [`laptop/hq/neon.py`](laptop/hq/neon.py) runs a manual tool loop (no automatic function calling), so every call is recorded and shown in "How Neon reached this". [`laptop/hq/validator.py`](laptop/hq/validator.py) checks every proposal.
- **Live second opinion at the post** while the uplink is on, flag only, never executed: [`laptop/cc/globalsvc.py`](laptop/cc/globalsvc.py).
- **Audit of edge decisions:** [`laptop/hq/audit.py`](laptop/hq/audit.py).
- **Cloud baseline in our scores:** [`distil/coordinator/preds/gemini.jsonl`](distil/coordinator/preds/gemini.jsonl), the same 136 rows as our models.
- No keys in the repository: `.env` is git-ignored and the history was checked.

### ClickHouse: offline at the post, one valley in the cloud
1. **At each post, offline:** an embedded **chDB** event log of every beacon, answer and decision ([`laptop/cc/store.py`](laptop/cc/store.py)).
2. **When a link returns:** the operator flips the uplink and the post syncs to **ClickHouse Cloud**, into one table keyed by post:
   ```sql
   CREATE TABLE events (site String, event_id String, ts DateTime64(3), node String, case_id String, kind String,
     payload String, source String, model_version String, version UInt64)
   ENGINE = ReplacingMergeTree(version) ORDER BY (site, event_id)
   ```
   Re-sending the same event is harmless: `ReplacingMergeTree` keeps the latest version, and HQ reads with `FINAL`.
3. **At HQ:** Gemini never writes SQL. It calls typed query tools (`posts_overview`, `cases_in_area`, `trend`, `team_status`, `data_age`) that HQ runs against ClickHouse ([`laptop/hq/tools_ch.py`](laptop/hq/tools_ch.py)). `data_age` is how Neon spotted that Dernau had gone quiet.

## A small model needs a safety net

### Autonomy earns less interruption, never more authority
- **A0 · done automatically:** reassure the victim, ask yes/no questions.
- **A1 · you were told:** for example, auto-dispatching a free real team to a life-threatening case, with **Cancel** available for 60 seconds.
- **A2 · needs your OK:** everything else.

### Every action passes a checker first
The checker rejects:
- promising an arrival time;
- stating facts nobody reported;
- sending a busy team;
- sending a real team to a simulated victim;
- repeating a question within 60 s, or asking more than 3 questions in 5 minutes;
- any message to a victim while a human owns the case.

If the model is slow or down, **rules with the same output shape** take over, and the dashboard says so plainly: *"AI model unavailable – standard rules (safe)"*.

### Every decision can be inspected
The dashboard shows what the AI saw, what it did, what the checker verified, and who decided: the local model, a safety rule, the operator, or the rescuer.

### Only facts leave the post
HQ receives structured facts. **No names, voice or transcripts leave the street.**

## Under the hood

How data moves, end to end:

```mermaid
flowchart LR
  subgraph ZONE["Flood zone: no power, no mobile network, no internet"]
    W["Victim watch<br/>ESP32-S3<br/>BLE beacon · wrist yes/no · phrases"]
    P["Rescuer phone · Android<br/>Interpreter 0.8B on device<br/>hotspot · HTTP :8000"]
    C["Local post · laptop<br/>Coordinator 2B via llama.cpp<br/>checker · rules · chDB · dashboard :8001"]
    W -- "Bluetooth LE<br/>Wi-Fi for voice" --> P
    P -- "cairn.street.v1<br/>WebSocket" --> C
  end
  H["Global HQ :8010<br/>Gemini Neon fusion<br/>ClickHouse Cloud · Tavily · Google Maps"]
  C -- "when a link exists:<br/>structured facts up" --> H
  H -- "requests down:<br/>the post accepts or declines" --> C
```


## Run it

> [!NOTE]
> Keys live only in `.env`, which is git-ignored. Copy `.env.example` to `.env` and add your own keys.

### 0. Get the models
The GGUF files are git-ignored. Rebuild them from the trained students (IDs from [`docs/MODELS.md`](docs/MODELS.md) and the run logs). You need a Distil account; downloads cost no credits.
```bash
# Coordinator 2B (student ce4003a0) and Interpreter 0.8B (student 91adb4de)
distil slm download -d work/coord  ce4003a0-8042-4a1e-902f-153533846a80
distil slm download -d work/interp 91adb4de-46cc-4e39-a1c8-7ce7d0050b91
# extract each tarball, then merge the LoRA adapter into the base model
python3 distil/coordinator/merge_local.py work/coord/<adapter_dir>  work/coord/merged
python3 distil/coordinator/merge_local.py work/interp/<adapter_dir> work/interp/merged
# convert with a llama.cpp checkout matching build 12774, then quantise
python3 llama.cpp/convert_hf_to_gguf.py work/coord/merged  --outtype f16 --outfile work/coord-f16.gguf
python3 llama.cpp/convert_hf_to_gguf.py work/interp/merged --outtype f16 --outfile work/interp-f16.gguf
llama-quantize work/coord-f16.gguf  models/cairn-coordinator-2b-distil-Q4_K_M.gguf Q4_K_M
llama-quantize work/interp-f16.gguf models/cairn-interpreter-0.8b-s3-q8_0.gguf Q8_0   # Q8_0 under 1B
```

### 1. Serve the Coordinator
```bash
# llama.cpp (brew install llama.cpp); GGUF built from the Distil download, see docs/MODELS.md
llama-server -m models/cairn-coordinator-2b-distil-Q4_K_M.gguf --alias coordinator --port 8080 \
  --jinja -np 2 -c 8192 --chat-template-kwargs '{"enable_thinking": false}'
```

### 2. Start the local post
```bash
cd laptop
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
CAIRN_AUTO_DISPATCH=1 .venv/bin/uvicorn cc.app:app --app-dir . --host 0.0.0.0 --port 8001
```
Dashboard: `http://localhost:8001`. Between demo takes, use **Setup → Reset demo…** or run `laptop/tools/demo_reset.sh`.

<details>
<summary><strong>3. Start Global HQ (only when online)</strong></summary>

```bash
cd laptop
python3 -m venv hq/.venv && hq/.venv/bin/pip install -r hq/requirements.txt
hq/.venv/bin/uvicorn hq.app:app --port 8010           # dashboard: http://localhost:8010/hq/
hq/.venv/bin/python -m hq.synth.replay --reset         # simulated posts, clearly labelled
```
</details>

<details>
<summary><strong>4. Install the rescuer phone (Android)</strong></summary>

```bash
cd android && ./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb push ../models/cairn-interpreter-0.8b-s3-q8_0.gguf /sdcard/Android/data/org.cairn.street/files/models/interp-s3.gguf
```
In the app, open **Settings → Command centre host** and enter the laptop's IP with port `:8001`. If the Wi-Fi isolates devices, put the laptop on the phone's hotspot.
</details>

<details>
<summary><strong>5. Flash the victim watch (Waveshare ESP32-S3-Touch-AMOLED-1.8)</strong></summary>

```bash
cd firmware
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB \
  --library ~/Developer/Arduino/libraries/GFX_Library_for_Arduino lifeline_watch_ui
arduino-cli upload -p /dev/cu.usbmodem101 --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB lifeline_watch_ui
```
The board uses the **CO5300** display driver. Other quirks are in [`docs/HARDWARE.md`](docs/HARDWARE.md).
</details>

<details>
<summary><strong>6. Reproduce the scores</strong></summary>

```bash
python3 distil/coordinator/score_coord.py --help   # exact calls, tools, priority, request_human recall, rule errors
python3 distil/interpreter/bench.py --help         # field-level score on the frozen dev set
```
</details>

### Repository
```
firmware/    ESP32 watch (lifeline_watch_ui is the main sketch)
android/     rescuer phone: native Android, on-device Interpreter via llama.cpp (JNI)
laptop/cc/   local post: Coordinator runner, checker, rules, dashboard, chDB, HQ relay
laptop/hq/   Global HQ: Gemini Neon, ClickHouse Cloud, Tavily, relay
diagrams/    HQ dashboard (global_view/) and UI flow diagrams
distil/      both models: task descriptions, data, configs, scorers, run logs
docs/        specs per layer (WATCH, PHONE, COMMAND, GLOBAL), MODELS, HARDWARE, PARTNERS
```

## Honesty notes

> [!IMPORTANT]
> **One watch is real.** The other street victims and four of the five posts are simulated, and labelled as simulated on every screen.

- **Aikido** appears in our partner diagram and video. Its scan of this repository was set up only once the repo went public at submission time; we haven't published a scan result here.
- **"Matches its teacher on our task"** refers to the frozen test sets above. We don't claim these models beat frontier models in general.
- **Speeds** were measured on our hardware: an Apple M4 laptop and a mid-range Android phone. The 4B's speed is an estimate.
- **Missing-persons matching** at HQ is a concept card and doesn't run.
- **Credits** for photos, press pages, music and map data are in [`docs/CREDITS.md`](docs/CREDITS.md).

<p align="center"><sub>In memory of the people of the Ahr valley, July 2021.</sub></p>
