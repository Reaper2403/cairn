# CAIRN: 5-minute live pitch (v1)

Builds on `pitch_lines.md` and `video_script.md` (facts and sources are in its fact table; use only those).
Honesty rules (CLAUDE.md #6): no invented numbers; say "matches its teacher on our task"; say out loud what is simulated.

## Structure (5:00)
| Time | Block | Speaker notes |
|---|---|---|
| 0:00–0:40 | **Hook: Ahr 2021** | Quiet tone. "On the 14th of July 2021, the Ahr valley flooded at night. The power failed, the mobile network failed, and many calls for help never got through. In Sinzig, twelve residents of a care home drowned on the ground floor. In the valley, 134 people died." Pause. "Satellite SOS helps people who can see the sky. CAIRN is for people who can't." |
| 0:40–1:10 | **Insight** | "Finding people isn't the bottleneck. Too few humans coordinating too many victims, with no network, is. So CAIRN does the routine contact (reassurance, check-ins, yes/no triage) and hands a human only the cases that need one." |
| 1:10–1:40 | **Architecture, one hero per layer** | Show the four-layer diagram. Watch: works with zero network. Phone: Interpreter on-device. Local post: Coordinator on the laptop, offline, with a safety-rule net, and the operator approves. HQ: Gemini Neon fusion when a link exists. "HQ advises; the local post decides." |
| 1:40–3:40 | **Live demo** (choreography below) | |
| 3:40–4:20 | **Distil results** | Interpreter: 0.963 student vs 0.965 teacher vs 0.565 base, on our held-out set; about 5 s per answer on the phone; 39/40 on-device tests. Coordinator: **⟨TBD: 4B / 2B scores⟩**, trained from Distil-generated data on our university cluster because of a Distil GPU shortage. "Matches its teacher on our task, and fits in a pocket." |
| 4:20–4:45 | **Partner tech** | Distil (both models), Gemini Neon (HQ fusion, live path), ClickHouse (event store), Gradium (watch voice phrases), Tavily (official info while online), Vonage (when the uplink returns). Name only the ones that are live on Sunday. |
| 4:45–5:00 | **Close** | "Next time the network goes down, nobody should be left talking to a busy tone." |

## Demo choreography (2:00)
**Setup:** the laptop projects a split screen: **left, the Sinzig local post dashboard (:8001); right, the HQ global view (:8010)**. The presenter holds the phone (scrcpy mirror in a corner of the left pane, if possible). A teammate wears the watch. Laptop Wi-Fi is off; the uplink switch is off.

| t | Who | Action | Say |
|---|---|---|---|
| 0:00 | Presenter | Point at the OFFLINE badge and the uplink switch (off). | "Everything you see now is offline." |
| 0:10 | Teammate | Goes still; the watch shows ARE YOU OK?, then SOS. | "She's stopped moving. The band asks, then calls for help itself." |
| 0:25 | Presenter | The phone finds the beacon and connects; the watch shows "Rescue team connected". | "My phone found her over Bluetooth, no tower involved." |
| 0:35 | Presenter | Asks "Are you trapped?"; the teammate twists their wrist (yes) or speaks. | |
| 0:45 | Presenter | Phone shows the "Interpreted on this phone" chip with the structured facts. | "That's our distilled Interpreter, running on this phone." |
| 0:55 | Left pane | The case reaches the Sinzig post, is ranked, and the Coordinator proposes actions; the rule net shows its checks. | "The local Coordinator ranks her against everyone else. The others here are simulated, and labelled." |
| 1:15 | Presenter | Tap **Approve**. | "A person approves. The model proposes, it never acts alone." |
| 1:25 | Presenter | Flip the uplink switch on. | "Now a link comes back." |
| 1:30 | Right pane | HQ: Gemini Neon fuses Sinzig with the other (simulated) posts and sends a request to Sinzig. | |
| 1:45 | Left pane | The operator acknowledges or declines the HQ request. | "HQ advises. The post on the ground decides." |
| 1:55 | Presenter | | "Same case, wrist to HQ and back." |

**Fallbacks:** if the BLE link fails, use a judge's phone as a virtual watch (`/v/<code>` QR). If Gemini is slow (30–60 s per call), start the fusion at 1:25 and keep talking, or show a recorded run and **say it's recorded**. Keep the 2-minute video ready as the last resort.

## Likely judge questions
| Question | Answer |
|---|---|
| **Why small models?** | They have to run where the network isn't: on a phone and a laptop, on battery, with no cloud. The Interpreter scores 0.963 against its teacher's 0.965 on our task, at about 5 s per answer on the phone. |
| **Why offline?** | In the Ahr flood the power and mobile network failed in the first hours. A system that needs the cloud fails exactly when it's needed. CAIRN goes online only at the command centre, and only when the operator switches the uplink on. |
| **How accurate is it?** | Interpreter: 0.963 on our held-out test set (teacher 0.965, untrained base 0.565, gemini-4-neon 0.942); 39/40 on-device tests. Coordinator: ⟨TBD⟩. It's one task-specific test set, not a general benchmark. |
| **What if the model is wrong?** | Three nets: a rule-based safety layer checks every proposal, with a rule fallback if the model fails; autonomy levels (A0–A2) limit what runs without a human; the operator approves. HQ can't override the local post. |
| **Privacy?** | Health and location data stay on the devices and the local post while offline. Only the command centre syncs, and only with the uplink on. ⟨Confirm what HQ stores before claiming more.⟩ |
| **Cost?** | Distil training so far is about $32 by dry-run prices (confirm with `distil billing balance`). The watch is an ESP32 board. ⟨Add a hardware price only if you have a real one.⟩ |
| **What's simulated?** | The other victims on the dashboard, the posts cc-1 to cc-4 at HQ, and their rows (marked `source='sim'`). Real: one watch, one phone, the Sinzig post, the HQ fusion calls and the case traced end to end. |
| **Why was the Coordinator trained off-platform?** | Distil had a GPU shortage, so we trained from Distil-generated data on our university cluster. We say so on the results slide. |
| **Does it work in practice?** | It's a hackathon prototype, and real-world use would need field trials with rescue services. The Ahr inquiry shows the communication gap is real. |
