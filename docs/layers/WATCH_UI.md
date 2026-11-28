> **2026-11-28 decision: on-screen text is English only for now.** Ignore DE-specific notes below; they apply only if German is added later.

# Watch UI build spec (victim wristband)

Companion to `docs/layers/WATCH.md` §5. Visual reference: `diagrams/watch_ui/flows.html` (every screen at 1:1).
Target: Arduino_GFX canvas 368 x 448, built-in 5x7 font. Text size N = 6N x 8N px per char. All coordinates are `x,y,w,h` in panel px; text `y` is the top of the glyph cell.
Helper assumed: `ctext(y, N, colour, str)` draws centred at x = 184 - 3*N*len. Max chars per line inside the 16 px gutters (336 px): size 2 = 28, size 3 = 18, size 4 = 14, size 5 = 11, size 6 = 9, size 7 = 8.

## 1. Palette

| Token | Use | CSS | RGB565 |
|---|---|---|---|
| BLACK | background | #000000 | 0x0000 |
| WHITE | main text | #FFFFFF | 0xFFFF |
| GREY | secondary text, outlines | #8A8A8A | 0x8C51 |
| DGREY | dividers, empty bars, neutral buttons | #2A2A2A | 0x2945 |
| GREEN | OK, linked, very close | #00C853 | 0x064A |
| DGREEN | green button fill | #0B3D1E | 0x09E3 |
| AMBER | checking, low battery | #FFB300 | 0xFD80 |
| DAMBER | countdown track | #4A3300 | 0x4980 |
| RED | SOS, help, NO | #FF3B30 | 0xF9C6 |
| DRED | red button fill, SOS band | #6B0F0A | 0x6861 |
| CYAN | rescuer / info | #00D8FF | 0x06DF |
| DCYAN | cyan fill | #00343F | 0x01A7 |
| BLUE | official update | #2F7BFF | 0x2BDF |

Buttons are always: dark fill + 3 px bright outline (draw `fillRoundRect` bright, then inset dark by 3 px). Rule: colour never carries meaning alone; each colour comes with a word.

## 2. Shared elements

**Status bar (every screen except OFF), y 0-40**
| Element | Geometry | Style |
|---|---|---|
| Link dot | circle c(22,20) r5 | GREY beacon / CYAN near / GREEN linked |
| Link label | text (34,12) size 2 | same colour; `BEACON` / `RESCUER_NEAR` / `RESCUER_LINKED` |
| Device id | text (244,12) size 2, e.g. `#4DD0` | GREY; hidden if label > 16 chars (DE) |
| Battery | outline rrect (312,11,36,18) r3 GREY 2 px; nub (349,16,4,8); fill (315,14, 30*pct/100, 12) | GREEN > 20 %, AMBER 11-20 %, RED <= 10 % |
| Divider | line (16,40)-(352,40) | DGREY 2 px |

**Proximity strip, y 48-88** (HOME, CHECK, SOS)
- Unknown band, no link: outline rrect (16,48,336,40) r10 DGREY, text (28,60) size 2 GREY `YOUR SIGNAL IS ON` (new string, reassurance that the beacon works).
- Known band: rrect (16,48,336,40) r10 fill DCYAN (DGREEN for very_close), 2 px outline CYAN/GREEN.
  - 3 bars at x = 28, 40, 52, w 8, heights 10/18/26, bottom y = 80. Filled count: in_range 1, near 2, very_close 3; rest DGREY.
  - Label (72,60) size 2: `PROX_IN_RANGE` / `PROX_NEAR` / `PROX_VERY_CLOSE`.
  - Pulse: dot c(336,68) r5 solid; ring r grows 5 -> 14 and fades (draw in colour then DGREY). Period: in_range 2000 ms, near 1200 ms, very_close 600 ms.
- Never show a number.

**SOS band (on top of every overlay while SOS is active), y 48-76**: rrect (16,48,336,28) r8 DRED, outline RED 2 px, ctext(54, 2, RED, "SOS ACTIVE  m:ss"). Overlay content starts at y = 84.

**Bottom action zone, y 288-432**: all primary buttons live here (thumb-reachable, 144 px tall = ~12 mm). Nothing else is touchable above y 288 except overlay close buttons.

## 3. Screens

### OFF (DORMANT)
Panel sleep, brightness 0. Live inputs: BOOT 2 s -> SOS; `shake_sos` -> SOS; impact -> CHECK(IMPACT); ACTIVATE -> HOME. Touch off. On wake: draw the target screen first, then ramp brightness 0 -> 100 % over 400 ms (no white flash).

### HOME (RESCUE/LINKED idle)
| Element | Geometry | Style |
|---|---|---|
| Status + prox strip | §2 | |
| Heart | circles c(58,130) r14, c(86,130) r14, triangle (45,136)(99,136)(72,166) | RED; on each beat (period 60000/HR ms) draw RED for 150 ms, else DRED. No HR: DGREY, static |
| Heart rate | text (120,104) size 8, 2-3 digits or `--` | WHITE |
| `BPM` | text (224,152) size 2 | GREY |
| Motion dot | circle c(32,210) r8 | GREEN moving / AMBER still |
| Motion text | text (52,200) size 3: `MOVING` or `STILL m:ss` | GREEN / AMBER |
| Divider | line y 244 | DGREY |
| Hint | text (16,258) size 2 `NEED HELP? HOLD BELOW` | GREY |
| Help button | rrect (16,288,336,144) r28, DRED fill, RED outline 3 px | |
| Button text | ctext(312, 7, `HELP`), ctext(384, 3, `HOLD 3 s`) | WHITE |

Touch zone: help button rect. Hold behaviour: on finger down, button text switches to ctext(320,4,`KEEP`), ctext(360,4,`HOLDING`), ctext(400,2,`n s LEFT`); RED fill grows from x 19 with width 330*t/3000 (redraw each frame). Soft tick (short 1 kHz, 40 ms) at 1 s and 2 s. Release before 3 s: animate fill back to 0 over 200 ms, nothing sent. Finger sliding out of the rect counts as release. At 3 s -> SOS.
Live inputs: touch (button), BOOT 2 s, shake_sos, impact, still timer.

### CHECK (stillness or impact)
| Element | Geometry | Style |
|---|---|---|
| Amber frame (only when prox unknown) | rrect outline (4,44,360,400) r30, 3 px | AMBER |
| Title | ctext(100, 4, `ARE_YOU_OK`) | AMBER |
| Reason | ctext(140, 2, `NO_MOVEMENT` / `IMPACT`) | GREY |
| Countdown text | ctext(168, 2, `SENDING_HELP_IN` %d) | WHITE |
| Countdown bar | track rrect (16,192,336,12) r6 DAMBER; fill width 336*remaining/CHECK_TIMEOUT | AMBER |
| Wrist hint | ctext(220,2,`TWIST WRIST = OK`) AMBER; ctext(244,2,`HAND UP-DOWN = HELP`) RED | |
| OK button | rrect (16,288,336,144) r28 DGREEN, GREEN outline | |
| Button text | ctext(320,6,`IM_OK`) WHITE; ctext(384,2,`TAP  or  TWIST WRIST`) GREEN | |

Animation: bar updated every 250 ms (smooth); short beep each of the last 5 s. Plays `ARE_YOU_OK` on entry; repeat once at half time.
Inputs: tap anywhere in OK button (tap is fine here: a deliberate tap proves consciousness) -> HOME; `wrist_yes` -> HOME; `wrist_no` -> SOS; timeout -> SOS (`HELP_COMING`); shake_sos -> SOS. Wrist detection ON.

### SOS (base screen)
| Element | Geometry | Style |
|---|---|---|
| Status + prox strip | §2 | |
| Halo | circle outline c(184,180) r84, 2 px | DRED |
| Core | filled circle c(184,180), r = 64 +/- 6 | RED |
| `SOS` | ctext(160, 5) | WHITE |
| `HELP_REQUESTED` | ctext(276, 3) | WHITE |
| Time since | ctext(306, 2, `SENT m:ss AGO` / `SENT JUST NOW` for first 10 s) | GREY |
| Reassurance | ctext(334, 2, `YOU ARE NOT ALONE`) | GREEN |
| `STAY` | ctext(358, 2) | WHITE |
| Cancel hint | ctext(412, 2, `HOLD_CANCEL`) | GREY |

Animation: core radius `64 + 6*sin(2*pi*t/2000)` (2 s period = calm breathing pace, no strobe, no colour flashing). Clear only the 168x168 box around the circle each frame. Time text redraws once per second.
Cancel: hold anywhere 3 s. Shows track rrect (16,392,336,12) r6 DGREY with WHITE fill growing over 3 s, text ctext(414,2,`KEEP HOLDING TO CANCEL`). Release = abort. On cancel -> HOME and `EVT,sos_cancel`.
Dimming: after 30 s without touch, brightness 25 %; any touch, gesture or incoming overlay -> 100 %. The first touch after dimming only wakes (it never starts a cancel).
Live: touch (hold), wrist detection off except during `MOVE_IF_HEAR` check, all rescuer commands.

### CONNECTING / CONNECTED (transient full screen)
CONNECTING: 3 dots c(136/184/232, 190) r14 CYAN; the bright one steps every 400 ms (others at 55 % and 25 %: use DCYAN mix 0x0475 and 0x01A7). ctext(260,3,CYAN,`RESCUER NEARBY`), ctext(300,3,WHITE,`CONNECTING...`), ctext(360,2,GREY,`keep still, all is ok`). No input. Max 15 s, then back to base.
CONNECTED: circle c(184,180) r76 GREEN, check mark = thick lines (144,182)-(172,212)-(226,148) 14 px (draw as 7 offset 2 px lines). ctext(288,3,`RESCUE TEAM`), ctext(320,4,GREEN,`CONNECTED`), ctext(376,2,`YOU ARE NOT ALONE`). Plays `WE_HEARD_YOU`. 4 s then base screen.

### VERY CLOSE takeover (first entry to very_close only)
rrect (4,44,360,400) r30 DGREEN, GREEN 4 px outline. Bars (136,150,24,40), (172,120,24,70), (208,90,24,100) GREEN. ctext(222,5,`RESCUERS`), ctext(270,4,GREEN,`VERY CLOSE`), ctext(336,3,AMBER,`KNOCK OR SHOUT`), ctext(376,2,`when you hear them`). Plays `RESCUERS_CLOSE`. 6 s or tap -> base.

### ASK (overlay)
| Element | Geometry | Style |
|---|---|---|
| SOS band | §2 (if SOS active) | |
| `QUESTION` | text (16,88) size 2 | CYAN |
| Question | up to 3 lines, ctext(116 + 44*i, 4); use size 3 if a line > 14 chars | WHITE |
| Hint | ctext(232, 2, `tap, or move your wrist`) | GREY |
| YES | rrect (16,288,164,144) r24 DGREEN, GREEN outline; ctext(318,5,`YES`, cx 98); ctext(380,2,GREEN,`twist`, cx 98) | |
| NO | rrect (188,288,164,144) r24 DRED, RED outline; ctext(318,5,`NO`, cx 270); ctext(380,2,RED,`up-down`, cx 270) | |

The gesture label sits inside its button, so the gesture is learned by looking at the answer.
Touch: press highlights the button (fill bright colour); answer counts on release inside the same button after >= 150 ms (rejects brushes). 16 px dead gap between buttons (x 180-188) is ignored. Wrist detection ON (first non-unclear gesture). Question clip repeats every 20 s; after 60 s without answer -> `unanswered`, return to base.
ANSWER SENT (2 s): circle c(184,200) r72 GREEN or RED, white check, ctext(296,5,`YES`/`NO`), ctext(348,3,`ANSWER SENT`), ctext(384,2,GREY,`thank you`). Then return to base.

### MSG (overlay)
Header rrect (16,84,336,36) r10: team = DCYAN fill CYAN outline + ctext(94,2,CYAN,`FROM_TEAM`); official = BLACK fill BLUE outline + ctext(94,2,BLUE,`OFFICIAL`). Body: size 3 word-wrapped at 18 chars, lines at y = 136 + 34*i, max 6 lines (longer text: size 2, 28 chars, 24 px pitch, max 9). Age text (16,344) size 2 GREY. Close button rrect (16,384,336,48) r16 DGREY, ctext(400,2,`TAP TO CLOSE`). Chime before showing. Touch: close button only (prevents closing by accident while reading). Auto-return after 120 s; the last message can be reopened by a tap on the SOS band (nice-to-have).

### TALK (overlay, opened by rescuer)
- Idle: ctext(92,3,CYAN,`HOLD_TO_TALK`); circle c(184,256) r112 DCYAN, CYAN 4 px outline; mic icon (rrect (168,208,32,56) r16 WHITE + U-shaped stand from lines). Close: rrect (312,388,40,40) r12 DGREY with `X`, text (184 centred,400) `tap X to close`.
- Recording (finger down in circle): circle DRED/RED, title `RECORDING` RED; 7 level bars x = 88 + 28*i, w 16, centred y 376, height from mic RMS (update every 50 ms); progress track (16,404,336,12) fills RED over 8 s; text size 1 at y 424 `n s left - let go to send`. Release or 8 s -> send. Recording < 500 ms is discarded (accidental tap).
- Sent (2 s): green check circle c(184,210) r72, ctext(310,4,GREEN,`SENT`), ctext(354,2,`They will listen`), ctext(380,2,GREY,`to your message`).
- Playing: header as MSG team; ctext(144,3,`PLAYING`); 22 bars x = 30 + 14*i, w 8, heights from clip envelope (precompute 22 peaks), CYAN for played part, DGREY rest; progress (16,320,336,12); `0:03 / 0:07` at y 344; button (16,384,336,48) `HOLD TO REPLY`. Chime first.

### BATTERY LOW notice (once at <= 10 %)
Battery outline rrect (104,120,148,76) r12 RED 6 px, nub (254,144,14,28), fill (114,130,18,56). ctext(232,4,AMBER,`BATTERY LOW`), ctext(280,2,`YOUR SIGNAL STAYS ON`), ctext(308,2,GREY,`screen will dim`), close button as MSG. 8 s or tap -> base. Below 10 %: max brightness 50 %, dim after 15 s.

## 4. Inputs live per screen

| Screen | Touch | Wrist yes/no | shake_sos | BOOT 2 s | Impact |
|---|---|---|---|---|---|
| OFF | no | no | yes | yes | yes |
| HOME | hold button | no | yes | yes | yes |
| CHECK | tap OK | yes | yes | yes | ignored |
| SOS | hold anywhere 3 s | only during MOVE_IF_HEAR | ignored (already SOS) | ignored | logged only |
| ASK | tap YES/NO | yes | yes (-> SOS under overlay) | yes | logged |
| MSG / TALK / notices | buttons | no | yes | yes | logged |
| CONNECTING / CONNECTED | no | no | yes | yes | logged |

## 5. Transition table

| From | Trigger | To | Sound |
|---|---|---|---|
| OFF | impact > 2.8 g | CHECK (IMPACT) | chime + ARE_YOU_OK |
| OFF | ACTIVATE / ARM | HOME | chime |
| OFF, any | BOOT 2 s or shake 3 s | SOS | rising tone + HELP_COMING |
| HOME | still > STILL_CHECK_MS, or impact | CHECK | chime + ARE_YOU_OK |
| HOME | hold button 3 s | SOS | rising tone |
| CHECK | tap OK / wrist_yes | HOME | short low "ok" tone |
| CHECK | wrist_no / timeout | SOS | rising tone + HELP_COMING |
| SOS | hold 3 s | HOME | falling tone |
| HOME/SOS | link connecting | CONNECTING | none |
| CONNECTING | linked | CONNECTED (4 s) -> base | WE_HEARD_YOU |
| CONNECTING | 15 s, no link | base | none |
| base | first very_close | VERY CLOSE (6 s) -> base | RESCUERS_CLOSE |
| base | ASK | ASK -> ANSWER SENT (2 s) -> base | chime + question |
| base | SHOW,TEAM / SHOW,OFFICIAL | MSG -> base on close | chime |
| base | TALK / clip | TALK -> base on X | chime |
| any | battery <= 10 % first time | BATTERY LOW (8 s) | none |

"base" = SOS if SOS is active, else HOME. Overlays queue (one at a time; ASK beats MSG beats notices). An SOS triggered under an overlay sets the SOS band immediately; the overlay stays.

## 6. Frame loop (keeps it a few hours of work)
- 20 fps canvas flush (HARDWARE.md). Each screen = `draw<Screen>(state, t)` that redraws fully; screens are simple enough that full redraw at 20 fps is fine.
- One `ui_state` struct: base (HOME/SOS), overlay (NONE/ASK/MSG/TALK/CONNECT/NOTICE), overlay deadline, touch hold start, prox band, last beat ms.
- One touch handler per screen with rect hit tests; holds use `millis()` from finger down.
- Strings from a `str(key)` table keyed by `lang`; layout must not depend on language except wrap.

## 7. Rationale
- **One meaning per colour, one action per screen.** Panic shrinks attention; each screen asks for at most one decision, with the answer area always in the same place (bottom 144 px).
- **Asymmetric friction.** Asking for help is one long hold (3 s, with visible fill and ticks) so pocket/rubble touches do not send it; cancelling SOS needs the same hold. Saying "I'm OK" is a single tap, because a deliberate tap already shows the person is conscious. YES/NO need press+release in the same button.
- **No touch needed.** Every decision screen names its wrist gesture inside the button it replaces, and the audio says it too. Silence is also an answer: CHECK times out to SOS.
- **Calm motion.** The SOS pulse breathes at 2 s, never flashes. Progress is always shown (countdown bar, hold fill, time since sent), so the person sees that something is happening.
- **Reassurance without promises.** `YOU ARE NOT ALONE`, `YOUR SIGNAL IS ON`, and proximity bands that only go up after 5 s of strength. No ETAs, no metres.
- **AMOLED and power.** Black background, small lit areas, dimming after 30 s in SOS.
- **Font.** The 5x7 font is legible at size >= 2 but blocky. Later: a U8g2 bold sans (e.g. `u8g2_font_helvB24`) for the 3-4 large words would help elderly readers and allow real umlauts.

## 8. Recommended changes to WATCH.md (not applied)
1. §6.4 says wrist gestures are active only in ASK, but §5 CHECK uses `wrist_yes` / `wrist_no`. Add CHECK to the list of screens where wrist detection is active.
2. Appendix B: add strings `YOUR_SIGNAL_ON` (YOUR SIGNAL IS ON / IHR SIGNAL IST AN), `NOT_ALONE` (YOU ARE NOT ALONE / SIE SIND NICHT ALLEIN), `SENT_AGO` (SENT %s AGO / VOR %s GESENDET), `HELP` + `HOLD_3S` (HELP / HILFE, HOLD 3 s / 3 s HALTEN), `KEEP_HOLDING`, `TWIST_OK` / `UPDOWN_HELP`, `TAP_CLOSE`, `ANSWER_SENT`, `RECORDING`, `SENT`, `PLAYING`, `HOLD_REPLY`, `KNOCK_SHOUT`, `BATTERY_LOW`, `SIGNAL_STAYS_ON`, plus one screen string per question ID (`ARE_YOU_TRAPPED` -> "ARE YOU TRAPPED?" etc.).
3. Appendix B: shorten DE strings that overflow 28 chars at size 2 or 18 at size 3: `PROX_IN_RANGE` -> `TEAM IN REICHWEITE`, `HOLD_FOR_HELP` -> `HILFE: 3 s HALTEN`, `IM_OK` -> `MIR GEHT ES GUT` at size 3 (too long for size 6; or `GUT` at size 6 with `MIR GEHT ES GUT` below), `WRIST_HINT` split into two lines.
4. §5 HOME: replace one-line `HOLD FOR HELP` with big `HELP` + `HOLD 3 s` and a live hold fill; add a HOME `NEED HELP? HOLD BELOW` hint.
5. §5: define the SOS band on overlays, the VERY CLOSE takeover (6 s), the ANSWER SENT confirmation (2 s), the BATTERY LOW notice, and SOS dimming (25 % after 30 s, first touch only wakes).
6. §5 ASK: define the ASK timeout (60 s -> `unanswered`) and question repeat (20 s); answer on release after >= 150 ms.
7. §5 TALK: say who opens it (rescuer command) and how it closes (X button); discard recordings < 500 ms.
8. §5 CONNECTING: 15 s timeout back to base; CONNECTED shown 4 s.
9. Overlay priority/queue: ASK > MSG > notices; never stack two overlays.
