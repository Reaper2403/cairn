// Lifeline — minimal raw sensor test for Waveshare ESP32-S3-Touch-AMOLED-1.8
// IMU (QMI8658) + mic (ES8311) follow the Amber firmware code.
// Display (CO5300), IO expander (TCA9554) and touch (FT3168) follow the Waveshare examples.
// Garmin heart rate is a separate BLE stream (standard HR service 0x180D).
// Serial: one CSV line every 100 ms for a laptop viewer.

#include <Arduino.h>
#include <Wire.h>
#include <ESP_I2S.h>
#include <Arduino_GFX_Library.h>
#include <NimBLEDevice.h>
extern "C" {
#include "es8311.h"
}

// ---------- pins (Waveshare pin_config.h / Amber pin_config.h) ----------
#define IIC_SDA 15
#define IIC_SCL 14
#define TP_INT 21
#define LCD_SDIO0 4
#define LCD_SDIO1 5
#define LCD_SDIO2 6
#define LCD_SDIO3 7
#define LCD_SCLK 11
#define LCD_CS 12
#define LCD_W 368
#define LCD_H 448
#define MCLKPIN 16
#define BCLKPIN 9
#define WSPIN 45
#define DOPIN 10
#define DIPIN 8
#define PA 46

// ---------- display ----------
Arduino_DataBus *bus = new Arduino_ESP32QSPI(LCD_CS, LCD_SCLK, LCD_SDIO0, LCD_SDIO1, LCD_SDIO2, LCD_SDIO3);
Arduino_CO5300 *gfx = new Arduino_CO5300(bus, -1, 0, LCD_W, LCD_H, 0, 0, 0, 0);  // this board revision uses CO5300 (SH8601 stays blank)

// ---------- I2C helpers ----------
static bool i2cW(uint8_t addr, uint8_t reg, uint8_t val) {
  Wire.beginTransmission(addr); Wire.write(reg); Wire.write(val);
  return Wire.endTransmission() == 0;
}
static bool i2cR(uint8_t addr, uint8_t reg, uint8_t *buf, size_t n) {
  Wire.beginTransmission(addr); Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(addr, (uint8_t)n) != n) return false;
  for (size_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

// ---------- TCA9554 expander (as Waveshare example: pins 0..2 low then high) ----------
#define TCA_ADDR 0x20
static void expanderInit() {
  i2cW(TCA_ADDR, 0x03, 0xF8);  // P0..P2 outputs
  i2cW(TCA_ADDR, 0x01, 0x00); delay(20);
  i2cW(TCA_ADDR, 0x01, 0x07); delay(120);
}

// ---------- QMI8658 (Amber imu_inference_engine.cpp) ----------
static uint8_t qmiAddr = 0x6B;
static bool imuOk = false;
struct Imu { float ax, ay, az, gx, gy, gz; } imu{};
static bool imuInit() {
  uint8_t who = 0;
  for (uint8_t a : {0x6B, 0x6A}) {
    if (i2cR(a, 0x00, &who, 1) && who == 0x05) { qmiAddr = a; break; }
    who = 0;
  }
  if (who != 0x05) return false;
  i2cW(qmiAddr, 0x02, 0x60);                // CTRL1
  i2cW(qmiAddr, 0x03, (0x02 << 4) | 0x07);  // CTRL2 accel ±8g, 62.5 Hz
  i2cW(qmiAddr, 0x04, (0x04 << 4) | 0x07);  // CTRL3 gyro ±512 dps, 62.5 Hz
  i2cW(qmiAddr, 0x08, 0x03);                // CTRL7 enable accel + gyro
  return true;
}
static void imuRead() {
  uint8_t b[12];
  if (!i2cR(qmiAddr, 0x35, b, 12)) return;
  auto s = [&](int i) { return (int16_t)((b[i + 1] << 8) | b[i]); };
  imu.ax = s(0) / 4096.0f; imu.ay = s(2) / 4096.0f; imu.az = s(4) / 4096.0f;   // g
  imu.gx = s(6) / 64.0f;   imu.gy = s(8) / 64.0f;   imu.gz = s(10) / 64.0f;    // dps
}

// ---------- ES8311 mic (Amber amber_audio_arduino_probe_official) ----------
I2SClass i2s;
#define SAMPLE_RATE 16000
static bool micOk = false;
static float micRms = 0, micPeak = 0;
static bool micInit() {
  pinMode(PA, OUTPUT); digitalWrite(PA, LOW);  // speaker amp off
  i2s.setPins(BCLKPIN, WSPIN, DIPIN, DOPIN, MCLKPIN);
  if (!i2s.begin(I2S_MODE_STD, SAMPLE_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) return false;
  es8311_handle_t h = es8311_create(0, ES8311_ADDRRES_0);
  if (!h) return false;
  const es8311_clock_config_t clk = {
    .mclk_inverted = false, .sclk_inverted = false, .mclk_from_mclk_pin = true,
    .mclk_frequency = SAMPLE_RATE * 256, .sample_frequency = SAMPLE_RATE,
  };
  if (es8311_init(h, &clk, ES8311_RESOLUTION_16, ES8311_RESOLUTION_16) != ESP_OK) return false;
  es8311_microphone_config(h, false);
  es8311_microphone_gain_set(h, ES8311_MIC_GAIN_36DB);
  return true;
}
static void micRead() {  // ~32 ms block
  static int16_t buf[512];
  size_t n = i2s.readBytes((char *)buf, sizeof(buf)) / 2;
  if (!n) return;
  double sum = 0; int pk = 0;
  for (size_t i = 0; i < n; i++) { int v = buf[i]; sum += (double)v * v; if (abs(v) > pk) pk = abs(v); }
  micRms = sqrt(sum / n); micPeak = pk;
}

// ---------- FT3168 touch (raw registers; Waveshare uses address 0x38) ----------
static int touchX = -1, touchY = -1, touchCount = 0;
static bool lastTouch = false;
static void touchRead() {
  uint8_t b[5];
  if (!i2cR(0x38, 0x02, b, 5)) return;
  bool down = (b[0] & 0x0F) > 0;
  if (down) { touchX = ((b[1] & 0x0F) << 8) | b[2]; touchY = ((b[3] & 0x0F) << 8) | b[4]; }
  if (down && !lastTouch) touchCount++;
  lastTouch = down;
}

// ---------- Garmin HR over BLE (separate stream) ----------
static const NimBLEUUID HR_SVC((uint16_t)0x180D), HR_CHR((uint16_t)0x2A37);
static volatile int hrBpm = -1;
static volatile uint32_t hrLastMs = 0;
static NimBLEAddress hrAddr;
static volatile bool hrFound = false;
static NimBLEClient *hrClient = nullptr;
class ScanCB : public NimBLEScanCallbacks {
  void onResult(const NimBLEAdvertisedDevice *d) override {
    if (!hrFound && d->isAdvertisingService(HR_SVC)) { hrAddr = d->getAddress(); hrFound = true; NimBLEDevice::getScan()->stop(); }
  }
} scanCB;
static void onHR(NimBLERemoteCharacteristic *, uint8_t *p, size_t n, bool) {
  if (!n) return;
  hrBpm = (p[0] & 1) ? (p[1] | (p[2] << 8)) : p[1];
  hrLastMs = millis();
}
static void hrService() {  // called from loop, non-blocking unless connecting
  static uint32_t lastTry = 0;
  if (hrClient && hrClient->isConnected()) return;
  if (millis() - lastTry < 5000) return;
  lastTry = millis();
  if (!hrFound) { auto s = NimBLEDevice::getScan(); if (!s->isScanning()) s->start(4000, false, true); return; }
  if (!hrClient) hrClient = NimBLEDevice::createClient();
  hrClient->setConnectTimeout(3000);
  if (hrClient->connect(hrAddr)) {
    auto svc = hrClient->getService(HR_SVC);
    auto ch = svc ? svc->getCharacteristic(HR_CHR) : nullptr;
    if (!(ch && ch->subscribe(true, onHR))) hrClient->disconnect();
  } else hrFound = false;  // rescan next time
}

// ---------- GUI ----------
static void drawStatic() {
  gfx->fillScreen(BLACK);
  gfx->setTextColor(0x07FF, BLACK); gfx->setTextSize(3);
  gfx->setCursor(16, 14); gfx->print("LIFELINE");
  gfx->setTextSize(2); gfx->setTextColor(0x8410, BLACK);
  gfx->setCursor(16, 46); gfx->print("raw sensor test");
  const char *heads[] = {"IMU", "MIC", "HEART (Garmin)", "TOUCH"};
  const int ys[] = {80, 210, 290, 370};
  for (int i = 0; i < 4; i++) { gfx->setTextColor(YELLOW, BLACK); gfx->setCursor(16, ys[i]); gfx->print(heads[i]); }
}
static void bar(int x, int y, int w, int h, float frac, uint16_t col) {
  frac = constrain(frac, 0.f, 1.f); int f = (int)(w * frac);
  gfx->fillRect(x, y, f, h, col); gfx->fillRect(x + f, y, w - f, h, 0x2104);
}
static void drawLive() {
  char line[48];
  gfx->setTextSize(2); gfx->setTextColor(WHITE, BLACK);
  if (!imuOk) { gfx->setCursor(16, 104); gfx->print("IMU not found       "); }
  else {
    snprintf(line, sizeof line, "a %+5.2f %+5.2f %+5.2f g ", imu.ax, imu.ay, imu.az); gfx->setCursor(16, 104); gfx->print(line);
    snprintf(line, sizeof line, "g %+6.0f %+6.0f %+6.0f  ", imu.gx, imu.gy, imu.gz); gfx->setCursor(16, 130); gfx->print(line);
    float mag = sqrtf(imu.ax * imu.ax + imu.ay * imu.ay + imu.az * imu.az);
    snprintf(line, sizeof line, "|a| %4.2f g  ", mag); gfx->setCursor(16, 156); gfx->print(line);
    bar(16, 180, 336, 14, fabsf(mag - 1.0f) / 2.0f, mag > 2.0f ? RED : GREEN);
  }
  if (!micOk) { gfx->setCursor(16, 234); gfx->print("mic init failed     "); }
  else {
    snprintf(line, sizeof line, "rms %5.0f  peak %5.0f ", micRms, micPeak); gfx->setCursor(16, 234); gfx->print(line);
    bar(16, 260, 336, 14, log10f(micRms + 1) / 4.0f, 0x07FF);
  }
  bool hrFresh = hrBpm > 0 && millis() - hrLastMs < 5000;
  gfx->setCursor(16, 314);
  if (hrFresh) { gfx->setTextSize(4); gfx->setTextColor(RED, BLACK); snprintf(line, sizeof line, "%3d bpm ", hrBpm); gfx->print(line); }
  else { gfx->setTextSize(2); gfx->setTextColor(0x8410, BLACK); gfx->print(hrFound ? "connecting...       " : "searching Garmin... "); gfx->fillRect(16, 332, 300, 14, BLACK); }
  gfx->setTextSize(2); gfx->setTextColor(WHITE, BLACK);
  snprintf(line, sizeof line, "taps %d  x %3d y %3d  ", touchCount, touchX, touchY); gfx->setCursor(16, 394); gfx->print(line);
  if (lastTouch && touchX >= 0) gfx->fillCircle(touchX, touchY, 6, MAGENTA);
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("[BOOT] lifeline_sensor_test");
  Wire.begin(IIC_SDA, IIC_SCL);
  Wire.setClock(400000);
  expanderInit();
  if (!gfx->begin()) Serial.println("[ERR] display begin failed");
  gfx->setBrightness(200);
  drawStatic();
  imuOk = imuInit();
  Serial.printf("[IMU] %s addr=0x%02X\n", imuOk ? "ok" : "FAIL", qmiAddr);
  micOk = micInit();
  Serial.printf("[MIC] %s\n", micOk ? "ok" : "FAIL");
  NimBLEDevice::init("Lifeline");
  auto s = NimBLEDevice::getScan(); s->setScanCallbacks(&scanCB); s->setActiveScan(true);
  Serial.println("ms,ax,ay,az,gx,gy,gz,mic_rms,mic_peak,hr_bpm,touch_x,touch_y,taps");
}

void loop() {
  static uint32_t lastImu = 0, lastUi = 0, lastCsv = 0;
  uint32_t now = millis();
  if (imuOk && now - lastImu >= 16) { lastImu = now; imuRead(); }
  if (micOk) micRead();
  touchRead();
  hrService();
  if (now - lastUi >= 150) { lastUi = now; drawLive(); }
  if (now - lastCsv >= 100) {
    lastCsv = now;
    Serial.printf("%lu,%.3f,%.3f,%.3f,%.1f,%.1f,%.1f,%.0f,%.0f,%d,%d,%d,%d\n", now, imu.ax, imu.ay, imu.az,
                  imu.gx, imu.gy, imu.gz, micRms, micPeak, (hrBpm > 0 && now - hrLastMs < 5000) ? (int)hrBpm : -1,
                  touchX, touchY, touchCount);
  }
}
