// Display probe: tries SH8601 then CO5300 drivers, 8 s each, in a loop.
// Each attempt fills the screen with colours and a big label naming the driver.
#include <Arduino.h>
#include <Wire.h>
#include <Arduino_GFX_Library.h>

#define IIC_SDA 15
#define IIC_SCL 14

static void tca(uint8_t reg, uint8_t v) { Wire.beginTransmission(0x20); Wire.write(reg); Wire.write(v); Wire.endTransmission(); }
static void expanderReset() {
  tca(0x03, 0xF8);           // P0..P2 outputs
  tca(0x01, 0x00); delay(20);
  tca(0x01, 0x07); delay(120);
}

Arduino_DataBus *bus = new Arduino_ESP32QSPI(12, 11, 4, 5, 6, 7);
Arduino_SH8601 *sh = new Arduino_SH8601(bus, -1, 0, false, 368, 448);
Arduino_CO5300 *co = new Arduino_CO5300(bus, -1, 0, 368, 448, 0, 0, 0, 0);

static void attempt(Arduino_OLED *g, const char *name, uint16_t bg) {
  expanderReset();
  bool ok = g->begin();
  Serial.printf("[PROBE] %s begin=%d\n", name, ok);
  g->setBrightness(255);
  uint16_t cols[] = {RED, GREEN, BLUE};
  for (uint16_t c : cols) { g->fillScreen(c); delay(400); }
  g->fillScreen(bg);
  g->setTextColor(WHITE); g->setTextSize(6);
  g->setCursor(30, 180); g->print(name);
  g->setTextSize(3); g->setCursor(30, 260); g->print("driver test");
  delay(8000);
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Wire.begin(IIC_SDA, IIC_SCL);
  Serial.println("[PROBE] start");
}

RTC_NOINIT_ATTR uint32_t bootCount;
void loop() {
  bootCount++;
  if (bootCount & 1) attempt(sh, "SH8601", 0x001F);   // blue background
  else               attempt(co, "CO5300", 0xF800);   // red background
  esp_restart();  // next boot tries the other driver
}
