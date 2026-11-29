// CAIRN watch — GATT server + adverts (§7, §8.1), Wi-Fi/UDP (§8.4), proximity (§6.5), unified command parser (§8.3).
#pragma once
#include "core.h"

// ---------- GATT ----------
static NimBLEServer *srv = nullptr; static NimBLECharacteristic *cmdChr = nullptr, *infoChr = nullptr;
static NimBLEAdvertising *adv = nullptr;
static QueueHandle_t cmdQ = nullptr;
struct CmdMsg { char s[512]; };
static volatile bool evConnect = false, evDisconnect = false; static volatile uint16_t evHandle = 0xFFFF;
static volatile int mtuChanged = 0;

class SrvCB : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer *, NimBLEConnInfo &ci) override { evHandle = ci.getConnHandle(); evConnect = true; }
  void onDisconnect(NimBLEServer *, NimBLEConnInfo &, int) override { evDisconnect = true; }
  void onMTUChange(uint16_t m, NimBLEConnInfo &) override { mtuChanged = m; }
} srvCB;
class CmdCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *c, NimBLEConnInfo &) override {
    CmdMsg m; std::string v = c->getValue(); size_t n = min(v.size(), sizeof(m.s) - 1); memcpy(m.s, v.data(), n); m.s[n] = 0;
    if (cmdQ) xQueueSend(cmdQ, &m, 0);
  }
} cmdCB;
class EvtCB : public NimBLECharacteristicCallbacks {
  void onSubscribe(NimBLECharacteristic *, NimBLEConnInfo &, uint16_t sub) override { evtSubscribed = sub & 1; }
} evtCB;

static void updateInfo() {
  if (!infoChr) return;
  String s = String("{\"schema\":\"cairn.watch.info.v1\",\"device_id\":\"") + devIdHex + "\",\"fw\":\"" FW_VERSION "\",\"lang\":\"" + lang + "\",\"phrases\":" + phrasesJsonList() + "}";
  infoChr->setValue(s.c_str());
}

static void advApply() {
  if (!adv) return;
  adv->stop();
  NimBLEAdvertisementData ad, sr;
  ad.setFlags(BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP);
  char name[16];
  if (mode == M_DORMANT) {
    snprintf(name, sizeof name, "CAIRN-D%s", id4);
    adv->setMinInterval(ADV_INTERVAL_DORMANT_MS * 8 / 5); adv->setMaxInterval(ADV_INTERVAL_DORMANT_MS * 8 / 5);
  } else {
    snprintf(name, sizeof name, "CAIRN-%s", id4);
    beaconBuild(); ad.setManufacturerData(beaconPayload, 22);
    adv->setMinInterval(ADV_INTERVAL_RESCUE_MS * 8 / 5); adv->setMaxInterval(ADV_INTERVAL_RESCUE_MS * 8 / 5);
  }
  sr.setName(name); sr.setCompleteServices(NimBLEUUID(LINK_SVC));
  adv->setAdvertisementData(ad); adv->setScanResponseData(sr);
  adv->start();
}
static void beaconTick() {
  if (mode == M_DORMANT || !adv) return;
  if (beaconBuild()) {
    NimBLEAdvertisementData ad; ad.setFlags(BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP); ad.setManufacturerData(beaconPayload, 22);
    adv->setAdvertisementData(ad);
  }
  if (!adv->isAdvertising()) adv->start();
}
static void gattInit() {
  cmdQ = xQueueCreate(8, sizeof(CmdMsg));
  srv = NimBLEDevice::createServer(); srv->setCallbacks(&srvCB); srv->advertiseOnDisconnect(true);
  NimBLEService *svc = srv->createService(LINK_SVC);
  cmdChr = svc->createCharacteristic(LINK_CMD, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::WRITE_NR); cmdChr->setCallbacks(&cmdCB);
  evtChr = svc->createCharacteristic(LINK_EVT, NIMBLE_PROPERTY::NOTIFY); evtChr->setCallbacks(&evtCB);
  infoChr = svc->createCharacteristic(LINK_INFO, NIMBLE_PROPERTY::READ);
  updateInfo();
  svc->start();
  NimBLEDevice::setMTU(247);
  adv = NimBLEDevice::getAdvertising();
  advApply();
}

// ---------- legacy linkState + Wi-Fi / UDP ----------
enum LinkSt { LS_BLE = 0, LS_JOINING, LS_WIFI, LS_RESCUER };
static const char *LS_NAMES[] = {"BLE", "JOINING", "WIFI", "RESCUER"};
static int linkSt = LS_BLE;
static String joinSsid, joinPass; static bool joinPending = false; static uint32_t wifiStartAt = 0, lastHello = 0;
static bool wifiUp() { return linkSt >= LS_WIFI && WiFi.status() == WL_CONNECTED; }
static void linkSet(int l) { if (l == linkSt) return; linkSt = l; evt("linkState,%s", LS_NAMES[l]); }
static int linkIndicator() { if (mode == M_LINKED) return 2; if (gattConnected || linkSt >= LS_JOINING) return 1; return 0; }

static void linkUp() {
  linkLastRx = millis();
  if (mode == M_LINKED) return;
  if (mode == M_DORMANT) return;   // a dormant watch must be activated first
  setMode(M_LINKED, "link");
  requestOverlay(OV_CONNECTED);
}
static void wifiService() {
  if (joinPending) {
    joinPending = false; evt("join_request,%s", joinSsid.c_str());
    WiFi.mode(WIFI_STA); WiFi.setSleep(true); WiFi.begin(joinSsid.c_str(), joinPass.c_str());
    wifiStartAt = millis(); linkSet(LS_JOINING);
    if (mode != M_LINKED) requestOverlay(OV_CONNECTING);
  }
  if (linkSt == LS_JOINING) {
    if (WiFi.status() == WL_CONNECTED) {
      udp.begin(UDP_PORT);
      evt("wifi_ip,%s,gw,%s", WiFi.localIP().toString().c_str(), WiFi.gatewayIP().toString().c_str());
      linkSet(LS_WIFI);
    } else if (millis() - wifiStartAt > 20000) {
      evt("wifi_fail,%d", WiFi.status());
      WiFi.disconnect(true); WiFi.mode(WIFI_OFF); linkSet(LS_BLE);
    }
  }
  if (linkSt >= LS_WIFI) {
    if (WiFi.status() != WL_CONNECTED) { rescuerKnown = false; linkSet(LS_JOINING); wifiStartAt = millis(); return; }
    if (!rescuerKnown && millis() - lastHello > 1500) { lastHello = millis(); char h[64]; snprintf(h, sizeof h, "HELLO,%s,%s", id4, WiFi.localIP().toString().c_str()); udpSend(h); }
    int n;
    while ((n = udp.parsePacket()) > 0) {
      static char buf[600]; int len = udp.read(buf, sizeof(buf) - 1); buf[len > 0 ? len : 0] = 0;
      IPAddress from = udp.remoteIP();
      if (from == WiFi.localIP()) continue;   // our own broadcast
      String in(buf); in.trim();
      if (in.startsWith("HELLO,") && !rescuerKnown) continue;   // another watch
      if (!rescuerKnown) { rescuerIp = from; rescuerKnown = true; linkSet(LS_RESCUER); evt("rescuer,%s", from.toString().c_str()); linkUp(); }
      if (from == rescuerIp) linkUp();
      if (in == "ACK") continue;
      if (in.startsWith("JOIN\n")) { handleCommand(in, SRC_UDP); continue; }
      int s = 0; while (s <= (int)in.length()) { int e = in.indexOf('\n', s); if (e < 0) e = in.length(); String l = in.substring(s, e); l.trim(); if (l.length()) handleCommand(l, SRC_UDP); s = e + 1; }
    }
  }
}

// ---------- GATT service in loop ----------
static uint32_t lastSnapAt = 0;
static void gattService() {
  if (evConnect) {
    evConnect = false; gattConnected = true; gattHandle = evHandle; gattMtu = srv->getPeerMTU(gattHandle); if (gattMtu < 23) gattMtu = 23;
    if (mode != M_LINKED && mode != M_DORMANT) requestOverlay(OV_CONNECTING);
    if (mode != M_DORMANT) NimBLEDevice::startAdvertising();   // keep the beacon visible while connected
  }
  if (evDisconnect) {
    evDisconnect = false; gattConnected = srv->getConnectedCount() > 0; if (!gattConnected) { evtSubscribed = false; gattHandle = 0xFFFF; helloSeen = false; }
    if (!adv->isAdvertising()) adv->start();
  }
  if (mtuChanged) { gattMtu = mtuChanged; mtuChanged = 0; }
  CmdMsg m;
  while (cmdQ && xQueueReceive(cmdQ, &m, 0) == pdTRUE) {
    String in(m.s); linkLastRx = millis();
    if (in.startsWith("JOIN\n")) { handleCommand(in, SRC_GATT); continue; }
    int s = 0; while (s <= (int)in.length()) { int e = in.indexOf('\n', s); if (e < 0) e = in.length(); String l = in.substring(s, e); l.trim(); if (l.length()) handleCommand(l, SRC_GATT); s = e + 1; }
  }
  // link_lost: no traffic for 15 s and no GATT connection (§8.1)
  if (mode == M_LINKED && !gattConnected && millis() - linkLastRx > LINK_TIMEOUT_MS) {
    rescuerKnown = false; helloSeen = false; if (linkSt == LS_RESCUER) linkSet(LS_WIFI);
    setMode(M_RESCUE, "link_lost");
  }
  // snapshots every 2 s while connected
  if ((gattConnected && evtSubscribed) || rescuerKnown) {
    if (millis() - lastSnapAt >= SNAP_PERIOD_MS) { lastSnapAt = millis(); sendSnapshot(false); }
  }
}

// ---------- proximity (§6.5) ----------
static int proxRing[PROX_MEDIAN_N]; static int proxRingN = 0, proxRingIdx = 0; static uint32_t proxLastReadAt = 0;
static int proxHist[10]; static int proxHistN = 0, proxHistIdx = 0;
static int proxCand = PB_UNKNOWN, proxHoldCnt = 0; static uint32_t proxOverrideUntil = 0;
static void proxEmit() { evt("prox,%s,%d,%d,%s", PROX_NAMES[proxBand], proxHasRssi ? proxRssi : 0, proxTrend, PROX_SRC_NAMES[proxSource]); }
static void proxBandSet(int b) {
  if (b == proxBand) return;
  proxBand = b; proxEmit();
  if (b == PB_VERY_CLOSE && !veryCloseShown && mode != M_DORMANT) { veryCloseShown = true; requestOverlay(OV_VERYCLOSE); }
}
static void proxTick() {
  int r = 0; bool got = false; int src = 0;
  if (gattConnected && gattHandle != 0xFFFF) { int8_t rr; if (ble_gap_conn_rssi(gattHandle, &rr) == 0 && rr != 127) { r = rr; got = true; src = 0; } }
  if (!got && WiFi.status() == WL_CONNECTED) { r = WiFi.RSSI(); if (r != 0) { got = true; src = 1; } }
  if (got) {
    proxRing[proxRingIdx] = r; proxRingIdx = (proxRingIdx + 1) % PROX_MEDIAN_N; if (proxRingN < PROX_MEDIAN_N) proxRingN++;
    proxLastReadAt = millis();
    int t[PROX_MEDIAN_N]; memcpy(t, proxRing, sizeof t); std::sort(t, t + proxRingN);
    proxRssi = t[proxRingN / 2]; proxHasRssi = true;
    proxHist[proxHistIdx] = proxRssi; proxHistIdx = (proxHistIdx + 1) % 10; if (proxHistN < 10) proxHistN++;
    if (proxHistN == 10) {
      float a = 0, b = 0; for (int k = 0; k < 5; k++) { b += proxHist[(proxHistIdx + k) % 10]; a += proxHist[(proxHistIdx + 5 + k) % 10]; }
      float d = (a - b) / 5; proxTrend = d > PROX_TREND_DB ? 1 : d < -PROX_TREND_DB ? -1 : 0;
    }
  }
  if (millis() < proxOverrideUntil) return;   // street node's estimate wins for 15 s
  if (!proxHasRssi || millis() - proxLastReadAt > PROX_UNKNOWN_S * 1000UL) {
    if (proxHasRssi && millis() - proxLastReadAt > PROX_UNKNOWN_S * 1000UL) { proxHasRssi = false; proxRingN = 0; proxHistN = 0; proxTrend = 0; }
    proxHoldCnt = 0; proxBandSet(PB_UNKNOWN); return;
  }
  if (!got) return;
  proxSource = src;
  int cand = proxRssi >= PROX_VERY_CLOSE_DBM ? PB_VERY_CLOSE : proxRssi >= PROX_NEAR_DBM ? PB_NEAR : PB_IN_RANGE;
  if (proxBand == PB_UNKNOWN) { proxBandSet(PB_IN_RANGE); proxHoldCnt = 0; }
  if (cand == proxBand) { proxHoldCnt = 0; return; }
  if (cand != proxCand) { proxCand = cand; proxHoldCnt = 0; }
  if (++proxHoldCnt >= PROX_HOLD_S) { proxHoldCnt = 0; proxBandSet(cand); }
}

// ---------- unified command parser (§8.3) ----------
static void historyUpload(uint32_t since);   // history.h
static bool authCheck(uint8_t type, const String &args, const char **err);   // auth.h

// split "a,b,rest": fills up to n fields, last takes the rest
static int splitFields(const String &s, String *f, int n) {
  int k = 0, p = 0;
  while (k < n - 1) { int c = s.indexOf(',', p); if (c < 0) break; f[k++] = s.substring(p, c); p = c + 1; }
  f[k++] = s.substring(p); return k;
}
static void handleCommand(String in, int src) {
  if (in.startsWith("JOIN\\n")) { in.replace("\\n", "\n"); }   // serial is line-based: accept a literal \n
  if (in.startsWith("JOIN\n")) {
    int a = in.indexOf('\n', 5);
    joinSsid = a < 0 ? in.substring(5) : in.substring(5, a); joinPass = a < 0 ? String("") : in.substring(a + 1);
    joinPass.trim(); joinPending = true; return;
  }
  in.trim(); if (!in.length()) return;
  // legacy space forms
  if (in.startsWith("ASK ")) in = "ASKTEXT," + in.substring(4);
  else if (in.startsWith("MSG ")) in = "SHOW,TEAM," + in.substring(4);
  int c = in.indexOf(','); String name = c < 0 ? in : in.substring(0, c); String args = c < 0 ? String("") : in.substring(c + 1);
  bool passive = name == "PING" || name == "ACK" || name == "HELLO" || name == "TIME" || name == "SNAP" || name == "STATUS" || name == "PROX";
  if (src != SRC_SERIAL && !passive) rescuerQuietUntil = millis() + RESCUER_QUIET_S * 1000UL;
  String f[4];

  if (name == "PING" || name == "ACK") return;
  else if (name == "HELLO") { helloSeen = true; nodeId = args; linkUp(); }
  else if (name == "STATUS") {
    char bh[45]; beaconBuild(); for (int i = 0; i < 22; i++) snprintf(bh + 2 * i, 3, "%02x", beaconPayload[i]);
    evt("status,mode=%s,link=%s,screen=%s,wifi=%d,ip=%s,rssi=%d,gatt=%d,mtu=%d,prox=%s,ffat=%d,phrases=%d,lang=%s,fw=%s,beacon=%s", MODE_NAMES[mode], LS_NAMES[linkSt], SCREEN_NAMES[currentScreenId()],
        WiFi.status(), WiFi.localIP().toString().c_str(), WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0, gattConnected, gattMtu, PROX_NAMES[proxBand], ffatOk,
        [] { int n = 0; for (int i = 1; i < N_PHRASES; i++) n += phraseExists(PHRASE_IDS[i]); return n; }(), lang.c_str(), FW_VERSION, bh);
  }
  else if (name == "SNAP") sendSnapshot(true);
  else if (name == "ARM") { if (src != SRC_SERIAL) { evt("error,auth_required"); return; } if (mode == M_DORMANT) setMode(M_RESCUE, "serial"); else forceScreenEvt = true; }
  else if (name == "DISARM") {
    if (src == SRC_SERIAL && !args.length()) { setMode(M_DORMANT, "serial"); return; }
    const char *err; if (!authCheck(0xA0, args, &err)) { evt("error,%s", err); return; }
    setMode(M_DORMANT, "disarm");
  }
  else if (name == "ACTIVATE") {
    const char *err; if (!authCheck(0xA1, args, &err)) { evt("error,%s", err); return; }
    if (mode == M_DORMANT) setMode(M_RESCUE, "activate");
  }
  else if (name == "ASK") {
    int n = splitFields(args, f, 3); String qid = f[0]; qid.trim(); if (!qid.length()) { evt("error,bad_args"); return; }
    int mask = (n >= 2 && f[1].length()) ? f[1].toInt() : 3; if (mask <= 0 || mask > 7) mask = 3;
    String txt = n >= 3 && f[2].length() ? f[2] : questionText(qid);
    requestOverlay(OV_ASK, qid, txt, mask);
  }
  else if (name == "ASKTEXT") requestOverlay(OV_ASK, "CUSTOM", args, 3);
  else if (name == "PLAY") { if (mode == M_DORMANT) { evt("error,dormant"); return; } if (playPhrase(args, true)) { const char *t = phraseText(args); if (t) requestOverlay(OV_MSG, "PHRASE", t); } }
  else if (name == "SHOW") { int n = splitFields(args, f, 2); String k = f[0]; if (n < 2 || (k != "TEAM" && k != "OFFICIAL")) { evt("error,bad_args"); return; } requestOverlay(OV_MSG, k, f[1]); }
  else if (name == "CHECKIN" || name == "CHECK") startCheck(false);
  else if (name == "SOS") { startSos("cmd", true); forceScreenEvt = true; }
  else if (name == "CLEAR") {
    checkOn = false; ov = OV_NONE; ovqN = 0; sosActive = false; moveCheckOn = false; base = SC_HOME; needsAttention = false;
    lastMoveAt = millis(); stillArmed = false; impactPending = false; forceScreenEvt = true;
  }
  else if (name == "LANG") { if (args != "de" && args != "en" && args != "ar") { evt("error,bad_args"); return; } lang = args; storeSaveLang(); updateInfo(); evt("lang,%s", lang.c_str()); }
  else if (name == "RECORD") { int s = args.length() ? args.toInt() : CLIP_MAX_S; requestOverlay(OV_TALK, "", "", constrain(s, 1, CLIP_MAX_S)); }
  else if (name == "PLAYURL") {
    if (!args.length()) { evt("error,bad_args"); return; }
    if (mode == M_DORMANT) { evt("error,playurl_dormant"); return; }
    if (ov == OV_TALK) { if (talkSt == TK_REC) { evt("error,playurl_recording"); return; } talkStartPlayUrl(args); return; }   // Talk screen already open: play now
    int r = requestOverlay(OV_TALK, args, "", CLIP_MAX_S);
    if (r == 1) evt("error,playurl_queued,%s", SCREEN_NAMES[currentScreenId()]); else if (r == 2) evt("error,playurl_queue_full");
  }
  else if (name == "HISTORY") historyUpload(args.length() ? (uint32_t)args.toInt() : HISTORY_S);
  else if (name == "SYNCPHRASES") { syncPhrases(args); updateInfo(); }
  else if (name == "TIME") { uint32_t t = strtoul(args.c_str(), nullptr, 10); if (!t) { evt("error,bad_args"); return; } timeSet = true; timeBaseUnix = t; timeBaseMs = millis(); evt("time,%lu", (unsigned long)t); }
  else if (name == "PROX") {
    int b = -1; for (int i = 0; i < 4; i++) if (args == PROX_NAMES[i]) b = i;
    if (b < 0) { evt("error,bad_args"); return; }
    proxOverrideUntil = millis() + PROX_OVERRIDE_MS; proxSource = 2;
    if (b == proxBand) proxEmit(); else proxBandSet(b);
  }
  else if (name == "SIMBATT") { simBatt = args.toInt(); if (simBatt < 0) { simBatt = -1; evt("battery,%d,real", batteryPct); } else { simBatt = min(simBatt, 100); evt("battery,%d,sim", simBatt); } }
  else if (name == "IMU") { for (int i = 0; i < 10; i++) { imuRead(); Serial.printf("DBG,imu,%.3f,%.3f,%.3f,%.1f,%.1f,%.1f,rms=%.3f\n", ax, ay, az, gxv, gyv, gzv, motionRms); delay(50); } }   // debug only
  else evt("error,unknown_cmd,%s", name.c_str());
}

static void serialService() {
  static String in;
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n' || ch == '\r') { in.trim(); if (in.length()) handleCommand(in, SRC_SERIAL); in = ""; }
    else if (in.length() < 500) in += ch;
  }
}
