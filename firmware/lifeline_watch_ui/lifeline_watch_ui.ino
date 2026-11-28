// Lifeline — emergency watch UI (no ML models yet; raw-sensor placeholders)
// Board: Waveshare ESP32-S3-Touch-AMOLED-1.8 (CO5300 display)
//
// Screens
//   HOME   : heart rate, motion status, beacon indicator, big "HOLD FOR HELP" button (hold 3 s)
//   CHECK  : auto after long stillness or a hard impact -> "ARE YOU OK?" + countdown -> SOS
//   SOS    : red pulsing "HELP REQUESTED" screen; hold anywhere 3 s to cancel
//   ASK    : rescuer/agent question with giant YES / NO buttons   (serial: ASK <text>)
//   MSG    : message from rescuer, tap to dismiss                  (serial: MSG <text>)
// Physical fallback: hold BOOT button 2 s -> SOS.
//
// Serial in : ASK <text> | MSG <text> | SOS | CLEAR | CHECK
// Serial out: D,<ms>,ax,ay,az,gx,gy,gz,mic_rms,mic_peak,hr,state,still_s   (every 100 ms)
//             EVT,<name>[,value]                                           (state changes, answers)

#include <Arduino.h>
#include <Wire.h>
#include <ESP_I2S.h>
#include <Arduino_GFX_Library.h>
#include <NimBLEDevice.h>
#include <WiFi.h>
#include <WiFiUdp.h>
extern "C" {
#include "es8311.h"
}

// ---------- pins ----------
#define IIC_SDA 15
#define IIC_SCL 14
#define LCD_W 368
#define LCD_H 448
#define MCLKPIN 16
#define BCLKPIN 9
#define WSPIN 45
#define DOPIN 10
#define DIPIN 8
#define PA 46
#define BOOT_BTN 0

// ---------- tunables (placeholders until models exist) ----------
const uint32_t STILL_CHECK_MS = 30000;  // stillness before "Are you OK?" (demo value)
const uint32_t CHECK_TIMEOUT_MS = 20000; // no answer -> SOS
const uint32_t HOLD_SOS_MS = 3000;
const uint32_t HOLD_CANCEL_MS = 3000;
const float IMPACT_G = 2.8f;

// ---------- colours (RGB565) ----------
#define C_BG     0x0000
#define C_TEXT   0xFFFF
#define C_DIM    0x7BEF
#define C_GREEN  0x07E0
#define C_DKGRN  0x0320
#define C_RED    0xF800
#define C_DKRED  0x6000
#define C_AMBER  0xFD20
#define C_BLUE   0x041F
#define C_CYAN   0x07FF
#define C_PANEL  0x18E3

// ---------- display ----------
Arduino_DataBus *bus = new Arduino_ESP32QSPI(12, 11, 4, 5, 6, 7);
Arduino_CO5300 *panel = new Arduino_CO5300(bus, -1, 0, LCD_W, LCD_H, 0, 0, 0, 0);
Arduino_Canvas *gfx = new Arduino_Canvas(LCD_W, LCD_H, panel);

// ---------- I2C helpers ----------
static bool i2cW(uint8_t a, uint8_t r, uint8_t v) { Wire.beginTransmission(a); Wire.write(r); Wire.write(v); return Wire.endTransmission() == 0; }
static bool i2cR(uint8_t a, uint8_t r, uint8_t *b, size_t n) {
  Wire.beginTransmission(a); Wire.write(r);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(a, (uint8_t)n) != n) return false;
  for (size_t i = 0; i < n; i++) b[i] = Wire.read();
  return true;
}
static void expanderInit() { i2cW(0x20, 0x03, 0xF8); i2cW(0x20, 0x01, 0x00); delay(20); i2cW(0x20, 0x01, 0x07); delay(120); }

// ---------- IMU (QMI8658, from Amber firmware) ----------
static uint8_t qmiAddr = 0x6B;
static bool imuOk = false;
static float ax, ay, az, gxv, gyv, gzv;
static bool imuInit() {
  uint8_t who = 0;
  for (uint8_t a : {0x6B, 0x6A}) { if (i2cR(a, 0x00, &who, 1) && who == 0x05) { qmiAddr = a; break; } who = 0; }
  if (who != 0x05) return false;
  i2cW(qmiAddr, 0x02, 0x60); i2cW(qmiAddr, 0x03, (0x02 << 4) | 0x07); i2cW(qmiAddr, 0x04, (0x04 << 4) | 0x07); i2cW(qmiAddr, 0x08, 0x03);
  return true;
}
static void imuRead() {
  uint8_t b[12]; if (!i2cR(qmiAddr, 0x35, b, 12)) return;
  auto s = [&](int i) { return (int16_t)((b[i + 1] << 8) | b[i]); };
  ax = s(0) / 4096.f; ay = s(2) / 4096.f; az = s(4) / 4096.f; gxv = s(6) / 64.f; gyv = s(8) / 64.f; gzv = s(10) / 64.f;
}

// ---------- mic (ES8311, from Amber probe) ----------
I2SClass i2s;
static bool micOk = false;
static float micRms = 0, micPeak = 0;
static bool micInit() {
  pinMode(PA, OUTPUT); digitalWrite(PA, LOW);
  i2s.setPins(BCLKPIN, WSPIN, DIPIN, DOPIN, MCLKPIN);
  if (!i2s.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT)) return false;
  es8311_handle_t h = es8311_create(0, ES8311_ADDRRES_0); if (!h) return false;
  const es8311_clock_config_t clk = { .mclk_inverted = false, .sclk_inverted = false, .mclk_from_mclk_pin = true, .mclk_frequency = 16000 * 256, .sample_frequency = 16000 };
  if (es8311_init(h, &clk, ES8311_RESOLUTION_16, ES8311_RESOLUTION_16) != ESP_OK) return false;
  es8311_microphone_config(h, false); es8311_microphone_gain_set(h, ES8311_MIC_GAIN_36DB);
  return true;
}
static void micRead() {
  static int16_t buf[256];
  size_t n = i2s.readBytes((char *)buf, sizeof(buf)) / 2; if (!n) return;
  double s = 0; int pk = 0;
  for (size_t i = 0; i < n; i++) { int v = buf[i]; s += (double)v * v; if (abs(v) > pk) pk = abs(v); }
  micRms = sqrt(s / n); micPeak = pk;
}

// ---------- touch (FT3168 @0x38) ----------
static bool tDown = false, tWasDown = false; static int tX = 0, tY = 0; static uint32_t tDownAt = 0;
static void touchRead() {
  uint8_t b[5]; tWasDown = tDown;
  if (!i2cR(0x38, 0x02, b, 5)) return;
  tDown = (b[0] & 0x0F) > 0;
  if (tDown) { tX = ((b[1] & 0x0F) << 8) | b[2]; tY = ((b[3] & 0x0F) << 8) | b[4]; }
  if (tDown && !tWasDown) tDownAt = millis();
}
static bool tapped() { return tWasDown && !tDown; }             // released this frame
static uint32_t heldMs() { return tDown ? millis() - tDownAt : 0; }

// ---------- Garmin HR (separate BLE stream) ----------
static const NimBLEUUID HR_SVC((uint16_t)0x180D), HR_CHR((uint16_t)0x2A37);
static volatile int hrBpm = -1; static volatile uint32_t hrAt = 0;
static NimBLEAddress hrAddr; static volatile bool hrFound = false; static NimBLEClient *hrClient = nullptr;
class ScanCB : public NimBLEScanCallbacks {
  void onResult(const NimBLEAdvertisedDevice *d) override { if (!hrFound && d->isAdvertisingService(HR_SVC)) { hrAddr = d->getAddress(); hrFound = true; NimBLEDevice::getScan()->stop(); } }
} scanCB;
static void onHR(NimBLERemoteCharacteristic *, uint8_t *p, size_t n, bool) { if (n) { hrBpm = (p[0] & 1) ? (p[1] | (p[2] << 8)) : p[1]; hrAt = millis(); } }
static void hrService() {
  static uint32_t lastTry = 0;
  if (hrClient && hrClient->isConnected()) return;
  if (millis() - lastTry < 5000) return; lastTry = millis();
  if (!hrFound) { auto s = NimBLEDevice::getScan(); if (!s->isScanning()) s->start(3000, false, true); return; }
  if (!hrClient) hrClient = NimBLEDevice::createClient();
  hrClient->setConnectTimeout(3000);
  if (hrClient->connect(hrAddr)) { auto sv = hrClient->getService(HR_SVC); auto ch = sv ? sv->getCharacteristic(HR_CHR) : nullptr; if (!(ch && ch->subscribe(true, onHR))) hrClient->disconnect(); }
  else hrFound = false;
}
static int hrNow() { return (hrBpm > 0 && millis() - hrAt < 5000) ? hrBpm : -1; }

// ---------- rescuer linkState: BLE beacon + "join Wi-Fi" command, then UDP over Wi-Fi ----------
// BLE service 4c494645-0000-... ("LIFE"), write characteristic ...0001 accepts:
//   "JOIN\n<ssid>\n<password>"   -> watch joins Wi-Fi, then broadcasts HELLO on UDP 4210
// Credentials stay in RAM only (never written to flash).
#define LINK_SVC "4c494645-0000-4000-8000-00000000aa00"
#define LINK_CMD "4c494645-0000-4000-8000-00000000aa01"
#define UDP_PORT 4210
WiFiUDP udp;
static String joinSsid, joinPass; static volatile bool joinPending = false;
static IPAddress rescuerIp; static bool rescuerKnown = false;
static uint32_t lastHello = 0, wifiStartAt = 0;
enum Link { LINK_BLE, LINK_JOINING, LINK_WIFI, LINK_RESCUER };
static Link linkState = LINK_BLE;
static const char *LINK_NAMES[] = {"BLE", "JOINING", "WIFI", "RESCUER"};
static void sendRescuer(const char *line);
class CmdCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c, NimBLEConnInfo &) override {
    std::string v = c->getValue();
    if (v.rfind("JOIN\n", 0) == 0) {
      size_t a = v.find('\n', 5);
      joinSsid = String(v.substr(5, a == std::string::npos ? std::string::npos : a - 5).c_str());
      joinPass = a == std::string::npos ? String("") : String(v.substr(a + 1).c_str());
      joinPending = true;
    }
  }
} cmdCB;
static NimBLEAdvertising *adv = nullptr;
static void beaconInit() {
  NimBLEServer *srv = NimBLEDevice::createServer();
  NimBLEService *svc = srv->createService(LINK_SVC);
  svc->createCharacteristic(LINK_CMD, NIMBLE_PROPERTY::WRITE)->setCallbacks(&cmdCB);
  svc->start();
  adv = NimBLEDevice::getAdvertising();
  adv->setName("Lifeline-17");
  adv->addServiceUUID(LINK_SVC);
  adv->enableScanResponse(true);
  adv->start();
}

enum Screen { HOME, CHECK, SOS, ASK, MSG };
static Screen screen = HOME, beforeOverlay = HOME;
static const char *SCREEN_NAMES[] = {"HOME", "CHECK", "SOS", "ASK", "MSG"};
static uint32_t screenAt = 0, lastMoveAt = 0, sosAt = 0, bootHeldAt = 0;
static bool impact = false, checkFired = false;
static String askText, msgText;
static void linkSet(int l) { linkState = (Link)l; Serial.printf("EVT,linkState,%s\n", LINK_NAMES[l]); }
static void go(int si) {
  Screen s = (Screen)si;
  if ((s == ASK || s == MSG) && screen != ASK && screen != MSG) beforeOverlay = screen;
  screen = s; screenAt = millis();
  if (s == SOS) sosAt = millis();
  Serial.printf("EVT,screen,%s\n", SCREEN_NAMES[s]);
  { char e[48]; snprintf(e, sizeof e, "EVT,screen,%s", SCREEN_NAMES[s]); sendRescuer(e); }
}
static uint32_t stillMs() { return millis() - lastMoveAt; }

// ---------- drawing helpers (built-in 6x8 font, scaled) ----------
static void textC(const char *s, int y, int size, uint16_t col) {
  int w = strlen(s) * 6 * size; gfx->setTextSize(size); gfx->setTextColor(col); gfx->setCursor((LCD_W - w) / 2, y); gfx->print(s);
}
static int wrapC(const String &s, int y, int size, uint16_t col, int maxLines) {  // centered word wrap, returns next y
  int maxChars = (LCD_W - 24) / (6 * size); String line, word; int lines = 0;
  auto flush = [&]() { if (line.length() && lines < maxLines) { textC(line.c_str(), y, size, col); y += 10 * size; lines++; } line = ""; };
  for (unsigned i = 0; i <= s.length(); i++) {
    char c = i < s.length() ? s[i] : ' ';
    if (c == ' ') { if (line.length() + word.length() + (line.length() ? 1 : 0) > (unsigned)maxChars) flush(); if (word.length()) { if (line.length()) line += ' '; line += word; } word = ""; }
    else word += c;
  }
  flush(); return y;
}
static void heart(int cx, int cy, int r, uint16_t col) {
  gfx->fillCircle(cx - r / 2, cy - r / 4, r / 2 + 1, col); gfx->fillCircle(cx + r / 2, cy - r / 4, r / 2 + 1, col);
  gfx->fillTriangle(cx - r - 1, cy - r / 6, cx + r + 1, cy - r / 6, cx, cy + r, col);
}
static void ringProgress(int cx, int cy, int r, int th, float f, uint16_t col) {  // simple arc from dots
  for (int a = 0; a < (int)(360 * f); a += 3) { float rad = (a - 90) * DEG_TO_RAD; gfx->fillCircle(cx + cosf(rad) * r, cy + sinf(rad) * r, th, col); }
}
static void beaconDot(int x, int y) {
  float p = (millis() % 1500) / 1500.f;
  gfx->drawCircle(x, y, 6 + (int)(p * 12), p < 0.7f ? C_CYAN : C_PANEL);
  gfx->fillCircle(x, y, 5, C_CYAN);
}
static void fmtDur(char *o, size_t n, uint32_t ms) { uint32_t s = ms / 1000; if (s < 60) snprintf(o, n, "%lus", s); else snprintf(o, n, "%lum %02lus", s / 60, s % 60); }

// ---------- screens ----------
static void drawHome() {
  gfx->fillScreen(C_BG);
  beaconDot(30, 30);
  gfx->setTextSize(2); gfx->setTextColor(linkState == LINK_RESCUER ? C_GREEN : C_DIM); gfx->setCursor(50, 23);
  gfx->print(linkState == LINK_RESCUER ? "RESCUER LINKED" : linkState == LINK_BLE ? "BEACON ON" : linkState == LINK_JOINING ? "JOINING WI-FI" : "WI-FI, NO RESCUER");
  gfx->setTextColor(C_DIM); gfx->setCursor(LCD_W - 70, 23); gfx->print("#17");

  // heart rate
  int hr = hrNow(); char b[24];
  float beat = hr > 0 ? (sinf(millis() * 2 * PI * hr / 60000.f) > 0.6f ? 1.f : 0.f) : 0.f;
  heart(70, 130, 26 + (int)(beat * 4), hr > 0 ? C_RED : C_PANEL);
  gfx->setTextColor(C_TEXT); gfx->setTextSize(9); gfx->setCursor(120, 96);
  if (hr > 0) snprintf(b, sizeof b, "%d", hr); else snprintf(b, sizeof b, "--");
  gfx->print(b);
  gfx->setTextSize(2); gfx->setTextColor(C_DIM); gfx->setCursor(122, 172); gfx->print(hr > 0 ? "BPM  (Garmin)" : "searching heart sensor");

  // motion status
  bool moving = stillMs() < 3000;
  gfx->fillRoundRect(16, 205, LCD_W - 32, 60, 14, C_PANEL);
  gfx->fillCircle(46, 235, 10, moving ? C_GREEN : C_AMBER);
  gfx->setTextSize(3); gfx->setTextColor(C_TEXT); gfx->setCursor(70, 224);
  if (moving) gfx->print("MOVING");
  else { char d[16]; fmtDur(d, sizeof d, stillMs()); snprintf(b, sizeof b, "STILL %s", d); gfx->print(b); }

  // SOS hold button
  uint32_t h = (tDown && tDownAt && tY > 290) ? heldMs() : 0;
  float f = min(1.f, h / (float)HOLD_SOS_MS);
  gfx->fillRoundRect(16, 292, LCD_W - 32, 140, 28, C_DKRED);
  if (f > 0) gfx->fillRoundRect(16, 292, (int)((LCD_W - 32) * f), 140, 28, C_RED);
  textC("SOS", 318, 7, C_TEXT);
  textC(f > 0 ? "KEEP HOLDING..." : "HOLD FOR HELP", 392, 3, C_TEXT);
}

static void drawCheck() {
  uint32_t left = CHECK_TIMEOUT_MS - min(CHECK_TIMEOUT_MS, millis() - screenAt);
  bool flash = (millis() / 500) % 2;
  gfx->fillScreen(flash ? 0x2980 : C_BG);
  textC(impact ? "IMPACT DETECTED" : "NO MOVEMENT", 30, 3, C_AMBER);
  textC("ARE YOU", 80, 6, C_TEXT);
  textC("OK?", 140, 8, C_TEXT);
  char b[32]; snprintf(b, sizeof b, "Sending help in %lu", (left + 999) / 1000);
  textC(b, 222, 2, C_AMBER);
  gfx->fillRoundRect(16, 260, LCD_W - 32, 172, 30, C_GREEN);
  textC("I'M OK", 316, 7, C_BG);
  textC("TAP", 386, 3, C_BG);
}

static void drawSos() {
  float p = 0.5f + 0.5f * sinf(millis() / 300.f);
  uint16_t r = (uint16_t)(10 + p * 21);  // pulse red 10..31
  gfx->fillScreen(r << 11);
  ringProgress(LCD_W / 2, 120, 70, 4, 1.f, C_TEXT);
  textC("SOS", 96, 7, C_TEXT);
  textC("HELP", 216, 6, C_TEXT);
  textC("REQUESTED", 276, 4, C_TEXT);
  char d[16], b[40]; fmtDur(d, sizeof d, millis() - sosAt); snprintf(b, sizeof b, "Signal sent %s ago", d);
  textC(b, 326, 2, C_TEXT);
  textC("Stay where you are", 356, 2, C_TEXT);
  uint32_t h = heldMs(); float f = min(1.f, h / (float)HOLD_CANCEL_MS);
  if (f > 0) { gfx->fillRect(0, LCD_H - 46, (int)(LCD_W * f), 46, C_BG); textC("CANCELLING...", LCD_H - 34, 2, C_TEXT); }
  else textC("hold 3s to cancel", LCD_H - 34, 2, 0xFBEF);
}

static void drawAsk() {
  gfx->fillScreen(C_BG);
  gfx->fillRect(0, 0, LCD_W, 44, C_BLUE);
  textC("RESCUER ASKS", 14, 2, C_TEXT);
  wrapC(askText, 70, 4, C_TEXT, 4);
  gfx->fillRoundRect(12, 262, 166, 170, 26, C_GREEN);
  gfx->fillRoundRect(190, 262, 166, 170, 26, C_RED);
  gfx->setTextSize(6); gfx->setTextColor(C_BG); gfx->setCursor(42, 320); gfx->print("YES");
  gfx->setTextColor(C_TEXT); gfx->setCursor(237, 320); gfx->print("NO");
}

static void drawMsg() {
  gfx->fillScreen(0x0006);
  gfx->fillRect(0, 0, LCD_W, 44, C_BLUE);
  textC("FROM RESCUE TEAM", 14, 2, C_TEXT);
  wrapC(msgText, 90, 4, C_TEXT, 6);
  textC("tap to close", LCD_H - 34, 2, C_DIM);
}

// ---------- linkState service ----------
static void handleCommand(String in);
static void sendRescuer(const char *line) {
  if (linkState < LINK_WIFI) return;
  udp.beginPacket(rescuerKnown ? rescuerIp : IPAddress(255, 255, 255, 255), UDP_PORT);
  udp.write((const uint8_t *)line, strlen(line)); udp.endPacket();
}
static void linkService() {
  if (joinPending) {
    joinPending = false;
    Serial.printf("EVT,join_request,%s\n", joinSsid.c_str());
    WiFi.mode(WIFI_STA); WiFi.setSleep(true);
    WiFi.begin(joinSsid.c_str(), joinPass.c_str());
    wifiStartAt = millis(); linkSet(LINK_JOINING);
    msgText = "Rescuer nearby. Connecting..."; go(MSG);
  }
  if (linkState == LINK_JOINING) {
    if (WiFi.status() == WL_CONNECTED) {
      udp.begin(UDP_PORT);
      Serial.printf("EVT,wifi_ip,%s,gw,%s\n", WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str());
      linkSet(LINK_WIFI);
      msgText = "Wi-Fi joined. Looking for rescue team..."; if (screen == MSG) screenAt = millis(); else go(MSG);
    } else if (millis() - wifiStartAt > 20000) {
      Serial.printf("EVT,wifi_fail,%d\n", WiFi.status());  // 1=no SSID found, 4=connect failed (often wrong password), 6=disconnected
      WiFi.disconnect(true); WiFi.mode(WIFI_OFF); linkSet(LINK_BLE);
      msgText = WiFi.status() == WL_NO_SSID_AVAIL ? "Wi-Fi network not found (needs 2.4 GHz). Still sending beacon." : "Wi-Fi rejected (check password). Still sending beacon."; go(MSG);
    }
  }
  if (linkState >= LINK_WIFI) {
    if (WiFi.status() != WL_CONNECTED) { rescuerKnown = false; linkSet(LINK_JOINING); wifiStartAt = millis(); return; }
    if (!rescuerKnown && millis() - lastHello > 1500) {
      lastHello = millis(); char h[64];
      snprintf(h, sizeof h, "HELLO,17,%s", WiFi.localIP().toString().c_str()); sendRescuer(h);
    }
    int n = udp.parsePacket();
    if (n > 0) {
      char buf[256]; int len = udp.read(buf, sizeof(buf) - 1); buf[len > 0 ? len : 0] = 0;
      String in(buf); in.trim();
      if (!rescuerKnown) {
        rescuerIp = udp.remoteIP(); rescuerKnown = true; linkSet(LINK_RESCUER);
        Serial.printf("EVT,rescuer,%s\n", rescuerIp.toString().c_str());
        msgText = "Rescue team connected. Help is near."; go(MSG);
      }
      if (in != "ACK") handleCommand(in);
    }
  }
}
// ---------- logic ----------
static void handleCommand(String in) {
  if (in.startsWith("ASK ")) { askText = in.substring(4); go(ASK); }
  else if (in.startsWith("MSG ")) { msgText = in.substring(4); go(MSG); }
  else if (in == "STATUS") Serial.printf("EVT,status,link=%s,wifi=%d,ip=%s,gw=%s,rssi=%d\n", LINK_NAMES[linkState], WiFi.status(), WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str(), WiFi.RSSI());
  else if (in == "SOS") go(SOS);
  else if (in == "CHECK") { impact = false; go(CHECK); }
  else if (in == "CLEAR") { lastMoveAt = millis(); checkFired = false; go(HOME); }
}
static void handleSerial() {
  static String in;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      in.trim(); handleCommand(in); in = "";
    } else if (in.length() < 200) in += c;
  }
}

static void updateLogic() {
  // motion / impact (placeholder for the on-device model)
  float amag = sqrtf(ax * ax + ay * ay + az * az), gmag = sqrtf(gxv * gxv + gyv * gyv + gzv * gzv);
  if (fabsf(amag - 1.f) > 0.08f || gmag > 15.f) { lastMoveAt = millis(); checkFired = false; }
  if (amag > IMPACT_G && screen == HOME) { impact = true; Serial.printf("EVT,impact,%.2f\n", amag); go(CHECK); }
  if (screen == HOME && !checkFired && stillMs() > STILL_CHECK_MS) { checkFired = true; impact = false; Serial.println("EVT,still_long"); go(CHECK); }

  // BOOT button hold -> SOS
  if (digitalRead(BOOT_BTN) == LOW) { if (!bootHeldAt) bootHeldAt = millis(); if (screen != SOS && millis() - bootHeldAt > 2000) { Serial.println("EVT,sos,button"); go(SOS); } }
  else bootHeldAt = 0;

  switch (screen) {
    case HOME:
      if (tDown && tY > 290 && heldMs() > HOLD_SOS_MS) { Serial.println("EVT,sos,touch"); go(SOS); }
      break;
    case CHECK:
      if (tapped() && tY > 250) { Serial.println("EVT,check,ok"); lastMoveAt = millis(); go(HOME); }
      else if (millis() - screenAt > CHECK_TIMEOUT_MS) { Serial.println("EVT,sos,no_response"); go(SOS); }
      break;
    case SOS:
      if (heldMs() > HOLD_CANCEL_MS && millis() - screenAt > 1500) { Serial.println("EVT,sos_cancel"); tDownAt = 0; lastMoveAt = millis(); checkFired = false; go(HOME); }
      break;
    case ASK:
      if (tapped() && tY > 255) { bool yes = tX < LCD_W / 2; Serial.printf("EVT,answer,%s,%s\n", yes ? "YES" : "NO", askText.c_str());
        { String e = String("EVT,answer,") + (yes ? "YES," : "NO,") + askText; sendRescuer(e.c_str()); } go(beforeOverlay); }
      break;
    case MSG:
      if (tapped() && millis() - screenAt > 500) { Serial.println("EVT,msg_read"); go(beforeOverlay); }
      break;
  }
}

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 2500) delay(10);
  delay(1500);  // let USB come up so boot steps are visible
  Serial.println("EVT,boot,lifeline_watch_ui");
  pinMode(BOOT_BTN, INPUT_PULLUP);
  Serial.println("BOOT,i2c"); Serial.flush();
  Wire.begin(IIC_SDA, IIC_SCL); Wire.setClock(400000);
  expanderInit();
  Serial.println("BOOT,display"); Serial.flush();
  if (!gfx->begin()) Serial.println("EVT,error,display");
  panel->setBrightness(230);
  imuOk = imuInit(); micOk = micInit();
  Serial.printf("EVT,sensors,imu=%d,mic=%d\n", imuOk, micOk);
  Serial.println("BOOT,ble"); Serial.flush();
  NimBLEDevice::init("Lifeline");
  auto s = NimBLEDevice::getScan(); s->setScanCallbacks(&scanCB); s->setActiveScan(true);
  Serial.println("BOOT,beacon"); Serial.flush();
  beaconInit();
  Serial.println("BOOT,done"); lastMoveAt = millis();
  go(HOME);
}

void loop() {
  static uint32_t lastImu = 0, lastUi = 0, lastCsv = 0;
  uint32_t now = millis();
  if (imuOk && now - lastImu >= 16) { lastImu = now; imuRead(); }
  if (micOk) micRead();
  touchRead();
  handleSerial();
  hrService();
  linkService();
  updateLogic();
  if (now - lastUi >= 50) {
    lastUi = now;
    switch (screen) { case HOME: drawHome(); break; case CHECK: drawCheck(); break; case SOS: drawSos(); break; case ASK: drawAsk(); break; case MSG: drawMsg(); break; }
    gfx->flush();
  }
  static uint32_t lastUp = 0;
  if (linkState == LINK_RESCUER && now - lastUp >= 1000) {
    lastUp = now; char d[96];
    snprintf(d, sizeof d, "D,%s,hr=%d,still_s=%lu,mic=%.0f", SCREEN_NAMES[screen], hrNow(), stillMs() / 1000, micRms); sendRescuer(d);
  }
  if (now - lastCsv >= 100) {
    lastCsv = now;
    Serial.printf("D,%lu,%.3f,%.3f,%.3f,%.1f,%.1f,%.1f,%.0f,%.0f,%d,%s,%lu\n", now, ax, ay, az, gxv, gyv, gzv, micRms, micPeak, hrNow(), SCREEN_NAMES[screen], stillMs() / 1000);
  }
}
