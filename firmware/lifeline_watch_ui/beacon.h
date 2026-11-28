// CAIRN watch — beacon v1 encoder (§7) and snapshot cairn.watch.v1 (§9.1).
#pragma once
#include "core.h"

static uint8_t beaconSeq = 0;
static uint8_t beaconPayload[22];

// flags byte 15
static uint8_t beaconFlags() {
  uint8_t f = 0;
  if (vad) f |= 1;
  if (sosActive) f |= 2;
  if (fallRecent()) f |= 4;
  if (answeredRecent()) f |= 8;
  int b = battNow(); if (b != 255 && b < 20) f |= 16;
  if (hrNow() > 0) f |= 32;
  if (needsAttention) f |= 64;
  return f;
}
// Fill the 22-byte manufacturer payload. Returns true if it changed (seq bumped).
static bool beaconBuild() {
  uint8_t p[22];
  p[0] = 0xFF; p[1] = 0xFF; p[2] = 0x43; p[3] = 1;
  p[4] = devId & 0xFF; p[5] = (devId >> 8) & 0xFF; p[6] = (devId >> 16) & 0xFF; p[7] = (devId >> 24) & 0xFF;
  p[8] = beaconSeq;
  p[9] = (uint8_t)mode;
  p[10] = (uint8_t)bodyCls.label;
  p[11] = (uint8_t)constrain((int)lroundf(bodyCls.conf * 100), 0, 100);
  int hr = hrNow(); p[12] = hr > 0 ? (uint8_t)min(hr, 255) : 0;
  p[13] = (uint8_t)(int8_t)hrTrend;
  p[14] = (uint8_t)min<uint32_t>(255, stillMs() / 60000);
  p[15] = beaconFlags();
  p[16] = (uint8_t)min(15, (int)floorf(motionRms / 0.02f));
  p[17] = (uint8_t)min(255, sosCount);
  p[18] = (uint8_t)battNow();
  p[19] = (uint8_t)lastAnswer;
  p[20] = (uint8_t)min(255, missedCheckins);
  p[21] = (uint8_t)txPower1m;
  bool changed = false;
  for (int i = 0; i < 22; i++) if (i != 8 && p[i] != beaconPayload[i]) changed = true;
  if (changed) { beaconSeq++; p[8] = beaconSeq; memcpy(beaconPayload, p, 22); }
  return changed;
}

// ---------- snapshot (§9.1). All keys always present; unknown -> null ----------
static uint32_t snapSeq = 0;
static int jsonCls(char *o, size_t n, const char *key, const char *label, float conf) {
  return snprintf(o, n, "\"%s\":{\"label\":\"%s\",\"confidence\":%.2f,\"source\":\"rule\",\"model_version\":\"rule-v1\"}", key, label, conf);
}
static int buildSnapshot(char *o, size_t n) {
  int k = 0;
  #define ADD(...) k += snprintf(o + k, k < (int)n ? n - k : 0, __VA_ARGS__)
  int hr = hrNow(); int b = battNow(); char tmp[160];
  ADD("{\"schema\":\"cairn.watch.v1\",\"device_id\":\"%s\",\"seq\":%lu,\"uptime_s\":%lu,\"mode\":\"%s\",", id4, (unsigned long)++snapSeq, (unsigned long)(millis() / 1000), MODE_NAMES[mode]);
  jsonCls(tmp, sizeof tmp, "body_state", BODY_NAMES[bodyCls.label], bodyCls.conf); ADD("%s,", tmp);
  jsonCls(tmp, sizeof tmp, "gesture", GESTURE_NAMES[gestureCls.label], gestureCls.conf); ADD("%s,", tmp);
  jsonCls(tmp, sizeof tmp, "audio_class", AUDIO_NAMES[audioCls.label], audioCls.conf); ADD("%s,", tmp);
  if (hr > 0) ADD("\"vitals\":{\"hr_bpm\":%d,\"hr_trend\":%d,\"hr_source\":\"garmin\"},", hr, hrTrend);
  else ADD("\"vitals\":{\"hr_bpm\":null,\"hr_trend\":0,\"hr_source\":\"none\"},");
  ADD("\"motion\":{\"still_s\":%lu,\"motion_rms\":%.2f,\"impact_g_max_60s\":%.2f,\"fall_recent\":%s},", (unsigned long)(stillMs() / 1000), motionRms, impactMax60, fallRecent() ? "true" : "false");
  ADD("\"audio\":{\"vad\":%s,\"rms\":%d},", vad ? "true" : "false", (int)micRms);
  if (proxBand == PB_UNKNOWN && !proxHasRssi) ADD("\"proximity\":{\"band\":\"unknown\",\"rssi\":null,\"trend\":0,\"source\":null},");
  else if (proxHasRssi) ADD("\"proximity\":{\"band\":\"%s\",\"rssi\":%d,\"trend\":%d,\"source\":\"%s\"},", PROX_NAMES[proxBand], proxRssi, proxTrend, PROX_SRC_NAMES[proxSource]);
  else ADD("\"proximity\":{\"band\":\"%s\",\"rssi\":null,\"trend\":%d,\"source\":\"%s\"},", PROX_NAMES[proxBand], proxTrend, PROX_SRC_NAMES[proxSource]);
  ADD("\"interaction\":{\"screen\":\"%s\",\"sos_active\":%s,\"sos_count\":%d,\"last_answer\":\"%s\",", SCREEN_NAMES[currentScreenId()], sosActive ? "true" : "false", sosCount, ANSWER_NAMES[lastAnswer]);
  if (lastAnswerMode >= 0) ADD("\"last_answer_mode\":\"%s\",", ANSWER_MODE_NAMES[lastAnswerMode]); else ADD("\"last_answer_mode\":null,");
  if (lastQuestionId.length()) ADD("\"last_question_id\":\"%s\",", lastQuestionId.c_str()); else ADD("\"last_question_id\":null,");
  ADD("\"missed_checkins\":%d,\"lang\":\"%s\"},", missedCheckins, lang.c_str());
  if (b != 255) ADD("\"device\":{\"battery_pct\":%d,\"fw\":\"%s\"}}", b, FW_VERSION); else ADD("\"device\":{\"battery_pct\":null,\"fw\":\"%s\"}}", FW_VERSION);
  #undef ADD
  return k;
}
static void sendSnapshot(bool toSerial) {
  static char buf[1100]; int n = snprintf(buf, sizeof buf, "SNAP,"); buildSnapshot(buf + n, sizeof buf - n);
  if (toSerial) emit(buf); else emitRemote(buf);
}
