// CAIRN watch — screens and touch, built to docs/layers/WATCH_UI.md (layout) + WATCH.md §5 (behaviour).
#pragma once
#include "core.h"
#include <Arduino_GFX_Library.h>

// ---------- palette (WATCH_UI §1) ----------
#define BLACK 0x0000
#define WHITE 0xFFFF
#define GREY 0x8C51
#define DGREY 0x2945
#define GREEN 0x064A
#define DGREEN 0x09E3
#define AMBER 0xFD80
#define DAMBER 0x4980
#define RED 0xF9C6
#define DRED 0x6861
#define CYAN 0x06DF
#define DCYAN 0x01A7
#define MCYAN 0x0475
#define BLUE 0x2BDF

Arduino_DataBus *bus = new Arduino_ESP32QSPI(12, 11, 4, 5, 6, 7);
Arduino_CO5300 *panel = new Arduino_CO5300(bus, -1, 0, LCD_W, LCD_H, 0, 0, 0, 0);
Arduino_Canvas *gfx = new Arduino_Canvas(LCD_W, LCD_H, panel);

static int linkIndicator();   // link.h: 0 beacon, 1 near, 2 linked
static bool displayOn = true; static uint32_t wakeAt = 0, lastInteractAt = 0; static bool dimmed = false, wakeOnlyTouch = false;
static void wakeScreen() { lastInteractAt = millis(); if (dimmed) { dimmed = false; } }
static void displayPower(bool on) {
  if (on == displayOn) return;
  displayOn = on;
  if (on) { panel->displayOn(); wakeAt = millis(); lastInteractAt = millis(); }
  else { panel->setBrightness(0); panel->displayOff(); }
}

// ---------- drawing helpers ----------
static void ctextAt(int cx, int y, int N, uint16_t col, const char *s) { gfx->setTextSize(N); gfx->setTextColor(col); gfx->setCursor(cx - 3 * N * (int)strlen(s), y); gfx->print(s); }
static void ctext(int y, int N, uint16_t col, const char *s) { ctextAt(184, y, N, col, s); }
static void text(int x, int y, int N, uint16_t col, const char *s) { gfx->setTextSize(N); gfx->setTextColor(col); gfx->setCursor(x, y); gfx->print(s); }
static void button(int x, int y, int w, int h, int r, uint16_t bright, uint16_t dark, bool pressedFill = false) {
  gfx->fillRoundRect(x, y, w, h, r, bright);
  if (!pressedFill) gfx->fillRoundRect(x + 3, y + 3, w - 6, h - 6, max(1, r - 3), dark);
}
static void thickRRect(int x, int y, int w, int h, int r, int t, uint16_t c) { for (int i = 0; i < t; i++) gfx->drawRoundRect(x + i, y + i, w - 2 * i, h - 2 * i, max(1, r - i), c); }
static void thickLine(int x0, int y0, int x1, int y1, uint16_t c) { for (int d = -6; d <= 6; d += 2) { gfx->drawLine(x0 + d / 2, y0 - d / 2, x1 + d / 2, y1 - d / 2, c); gfx->drawLine(x0, y0 + d, x1, y1 + d, c); } }
// word wrap into at most maxLines lines of maxChars; returns line count or -1 if it does not fit
static int wrapLines(const String &s, int maxChars, int maxLines, String *out) {
  int n = 0; String line, word;
  for (unsigned i = 0; i <= s.length(); i++) {
    char c = i < s.length() ? s[i] : ' ';
    if (c == ' ' || c == '\n') {
      if (word.length() > (unsigned)maxChars) return -1;
      if (word.length()) {
        if (line.length() + word.length() + (line.length() ? 1 : 0) > (unsigned)maxChars) { if (n >= maxLines) return -1; out[n++] = line; line = ""; }
        if (line.length()) line += ' '; line += word;
      }
      word = "";
      if (c == '\n' && line.length()) { if (n >= maxLines) return -1; out[n++] = line; line = ""; }
    } else word += c;
  }
  if (line.length()) { if (n >= maxLines) return -1; out[n++] = line; }
  return n;
}

// ---------- shared elements (§2) ----------
static void statusBar() {
  int li = linkIndicator(); uint16_t c = li == 2 ? GREEN : li == 1 ? CYAN : GREY;
  gfx->fillCircle(22, 20, 5, c);
  text(34, 12, 2, c, li == 2 ? S_RESCUER_LINKED : li == 1 ? S_RESCUER_NEAR : S_BEACON);
  char b[8]; snprintf(b, sizeof b, "#%s", id4); text(244, 12, 2, GREY, b);
  gfx->drawRoundRect(312, 11, 36, 18, 3, GREY); gfx->drawRoundRect(313, 12, 34, 16, 3, GREY);
  gfx->fillRect(349, 16, 4, 8, GREY);
  int p = battNow();
  if (p != 255) { uint16_t bc = p > 20 ? GREEN : p > 10 ? AMBER : RED; gfx->fillRect(315, 14, 30 * p / 100, 12, bc); }
  gfx->fillRect(16, 39, 336, 2, DGREY);
}
static void proxStrip() {
  if (proxBand == PB_UNKNOWN) {
    gfx->drawRoundRect(16, 48, 336, 40, 10, DGREY);
    text(28, 60, 2, GREY, S_YOUR_SIGNAL_ON);
    return;
  }
  bool vc = proxBand == PB_VERY_CLOSE; uint16_t fg = vc ? GREEN : CYAN;
  gfx->fillRoundRect(16, 48, 336, 40, 10, fg); gfx->fillRoundRect(18, 50, 332, 36, 9, vc ? DGREEN : DCYAN);
  int filled = proxBand; const int hs[3] = {10, 18, 26};
  for (int i = 0; i < 3; i++) gfx->fillRect(28 + 12 * i, 80 - hs[i], 8, hs[i], i < filled ? fg : DGREY);
  text(72, 60, 2, WHITE, proxBand == PB_IN_RANGE ? S_PROX_IN_RANGE : proxBand == PB_NEAR ? S_PROX_NEAR : S_PROX_VERY_CLOSE);
  uint32_t per = proxBand == PB_IN_RANGE ? 2000 : proxBand == PB_NEAR ? 1200 : 600;
  float t = (millis() % per) / (float)per;
  gfx->drawCircle(336, 68, 5 + (int)(9 * t), t < 0.6f ? fg : DGREY);
  gfx->fillCircle(336, 68, 5, fg);
}
static void sosBand() {
  if (!sosActive) return;
  gfx->fillRoundRect(16, 48, 336, 28, 8, RED); gfx->fillRoundRect(18, 50, 332, 24, 7, DRED);
  char t[12], b[32]; fmtMSS(t, sizeof t, millis() - sosAt); snprintf(b, sizeof b, S_SOS_ACTIVE, t);
  ctext(54, 2, RED, b);
}
static void heartShape(uint16_t c) {
  gfx->fillCircle(58, 130, 14, c); gfx->fillCircle(86, 130, 14, c); gfx->fillTriangle(45, 136, 99, 136, 72, 166, c);
}
static void checkMark(int cx, int cy, float s) {
  thickLine(cx - (int)(40 * s), cy + (int)(2 * s), cx - (int)(12 * s), cy + (int)(32 * s), WHITE);
  thickLine(cx - (int)(12 * s), cy + (int)(32 * s), cx + (int)(42 * s), cy - (int)(32 * s), WHITE);
}

// ---------- HOME ----------
static bool homeHold = false; static uint32_t homeHoldAt = 0, homeReleaseAt = 0; static float homeReleaseFrom = 0; static int homeTicks = 0;
static void drawHome() {
  statusBar(); proxStrip();
  int hr = hrNow();
  uint16_t hc = DGREY;
  if (hr > 0) { static uint32_t lastBeat = 0; uint32_t per = 60000 / max(30, hr); if (millis() - lastBeat >= per) lastBeat = millis(); hc = millis() - lastBeat < 150 ? RED : DRED; }
  heartShape(hc);
  char b[24]; if (hr > 0) snprintf(b, sizeof b, "%d", hr); else snprintf(b, sizeof b, "--");
  text(120, 104, 8, WHITE, b); text(224, 152, 2, GREY, S_BPM);
  bool moving = stillMs() < 3000; uint16_t mc = moving ? GREEN : AMBER;
  gfx->fillCircle(32, 210, 8, mc);
  if (moving) text(52, 200, 3, mc, S_MOVING); else { char d[12]; fmtMSS(d, sizeof d, stillMs()); snprintf(b, sizeof b, S_STILL, d); text(52, 200, 3, mc, b); }
  gfx->fillRect(16, 243, 336, 2, DGREY);
  text(16, 258, 2, GREY, S_NEED_HELP_HINT);
  button(16, 288, 336, 144, 28, RED, DRED);
  float f = 0;
  if (homeHold) f = min(1.f, (millis() - homeHoldAt) / (float)HOLD_SOS_MS);
  else if (homeReleaseAt && millis() - homeReleaseAt < 200) f = homeReleaseFrom * (1 - (millis() - homeReleaseAt) / 200.f);
  if (f > 0) gfx->fillRoundRect(19, 291, (int)(330 * f), 138, 25, RED);
  if (homeHold) {
    ctext(320, 4, WHITE, S_KEEP); ctext(360, 4, WHITE, S_HOLDING);
    int left = (int)ceilf((HOLD_SOS_MS - min<uint32_t>(HOLD_SOS_MS, millis() - homeHoldAt)) / 1000.f); snprintf(b, sizeof b, S_S_LEFT, left); ctext(400, 2, WHITE, b);
  } else { ctext(312, 7, WHITE, S_HELP); ctext(384, 3, WHITE, S_HOLD_3S); }
}
static void touchHome() {
  bool in = tDown && inRect(tX, tY, 16, 288, 336, 144);
  if (!homeHold && pressed() && in) { homeHold = true; homeHoldAt = millis(); homeTicks = 0; }
  if (homeHold && !in) { homeHold = false; homeReleaseAt = millis(); homeReleaseFrom = min(1.f, (millis() - homeHoldAt) / (float)HOLD_SOS_MS); return; }
  if (homeHold) {
    uint32_t h = millis() - homeHoldAt;
    if (h >= 1000 && homeTicks < 1) { homeTicks = 1; playTone(T_TICK); }
    if (h >= 2000 && homeTicks < 2) { homeTicks = 2; playTone(T_TICK); }
    if (h >= HOLD_SOS_MS) { homeHold = false; startSos("touch", false); }
  }
}

// ---------- CHECK ----------
static void drawCheck() {
  statusBar();
  if (proxBand == PB_UNKNOWN) thickRRect(4, 44, 360, 400, 30, 3, AMBER); else proxStrip();
  ctext(100, 4, AMBER, S_ARE_YOU_OK);
  ctext(140, 2, GREY, checkImpact ? S_IMPACT : S_NO_MOVEMENT);
  uint32_t el = min<uint32_t>(millis() - checkAt, CHECK_TIMEOUT_S * 1000UL); uint32_t rem = CHECK_TIMEOUT_S * 1000UL - el;
  char b[32]; snprintf(b, sizeof b, S_SENDING_HELP_IN, (int)((rem + 999) / 1000)); ctext(168, 2, WHITE, b);
  gfx->fillRoundRect(16, 192, 336, 12, 6, DAMBER);
  uint32_t q = (rem / 250) * 250; int w = 336 * q / (CHECK_TIMEOUT_S * 1000UL); if (w > 0) gfx->fillRoundRect(16, 192, w, 12, 6, AMBER);
  ctext(220, 2, AMBER, S_TWIST_OK); ctext(244, 2, RED, S_UPDOWN_HELP);
  button(16, 288, 336, 144, 28, GREEN, DGREEN, tDown && inRect(tX, tY, 16, 288, 336, 144));
  ctext(320, 6, WHITE, S_IM_OK); ctext(384, 2, GREEN, S_TAP_OR_TWIST);
}
static void touchCheck() { if (released() && inRect(tX, tY, 16, 288, 336, 144)) checkOk(AM_TOUCH); }

// ---------- SOS ----------
static bool sosHold = false; static uint32_t sosHoldAt = 0;
static void drawSos() {
  statusBar(); proxStrip();
  gfx->drawCircle(184, 180, 84, DRED); gfx->drawCircle(184, 180, 83, DRED);
  int r = 64 + (int)(6 * sinf(2 * PI * (millis() % 2000) / 2000.f));
  gfx->fillCircle(184, 180, r, RED);
  ctext(160, 5, WHITE, S_SOS);
  ctext(276, 3, WHITE, S_HELP_REQUESTED);
  char t[12], b[40]; uint32_t since = millis() - sosAt;
  if (since < 10000) snprintf(b, sizeof b, S_SENT_JUST_NOW); else { fmtMSS(t, sizeof t, (since / 1000) * 1000); snprintf(b, sizeof b, S_SENT_AGO, t); }
  ctext(306, 2, GREY, b);
  ctext(334, 2, GREEN, S_NOT_ALONE);
  ctext(358, 2, WHITE, S_STAY);
  if (sosHold) {
    float f = min(1.f, (millis() - sosHoldAt) / (float)HOLD_CANCEL_MS);
    gfx->fillRoundRect(16, 392, 336, 12, 6, DGREY); gfx->fillRoundRect(16, 392, max(12, (int)(336 * f)), 12, 6, WHITE);
    ctext(414, 2, WHITE, S_KEEP_HOLDING_CANCEL);
  } else ctext(412, 2, GREY, S_HOLD_CANCEL);
}
static void touchSos() {
  if (pressed() && tDownAt > sosAt + 300 && !wakeOnlyTouch) { sosHold = true; sosHoldAt = millis(); }
  if (!tDown) sosHold = false;
  if (sosHold && millis() - sosHoldAt >= HOLD_CANCEL_MS) { sosHold = false; cancelSos(); }
}

// ---------- CONNECTING / CONNECTED ----------
static void drawConnecting() {
  statusBar();
  int step = (millis() / 400) % 3; const uint16_t lv[3] = {CYAN, MCYAN, DCYAN};
  for (int i = 0; i < 3; i++) gfx->fillCircle(136 + 48 * i, 190, 14, lv[(i - step + 3) % 3]);
  ctext(260, 3, CYAN, S_RESCUER_NEARBY); ctext(300, 3, WHITE, S_CONNECTING2); ctext(360, 2, GREY, S_KEEP_STILL);
}
static void drawConnected() {
  statusBar();
  gfx->fillCircle(184, 180, 76, GREEN);
  thickLine(144, 182, 172, 212, WHITE); thickLine(172, 212, 226, 148, WHITE);
  ctext(288, 3, WHITE, S_RESCUE_TEAM); ctext(320, 4, GREEN, S_CONNECTED2); ctext(376, 2, WHITE, S_NOT_ALONE);
}

// ---------- VERY CLOSE ----------
static void drawVeryClose() {
  statusBar();
  gfx->fillRoundRect(4, 44, 360, 400, 30, DGREEN); thickRRect(4, 44, 360, 400, 30, 4, GREEN);
  gfx->fillRect(136, 150, 24, 40, GREEN); gfx->fillRect(172, 120, 24, 70, GREEN); gfx->fillRect(208, 90, 24, 100, GREEN);
  ctext(222, 5, WHITE, S_RESCUERS); ctext(270, 4, GREEN, S_VERY_CLOSE); ctext(336, 3, AMBER, S_KNOCK_SHOUT); ctext(376, 2, WHITE, S_WHEN_HEAR);
}

// ---------- ASK + ANSWER SENT ----------
static void drawAsk() {
  statusBar(); sosBand();
  text(16, 88, 2, CYAN, S_QUESTION);
  String L[3]; int n = wrapLines(askText, 14, 3, L);
  if (n >= 0) { for (int i = 0; i < n; i++) ctext(116 + 44 * i, 4, WHITE, L[i].c_str()); }
  else { String M[4]; n = wrapLines(askText, 18, 4, M); if (n < 0) n = 0; for (int i = 0; i < n; i++) ctext(116 + 30 * i, 3, WHITE, M[i].c_str()); }
  ctext(232, 2, GREY, (askMask & 2) ? S_ASK_HINT : "");
  bool pY = askPressed == 1 && tDown, pN = askPressed == 2 && tDown;
  button(16, 288, 164, 144, 24, GREEN, DGREEN, pY); ctextAt(98, 318, 5, WHITE, S_YES); if (askMask & 2) ctextAt(98, 380, 2, pY ? WHITE : GREEN, S_TWIST);
  button(188, 288, 164, 144, 24, RED, DRED, pN); ctextAt(270, 318, 5, WHITE, S_NO); if (askMask & 2) ctextAt(270, 380, 2, pN ? WHITE : RED, S_UPDOWN);
}
static void touchAsk() {
  if (!(askMask & 1)) return;
  if (pressed()) askPressed = inRect(tX, tY, 16, 288, 164, 144) ? 1 : inRect(tX, tY, 188, 288, 164, 144) ? 2 : 0;
  if (released() && askPressed) {
    int inBtn = inRect(tX, tY, 16, 288, 164, 144) ? 1 : inRect(tX, tY, 188, 288, 164, 144) ? 2 : 0;
    if (inBtn == askPressed && millis() - tDownAt >= ANSWER_MIN_PRESS_MS) askAnswer(askPressed == 1 ? A_YES : A_NO, AM_TOUCH);
    askPressed = 0;
  }
}
static void drawAskSent() {
  statusBar(); sosBand();
  bool y = sentAnswer == A_YES;
  gfx->fillCircle(184, 200, 72, y ? GREEN : RED); checkMark(184, 196, 1.0f);
  ctext(296, 5, WHITE, y ? S_YES : S_NO); ctext(348, 3, WHITE, S_ANSWER_SENT); ctext(384, 2, GREY, S_THANK_YOU);
}

// ---------- MSG ----------
static void drawMsg() {
  statusBar(); sosBand();
  bool team = msgKind != "OFFICIAL";
  if (team) { gfx->fillRoundRect(16, 84, 336, 36, 10, CYAN); gfx->fillRoundRect(18, 86, 332, 32, 9, DCYAN); ctext(94, 2, CYAN, S_FROM_TEAM); }
  else { gfx->drawRoundRect(16, 84, 336, 36, 10, BLUE); gfx->drawRoundRect(17, 85, 334, 34, 9, BLUE); ctext(94, 2, BLUE, S_OFFICIAL); }
  String L[9]; int n = wrapLines(msgText, 18, 6, L);
  if (n >= 0) for (int i = 0; i < n; i++) ctext(136 + 34 * i, 3, WHITE, L[i].c_str());
  else { n = wrapLines(msgText, 28, 9, L); if (n < 0) { n = 0; ctext(136, 2, WHITE, msgText.substring(0, 28).c_str()); } for (int i = 0; i < n; i++) ctext(136 + 24 * i, 2, WHITE, L[i].c_str()); }
  if (msgKind == "PHRASE") { gfx->fillRoundRect(16, 384, 336, 48, 16, tDown && inRect(tX, tY, 16, 384, 336, 48) ? GREY : DGREY); ctext(400, 2, WHITE, S_TAP_CLOSE); return; }
  char t[12], b[32]; uint32_t age = millis() - msgAt;
  if (age < 10000) snprintf(b, sizeof b, S_SENT_JUST_NOW); else { fmtMSS(t, sizeof t, age); snprintf(b, sizeof b, S_SENT_AGO, t); }
  text(16, 344, 2, GREY, b);
  gfx->fillRoundRect(16, 384, 336, 48, 16, tDown && inRect(tX, tY, 16, 384, 336, 48) ? GREY : DGREY); ctext(400, 2, WHITE, S_TAP_CLOSE);
}
static void touchMsg() { if (released() && inRect(tX, tY, 16, 384, 336, 48) && millis() - ovAt > 500) { if (msgKind != "PHRASE") evt("msg_read"); closeOverlay(); } }

// ---------- BATTERY LOW ----------
static void drawBattLow() {
  statusBar();
  thickRRect(104, 120, 148, 76, 12, 6, RED); gfx->fillRect(254, 144, 14, 28, RED); gfx->fillRect(114, 130, 18, 56, RED);
  ctext(232, 4, AMBER, S_BATTERY_LOW); ctext(280, 2, WHITE, S_SIGNAL_STAYS_ON); ctext(308, 2, GREY, S_SCREEN_DIM);
  gfx->fillRoundRect(16, 384, 336, 48, 16, DGREY); ctext(400, 2, WHITE, S_TAP_CLOSE);
}

// ---------- TALK (state lives in talk.h) ----------
static void drawTalk();
static void touchTalk();

// ---------- frame ----------
static int lastScreenEvt = -1;
static void uiFrame() {
  if (mode == M_DORMANT) return;   // panel off
  // brightness: wake ramp 400 ms, SOS dims to 25 % after 30 s without touch, battery <= 10 % caps at 50 %
  if (tDown || pressed()) {
    if (dimmed && pressed()) wakeOnlyTouch = true;
    dimmed = false; lastInteractAt = millis();
  }
  if (!tDown) wakeOnlyTouch = false;
  bool lowB = battNow() != 255 && battNow() <= 10;
  if (base == SC_SOS && ov == OV_NONE && !checkOn && millis() - lastInteractAt > (lowB ? 15000UL : SOS_DIM_S * 1000UL)) dimmed = true;
  if (ov != OV_NONE || checkOn) dimmed = false;
  float lvl = dimmed ? 0.25f : 1.0f; if (lowB) lvl = min(lvl, 0.5f);
  if (millis() - wakeAt < 400) lvl *= (millis() - wakeAt) / 400.f;
  static int lastB = -1; int bri = (int)(230 * lvl); if (bri != lastB) { panel->setBrightness(bri); lastB = bri; }

  // touch dispatch (the first touch after dimming only wakes)
  if (!wakeOnlyTouch) {
    if (checkOn) touchCheck();
    else switch (ov) {
      case OV_ASK: touchAsk(); break;
      case OV_MSG: touchMsg(); break;
      case OV_TALK: touchTalk(); break;
      case OV_VERYCLOSE: case OV_BATTLOW: if (released()) closeOverlay(); break;
      case OV_NONE: if (base == SC_HOME) touchHome(); else touchSos(); break;
      default: break;
    }
  } else if (base == SC_SOS) sosHold = false;

  gfx->fillScreen(BLACK);
  if (checkOn) drawCheck();
  else switch (ov) {
    case OV_ASK: drawAsk(); break;
    case OV_ASKSENT: drawAskSent(); break;
    case OV_MSG: drawMsg(); break;
    case OV_TALK: drawTalk(); break;
    case OV_CONNECTING: drawConnecting(); break;
    case OV_CONNECTED: drawConnected(); break;
    case OV_VERYCLOSE: drawVeryClose(); break;
    case OV_BATTLOW: drawBattLow(); break;
    default: if (base == SC_HOME) drawHome(); else drawSos(); break;
  }
  gfx->flush();
}
static void screenEvtTick() {
  int s = currentScreenId();
  if (s != lastScreenEvt || forceScreenEvt) { forceScreenEvt = false; lastScreenEvt = s; evt("screen,%s", SCREEN_NAMES[s]); }
}
