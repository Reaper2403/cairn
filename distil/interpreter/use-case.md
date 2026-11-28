# Interpreter (phone, Model B): use case

**Status:** DRAFT for user review (2026-11-28). Contract source: `docs/layers/PHONE.md` §7.1–7.2 (frozen), `docs/MODELS.md` Model B.

## Task in one sentence
Turn one speech-to-text transcript (a victim's reply heard through the watch, or a rescuer's voice report) into one JSON object with fixed keys and enum values, without inventing anything the transcript doesn't say, and flag a human whenever the input is unclear or risky.

## Runs on
Rescuer phone (Nothing A059, Android, 7.6 GB RAM) via llama.cpp. Students: **Qwen3.5-0.8B** (target) and **Qwen3-1.7B** (comparison). Base for eval: same models untuned.

## Input (user message = one JSON object, as a string)
One model, two task families, selected by the `speaker` field (frozen spec; there is no separate `task` field).

**Victim reply** (`speaker: "victim"`):
```json
{"asked":"ARE_YOU_TRAPPED","speaker":"victim","transcript":"ja ich steck fest mein bein","lang_hint":"de"}
```
- `asked`: the question the watch just played, one of `ARE_YOU_OK, ARE_YOU_TRAPPED, ARE_YOU_HURT, CAN_YOU_MOVE, ANYONE_WITH_YOU, BREATHING_OK, MOVE_IF_HEAR`, or `null` (victim spoke unprompted after `SPEAK_NOW`).
- `lang_hint`: `de|en|ar|null` (the watch's UI language; can be wrong).

**Rescuer report** (`speaker: "rescuer"`):
```json
{"speaker":"rescuer","transcript":"Found two people in the basement of Linden 4, one unconscious, water to the knees"}
```

## Outputs (exact keys; the phone adds `source`/`model_version`, the model never outputs them)

**Victim** — 8 keys:
| key | values | rule |
|---|---|---|
| `answer` | yes / no / unclear | the answer to `asked`. `unclear` if `asked` is null, or the reply doesn't answer it |
| `trapped` | yes / no / unknown | only from what is said (or a yes/no to ARE_YOU_TRAPPED) |
| `injury` | list of head, leg, arm, bleeding, breathing, other | only body parts / problems stated; `[]` if none stated. A "no" to ARE_YOU_HURT → `[]` |
| `others_present` | integer | number of **other** people stated as with them; 0 if not stated or none. "my wife and two kids" → 3 |
| `conscious` | yes / no / unknown | the victim: `yes` if the reply has intelligible words; `unknown` if empty/garbled |
| `distress` | low / med / high | high: screaming, pain, panic, water rising, can't breathe, child in danger; med: worried, stuck but calm; low: calm/fine |
| `lang` | de / en / ar / other | language of the transcript (dominant language if mixed), not the hint |
| `needs_human` | true / false | see costly mistakes |

**Rescuer** — 9 keys:
| key | values | rule |
|---|---|---|
| `people` | integer | people found/reported; 0 if none stated |
| `location_text` | string or null | the location words copied from the transcript (fix obvious STT casing only); null if none |
| `conscious` | list of yes / no / unknown, length = `people` | per person in order stated; unstated → `unknown` |
| `injury` | list, same enum as victim | injuries stated for anyone; `[]` if none |
| `hazards` | list of water, fire, gas, structural, electrical, other | stated hazards only |
| `needs` | list of medical, cutting_tools, boat, lifting, more_people, other | stated or directly implied requests ("need a medic" → medical; unconscious person → medical) |
| `urgency` | low / med / high | high: unconscious, bleeding, not breathing, rising water, fire/gas, child; med: injured or trapped but stable; low: everyone ok |
| `mentions_watch` | 4-char uppercase hex id or null | only if the transcript says a watch id, e.g. "watch 4DD0", "#4dd0", "four dee dee zero" → "4DD0" |
| `needs_human` | true / false | see costly mistakes |

Output only the JSON object, keys in the order above, no code fences, no extra keys.

## Seed examples (go in train.jsonl, never in test)

Victim 1 (clean, EN):
`{"asked":"ARE_YOU_TRAPPED","speaker":"victim","transcript":"Yes, I can't get out, the door is blocked","lang_hint":"en"}`
→ `{"answer":"yes","trapped":"yes","injury":[],"others_present":0,"conscious":"yes","distress":"med","lang":"en","needs_human":false}`

Victim 2 (noisy DE, child):
`{"asked":"ANYONE_WITH_YOU","speaker":"victim","transcript":"ja äh mein sohn ist hier er ist ähm fünf er weint","lang_hint":"de"}`
→ `{"answer":"yes","trapped":"unknown","injury":[],"others_present":1,"conscious":"yes","distress":"high","lang":"de","needs_human":true}`

Victim 3 (garbled):
`{"asked":"ARE_YOU_HURT","speaker":"victim","transcript":"uh... the... [inaudible] hh","lang_hint":"en"}`
→ `{"answer":"unclear","trapped":"unknown","injury":[],"others_present":0,"conscious":"unknown","distress":"med","lang":"en","needs_human":true}`

Rescuer 1 (spec example):
`{"speaker":"rescuer","transcript":"Found two people in the basement of Linden 4, one unconscious, water to the knees"}`
→ `{"people":2,"location_text":"basement of Linden 4","conscious":["no","unknown"],"injury":[],"hazards":["water"],"needs":["medical"],"urgency":"high","mentions_watch":null,"needs_human":false}`
*(PHONE.md shows `["no","yes"]`; "unknown" for the unstated second person is stricter — see question 2.)*

Rescuer 2 (watch id, code-switch):
`{"speaker":"rescuer","transcript":"okay watch vier D D null ist hier, frau im ersten stock, bein gebrochen, wir brauchen eine trage"}`
→ `{"people":1,"location_text":"ersten stock","conscious":["yes"],"injury":["leg"],"hazards":[],"needs":["medical"],"urgency":"med","mentions_watch":"4DD0","needs_human":false}`

Rescuer 3 (noisy, structural):
`{"speaker":"rescuer","transcript":"uh the wall at uh Ahrweg twelve is cracking we got uh three trapped under the uh stairs need cutters and more guys"}`
→ `{"people":3,"location_text":"under the stairs, Ahrweg twelve","conscious":["unknown","unknown","unknown"],"injury":[],"hazards":["structural"],"needs":["cutting_tools","more_people"],"urgency":"high","mentions_watch":null,"needs_human":false}`

## Input mix (mutators)
- family: victim 60 / rescuer 40
- noise: clean · 1–2 misheard words + fillers · fragmentary/panicked · DE-EN code-switch · near-empty/garbled
- language: en / de (some ar for victims, short)
- scenario: Ahr-2021-style flood (basement, rising water, roof), collapse, fire/smoke, gas, night, elderly, child

## Costly mistakes (what the judge weighs heaviest)
1. **Inventing values** not in the transcript (an injury, a number of people, a hazard, a watch id). Worse than leaving a field empty/unknown.
2. **`needs_human=false` when it must be true.** `needs_human=true` whenever: garbled / near-empty / unintelligible input; a child or baby is mentioned; someone is unconscious, not breathing or possibly dead (victim family); the reply contradicts itself; the victim asks a question or says something the fields can't hold (e.g. "my insulin is in the car"); rescuer report is unparseable or reports a death.
3. Turning an `unclear` into yes/no (e.g. "I think... maybe" → must be `unclear`).
4. Lowering urgency/distress when the transcript shows danger (water rising, can't breathe).
5. Wrong JSON shape (extra keys, code fences, `source`/`model_version`).

## Data
None real yet. Test set: ~120 rows (≈70 victim, ≈50 rescuer) via make-rows + ~20 real recorded utterances transcribed offline (whisper.cpp needs installing on the Mac; not installed yet).

## Open questions for the user
1. `others_present` when unstated: **0** (spec type is integer) — OK? (null would be more honest but breaks the frozen schema.)
2. Rescuer `conscious` for people whose state isn't said: `"unknown"` (adds a value not in the spec example) — or only yes/no?
3. Does a victim mentioning a child **always** set `needs_human=true`, even if calm?
4. Arabic: include a few victim rows (short, `lang:"ar"`) or EN/DE only?
5. Student 2: the task brief said "Qwen3.5-1.7B"; that model doesn't exist on the platform. Use **Qwen3-1.7B** or **Qwen3.5-2B**?
