// CAIRN watch — 30 min history ring in PSRAM (§9.2) and HISTORY upload (§8.4).
#pragma once
#include "core.h"
#include <HTTPClient.h>

struct HistRec { uint32_t t; uint8_t bs; uint8_t hr; uint16_t mr; uint8_t vad; uint8_t scr; };   // 10 B packed-ish
struct HistEv { uint32_t t; char ev[14]; char v[14]; };
static HistRec *hist = nullptr; static int histIdx = 0, histN = 0;
#define HEV_N 64
static HistEv hev[HEV_N]; static int hevIdx = 0, hevN = 0;
static void histInit() { hist = (HistRec *)ps_malloc(sizeof(HistRec) * HISTORY_S); }
static void histTick() {
  if (!hist) return;
  int h = hrNow();
  hist[histIdx] = {millis() / 1000, (uint8_t)bodyCls.label, (uint8_t)(h > 0 ? min(h, 255) : 0), (uint16_t)min(65535.f, motionRms * 1000), (uint8_t)vad, (uint8_t)currentScreenId()};
  histIdx = (histIdx + 1) % HISTORY_S; if (histN < HISTORY_S) histN++;
}
static void histEvent(const char *ev, const char *v) {
  HistEv &e = hev[hevIdx]; e.t = millis() / 1000; strlcpy(e.ev, ev, sizeof e.ev); strlcpy(e.v, v, sizeof e.v);
  hevIdx = (hevIdx + 1) % HEV_N; if (hevN < HEV_N) hevN++;
}
static void historyUpload(uint32_t since) {
  if (!hist) { evt("error,no_psram"); return; }
  if (!rescuerKnown || WiFi.status() != WL_CONNECTED) { evt("error,no_wifi"); return; }
  uint32_t now = millis() / 1000, from = since >= now ? 0 : now - since;
  size_t cap = (size_t)histN * 80 + HEV_N * 80 + 64; char *body = (char *)ps_malloc(cap); if (!body) { evt("error,no_psram"); return; }
  size_t k = 0; int n = 0;
  for (int i = 0; i < histN; i++) {
    const HistRec &r = hist[(histIdx - histN + i + HISTORY_S) % HISTORY_S]; if (r.t < from) continue;
    k += snprintf(body + k, cap - k, "{\"t\":%lu,\"bs\":\"%s\",\"hr\":%s,\"mr\":%.2f,\"vad\":%d,\"scr\":\"%s\"}\n", (unsigned long)r.t, BODY_NAMES[r.bs],
                  r.hr ? String(r.hr).c_str() : "null", r.mr / 1000.f, r.vad, SCREEN_NAMES[r.scr]);
    n++;
  }
  for (int i = 0; i < hevN; i++) {
    const HistEv &e = hev[(hevIdx - hevN + i + HEV_N) % HEV_N]; if (e.t < from) continue;
    k += snprintf(body + k, cap - k, "{\"t\":%lu,\"ev\":\"%s\",\"v\":\"%s\"}\n", (unsigned long)e.t, e.ev, e.v);
  }
  HTTPClient http; String url = "http://" + rescuerIp.toString() + ":8000/api/watch/" + id4 + "/history";
  http.setTimeout(8000); http.begin(url); http.addHeader("Content-Type", "application/x-ndjson");
  int code = http.POST((uint8_t *)body, k); http.end(); free(body);
  if (code >= 200 && code < 300) evt("history_uploaded,%d", n); else evt("error,http_%d", code);
}
