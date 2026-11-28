# Coordinator test set: review sample (round 1)

For each row: is this what CAIRN's coordinator should do? Mark OK, or say what's wrong.


## Row 3: `check` {"result": "ok"}
- case B3E9 (watch) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=moving hr=84 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "no", "injury": [], "others_present": 1, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}
- history: ['14:10 ask ARE_YOU_TRAPPED -> no (touch)', '14:12 ask ARE_YOU_HURT -> no (touch)', '14:14 ask CAN_YOU_MOVE -> yes (touch)', '14:16 ask ANYONE_WITH_YOU -> yes (touch)', '14:18 play HELP_COMING']
- teams: [('1', 'free', 'far')]
- **answer:** `play_phrase(id=B3E9, phrase_id=SAVE_ENERGY, lang=en)`; `set_checkin(id=B3E9, minutes=5)`

## Row 7: `answer` {"question_id": "BREATHING_OK", "answer": "unclear", "mode": "voice"}
- case S4 (sim) P2 autopilot=True owner=None quiet=False open_q=None missed=0 q10=2
- watch: mode=BEACON body=still hr=104 trend=0 sos=False attn=True lang=None
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: ['15:03 ask ARE_YOU_OK -> yes (wrist)', '15:06 ask BREATHING_OK -> unclear (voice)']
- teams: [('1', 'busy', 'near'), ('2', 'offline', 'near'), ('3', 'busy', 'far')]
- **answer:** `request_human(id=S4, reason=unclear answer)`; `ask_victim(id=S4, question_id=MOVE_IF_HEAR)`

## Row 13: `sos` {}
- case 7A1C (watch) P2 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=still hr=96 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "med", "lang": "en", "needs_human": false}
- history: []
- teams: [('1', 'busy', 'near'), ('2', 'offline', 'far')]
- **answer:** `update_case(id=7A1C, priority=1, reason=SOS, not yet contacted)`; `request_human(id=7A1C, reason=SOS not yet contacted)`; `play_phrase(id=7A1C, phrase_id=WE_HEARD_YOU, lang=en)`; `ask_victim(id=7A1C, question_id=MOVE_IF_HEAR)`; `set_checkin(id=7A1C, minutes=1)`

## Row 21: `approval` {"tool": "update_case", "status": "approved"}
- case 4DD0 (watch) P2 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=still hr=88 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "med", "lang": "en", "needs_human": false}
- history: []
- teams: [('1', 'busy', 'near'), ('2', 'free', 'far')]
- **answer:** `set_checkin(id=4DD0, minutes=2)`

## Row 23: `approval` {"tool": "brief_team", "status": "approved"}
- case S2 (sim) P1 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=moving hr=102 trend=0 sos=False attn=True lang=en
- facts: {"trapped": "no", "injury": ["arm"], "others_present": 1, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: []
- teams: [('3', 'free', 'far'), ('1', 'offline', 'near')]
- **answer:** `set_checkin(id=S2, minutes=1)`

## Row 27: `fall` {}
- case 4DD0 (watch) P2 autopilot=False owner=op_klein quiet=False open_q=None missed=0 q10=1
- watch: mode=LINKED body=fallen hr=118 trend=1 sos=False attn=False lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "en", "needs_human": false}
- history: ['14:02 ask ARE_YOU_TRAPPED -> no (wrist)', '14:03 set_checkin 2', '14:05 check ok']
- teams: [('1', 'busy', 'near'), ('2', 'busy', 'far')]
- **answer:** `update_case(id=4DD0, priority=1, reason=fall, hr 118 rising)`; `request_human(id=4DD0, reason=fall with worsening vitals)`

## Row 40: `facts` {"answer": "meine tochter ist bei mir, sie ist 8, wir kommen nicht raus, das wasser steigt", "trapped": "unknown", "injury": [], "others_present": 1, "conscious": "yes", "distress": "high", "lang": "de", "needs_human": true, "model_version": "v3"}
- case 7A1C (watch) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=still hr=104 trend=1 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: []
- teams: [('1', 'busy', 'near'), ('3', 'offline', 'far')]
- **answer:** `update_case(id=7A1C, priority=1, reason=child, fields={'others_present': 1, 'distress': 'high', 'needs_human': True})`; `request_human(id=7A1C, reason=child present, needs human)`; `play_phrase(id=7A1C, phrase_id=HELP_COMING, lang=de)`; `ask_victim(id=7A1C, question_id=MOVE_IF_HEAR)`

## Row 42: `answer` {"question_id": "ARE_YOU_TRAPPED", "answer": "yes", "mode": "wrist"}
- case 4DD0 (watch) P2 autopilot=True owner=None quiet=False open_q=None missed=0 q10=1
- watch: mode=BEACON body=still hr=88 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['15:02 ask ARE_YOU_TRAPPED']
- teams: [('1', 'busy', 'far'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=4DD0, priority=2, reason=trapped, fields={'trapped': 'yes'})`; `play_phrase(id=4DD0, phrase_id=HELP_COMING, lang=de)`; `ask_victim(id=4DD0, question_id=BREATHING_OK)`

## Row 43: `facts` {"answer": "ich blute aus dem arm, ein brett ist auf mir, ich brauche hilfe", "trapped": "unknown", "injury": ["arm", "bleeding"], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": true, "model_version": "v3"}
- case V2 (virtual) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=still hr=112 trend=1 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: []
- teams: [('2', 'free', 'near'), ('3', 'free', 'far')]
- **answer:** `update_case(id=V2, priority=1, reason=bleeding, fields={'injury': ['arm', 'bleeding'], 'distress': 'med', 'needs_human': True})`; `request_human(id=V2, reason=needs_human true, bleeding arm)`; `ask_victim(id=V2, question_id=BREATHING_OK)`; `brief_team(team=2, text=Case V2: victim bleeding from arm, board on top, conscious, hr 112 rising, still 8 min, near proximity. Needs cutting/lifting help., priority=1, id=V2)`

## Row 44: `report` {"people": 2, "location_text": "collapsed basement near the church in Insul", "conscious": ["yes", "no"], "injury": ["bleeding"], "hazards": ["water", "structural"], "needs": ["medical", "lifting"], "urgency": "high", "mentions_watch": null, "needs_human": true, "near_watches": []}
- case R-12 (report) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=LINKED body=moving hr=None trend=0 sos=False attn=False lang=ar
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "ar", "needs_human": false}
- history: ['15:02 report received: two people in collapsed basement', '15:03 update_case P2 urgent report', '15:04 request_human urgent report']
- teams: [('1', 'busy', 'near'), ('2', 'busy', 'far'), ('3', 'offline', 'far')]
- **answer:** `update_case(id=R-12, priority=1, reason=unconscious, fields={'injury': ['bleeding'], 'conscious': 'no', 'others_present': 2})`; `request_human(id=R-12, reason=urgent report, unconscious)`

## Row 58: `fall` {}
- case 4DD0 (watch) P2 autopilot=True owner=None quiet=False open_q=None missed=0 q10=2
- watch: mode=LINKED body=fallen hr=118 trend=1 sos=False attn=False lang=de
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['14:01 ask ARE_YOU_TRAPPED -> no (wrist)', '14:03 ask ARE_YOU_HURT -> no (wrist)']
- teams: [('1', 'free', 'near'), ('2', 'busy', 'far')]
- **answer:** `update_case(id=4DD0, priority=1, reason=fall)`; `request_human(id=4DD0, reason=fall)`; `ask_victim(id=4DD0, question_id=BREATHING_OK)`; `brief_team(team=1, text=Case 4DD0: watch reports fall, body fallen, hr 118 rising, victim answered earlier, German. Check victim status on site., priority=1, id=4DD0)`

## Row 61: `still_long` {}
- case B3E9 (watch) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=5
- watch: mode=LINKED body=still_long hr=76 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "no", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "en", "needs_human": false}
- history: ['14:00 ask MOVE_IF_HEAR -> yes (wrist)', '14:02 ask BREATHING_OK -> yes (wrist)', '14:04 ask ARE_YOU_TRAPPED -> no (wrist)', '14:06 ask ARE_YOU_HURT -> no (wrist)', '14:08 ask CAN_YOU_MOVE -> yes (wrist)']
- teams: [('1', 'free', 'near'), ('2', 'busy', 'far')]
- **answer:** `update_case(id=B3E9, priority=2, reason=stable, answering)`; `play_phrase(id=B3E9, phrase_id=SAVE_ENERGY, lang=en)`; `set_checkin(id=B3E9, minutes=2)`

## Row 70: `tool_failed` "no_link"
- case 4DD0 (watch) P1 autopilot=True owner=None quiet=False open_q=CAN_YOU_MOVE missed=0 q10=2
- watch: mode=LINKED body=still hr=96 trend=0 sos=True attn=False lang=de
- facts: {"trapped": "yes", "injury": ["leg"], "others_present": 0, "conscious": "yes", "distress": "med", "lang": "de", "needs_human": false}
- history: ['14:05 sos', '14:06 ask ARE_YOU_TRAPPED -> yes (wrist)', '14:07 play HELP_COMING', '14:09 ask ARE_YOU_HURT -> yes (wrist)']
- teams: [('1', 'busy', 'near'), ('2', 'busy', 'far'), ('3', 'offline', 'far')]
- **answer:** `request_human(id=4DD0, reason=watch unreachable)`; `set_checkin(id=4DD0, minutes=1)`

## Row 80: `team_free` {"team": "2"}
- case 7A1C (watch) P1 autopilot=True owner=None quiet=False open_q=None missed=2 q10=1
- watch: mode=BEACON body=still_long hr=96 trend=0 sos=True attn=True lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "en", "needs_human": false}
- history: ['14:05 sos', '14:06 ask MOVE_IF_HEAR', '14:07 check no_response', '14:08 check no_response']
- teams: [('2', 'free', 'near'), ('3', 'offline', 'far')]
- **answer:** `request_human(id=7A1C, reason=not responding)`; `set_checkin(id=7A1C, minutes=1)`; `brief_team(team=2, text=Case 7A1C: SOS active, no response to two checks, still 38 min, beacon mode, battery 31. Locate and check on victim., priority=1, id=7A1C)`

## Row 81: `checkin_due` {"missed_checkins": 1}
- case B3E9 (watch) P3 autopilot=True owner=None quiet=True open_q=None missed=1 q10=3
- watch: mode=LINKED body=still hr=78 trend=0 sos=False attn=False lang=de
- facts: {"trapped": "no", "injury": [], "others_present": 0, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: ['13:40 ask ARE_YOU_TRAPPED -> no (wrist)', '13:45 ask ARE_YOU_HURT -> no (wrist)', '13:50 ask CAN_YOU_MOVE -> yes (wrist)']
- teams: [('1', 'offline', 'near'), ('2', 'offline', 'far')]
- **answer:** `NO_ACTION`

## Row 86: `sos` {}
- case V2 (virtual) P3 autopilot=False owner=op_brandt quiet=False open_q=None missed=0 q10=0
- watch: mode=BEACON body=still_long hr=88 trend=0 sos=False attn=False lang=en
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "en", "needs_human": false}
- history: ['09:30 snapshot body_state still -> still_long', '09:50 check ok']
- teams: [('1', 'free', 'near'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=V2, priority=1, reason=SOS, not yet contacted)`; `request_human(id=V2, reason=SOS, not yet contacted)`

## Row 90: `report` {"people": 1, "location_text": "basement flooded near the bridge in Insul", "conscious": ["yes"], "injury": ["leg"], "hazards": ["water"], "needs": ["boat"], "urgency": "high", "mentions_watch": null, "needs_human": false, "near_watches": ["7A1C"]}
- case R-3 (report) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=None body=None hr=None trend=None sos=None attn=None lang=None
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "de", "needs_human": false}
- history: []
- teams: [('3', 'free', 'near'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=R-3, priority=1, reason=urgent report)`; `request_human(id=R-3, reason=urgent report)`; `merge_reports(a=R-3, b=7A1C, reason=possible duplicate)`; `brief_team(team=3, text=Case R-3: 1 person in flooded basement near bridge in Insul, conscious, leg injury, water hazard, needs boat, near watch 7A1C., priority=1, id=R-3)`

## Row 90: `report` {"people": 1, "location_text": "basement flooded near the bridge in Insul", "conscious": ["yes"], "injury": ["leg"], "hazards": ["water"], "needs": ["boat"], "urgency": "high", "mentions_watch": null, "needs_human": false, "near_watches": ["7A1C"]}
- case R-3 (report) P3 autopilot=True owner=None quiet=False open_q=None missed=0 q10=0
- watch: mode=None body=None hr=None trend=None sos=None attn=None lang=None
- facts: {"trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown", "distress": "unknown", "lang": "de", "needs_human": false}
- history: []
- teams: [('3', 'free', 'near'), ('2', 'busy', 'near')]
- **answer:** `update_case(id=R-3, priority=1, reason=urgent report)`; `request_human(id=R-3, reason=urgent report)`; `merge_reports(a=R-3, b=7A1C, reason=possible duplicate)`; `brief_team(team=3, text=Case R-3: 1 person in flooded basement near bridge in Insul, conscious, leg injury, water hazard, needs boat, near watch 7A1C., priority=1, id=R-3)`

## Row 93: `check` {"result": "no_response"}
- case B3E9 (watch) P1 autopilot=True owner=None quiet=False open_q=None missed=2 q10=2
- watch: mode=LINKED body=still hr=112 trend=1 sos=False attn=False lang=None
- facts: {"trapped": "yes", "injury": ["leg"], "others_present": 0, "conscious": "yes", "distress": "med", "lang": null, "needs_human": false}
- history: ['14:20 ask ARE_YOU_TRAPPED -> yes (wrist)', '14:21 play HELP_COMING', '14:22 ask ARE_YOU_HURT -> yes (wrist)', '14:24 brief team 2 (approved)', '14:30 check no_response']
- teams: [('2', 'busy', 'near'), ('3', 'free', 'near')]
- **answer:** `request_human(id=B3E9, reason=not responding)`; `set_checkin(id=B3E9, minutes=1)`

## Row 98: `impact` {}
- case 7A1C (watch) P3 autopilot=False owner=op_weber quiet=False open_q=None missed=0 q10=2
- watch: mode=LINKED body=moving hr=96 trend=1 sos=False attn=False lang=de
- facts: {"trapped": "no", "injury": ["arm"], "others_present": 2, "conscious": "yes", "distress": "low", "lang": "de", "needs_human": false}
- history: ['14:10 ask ARE_YOU_TRAPPED -> no (touch)', '14:12 ask ARE_YOU_HURT -> yes (touch)', '14:15 check ok']
- teams: [('2', 'free', 'near'), ('1', 'busy', 'near')]
- **answer:** `update_case(id=7A1C, priority=1, reason=impact)`; `request_human(id=7A1C, reason=impact)`
