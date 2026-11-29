// CAIRN watch — mode state machine (§4), screen/overlay logic (§5), scripted autonomy (§11).
#pragma once
#include "core.h"

static void advApply();          // link.h: switch advert between DORMANT and beacon v1
static void displayPower(bool on);  // ui.h
static void histEvent(const char *ev, const char *v);  // history.h
static void talkStartPlayUrl(const String &url);       // talk.h
static void wakeScreen();        // ui.h

enum Ov { OV_NONE = 0, OV_ASK, OV_ASKSENT, OV_MSG, OV_TALK, OV_CONNECTING, OV_CONNECTED, OV_VERYCLOSE, OV_BATTLOW };
static int base = SC_HOME;            // SC_HOME or SC_SOS
static int ov = OV_NONE; static uint32_t ovAt = 0;
static bool checkOn = false, checkImpact = false, checkHalfPlayed = false; static uint32_t checkAt = 0; static int checkLastBeep = -1;
static bool stillArmed = true;
static String askId, askText; static int askMask = 3; static uint32_t askLastPlay = 0; static int askUnclearRun = 0; static int askPressed = 0;
static int sentAnswer = A_NONE;
static String msgKind = "TEAM", msgText; static uint32_t msgAt = 0;
static int talkMaxS = CLIP_MAX_S;
static bool forceScreenEvt = false;
static bool veryCloseShown = false, battLowShown = false;
static bool moveCheckOn = false; static uint32_t moveCheckAt = 0, lastMoveCheckAt = 0, lastSosPhraseAt = 0; static bool sosPhraseToggle = false;
static uint32_t bootHeldAt = 0;

struct OvReq { int type; String a, b; int mask; };
#define OVQ_N 6
static OvReq ovq[OVQ_N]; static int ovqN = 0;
static int ovPrio(int t) { return t == OV_ASK ? 3 : (t == OV_MSG || t == OV_TALK) ? 2 : 1; }

static int currentScreenId() {
  if (mode == M_DORMANT) return SC_OFF;
  if (checkOn) return SC_CHECK;
  switch (ov) {
    case OV_ASK: case OV_ASKSENT: return SC_ASK;
    case OV_MSG: return SC_MSG;
    case OV_TALK: return SC_TALK;
    case OV_CONNECTING: case OV_CONNECTED: return SC_CONNECTING;
    default: return base;
  }
}
static bool rescuerQuiet() { return millis() < rescuerQuietUntil; }

// ---------- modes ----------
static void setMode(int m, const char *reason) {
  if (m == mode) return;
  int old = mode; mode = (Mode)m;
  evt("mode,%s,%s", MODE_NAMES[m], reason);
  if (m == M_DORMANT) {
    audioStopAll(); ov = OV_NONE; ovqN = 0; checkOn = false; sosActive = false; moveCheckOn = false; base = SC_HOME;
    hrEnabled = false; imuSetRate(true); displayPower(false); forceScreenEvt = true;
  } else if (old == M_DORMANT) {
    sosCount = 0; missedCheckins = 0; needsAttention = false; veryCloseShown = false;
    hrEnabled = true; imuSetRate(false); lastMoveAt = millis(); stillArmed = true; displayPower(true); forceScreenEvt = true;
  }
  advApply();
}

// ---------- SOS / CHECK ----------
static void startSos(const char *reason, bool helpPhrase) {
  if (mode == M_DORMANT) setMode(M_RESCUE, "self_sos");
  checkOn = false;
  if (sosActive) return;
  sosActive = true; sosAt = millis(); sosCount++; base = SC_SOS; lastSosPhraseAt = millis(); lastMoveCheckAt = millis();
  evt("sos,%s", reason); histEvent("sos", reason);
  playTone(T_RISING); if (helpPhrase) playPhrase("HELP_COMING", false);
  wakeScreen(); forceScreenEvt = true;
}
static void cancelSos() {
  sosActive = false; base = SC_HOME; moveCheckOn = false; lastMoveAt = millis(); stillArmed = false;
  evt("sos_cancel"); playTone(T_FALLING); forceScreenEvt = true;
}
static void startCheck(bool impact) {
  if (mode == M_DORMANT) setMode(M_RESCUE, impact ? "self_fall" : "self_still");
  checkOn = true; checkImpact = impact; checkAt = millis(); checkHalfPlayed = false; checkLastBeep = -1;
  playPhrase("ARE_YOU_OK", false) || (playTone(T_CHIME), true);
  wakeScreen(); forceScreenEvt = true;
}
static void checkOk(int how) {
  checkOn = false; evt("check,ok"); playTone(T_OK); lastMoveAt = millis(); stillArmed = false;
  if (ov) ovAt = millis(); forceScreenEvt = true;
  (void)how;
}
static void checkTimeout() {
  missedCheckins++; needsAttention = true;
  if (checkImpact) { fallAt = millis(); impactPending = false; evt("fall,%.2f", impactMax60); }
  histEvent("check_timeout", "");
  checkOn = false; startSos("no_response", true);
  if (sosActive && base != SC_SOS) base = SC_SOS;
  forceScreenEvt = true;
}

// ---------- overlays ----------
static void openOverlay(const OvReq &r) {
  ov = r.type; ovAt = millis(); wakeScreen();
  switch (r.type) {
    case OV_ASK:
      askId = r.a; askText = r.b; askMask = r.mask; askUnclearRun = 0; askPressed = 0; askLastPlay = millis();
      if (!playPhrase(askId, false)) playTone(T_CHIME);
      break;
    case OV_MSG: msgKind = r.a; msgText = r.b; msgAt = millis(); if (msgKind != "PHRASE") playTone(T_CHIME); break;   // PLAY already chimed
    case OV_TALK: talkMaxS = r.mask; playTone(T_CHIME); if (r.a.length()) talkStartPlayUrl(r.a); break;
    case OV_CONNECTED: if (!everLinked) { everLinked = true; playPhrase("WE_HEARD_YOU", false); } break;
    case OV_VERYCLOSE: playPhrase("RESCUERS_CLOSE", false); break;
    default: break;
  }
}
// returns 0 opened now, 1 queued behind the current overlay, 2 dropped (queue full or dormant)
static int requestOverlay(int type, const String &a = "", const String &b = "", int mask = 0) {
  if (mode == M_DORMANT) return 2;
  OvReq r{type, a, b, mask};
  if (type == OV_CONNECTED && ov == OV_CONNECTING) { openOverlay(r); return 0; }
  if (ov == OV_NONE) { openOverlay(r); return 0; }
  // a PLAYURL clip replaces transient link screens and phrase text, like PLAY does
  if (type == OV_TALK && (ov == OV_CONNECTING || ov == OV_CONNECTED || ov == OV_VERYCLOSE || (ov == OV_MSG && msgKind == "PHRASE"))) { ov = OV_NONE; openOverlay(r); return 0; }
  // PLAY phrase text must show while its clip plays: it replaces transient link screens and an older phrase
  if (type == OV_MSG && a == "PHRASE" && (ov == OV_CONNECTING || ov == OV_CONNECTED || ov == OV_VERYCLOSE || (ov == OV_MSG && msgKind == "PHRASE"))) { ov = OV_NONE; openOverlay(r); return 0; }
  if (ovqN < OVQ_N) { ovq[ovqN++] = r; return 1; }
  return 2;
}
static void closeOverlay() {
  ov = OV_NONE; forceScreenEvt = true;
  if (!ovqN) return;
  int best = 0; for (int i = 1; i < ovqN; i++) if (ovPrio(ovq[i].type) > ovPrio(ovq[best].type)) best = i;
  OvReq r = ovq[best]; for (int i = best; i < ovqN - 1; i++) ovq[i] = ovq[i + 1]; ovqN--;
  if (r.type == OV_CONNECTED || r.type == OV_CONNECTING) { if (r.type == OV_CONNECTING && mode == M_LINKED) return; }
  openOverlay(r);
}
static String questionText(const String &id) {
  for (auto &q : Q_STRINGS) if (id == q.id) return q.text;
  String s = id; s.replace("_", " "); return s + "?";
}
static void askAnswer(int ans, int how) {
  lastAnswer = ans; lastAnswerMode = how; lastQuestionId = askId; answeredAt = millis();
  evt("answer,%s,%s,%s", askId.c_str(), ANSWER_NAMES[ans], how >= 0 ? ANSWER_MODE_NAMES[how] : "none");
  histEvent("answer", ANSWER_NAMES[ans]);
  if (ans == A_YES || ans == A_NO) { sentAnswer = ans; ov = OV_ASKSENT; ovAt = millis(); playTone(T_OK); }
  else closeOverlay();
}

// ---------- inputs from sense.h ----------
static bool answerGesturesActive() {
  if (mode == M_DORMANT) return false;
  return checkOn || moveCheckOn || (ov == OV_ASK && (askMask & 2));
}
static void onGesture(int g, float conf) {
  Serial.printf("DBG,gesture,%s,%.2f\n", GESTURE_NAMES[g], conf);
  wakeScreen();
  if (g == G_SHAKE) { if (!sosActive) startSos("shake", true); return; }
  if (checkOn) { if (g == G_YES) checkOk(AM_WRIST); else if (g == G_NO) { checkOn = false; startSos("wrist_no", true); } return; }
  if (ov == OV_ASK && (askMask & 2)) {
    if (g == G_YES) askAnswer(A_YES, AM_WRIST);
    else if (g == G_NO) askAnswer(A_NO, AM_WRIST);
    else if (++askUnclearRun >= 2) askAnswer(A_UNCLEAR, AM_WRIST);
    if (g != G_UNCLEAR) askUnclearRun = 0;
    return;
  }
  if (moveCheckOn) {
    moveCheckOn = false; lastAnswer = A_YES; lastAnswerMode = AM_WRIST; lastQuestionId = "MOVE_IF_HEAR"; answeredAt = millis();
    evt("answer,MOVE_IF_HEAR,yes,wrist"); histEvent("answer", "yes");
  }
}
static void onImpact(float g) {
  evt("impact,%.2f", g); impactAt = millis(); impactPending = true; histEvent("impact", "");
  if (mode == M_DORMANT) { startCheck(true); return; }
  if (!checkOn && !sosActive && ov == OV_NONE && base == SC_HOME) startCheck(true);
}

// ---------- per-frame logic (touch handled in ui.h) ----------
static void logicTick() {
  uint32_t now = millis();
  // BOOT 2 s -> SOS (any mode)
  if (digitalRead(BOOT_BTN) == LOW) { if (!bootHeldAt) bootHeldAt = now; if (!sosActive && now - bootHeldAt > BOOT_SOS_MS) { startSos("button", true); } }
  else bootHeldAt = 0;
  if (mode == M_DORMANT) return;
  if (stillMs() < 1000) stillArmed = true;
  if (!checkOn && !sosActive && ov == OV_NONE && base == SC_HOME && stillArmed && stillMs() > STILL_CHECK_S * 1000UL) {
    stillArmed = false; evt("still_long"); startCheck(false);
  }
  if (checkOn) {
    uint32_t el = now - checkAt;
    if (!checkHalfPlayed && el > CHECK_TIMEOUT_S * 500UL) { checkHalfPlayed = true; playPhrase("ARE_YOU_OK", false); }
    int left = (int)((CHECK_TIMEOUT_S * 1000UL - min(el, CHECK_TIMEOUT_S * 1000UL)) / 1000);
    if (left < 5 && left != checkLastBeep && !audioBusy()) { checkLastBeep = left; playTone(T_BEEP); }
    if (el > CHECK_TIMEOUT_S * 1000UL) checkTimeout();
    return;
  }
  switch (ov) {
    case OV_ASK:
      if (now - ovAt > ASK_TIMEOUT_S * 1000UL) {
        lastAnswer = A_UNCLEAR; lastAnswerMode = AM_NONE; lastQuestionId = askId;
        evt("answer,%s,unclear,none", askId.c_str()); histEvent("answer", "unanswered"); closeOverlay();
      } else if (now - askLastPlay > ASK_REPEAT_S * 1000UL) { askLastPlay = now; playPhrase(askId, false); }
      break;
    case OV_ASKSENT: if (now - ovAt > ANSWER_SENT_MS) closeOverlay(); break;
    case OV_MSG:
      if (msgKind == "PHRASE") { if (audioBusy()) msgAt = now; else if (now - msgAt > PHRASE_HOLD_MS) closeOverlay(); }   // text stays while the clip plays, then a short hold
      else if (now - ovAt > MSG_AUTOCLOSE_S * 1000UL) closeOverlay();
      break;
    case OV_CONNECTING: if (mode == M_LINKED) { ov = OV_NONE; openOverlay({OV_CONNECTED, "", "", 0}); } else if (now - ovAt > CONNECTING_TIMEOUT_MS) closeOverlay(); break;
    case OV_CONNECTED: if (now - ovAt > CONNECTED_SHOW_MS) closeOverlay(); break;
    case OV_VERYCLOSE: if (now - ovAt > VERYCLOSE_SHOW_MS) closeOverlay(); break;
    case OV_BATTLOW: if (now - ovAt > BATTLOW_SHOW_MS) closeOverlay(); break;
    default: break;
  }
  if (moveCheckOn) {
    if (lastMoveAt > moveCheckAt + 500) { onGesture(G_UNCLEAR, 0.4f); }   // any movement counts as yes (routes to the moveCheck branch)
    else if (now - moveCheckAt > MOVECHECK_WINDOW_S * 1000UL) {
      moveCheckOn = false; missedCheckins++; lastAnswer = A_NO; lastAnswerMode = AM_NONE; lastQuestionId = "MOVE_IF_HEAR";
      evt("answer,MOVE_IF_HEAR,no,none"); histEvent("answer", "no");
    }
  }
}

// ---------- scripted autonomy, 1 Hz (§11) ----------
static void autonomyTick() {
  uint32_t now = millis();
  if (mode == M_DORMANT) return;
  int b = battNow();
  if (b != 255 && b <= 10 && !battLowShown) { battLowShown = true; requestOverlay(OV_BATTLOW); }
  if (b == 255 || b > 12) battLowShown = false;
  if (!sosActive || rescuerQuiet()) return;
  if (now - lastSosPhraseAt > AUTO_PHRASE_SOS_S * 1000UL && !audioBusy() && ov == OV_NONE) {
    lastSosPhraseAt = now; sosPhraseToggle = !sosPhraseToggle; playPhrase(sosPhraseToggle ? "HELP_COMING" : "SAVE_ENERGY", false);
  }
  if (!moveCheckOn && bodyCls.label == BS_STILL_LONG && now - lastMoveCheckAt > AUTO_MOVECHECK_S * 1000UL && ov == OV_NONE) {
    lastMoveCheckAt = now; moveCheckOn = true; moveCheckAt = now + 4000;   // window starts after the phrase
    if (!playPhrase("MOVE_IF_HEAR", false)) moveCheckAt = now;
  }
}
