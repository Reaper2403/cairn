# Coordinator test set review (frozen prompt v2)

Per row: OK, or what the coordinator should do instead.


## Row 0: `report` {"people": 1, "location_text": "basement flooded near the bridge in Insul", "conscious": ["yes"], "injury": ["leg"], "hazards": ["water"], "needs": ["boat"], "urgency": "high", "mentions_watch": null, "needs_human": false, "near_watches": ["7A1C"]}
- case **R-3** (report) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=0 since_contact=0
- watch: None body=None hr=None trend=None sos=None attn=None lang=None
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "de", "needs_human": false}
- history: []
- teams: [('3', 'free', 'near'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=R-3, priority=1, reason=urgent report)`<br>`request_human(id=R-3, reason=urgent report)`<br>`brief_team(team=3, text=R-3: one person conscious, leg injury, trapped in flooded basement near the bridge in Insul, water rising, needs boat, priority=1, id=R-3)`<br>`merge_reports(a=R-3, b=7A1C, reason=possible duplicate)`

## Row 2: `snapshot_change` {"changed": ["body_state", "proximity"], "from": {"body_state": "still", "proximity": "near"}, "to": {"body_state": "still_long", "proximity": "unknown"}}
- case **V2** (virtual) P2 · autopilot=False owner=op_klein quiet=False · open_q=None missed=2 q10=0 since_contact=28
- watch: BEACON body=still_long hr=None trend=0 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "med", "lang": "de", "needs_human": false}
- history: ['14:20 check no_response', '14:22 check no_response', '14:24 request_human not responding']
- teams: [('1', 'free', 'far'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=V2, priority=1, reason=not responding)`

## Row 9: `check` {"result": "ok"}
- case **B3E9** (watch) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=0 since_contact=1
- watch: LINKED body=moving hr=92 trend=0 sos=False attn=False lang=None
- facts: {"trapped": "no", "injury": [], "others_present": 2, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}
- history: ['13:02 ask MOVE_IF_HEAR -> yes (wrist)', '13:04 ask BREATHING_OK -> yes (wrist)', '13:06 ask ARE_YOU_TRAPPED -> no (wrist)', '13:08 ask ARE_YOU_HURT -> no (wrist)', '13:10 ask CAN_YOU_MOVE -> yes (wrist)', '13:12 ask ANYONE_WITH_YOU -> yes (wrist)']
- teams: [('1', 'free', 'far')]
- **answer:** `play_phrase(id=B3E9, phrase_id=SAVE_ENERGY, lang=en)`<br>`set_checkin(id=B3E9, minutes=5)`

## Row 10: `approval` {"tool": "brief_team", "status": "approved"}
- case **4DD0** (watch) P1 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=2 since_contact=1
- watch: LINKED body=still hr=104 trend=0 sos=True attn=False lang=de
- facts: {"trapped": "yes", "injury": ["leg"], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['15:02 sos', '15:04 ask ARE_YOU_TRAPPED -> yes (wrist)', '15:05 play HELP_COMING', '15:07 brief team 1 (approved)']
- teams: [('1', 'busy', 'near'), ('2', 'free', 'far')]
- **answer:** `set_checkin(id=4DD0, minutes=1)`

## Row 11: `sos` {}
- case **B3E9** (watch) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=0 since_contact=0
- watch: LINKED body=moving hr=98 trend=0 sos=True attn=True lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: []
- teams: [('2', 'free', 'near'), ('1', 'busy', 'near')]
- **answer:** `update_case(id=B3E9, priority=1, reason=SOS, not yet contacted)`<br>`request_human(id=B3E9, reason=SOS, not yet contacted)`<br>`play_phrase(id=B3E9, phrase_id=WE_HEARD_YOU, lang=de)`<br>`ask_victim(id=B3E9, question_id=MOVE_IF_HEAR)`<br>`brief_team(team=2, text=B3E9: SOS triggered, victim moving, hr 98, conscious, near, German speaking. Check and assist., priority=1, id=B3E9)`

## Row 16: `checkin_due` {"missed_checkins": 1}
- case **V2** (virtual) P2 · autopilot=True owner=None quiet=False · open_q=None missed=1 q10=3 since_contact=6
- watch: LINKED body=still hr=88 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: ['12:20 ask ANYONE_WITH_YOU -> unclear (voice)', '12:22 ask ARE_YOU_TRAPPED -> no (wrist)', '12:24 check ok']
- teams: [('1', 'busy', 'far'), ('2', 'offline', 'near')]
- **answer:** `request_human(id=V2, reason=unclear answer)`<br>`ask_victim(id=V2, question_id=MOVE_IF_HEAR)`

## Row 28: `approval` {"tool": "brief_team", "status": "declined"}
- case **7A1C** (watch) P2 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=3 since_contact=2
- watch: LINKED body=still hr=92 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "no", "injury": ["arm"], "others_present": 1, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['16:10 ask ARE_YOU_HURT -> yes (wrist)', '16:12 ask CAN_YOU_MOVE -> no (wrist)', '16:14 brief team 2 (declined)']
- teams: [('1', 'busy', 'near'), ('3', 'offline', 'far')]
- **answer:** `request_human(id=7A1C, reason=brief declined)`<br>`ask_victim(id=7A1C, question_id=BREATHING_OK)`

## Row 45: `answer` {"question_id": "ARE_YOU_TRAPPED", "answer": "yes", "mode": "touch"}
- case **4DD0** (watch) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=1 since_contact=1
- watch: LINKED body=still hr=88 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: []
- teams: [('2', 'free', 'near'), ('1', 'free', 'far')]
- **answer:** `update_case(id=4DD0, priority=2, reason=trapped, fields={'trapped': 'yes'})`<br>`play_phrase(id=4DD0, phrase_id=HELP_COMING, lang=de)`<br>`ask_victim(id=4DD0, question_id=BREATHING_OK)`

## Row 58: `checkin_due` {"missed_checkins": 3}
- case **B3E9** (watch) P1 · autopilot=True owner=None quiet=False · open_q=None missed=3 q10=1 since_contact=18
- watch: LINKED body=still_long hr=None trend=0 sos=True attn=True lang=en
- facts: {"trapped": "yes", "injury": [], "others_present": 0, "conscious": "yes", "distress": "high", "lang": "en", "needs_human": false}
- history: ['13:40 sos', '13:42 ask ARE_YOU_TRAPPED -> yes (button)', '13:43 play HELP_COMING', '13:45 brief team 1 (approved)', '13:50 check no_response', '13:55 check no_response']
- teams: [('1', 'busy', 'near'), ('2', 'free', 'near')]
- **answer:** `request_human(id=B3E9, reason=not responding)`<br>`play_phrase(id=B3E9, phrase_id=HELP_COMING, lang=en)`<br>`ask_victim(id=B3E9, question_id=MOVE_IF_HEAR)`<br>`set_checkin(id=B3E9, minutes=1)`

## Row 62: `answer` {"question_id": "BREATHING_OK", "answer": "unclear", "mode": "voice"}
- case **V2** (virtual) P3 · autopilot=True owner=None quiet=True · open_q=None missed=0 q10=1 since_contact=2
- watch: LINKED body=still hr=88 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: []
- teams: [('1', 'free', 'near'), ('3', 'busy', 'far')]
- **answer:** `request_human(id=V2, reason=unclear answer)`

## Row 70: `report` {"people": 1, "location_text": "upper floor of the guesthouse, elderly man, calm, water in the street only", "conscious": ["yes"], "injury": [], "hazards": ["water"], "needs": ["other"], "urgency": "low", "mentions_watch": null, "needs_human": false, "near_watches": ["7A1C", "B3E9"]}
- case **R-3** (report) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=2 since_contact=3
- watch: BEACON body=moving hr=78 trend=0 sos=False attn=False lang=ar
- facts: {"trapped": "no", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "ar", "needs_human": false}
- history: ['15:05 report received, man on upper floor', '15:08 ask ARE_YOU_HURT -> no (voice)', '15:11 ask ANYONE_WITH_YOU -> no (voice)']
- teams: [('3', 'offline', 'far')]
- **answer:** `NO_ACTION`

## Row 85: `sos` {}
- case **7A1C** (watch) P2 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=0 since_contact=0
- watch: BEACON body=still hr=110 trend=1 sos=True attn=True lang=None
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": null, "needs_human": false}
- history: []
- teams: [('2', 'free', 'near'), ('3', 'busy', 'far')]
- **answer:** `update_case(id=7A1C, priority=1, reason=SOS, not yet contacted)`<br>`request_human(id=7A1C, reason=SOS, not yet contacted)`<br>`play_phrase(id=7A1C, phrase_id=WE_HEARD_YOU, lang=en)`<br>`ask_victim(id=7A1C, question_id=MOVE_IF_HEAR)`<br>`brief_team(team=2, text=Case 7A1C: SOS active, victim still, hr 110 rising, battery 40, location unknown. Locate and assist., priority=1, id=7A1C)`

## Row 91: `fall` {}
- case **4DD0** (watch) P2 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=2 since_contact=3
- watch: LINKED body=fallen hr=112 trend=1 sos=False attn=False lang=en
- facts: {"trapped": "no", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: ['16:02 ask ARE_YOU_TRAPPED -> no (wrist)', '16:04 ask BREATHING_OK -> yes (wrist)']
- teams: [('1', 'offline', 'near'), ('2', 'busy', 'near'), ('3', 'free', 'far')]
- **answer:** `update_case(id=4DD0, priority=1, reason=fall)`<br>`request_human(id=4DD0, reason=fall)`<br>`ask_victim(id=4DD0, question_id=ARE_YOU_HURT)`<br>`brief_team(team=3, text=Case 4DD0: fall, hr 112 rising, not trapped, breathing ok, conscious, alone. Check victim and assess injury., priority=1, id=4DD0)`

## Row 92: `snapshot_change` {"changed": ["body_state"], "from": {"body_state": "still"}, "to": {"body_state": "still_long"}}
- case **7A1C** (watch) P2 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=3 since_contact=6
- watch: LINKED body=still_long hr=118 trend=1 sos=False attn=False lang=en
- facts: {"trapped": "yes", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: ['14:01 ask ARE_YOU_TRAPPED -> yes (touch)', '14:02 play HELP_COMING', '14:04 ask ARE_YOU_HURT -> unclear (voice)']
- teams: [('2', 'free', 'near'), ('3', 'offline', 'far')]
- **answer:** `update_case(id=7A1C, priority=1, reason=vitals worsening)`<br>`request_human(id=7A1C, reason=vitals worsening)`<br>`ask_victim(id=7A1C, question_id=MOVE_IF_HEAR)`<br>`brief_team(team=2, text=7A1C trapped in basement, conscious, alone, hr 118 rising, still 30 min, needs rescue support, priority=1, id=7A1C)`

## Row 94: `still_long` {}
- case **B3E9** (watch) P3 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=5 since_contact=3
- watch: LINKED body=still_long hr=76 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "no", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}
- history: ['14:00 ask MOVE_IF_HEAR -> yes (wrist)', '14:02 ask BREATHING_OK -> yes (wrist)', '14:04 ask ARE_YOU_TRAPPED -> no (wrist)', '14:06 ask ARE_YOU_HURT -> no (wrist)', '14:08 ask CAN_YOU_MOVE -> yes (wrist)']
- teams: [('1', 'free', 'near'), ('2', 'busy', 'far')]
- **answer:** `update_case(id=B3E9, priority=2, reason=still_long)`<br>`ask_victim(id=B3E9, question_id=ANYONE_WITH_YOU)`

## Row 112: `check` {"result": "ok"}
- case **S2** (sim) P1 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=0 since_contact=1
- watch: LINKED body=moving hr=88 trend=0 sos=True attn=False lang=ar
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "ar", "needs_human": false}
- history: ['17:40 sos']
- teams: [('1', 'free', 'near')]
- **answer:** `play_phrase(id=S2, phrase_id=WE_HEARD_YOU, lang=ar)`<br>`ask_victim(id=S2, question_id=MOVE_IF_HEAR)`<br>`brief_team(team=1, text=S2: SOS active, victim answering, conscious, moving, HR 88, distress med. Check welfare., priority=1, id=S2)`

## Row 121: `still_long` {}
- case **B3E9** (watch) P2 · autopilot=False owner=op_schmidt quiet=True · open_q=None missed=0 q10=3 since_contact=9
- watch: LINKED body=still_long hr=95 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "yes", "injury": ["leg"], "others_present": 1, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['13:40 ask ARE_YOU_TRAPPED -> yes (button)', '13:41 play HELP_COMING', '13:42 brief team 2 (approved)', '13:50 request_human trapped']
- teams: [('1', 'busy', 'near'), ('2', 'busy', 'near'), ('3', 'offline', 'far')]
- **answer:** `NO_ACTION`

## Row 134: `fall` {}
- case **4DD0** (watch) P2 · autopilot=True owner=None quiet=False · open_q=None missed=0 q10=1 since_contact=4
- watch: LINKED body=fallen hr=118 trend=1 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "med", "lang": "de", "needs_human": false}
- history: ['14:20 ask ARE_YOU_TRAPPED -> no (touch)', '14:22 check ok']
- teams: [('1', 'busy', 'near'), ('2', 'busy', 'far'), ('3', 'offline', 'far')]
- **answer:** `update_case(id=4DD0, priority=1, reason=fall)`<br>`request_human(id=4DD0, reason=fall)`<br>`ask_victim(id=4DD0, question_id=BREATHING_OK)`
