// CAIRN watch — sensing: IMU, mic/VAD, touch, Garmin HR, battery, rule-v1 classifiers and wrist gestures (§6).
#pragma once
#include "core.h"
#include <ESP_I2S.h>
#include <XPowersLib.h>
extern "C" {
#include "es8311.h"
}

static void onGesture(int g, float conf);   // modes.h
static void onImpact(float g);              // modes.h
static bool answerGesturesActive();         // modes.h

// ---------- IMU (QMI8658) ----------
static uint8_t qmiAddr = 0x6B; static bool imuOk = false;
static bool imuInit() {
  uint8_t who = 0;
  for (uint8_t a : {0x6B, 0x6A}) { if (i2cR(a, 0x00, &who, 1) && who == 0x05) { qmiAddr = a; break; } who = 0; }
  if (who != 0x05) return false;
  i2cW(qmiAddr, 0x02, 0x60); i2cW(qmiAddr, 0x03, (0x02 << 4) | IMU_ODR_ACTIVE); i2cW(qmiAddr, 0x04, (0x04 << 4) | IMU_ODR_ACTIVE); i2cW(qmiAddr, 0x08, 0x03);
  return true;
}
// Changing the QMI8658 ODR at runtime produced a bogus 13 g sample (false impact) on the bench, so the ODR stays at
// 62.5 Hz and DORMANT only polls it slower (IMU_PERIOD_DORMANT_MS). Impacts are also ignored for 1 s after a mode change.
static uint32_t imuSettleUntil = 0;
static void imuSetRate(bool dormant) { (void)dormant; imuSettleUntil = millis() + 1000; }
static bool imuRead() {
  uint8_t b[12]; if (!i2cR(qmiAddr, 0x35, b, 12)) return false;
  auto s = [&](int i) { return (int16_t)((b[i + 1] << 8) | b[i]); };
  ax = s(0) / 4096.f; ay = s(2) / 4096.f; az = s(4) / 4096.f; gxv = s(6) / 64.f; gyv = s(8) / 64.f; gzv = s(10) / 64.f;
  return true;
}

// ---------- mic + codec (ES8311) ----------
I2SClass i2s; static bool micOk = false; static es8311_handle_t es = nullptr;
static bool codecInit() {
  pinMode(PA, OUTPUT); digitalWrite(PA, LOW);
  i2s.setPins(BCLKPIN, WSPIN, DIPIN, DOPIN, MCLKPIN);
  if (!i2s.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) return false;
  es = es8311_create(0, ES8311_ADDRRES_0); if (!es) return false;
  const es8311_clock_config_t clk = { .mclk_inverted = false, .sclk_inverted = false, .mclk_from_mclk_pin = true, .mclk_frequency = 16000 * 256, .sample_frequency = 16000 };
  if (es8311_init(es, &clk, ES8311_RESOLUTION_16, ES8311_RESOLUTION_16) != ESP_OK) return false;
  es8311_microphone_config(es, false); es8311_microphone_gain_set(es, ES8311_MIC_GAIN_36DB);
  es8311_voice_volume_set(es, SPEAKER_VOLUME, NULL); es8311_voice_mute(es, false);
  return true;
}
static float vadFloor = 200; static uint32_t vadAboveSince = 0;
static int16_t *recBuf = nullptr; static volatile size_t recLen = 0; static size_t recCap = 0; static volatile bool recording = false;  // TALK (W9)
static volatile bool micPaused = true;
static void micRead() {
  static int16_t buf[256];   // 16 ms at 16 kHz
  size_t n = i2s.readBytes((char *)buf, sizeof(buf)) / 2; if (!n) return;
  double s = 0; for (size_t i = 0; i < n; i++) s += (double)buf[i] * buf[i];
  micRms = sqrt(s / n);
  if (recording && recBuf) { size_t l = recLen, c = min(n, recCap - l); memcpy(recBuf + l, buf, c * 2); recLen = l + c; }
  bool above = micRms > vadFloor * VAD_RATIO;
  if (above) { if (!vadAboveSince) vadAboveSince = millis(); } else vadAboveSince = 0;
  vad = above && millis() - vadAboveSince >= VAD_MIN_MS;
  if (!vad) vadFloor += VAD_FLOOR_ALPHA * (micRms - vadFloor);
  if (vadFloor < 20) vadFloor = 20;
}

// Mic reader on core 0, like Amber's tight read loop: reading once per UI loop dropped audio whenever a frame took
// longer than the I2S DMA buffer (~90 ms), which turned recorded speech into static.
static void micTask(void *) { for (;;) { if (micOk && !micPaused) micRead(); else vTaskDelay(pdMS_TO_TICKS(5)); } }
static void micTaskStart() { xTaskCreatePinnedToCore(micTask, "mic", 4096, nullptr, 5, nullptr, 0); }

// ---------- touch (FT3168) ----------
static bool tDown = false, tWasDown = false; static int tX = 0, tY = 0, tDownX = 0, tDownY = 0; static uint32_t tDownAt = 0;
static void touchRead() {
  uint8_t b[5]; tWasDown = tDown;
  if (!i2cR(0x38, 0x02, b, 5)) return;
  tDown = (b[0] & 0x0F) > 0;
  if (tDown) { tX = ((b[1] & 0x0F) << 8) | b[2]; tY = ((b[3] & 0x0F) << 8) | b[4]; }
  if (tDown && !tWasDown) { tDownAt = millis(); tDownX = tX; tDownY = tY; }
}
static bool released() { return tWasDown && !tDown; }
static bool pressed() { return tDown && !tWasDown; }
static uint32_t heldMs() { return tDown ? millis() - tDownAt : 0; }
static bool inRect(int x, int y, int rx, int ry, int rw, int rh) { return x >= rx && x < rx + rw && y >= ry && y < ry + rh; }

// ---------- Garmin HR (BLE central) ----------
static const NimBLEUUID HR_SVC((uint16_t)0x180D), HR_CHR((uint16_t)0x2A37);
static NimBLEAddress hrAddr; static volatile bool hrFound = false; static NimBLEClient *hrClient = nullptr;
static bool hrEnabled = true;
class ScanCB : public NimBLEScanCallbacks {
  void onResult(const NimBLEAdvertisedDevice *d) override { if (!hrFound && d->isAdvertisingService(HR_SVC)) { hrAddr = d->getAddress(); hrFound = true; NimBLEDevice::getScan()->stop(); } }
} scanCB;
static void onHR(NimBLERemoteCharacteristic *, uint8_t *p, size_t n, bool) { if (n) { hrBpm = (p[0] & 1) ? (p[1] | (p[2] << 8)) : p[1]; hrAt = millis(); } }
static void hrService() {
  static uint32_t lastTry = 0;
  if (!hrEnabled) { if (hrClient && hrClient->isConnected()) hrClient->disconnect(); return; }
  if (hrClient && hrClient->isConnected()) return;
  if (millis() - lastTry < 5000) return; lastTry = millis();
  if (!hrFound) { auto s = NimBLEDevice::getScan(); if (!s->isScanning()) s->start(3000, false, true); return; }
  if (!hrClient) hrClient = NimBLEDevice::createClient();
  hrClient->setConnectTimeout(3000);
  if (hrClient->connect(hrAddr)) { auto sv = hrClient->getService(HR_SVC); auto ch = sv ? sv->getCharacteristic(HR_CHR) : nullptr; if (!(ch && ch->subscribe(true, onHR))) hrClient->disconnect(); }
  else hrFound = false;
}

// ---------- battery (AXP2101) ----------
static XPowersAXP2101 pmu; static bool pmuOk = false;
static void battInit() { pmuOk = pmu.begin(Wire, AXP2101_SLAVE_ADDRESS, IIC_SDA, IIC_SCL); }
static void battRead() {
  if (!pmuOk || !pmu.isBatteryConnect()) { batteryPct = 255; return; }
  int p = pmu.getBatteryPercent(); batteryPct = (p < 0 || p > 100) ? 255 : p;
}

// ---------- motion features (§6.1) ----------
#define MR_N 125   // 2 s at 62.5 Hz
static float mrBuf[MR_N]; static int mrIdx = 0; static double mrSum = 0;
static float impSec[60]; static int impSecIdx = 0; static float impCur = 0;
static void motionUpdate() {
  float amag = sqrtf(ax * ax + ay * ay + az * az), gmag = sqrtf(gxv * gxv + gyv * gyv + gzv * gzv);
  float d = amag - 1.f;
  mrSum -= mrBuf[mrIdx]; mrBuf[mrIdx] = d * d; mrSum += mrBuf[mrIdx]; mrIdx = (mrIdx + 1) % MR_N;
  motionRms = sqrtf(max(0.0, mrSum / MR_N));
  if (fabsf(d) > MOVE_ACC_G || gmag > MOVE_GYRO_DPS) lastMoveAt = millis();
  if (amag > impCur) impCur = amag;
  if (amag > IMPACT_G && millis() > imuSettleUntil && millis() - gestureAt > GESTURE_IMPACT_SUPPRESS_MS && millis() - impactAt > 1500) {
    extern bool gestWindowOpen(); if (!gestWindowOpen()) onImpact(amag);
  }
}
static void impactSecondTick() {
  impSec[impSecIdx] = impCur; impSecIdx = (impSecIdx + 1) % 60; impCur = 0;
  float m = 0; for (float v : impSec) m = max(m, v); impactMax60 = m;
}

// ---------- wrist gestures (§6.4 rule-v1) ----------
static bool gwOpen = false; static uint32_t gwStart = 0, gwLastPeak = 0;
static float gwE[3]; static int gwSign[3]; static int gwRev[3];
static uint32_t shakeStart = 0, shakeLastHard = 0; static int shakeRev = 0, shakeSign[3] = {0, 0, 0};
static uint32_t gestRefractoryUntil = 0;
bool gestWindowOpen() { return gwOpen || (shakeStart && millis() - shakeLastHard < 300); }
static void gestureUpdate() {
  float g[3] = {gxv, gyv, gzv}; uint32_t now = millis();
  // shake_sos: |gyro| > 2*peak, >= 6 reversals, sustained >= SHAKE_SOS_S. Always active.
  bool hard = false;
  for (int i = 0; i < 3; i++) if (fabsf(g[i]) > 2 * WRIST_PEAK_DPS) {
    hard = true; int s = g[i] > 0 ? 1 : -1;
    if (shakeSign[i] && s != shakeSign[i]) shakeRev++;
    shakeSign[i] = s;
  }
  if (hard) { if (!shakeStart) { shakeStart = now; shakeRev = 0; } shakeLastHard = now; }
  if (shakeStart && now - shakeLastHard > 400) { shakeStart = 0; shakeRev = 0; memset(shakeSign, 0, sizeof shakeSign); }
  if (shakeStart && now - shakeStart >= SHAKE_SOS_S * 1000UL && shakeRev >= 6) {
    shakeStart = 0; shakeRev = 0; memset(shakeSign, 0, sizeof shakeSign); gwOpen = false;
    gestureAt = now; gestRefractoryUntil = now + WRIST_REFRACTORY_MS;
    gestureCls = {G_SHAKE, 0.6f}; onGesture(G_SHAKE, 0.6f); return;
  }
  // answer gesture window
  bool peak = false; for (int i = 0; i < 3; i++) if (fabsf(g[i]) > WRIST_PEAK_DPS) peak = true;
  if (!gwOpen) {
    if (!peak || now < gestRefractoryUntil) return;
    gwOpen = true; gwStart = now; memset(gwE, 0, sizeof gwE); memset(gwSign, 0, sizeof gwSign); memset(gwRev, 0, sizeof gwRev);
  }
  if (peak) gwLastPeak = now;
  for (int i = 0; i < 3; i++) {
    gwE[i] += g[i] * g[i];
    if (fabsf(g[i]) > WRIST_PEAK_DPS) { int s = g[i] > 0 ? 1 : -1; if (gwSign[i] && s != gwSign[i]) gwRev[i]++; gwSign[i] = s; }
  }
  if (now - gwLastPeak < WRIST_QUIET_MS && now - gwStart < WRIST_WINDOW_MS) return;
  gwOpen = false; gestureAt = now;
  const int R = WRIST_ROLL_AXIS, P = WRIST_PITCH_AXIS, O = 3 - R - P;
  if (max(gwRev[R], gwRev[P]) < WRIST_MIN_REVERSALS) return;   // not a deliberate back-and-forth
  if (!answerGesturesActive()) return;                          // answers only on ASK / CHECK / MOVE_IF_HEAR
  float eR = gwE[R], eP = gwE[P], eO = gwE[O];
  Serial.printf("DBG,gwin,ex=%.0f,ey=%.0f,ez=%.0f,rev=%d/%d/%d\n", gwE[0] / 1000, gwE[1] / 1000, gwE[2] / 1000, gwRev[0], gwRev[1], gwRev[2]);
  float rRoll = eR / max(1.f, max(eP, eO)), rPitch = eP / max(1.f, max(eR, eO));
  int lbl; float conf;
  if (rRoll >= WRIST_AXIS_RATIO) { lbl = G_YES; conf = constrain(0.5f + 0.15f * (rRoll - WRIST_AXIS_RATIO), 0.5f, 0.95f); }
  else if (rPitch >= WRIST_AXIS_RATIO) { lbl = G_NO; conf = constrain(0.5f + 0.15f * (rPitch - WRIST_AXIS_RATIO), 0.5f, 0.95f); }
  else { lbl = G_UNCLEAR; conf = 0.4f; }
  gestureCls = {lbl, conf};
  onGesture(lbl, conf);
}
static void gestureDecay() { if (gestureCls.label != G_NONE && millis() - gestureAt > 5000) gestureCls = {G_NONE, 1.0f}; }

// ---------- HR trend (§6.1) ----------
static int16_t hrSec[120]; static int hrSecIdx = 0, hrSecN = 0;
static void hrSecondTick() {
  int h = hrNow(); hrSec[hrSecIdx] = h; hrSecIdx = (hrSecIdx + 1) % 120; if (hrSecN < 120) hrSecN++;
  if (h < 0 || hrSecN < 120) { hrTrend = 0; return; }
  long a = 0, b = 0; int na = 0, nb = 0;
  for (int k = 0; k < 120; k++) { int v = hrSec[(hrSecIdx + k) % 120]; if (v <= 0) continue; if (k < 60) { b += v; nb++; } else { a += v; na++; } }
  if (!na || !nb) { hrTrend = 0; return; }
  float d = a / (float)na - b / (float)nb; hrTrend = d > HR_TREND_BPM ? 1 : d < -HR_TREND_BPM ? -1 : 0;
}

// ---------- classifiers, 1 Hz (§6.2) ----------
static void classify() {
  uint32_t still = stillMs() / 1000;
  if (impactPending && still >= FALL_STILL_S) { impactPending = false; fallAt = millis(); evt("fall,%.2f", impactMax60); }
  if (impactPending && millis() - impactAt > 60000) impactPending = false;
  if (sosActive) bodyCls = {BS_SOS, 1.0f};
  else if (fallRecent() && still >= FALL_STILL_S) bodyCls = {BS_FALL, 0.6f};
  else if (impactPending) bodyCls = {BS_IMPACT, 0.6f};
  else if (still > STILL_LONG_S) bodyCls = {BS_STILL_LONG, 0.6f};
  else if (motionRms > 0.05f) bodyCls = {BS_MOVING, 0.6f};
  else bodyCls = {BS_OK, 0.5f};
  if (audioBusy()) return;   // VAD paused during playback
  if (!vad) audioCls = {AC_SILENCE, 0.7f};
  else if (micRms > LOUD_RMS) audioCls = {AC_SHOUT, 0.6f};
  else audioCls = {AC_SPEECH, 0.6f};
}
