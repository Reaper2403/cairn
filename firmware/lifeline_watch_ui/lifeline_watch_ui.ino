// CAIRN — victim watch (edge node). Spec: docs/layers/WATCH.md (behaviour) + docs/layers/WATCH_UI.md (layout).
// Board: Waveshare ESP32-S3-Touch-AMOLED-1.8 (CO5300 display). Build/flash: docs/HARDWARE.md.
// Modules (single translation unit, included in dependency order):
//   config.h ui_strings.h core.h  sense.h  beacon.h  audio.h  auth.h  history.h  modes.h  ui.h  talk.h  link.h
#include "core.h"
#include "sense.h"
#include "beacon.h"
#include "audio.h"
#include "auth.h"
#include "history.h"
#include "modes.h"
#include "ui.h"
#include "talk.h"
#include "link.h"

static void expanderInit() { i2cW(0x20, 0x03, 0xF8); i2cW(0x20, 0x01, 0x00); delay(20); i2cW(0x20, 0x01, 0x07); delay(120); }

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 2500) delay(10);
  delay(300);
  pinMode(BOOT_BTN, INPUT_PULLUP);
  uint64_t mac = ESP.getEfuseMac();   // byte 0 of the MAC is in the low bits
  uint8_t m[6]; for (int i = 0; i < 6; i++) m[i] = (mac >> (8 * i)) & 0xFF;
  devId = ((uint32_t)m[2] << 24) | ((uint32_t)m[3] << 16) | ((uint32_t)m[4] << 8) | m[5];   // low 4 bytes of the 48-bit MAC
  snprintf(id4, sizeof id4, "%04X", (unsigned)(devId & 0xFFFF)); snprintf(devIdHex, sizeof devIdHex, "%08lX", (unsigned long)devId);
  Serial.printf("EVT,boot,%s,%s\n", FW_VERSION, id4);
  Wire.begin(IIC_SDA, IIC_SCL); Wire.setClock(400000);
  expanderInit();
  if (!gfx->begin()) Serial.println("EVT,error,display");
  gfx->fillScreen(BLACK); gfx->flush(); panel->setBrightness(0); wakeAt = millis();
  imuOk = imuInit(); micOk = codecInit(); battInit(); battRead();
  storeInit(); histInit(); talkInit(); micTaskStart(); audioTaskStart();
  Serial.printf("EVT,sensors,imu=%d,mic=%d,pmu=%d,ffat=%d,psram=%d\n", imuOk, micOk, pmuOk, ffatOk, hist != nullptr);
  char name[16]; snprintf(name, sizeof name, "CAIRN-%s", id4);
  NimBLEDevice::init(name);
  auto s = NimBLEDevice::getScan(); s->setScanCallbacks(&scanCB); s->setActiveScan(true);
  gattInit();
  lastMoveAt = millis();
  Serial.println("EVT,ready");
}

void loop() {
  static uint32_t lastImu = 0, lastUi = 0, lastSec = 0, lastBatt = 0;
  uint32_t now = millis();
  if (imuOk && now - lastImu >= (mode == M_DORMANT ? IMU_PERIOD_DORMANT_MS : IMU_PERIOD_ACTIVE_MS)) {
    lastImu = now; if (imuRead()) { motionUpdate(); gestureUpdate(); }
  }
  micPaused = mode == M_DORMANT || playing || pqCount > 0;   // mic task (core 0); VAD pauses during playback (half duplex)
  if (mode != M_DORMANT) touchRead();
  serialService();
  gattService();
  wifiService();
  hrService();
  logicTick();
  talkService();
  audioService();
  if (now - lastSec >= 1000) {
    lastSec = now;
    impactSecondTick(); hrSecondTick(); classify(); gestureDecay();
    if (now - lastBatt >= 10000) { lastBatt = now; battRead(); }
    beaconTick(); proxTick(); autonomyTick(); histTick();
  }
  if (now - lastUi >= 50) { lastUi = now; uiFrame(); }
  screenEvtTick();
}
