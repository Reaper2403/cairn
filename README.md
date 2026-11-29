<div align="center">

<img src="docs/media/cairn_hero.gif" alt="CAIRN across the Ahr valley: watches, rescuer phones and local posts work offline inside the flood zone; only HQ outside the zone goes online" width="820">
<br><sub>River data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL) · town positions illustrative · simulated layers labelled</sub>

# CAIRN
### Coordinating Aid In Radio-silent Networks

**Satellite SOS helps people who can see the sky. CAIRN is for people who can't.**

![Track](https://img.shields.io/badge/track-Distil%20Labs%20%C2%B7%20Going%20Offline-6f42c1)
![Coordinator](https://img.shields.io/badge/Coordinator%202B-%E2%89%A5%20teacher%20on%205%2F6%20metrics-2ea44f)
![Interpreter](https://img.shields.io/badge/Interpreter%200.8B-0.963%20vs%20teacher%200.965-2ea44f)
![Runs](https://img.shields.io/badge/runs-offline%20on%20a%20laptop%20%26%20a%20phone-blue)
![Built at](https://img.shields.io/badge/built%20at-Big%20Berlin%20Hack%202026-black)

[The problem](#-the-problem) ·
[What CAIRN does](#-what-cairn-does) ·
[The two distilled models](#-the-two-distilled-models-distil-labs) ·
[Results](#-results) ·
[What we learned](#-what-worked-and-what-didnt) ·
[Safety](#-safety-a-small-model-with-a-safety-net) ·
[Architecture](#-architecture) ·
[Run it](#-run-it) ·
[Partners](#-partner-technologies) ·
[Repo map](#-repo-map) ·
[Honesty notes](#-honesty-notes)

</div>

---

## 🌊 The problem

On **14–15 July 2021** the Ahr valley in Germany flooded overnight. Power went out, **mobile networks failed**, and emergency calls often never got through. The dispatch centre was so overloaded it had to prioritise calls by hand. In **Sinzig**, twelve residents of a care home for people with disabilities drowned on the ground floor while help was hours away.

That night, finding people wasn't the hardest part. **Coordinating many victims with too few rescuers, with no network at all, was.**

## 🧭 What CAIRN does

CAIRN is an offline rescue system with **four layers**. Each has one hero:

| Layer | Hardware | Hero | Works without internet? |
|---|---|---|---|
| ⌚ **Victim watch** | ESP32-S3 AMOLED wrist board | Calls for help and answers yes/no with a **twist of the wrist**, over Bluetooth | ✅ always |
| 📱 **Rescuer phone** | Any Android phone | The **Interpreter**, a distilled 0.8B model **on the phone**, turns speech into structured facts | ✅ always |
| 💻 **Local post** (the command centre) | A laptop at the street | The **Coordinator**, a distilled 2B model **on the laptop**, triages every victim, asks questions, and **dispatches the nearest rescuer itself** | ✅ always |
| 🛰️ **Global HQ** | Any machine with a link | **Gemini** fuses every post into one valley picture and *advises* | only when a link exists |

> **Offline-first: the ground decides, HQ advises.** HQ can ask a post to do something; the post can accept it or decline it with a reason.

### One real case, end to end (we ran this with the real hardware)
1. ⌚ A victim holds **HOLD FOR HELP**. Nobody hears it yet, and nothing is online.
2. 📱 A rescuer walks into Bluetooth range. Their phone picks the watch up at **FAR**, then **NEAR**.
3. 💻 From that first contact, the laptop's **Coordinator** works the case through the phone: it plays *"We heard you"* on the watch and asks *"If you can hear me, move your wrist."*
4. ⌚ The victim twists their wrist, which means **yes**.
5. 💻 The Coordinator triages the case as **life-threatening** and **auto-dispatches the nearest real team**. A safety checker verifies every word of the brief first.
6. 📱 The rescuer gets **one** task card, taps **Accept**, and can then ask questions, send a voice note (it plays on the watch) or **take over** (the AI goes quiet).
7. 🛰️ When a link exists, HQ shows the same case with its whole journey (found → triaged → dispatched → on the way) next to the rest of the valley.

---

## 🧠 The two distilled models (Distil Labs)

Both models were **fine-tuned on the Distil Labs platform**, from task descriptions and seed examples we wrote, then run **locally with llama.cpp**. No cloud calls happen in the field.

### 1 · The Coordinator: the brain of the local post
*One event plus one victim's case plus team status in; tool calls out.*

- **Student:** Qwen3.5-2B, live on the laptop. Qwen3.5-4B is also trained.
- **Teacher:** `zai.glm-5.3-low-thinking`.
- **Task:** chat-completion with **tool calling**. Eight tools, one shared schema in [`laptop/cc/tools.json`](laptop/cc/tools.json): `update_case`, `play_phrase`, `ask_victim`, `set_checkin`, `request_human`, `brief_team`, `resume_autopilot`, `merge_reports`.
- **Hard cases** the training data covers on purpose:
  - no answer, once and twice
  - panic
  - a worsening heart rate
  - a possible child
  - a duplicate report
  - "rescuer busy, don't interrupt"
  - victim reached, so close the case
- **Never invents text for victims.** It can only pick from a frozen list of phrase and question IDs.

### 2 · The Interpreter: the ears of the rescuer phone
*One noisy speech transcript in; one strict JSON object out.*

- **Student:** Qwen3.5-0.8B, Q8_0, **812 MB, running on an Android phone**.
- **Two tasks in one model:**
  - **A victim's reply:** yes, no or unclear; trapped; injuries; others present; distress; needs a human.
  - **A rescuer's field report:** people, location, conscious, injuries, hazards, needs, urgency, watch ID.
- **Trained on speech-recognition-style noise:**
  - misheard words
  - fillers ("äh", "uh")
  - German/English code-switching
  - fragments
  - near-empty input
- **Rule that matters most:** never invent a value the transcript doesn't say. When unsure, use `unknown` and hand it to a human.

---

## 📊 Results

> All scores are on **frozen, held-out test sets we never trained on**, and every model column is run on the same rows.

### Coordinator: frozen test set, n = 136

| Model | Platform judge | Exact calls | Right tools | Priority | Hands to a human (recall) | Hard-rule errors |
|---|---:|---:|---:|---:|---:|---:|
| Base Qwen3.5-2B (untrained) | 0.015 | 0.06 | 0.10 | 0.51 | 0.10 | 10% |
| Base Qwen3.5-4B (untrained) | 0.074 | 0.08 | 0.08 | 0.77 | 0.09 | 16% |
| Teacher (`zai.glm-5.3-low-thinking`) | 0.52 | 0.47 | 0.60 | 0.93 | 0.78 | 2.2% |
| **Distil 2B** · *deployed on the laptop* | **0.69** | **0.69** | **0.73** | 0.90 | **0.91** | **0.7%** |
| **Distil 4B** | **0.81** | **0.80** | **0.83** | **0.96** | **0.95** | **0.7%** |

- **The 4B matches or exceeds its teacher on every metric of our task.**
- **The 2B matches or exceeds its teacher on every metric except priority** (0.90 vs 0.93).
- **We deploy the 2B for speed:** about **6–13 s per decision** on an Apple M4 laptop, fully offline.
- The 4B is about twice the size; we estimate it at about 2× slower, but didn't measure it locally.
- **Biggest win, the safety-critical one:** recall on handing cases to a human went from 0.10 (untrained) to **0.91** (2B) and **0.95** (4B), above the teacher's 0.78.

### Interpreter: frozen dev set, n = 177

| Model | Our score | Exact match | Hands to a human (recall) | Rows with an invented value |
|---|---:|---:|---:|---:|
| Base Qwen3.5-0.8B (untrained) | 0.565 | 0.00 | 0.56 | **80%** |
| gemini-4-neon (cloud) | 0.942 | 0.67 | 0.95 | 10% |
| Teacher (mean of 2 runs) | 0.965 | 0.75 | 0.97 | 7% |
| **Distil 0.8B, local Q8_0** | **0.963** | **0.76** | 0.95 | **5%** |

- **It matches its teacher on our task** (0.963 vs 0.965; Distil's own judge: 0.939 vs 0.937).
- **On this task it's on par with a frontier cloud model** (gemini-4-neon 0.942), and **invents values half as often** (5% vs 10%).
- **On the phone itself:** **39 / 40** of our device tests pass, at about **5 s per answer**, with no network.

Full logs: [`distil/coordinator/RUNLOG.md`](distil/coordinator/RUNLOG.md) · [`distil/interpreter/RUNLOG.md`](distil/interpreter/RUNLOG.md) · method in [`docs/MODELS.md`](docs/MODELS.md).

---

## 🔬 What worked, and what didn't

| | What happened | What we did |
|---|---|---|
| ✅ **Fixing the teacher first** | Writing four domain conventions into the Interpreter's task description (e.g. *"smoke isn't a breathing injury"*, *"not breathing → a human"*) raised the teacher from **0.949 → 0.965**, and its recall on handing cases to a human from **0.91 → 0.97**. | A better teacher gave better students. Fix the labels before adding more data. |
| ✅ **Targeted top-ups** | The Interpreter missed watch IDs written `#7A1C`, and "one of two people unconscious". | We generated a few hundred **hard-case** examples for exactly those patterns, and student 3 fixed both. |
| ✅ **Ownership is absolute** | In a live test the AI kept asking *"are you OK?"* after the rescuer had taken over. | Take-over now drops every queued AI message, and the checker blocks any AI message to the victim while a human owns the case. |
| ❌ **Sampling settings** | The same Interpreter scored **0.957 on the laptop but 27 / 40 on the phone.** | The phone was sampling at temperature 1.0; the benchmark used 0. Greedy decoding on the phone gave **39 / 40**. Most of the gap was decoding settings, not the model. |
| ❌ **The model wrote facts it hadn't heard** | The 2B wrote *"trapped, alone"* in a team brief before the victim had been asked. | Two fixes: (1) a reopened case starts with no leftover facts; (2) a new checker rule, `unsupported_fact`, rejects any brief that states something not in the case or the answers. The safety rule's brief, built from facts only, goes out instead. |
| ❌ **GPU queue on the night** | The Distil training cluster was short of GPUs, and our first 4B run ran out of memory (our batch size). | We resubmitted with memory-optimised training (Distil's documented fix), and kept the queue. All published numbers are **Distil platform-trained**. |

---

## 🛡️ Safety: a small model with a safety net

A 2B model shouldn't be trusted blindly with a rescue. CAIRN wraps it in layers:

- **Autonomy levels:**
  - **A0 · done automatically:** reassure, ask yes/no questions.
  - **A1 · you were told:** e.g. auto-dispatching a free, real team to a life-threatening case, with a **Cancel** button for 60 s.
  - **A2 · needs your OK:** anything else.
- **A checker runs before every action. It rejects:**
  - promising an arrival time;
  - stating unsupported facts;
  - sending a busy team;
  - sending a *real* team to a *simulated* victim;
  - repeating the same question within 60 s, or asking more than 3 questions in 5 minutes;
  - any message to a victim while a human owns the case.
- **A rules fallback with the same output shape** keeps working if the model is slow or down. The dashboard says so honestly: *"AI model unavailable – standard rules (safe)"*.
- **Every decision is shown:** what the AI saw, what it did, what the checker verified, and who decided (local model, safety rule, operator or rescuer).
- **Privacy:** HQ receives structured facts only. **No names, voice or transcripts leave the post.**

---

## 🏗️ Architecture

```mermaid
flowchart LR
  subgraph ZONE["🌊 Flood zone: no power, no mobile network, no internet"]
    W["⌚ Victim watch<br/>ESP32-S3<br/>BLE beacon · wrist yes/no · phrases"]
    P["📱 Rescuer phone · Android<br/><b>Interpreter 0.8B</b> on-device<br/>hotspot · HTTP :8000"]
    C["💻 Local post · laptop<br/><b>Coordinator 2B</b> via llama.cpp<br/>checker · rules · chDB · dashboard :8001"]
    W -- "Bluetooth LE<br/>Wi-Fi for voice" --> P
    P -- "cairn.street.v1<br/>WebSocket" --> C
  end
  H["🛰️ Global HQ :8010<br/><b>Gemini Neon</b> fusion<br/>ClickHouse Cloud · Tavily · Google Maps"]
  C -- "when a link exists:<br/>structured facts up" --> H
  H -- "requests down:<br/>the post accepts or declines" --> C
```

More diagrams: [partner map](diagrams/partner_map.png) · [command-centre scope](diagrams/command_scope.png) · [phone flows](diagrams/phone_ui/flows.png) · [watch flows](diagrams/watch_ui/flows.png)

---

## 🚀 Run it

> Keys live **only** in `.env` (git-ignored). Copy `.env.example` → `.env` and fill in your own.

<details>
<summary><b>1 · The Coordinator model (laptop)</b></summary>

```bash
# needs llama.cpp (brew install llama.cpp); GGUF built from the Distil download (see docs/MODELS.md)
llama-server -m models/cairn-coordinator-2b-distil-Q4_K_M.gguf --alias coordinator --port 8080 \
  --jinja -np 2 -c 8192 --chat-template-kwargs '{"enable_thinking": false}'
```
</details>

<details>
<summary><b>2 · The local post (command centre)</b></summary>

```bash
cd laptop
python3 -m venv .venv && .venv/bin/pip install fastapi "uvicorn[standard]" pydantic websockets httpx chdb clickhouse-connect qrcode google-genai tavily-python
CAIRN_AUTO_DISPATCH=1 .venv/bin/uvicorn cc.app:app --app-dir . --host 0.0.0.0 --port 8001
# dashboard: http://localhost:8001 · reset between demo takes: Setup → "Reset demo…" (or laptop/tools/demo_reset.sh)
```
</details>

<details>
<summary><b>3 · Global HQ (only when online)</b></summary>

```bash
cd laptop
python3 -m venv hq/.venv && hq/.venv/bin/pip install fastapi "uvicorn[standard]" httpx clickhouse-connect google-genai tavily-python
hq/.venv/bin/uvicorn hq.app:app --port 8010              # dashboard: http://localhost:8010/hq/
hq/.venv/bin/python -m hq.synth.replay --reset            # simulated posts (clearly labelled)
```
</details>

<details>
<summary><b>4 · The rescuer phone (Android)</b></summary>

```bash
cd android && ./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb push models/cairn-interpreter-0.8b-s3-q8_0.gguf /sdcard/Android/data/org.cairn.street/files/models/interp-s3.gguf   # the on-device Interpreter
```
In the app: **Settings (⚙) → Command centre host** = the laptop's IP and `:8001`. If the venue Wi-Fi isolates devices, put the laptop on the phone's hotspot.
</details>

<details>
<summary><b>5 · The victim watch (Waveshare ESP32-S3-Touch-AMOLED-1.8)</b></summary>

```bash
cd firmware
arduino-cli compile --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB \
  --library ~/Developer/Arduino/libraries/GFX_Library_for_Arduino lifeline_watch_ui
arduino-cli upload -p /dev/cu.usbmodem101 --fqbn esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M,PartitionScheme=app3M_fat9M_16MB lifeline_watch_ui
```
Board quirks (it uses the **CO5300** display driver): [`docs/HARDWARE.md`](docs/HARDWARE.md).
</details>

<details>
<summary><b>6 · Reproduce the scores</b></summary>

```bash
python3 distil/coordinator/score_coord.py --help   # Coordinator: exact calls, tools, priority, request_human recall, rule errors
python3 distil/interpreter/bench.py --help         # Interpreter: field-level score on the frozen dev set
```
</details>

---

## 🤝 Partner technologies

| Partner | What it does in CAIRN |
|---|---|
| **Distil Labs** | Both models: the **Coordinator** (2B and 4B) and the **Interpreter** (0.8B), trained on the platform and run locally |
| **Google DeepMind · Gemini** | **Gemini Neon** situation fusion at HQ: findings, then proposals, with the real tool calls shown (*"How Neon reached this"*). Also the cloud baseline in our scores |
| **ClickHouse** | **chDB** event log at each post, offline; syncs to **ClickHouse Cloud** when a link exists; HQ reads the valley from it |
| **Tavily** | A search tool **Gemini calls itself**, restricted to an allowlist of official sources (DWD, BBK, the district authority…) |
| **Gradium** | Text-to-speech for the calm, human voice phrases the watch plays to victims, in English and German |

Also used: llama.cpp, Google Maps, Arduino-ESP32, NimBLE-Arduino, Arduino_GFX, Jetpack Compose.

---

## 🗺️ Repo map

```
firmware/    ESP32 watch (lifeline_watch_ui = main sketch)
android/     rescuer phone: native Android, on-device Interpreter via llama.cpp (JNI)
laptop/cc/   local post: Coordinator runner, checker, rules, dashboard, chDB, HQ relay
laptop/hq/   Global HQ: Gemini Neon, ClickHouse Cloud, Tavily, relay
diagrams/    HQ dashboard (global_view/) and UI flow diagrams
distil/      Coordinator + Interpreter: task descriptions, data, configs, scorers, RUNLOGs
docs/        specs per layer (WATCH, PHONE, COMMAND, GLOBAL), MODELS, HARDWARE, PARTNERS
```

---

## 🧾 Honesty notes

- **Simulated vs real:** in the demo, **one watch is real**. The other street victims and four of the five posts are **simulated**, and labelled as such on every screen.
- **"Matches its teacher on our task"** means the frozen test sets above, nothing more. We don't claim these models beat frontier models in general.
- **Speeds** are measured on our hardware (Apple M4 laptop; a mid-range Android phone). The 4B's speed is an estimate.
- **What's concept only:** missing-persons matching at HQ is shown as a concept card and doesn't run.
- **Credits** for photos, press pages, music and map data: [`docs/CREDITS.md`](docs/CREDITS.md).

<div align="center">

---

*Built in 30 hours at **Big Berlin Hack 2026** (Tech: Europe, Berlin) for the **Distil Labs "Going Offline"** track.*

**In memory of the people of the Ahr valley, July 2021.**

</div>
