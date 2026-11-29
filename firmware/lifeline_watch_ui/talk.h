// CAIRN watch — TALK: victim clip recording + upload, rescuer clip download + playback (§8.4, W9).
#pragma once
#include "core.h"
#include <HTTPClient.h>

enum TalkSt { TK_IDLE = 0, TK_REC, TK_SENT, TK_PLAY };
static int talkSt = TK_IDLE; static uint32_t talkAt = 0, talkActAt = 0;
static uint8_t *clipMem = nullptr;                 // 44 B WAV header + samples
static uint8_t *dlMem = nullptr; static size_t dlLen = 0, dlOff = 0, dlSz = 0;
static uint8_t peaks[22]; static uint32_t playDurMs = 0;
#define DL_CAP (44 + CLIP_MAX_S * 32000 + 4096)
static void talkInit() {
  clipMem = (uint8_t *)ps_malloc(44 + CLIP_MAX_S * 32000); dlMem = (uint8_t *)ps_malloc(DL_CAP);
  if (clipMem) { recBuf = (int16_t *)(clipMem + 44); recCap = CLIP_MAX_S * 16000; }
}
static void wavHeader(uint8_t *h, uint32_t dataBytes) {
  auto w32 = [&](int o, uint32_t v) { h[o] = v; h[o + 1] = v >> 8; h[o + 2] = v >> 16; h[o + 3] = v >> 24; };
  memcpy(h, "RIFF", 4); w32(4, 36 + dataBytes); memcpy(h + 8, "WAVEfmt ", 8); w32(16, 16);
  h[20] = 1; h[21] = 0; h[22] = 1; h[23] = 0; w32(24, 16000); w32(28, 32000); h[32] = 2; h[33] = 0; h[34] = 16; h[35] = 0;
  memcpy(h + 36, "data", 4); w32(40, dataBytes);
}
static void talkUpload() {
  delay(25);   // let the mic task finish its last block
  uint32_t ms = recLen / 16;
  if (ms < TALK_MIN_MS) { talkSt = TK_IDLE; return; }   // accidental tap
  if (!rescuerKnown || WiFi.status() != WL_CONNECTED) { evt("error,no_wifi"); talkSt = TK_IDLE; return; }
  wavHeader(clipMem, recLen * 2);
  // Plain-socket POST in 4 KB chunks: HTTPClient's single large write failed (http_-1) on a slow network.
  size_t total = 44 + recLen * 2; WiFiClient c; c.setTimeout(10);
  if (!c.connect(rescuerIp, 8000)) { evt("error,http_-1"); talkSt = TK_IDLE; return; }
  c.printf("POST /api/watch/%s/clip HTTP/1.1\r\nHost: %s:8000\r\nContent-Type: audio/wav\r\nContent-Length: %u\r\nConnection: close\r\n\r\n",
           id4, rescuerIp.toString().c_str(), (unsigned)total);
  size_t sent = 0; uint32_t t0 = millis();
  while (sent < total && c.connected() && millis() - t0 < 30000) {
    size_t w = c.write(clipMem + sent, min((size_t)4096, total - sent));
    if (w == 0) { delay(10); continue; }
    sent += w;
  }
  if (sent < total) { c.stop(); evt("error,upload_incomplete"); talkSt = TK_IDLE; return; }
  String resp; t0 = millis();
  while ((c.connected() || c.available()) && millis() - t0 < 10000) { if (c.available()) resp += (char)c.read(); else delay(5); }
  c.stop();
  int code = resp.startsWith("HTTP/1.") ? resp.substring(9, 12).toInt() : -1;
  if (code < 200 || code >= 300) { evt("error,http_%d", code); talkSt = TK_IDLE; return; }
  int i = resp.indexOf("\"clip_id\""); String id = "?";
  if (i >= 0) { int a = resp.indexOf('"', resp.indexOf(':', i) + 1), b = resp.indexOf('"', a + 1); if (a > 0 && b > a) id = resp.substring(a + 1, b); }
  evt("clip_uploaded,%s", id.c_str()); talkSt = TK_SENT; talkAt = millis();
}
static void talkStartPlayUrl(const String &url) {
  talkActAt = millis();
  if (!dlMem) { evt("error,playurl_no_psram"); return; }
  if (WiFi.status() != WL_CONNECTED) { evt("error,playurl_no_wifi"); return; }
  HTTPClient http; http.setTimeout(8000); http.setConnectTimeout(5000);
  if (!http.begin(url)) { evt("error,playurl_bad_url"); return; }
  int code = http.GET();   // <0: -1 connect refused/failed, -11 read timeout (HTTPClient codes)
  if (code != 200) { http.end(); if (code < 0) evt("error,playurl_conn_%d", -code); else evt("error,playurl_http_%d", code); return; }
  WiFiClient *st = http.getStreamPtr(); int total = http.getSize(); dlLen = 0; uint32_t t0 = millis();
  while (http.connected() && (total < 0 || (int)dlLen < total) && dlLen < DL_CAP && millis() - t0 < 10000) {
    size_t a = st->available(); if (!a) { delay(2); continue; }
    dlLen += st->readBytes(dlMem + dlLen, min(a, DL_CAP - dlLen));
  }
  http.end();
  if (total > 0 && (int)dlLen < total) { evt(dlLen >= DL_CAP ? "error,playurl_too_big" : "error,playurl_short_%u_of_%d", (unsigned)dlLen, total); return; }
  if (!wavParseBuf(dlMem, dlLen, dlOff, dlSz)) { evt("error,playurl_bad_wav"); return; }
  size_t ns = dlSz / 2; int16_t *s = (int16_t *)(dlMem + dlOff);
  { // peak-normalise rescuer voice clips to ~-1 dBFS (gain capped so a near-silent clip doesn't turn into loud noise); phrases keep their level
    int pk = 1; for (size_t i = 0; i < ns; i++) pk = max(pk, abs((int)s[i]));
    float g = min(PLAYURL_MAX_GAIN, 29000.f / pk);
    if (g > 1.05f) for (size_t i = 0; i < ns; i++) s[i] = (int16_t)constrain((int)(s[i] * g), -32767, 32767);
  }
  for (int b = 0; b < 22; b++) { int pk = 0; for (size_t i = ns * b / 22; i < ns * (b + 1) / 22; i++) pk = max(pk, abs((int)s[i])); peaks[b] = min(255, pk / 64); }
  playDurMs = ns / 16; audioStopAll(); playTone(T_CHIME); playBuf(s, ns, "url"); talkSt = TK_PLAY; talkAt = millis();
}
static void talkService() {
  if (ov != OV_TALK) { if (recording) recording = false; return; }
  uint32_t now = millis();
  if (talkSt == TK_REC && (recLen >= (size_t)talkMaxS * 16000)) { recording = false; talkUpload(); }
  if (talkSt == TK_SENT && now - talkAt > 2000) { talkSt = TK_IDLE; talkActAt = now; }
  if (talkSt == TK_PLAY && !audioBusy()) { talkSt = TK_IDLE; talkActAt = now; }
  if (talkSt == TK_IDLE && now - max(talkActAt, ovAt) > TALK_IDLE_S * 1000UL) closeOverlay();
}
static void touchTalk() {
  if (released() && inRect(tX, tY, 312, 388, 40, 40) && talkSt != TK_REC) { recording = false; talkSt = TK_IDLE; closeOverlay(); return; }
  bool inCircle = tDown && ((tX - 184) * (tX - 184) + (tY - 256) * (tY - 256) < 112 * 112);
  bool inReply = tDown && talkSt == TK_PLAY && inRect(tX, tY, 16, 384, 336, 48);
  if (pressed() && (inCircle || inReply) && talkSt != TK_REC && !playing) {
    audioStopAll(); recLen = 0; recording = true; talkSt = TK_REC; talkAt = millis();
  }
  if (talkSt == TK_REC && !tDown) { recording = false; talkUpload(); talkActAt = millis(); }
}
static void drawTalk() {
  statusBar(); sosBand();
  char b[40];
  if (talkSt == TK_SENT) {
    gfx->fillCircle(184, 210, 72, GREEN); checkMark(184, 206, 1.0f);
    ctext(310, 4, GREEN, S_SENT); ctext(354, 2, WHITE, S_THEY_LISTEN); ctext(380, 2, GREY, S_TO_YOUR_MSG); return;
  }
  if (talkSt == TK_PLAY) {
    gfx->fillRoundRect(16, 84, 336, 36, 10, CYAN); gfx->fillRoundRect(18, 86, 332, 32, 9, DCYAN); ctext(94, 2, CYAN, S_FROM_TEAM);
    ctext(144, 3, WHITE, S_PLAYING);
    uint32_t el = min(playDurMs, (uint32_t)(millis() - playStartedAt)); int done = playDurMs ? 22 * el / playDurMs : 0;
    for (int i = 0; i < 22; i++) { int h = 6 + peaks[i] * 90 / 255; gfx->fillRect(30 + 14 * i, 250 - h / 2, 8, h, i < done ? CYAN : DGREY); }
    gfx->fillRoundRect(16, 320, 336, 12, 6, DGREY); if (playDurMs) gfx->fillRoundRect(16, 320, max(12, (int)(336 * el / playDurMs)), 12, 6, CYAN);
    char t1[8], t2[8]; fmtMSS(t1, sizeof t1, el); fmtMSS(t2, sizeof t2, playDurMs); snprintf(b, sizeof b, "%s / %s", t1, t2); ctext(344, 2, GREY, b);
    gfx->fillRoundRect(16, 384, 336, 48, 16, DGREY); ctext(400, 2, WHITE, S_HOLD_REPLY); return;
  }
  bool rec = talkSt == TK_REC;
  ctext(92, 3, rec ? RED : CYAN, rec ? S_RECORDING : S_HOLD_TO_TALK);
  gfx->fillCircle(184, 256, 112, rec ? RED : CYAN); gfx->fillCircle(184, 256, 108, rec ? DRED : DCYAN);
  gfx->fillRoundRect(168, 208, 32, 56, 16, WHITE);
  for (int i = 0; i < 3; i++) { gfx->drawCircle(184, 250, 28 + i, WHITE); }
  gfx->fillRect(150, 200, 68, 50, rec ? DRED : DCYAN); gfx->fillRoundRect(168, 208, 32, 56, 16, WHITE);
  gfx->fillRect(182, 278, 4, 18, WHITE); gfx->fillRect(170, 294, 28, 4, WHITE);
  if (rec) {
    for (int i = 0; i < 7; i++) { int h = 6 + (int)min(40.f, micRms / 60.f * (0.6f + 0.4f * sinf(millis() / 90.f + i))); gfx->fillRect(88 + 28 * i, 376 - h / 2, 16, h, RED); }
    float f = min(1.f, recLen / (float)(talkMaxS * 16000)); gfx->fillRoundRect(16, 404, 336, 12, 6, DGREY); gfx->fillRoundRect(16, 404, max(12, (int)(336 * f)), 12, 6, RED);
    snprintf(b, sizeof b, S_LET_GO, (int)(talkMaxS - recLen / 16000)); ctext(424, 1, WHITE, b);
  } else {
    gfx->fillRoundRect(312, 388, 40, 40, 12, DGREY); text(326, 400, 2, WHITE, "X");
    ctextAt(160, 400, 2, GREY, S_TAP_X);
  }
}
