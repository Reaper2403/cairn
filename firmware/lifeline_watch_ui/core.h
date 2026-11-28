// CAIRN watch — shared state, enums and the event bus (serial + GATT evt + UDP mirror).
#pragma once
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <NimBLEDevice.h>
#include "config.h"
#include "ui_strings.h"

// ---------- frozen enums (WATCH.md §6.3) ----------
enum Mode { M_DORMANT = 0, M_RESCUE = 1, M_LINKED = 2 };
static const char *MODE_NAMES[] = {"DORMANT", "RESCUE", "LINKED"};
enum BodyState { BS_OK = 0, BS_MOVING, BS_STILL_LONG, BS_FALL, BS_IMPACT, BS_SHAKING, BS_SOS };
static const char *BODY_NAMES[] = {"ok", "moving", "still_long", "fall", "impact", "shaking", "sos"};
enum Gesture { G_NONE = 0, G_YES, G_NO, G_UNCLEAR, G_SHAKE };
static const char *GESTURE_NAMES[] = {"none", "wrist_yes", "wrist_no", "wrist_unclear", "shake_sos"};
enum AudioClass { AC_SILENCE = 0, AC_SPEECH, AC_SHOUT, AC_KNOCK, AC_WATER, AC_OTHER };
static const char *AUDIO_NAMES[] = {"silence", "speech", "shout", "knock", "water_noise", "other"};
enum Answer { A_NONE = 0, A_YES, A_NO, A_UNCLEAR };
static const char *ANSWER_NAMES[] = {"none", "yes", "no", "unclear"};
enum AnswerMode { AM_NONE = -1, AM_TOUCH = 0, AM_WRIST, AM_VOICE, AM_BUTTON };
static const char *ANSWER_MODE_NAMES[] = {"touch", "wrist", "voice", "button"};
enum ProxBand { PB_UNKNOWN = 0, PB_IN_RANGE, PB_NEAR, PB_VERY_CLOSE };
static const char *PROX_NAMES[] = {"unknown", "in_range", "near", "very_close"};
enum CmdSrc { SRC_SERIAL = 0, SRC_GATT, SRC_UDP };

// Screens in EVT,screen (App. G)
enum ScreenId { SC_OFF = 0, SC_HOME, SC_CHECK, SC_SOS, SC_ASK, SC_MSG, SC_TALK, SC_CONNECTING };
static const char *SCREEN_NAMES[] = {"OFF", "HOME", "CHECK", "SOS", "ASK", "MSG", "TALK", "CONNECTING"};

// ---------- classifier object (§2) ----------
struct Cls { int label; float conf; };

// ---------- global state ----------
static uint32_t devId = 0;     // lower 4 bytes of efuse MAC
static char id4[5] = "0000";   // low 16 bits, uppercase hex
static char devIdHex[9] = "00000000";
static Mode mode = M_RESCUE;
static String lang = "en";

// sensing
static float ax, ay, az, gxv, gyv, gzv;
static float motionRms = 0, impactMax60 = 1.0f;
static uint32_t lastMoveAt = 0;
static bool fallRecent() ;
static uint32_t fallAt = 0;          // 0 = never
static uint32_t impactAt = 0;        // last impact
static bool impactPending = false;   // impact waiting for stillness -> fall
static float micRms = 0; static bool vad = false;
static Cls bodyCls = {BS_OK, 0.5f}, gestureCls = {G_NONE, 1.0f}, audioCls = {AC_SILENCE, 0.7f};
static uint32_t gestureAt = 0;

// HR
static volatile int hrBpm = -1; static volatile uint32_t hrAt = 0;
static int hrTrend = 0;
static int hrNow() { return (hrBpm > 0 && millis() - hrAt < HR_STALE_MS) ? hrBpm : -1; }

// interaction
static bool sosActive = false; static uint32_t sosAt = 0; static int sosCount = 0;
static int missedCheckins = 0; static bool needsAttention = false;
static int lastAnswer = A_NONE; static int lastAnswerMode = AM_NONE; static String lastQuestionId = "";
static uint32_t answeredAt = 0;
static int batteryPct = 255; static int simBatt = -1;

// link
static bool gattConnected = false; static uint16_t gattHandle = 0xFFFF; static uint16_t gattMtu = 23; static bool evtSubscribed = false;
static bool helloSeen = false; static String nodeId = "";
static bool everLinked = false;
static uint32_t linkLastRx = 0;
static bool rescuerKnown = false; static IPAddress rescuerIp;
static uint32_t rescuerQuietUntil = 0;   // §11: autonomy pauses after a rescuer command
static bool timeSet = false; static uint32_t timeBaseUnix = 0, timeBaseMs = 0;
static uint32_t nowUnix() { return timeSet ? timeBaseUnix + (millis() - timeBaseMs) / 1000 : 0; }

// proximity
static int proxBand = PB_UNKNOWN; static int proxRssi = 0; static bool proxHasRssi = false; static int proxTrend = 0;
static int proxSource = 0;  // 0 ble 1 wifi 2 rescuer
static const char *PROX_SRC_NAMES[] = {"ble", "wifi", "rescuer"};
static int8_t txPower1m = TX_POWER_1M_DEFAULT;

// forward declarations across modules
static void emit(const char *line);
static void evt(const char *fmt, ...);
static void handleCommand(String in, int src);
static int currentScreenId();
static bool audioBusy();

// ---------- event bus ----------
static NimBLECharacteristic *evtChr = nullptr;
static WiFiUDP udp;
static bool wifiUp();
static void gattSend(const char *line) {
  if (!gattConnected || !evtSubscribed || !evtChr) return;
  size_t len = strlen(line); int max = (int)gattMtu - 3; if (max < 20) max = 20;
  if ((int)len <= max) { evtChr->notify((const uint8_t *)line, len); return; }
  int body = max - 12;  // room for "PART,nn/NN,"
  int N = (len + body - 1) / body;
  char buf[260];
  for (int n = 1; n <= N; n++) {
    int off = (n - 1) * body; int cl = min((int)len - off, body);
    int h = snprintf(buf, sizeof buf, "PART,%d/%d,", n, N);
    memcpy(buf + h, line + off, cl);
    evtChr->notify((const uint8_t *)buf, h + cl);
  }
}
static void udpSend(const char *line) {
  if (!wifiUp()) return;
  udp.beginPacket(rescuerKnown ? rescuerIp : IPAddress(255, 255, 255, 255), UDP_PORT);
  udp.write((const uint8_t *)line, strlen(line)); udp.endPacket();
}
static void emitRemote(const char *line) { gattSend(line); if (rescuerKnown) udpSend(line); }
static void emit(const char *line) { Serial.println(line); emitRemote(line); }
static void evt(const char *fmt, ...) {
  char b[300]; int n = snprintf(b, sizeof b, "EVT,");
  va_list ap; va_start(ap, fmt); vsnprintf(b + n, sizeof b - n, fmt, ap); va_end(ap);
  emit(b);
}

// ---------- I2C helpers ----------
static bool i2cW(uint8_t a, uint8_t r, uint8_t v) { Wire.beginTransmission(a); Wire.write(r); Wire.write(v); return Wire.endTransmission() == 0; }
static bool i2cR(uint8_t a, uint8_t r, uint8_t *b, size_t n) {
  Wire.beginTransmission(a); Wire.write(r);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(a, (uint8_t)n) != n) return false;
  for (size_t i = 0; i < n; i++) b[i] = Wire.read();
  return true;
}
static uint32_t stillMs() { return millis() - lastMoveAt; }
static bool fallRecent() { return fallAt && millis() - fallAt < 600000UL; }
static bool answeredRecent() { return answeredAt && millis() - answeredAt < 120000UL; }
static int battNow() { return simBatt >= 0 ? simBatt : batteryPct; }
static void fmtMSS(char *o, size_t n, uint32_t ms) { uint32_t s = ms / 1000; snprintf(o, n, "%lu:%02lu", (unsigned long)(s / 60), (unsigned long)(s % 60)); }
