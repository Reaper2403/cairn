// CAIRN watch — speaker playback (App. C), tones, FFat phrase store (App. D), SYNCPHRASES (§8.4).
#pragma once
#include "core.h"
#include <FFat.h>
#include <HTTPClient.h>

static const char *PHRASE_IDS[] = {"CHIME", "HELP_COMING", "STAY_STILL", "MOVE_IF_HEAR", "ARE_YOU_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT",
  "CAN_YOU_MOVE", "ANYONE_WITH_YOU", "BREATHING_OK", "RESCUERS_CLOSE", "RESCUERS_MINUTES", "COVER_MOUTH", "GO_UP", "SAVE_ENERGY",
  "WE_HEARD_YOU", "SPEAK_NOW", "CHECKING_AGAIN"};
static const int N_PHRASES = sizeof(PHRASE_IDS) / sizeof(PHRASE_IDS[0]);
static bool ffatOk = false;

enum ToneKind { T_CHIME = 0, T_RISING, T_FALLING, T_TICK, T_BEEP, T_OK };
enum ItemType { IT_TONE = 0, IT_FILE, IT_BUF };
struct PlayItem { int type; int tone; String path; String evtId; const int16_t *buf; size_t len; };
#define PQ_N 8
static PlayItem pq[PQ_N]; static int pqHead = 0, pqCount = 0;
static volatile bool playing = false; static PlayItem cur; static File curFile; static uint32_t curRemain = 0; static size_t bufPos = 0;
static uint32_t toneSample = 0, toneTotal = 0; static float tonePhase = 0;
static uint32_t paOffAt = 0; static bool paOn = false;
static float playLevel = 0;   // last chunk RMS (for TALK waveform)
static uint32_t playStartedAt = 0;

static bool audioBusy() { return playing || pqCount > 0 || recording; }
// Playback runs in its own task on core 0 (audioTaskStart). Feeding I2S only between UI loop passes underran the DMA
// and made speech sound jittery. The mutex guards the queue and the current item; events are handed back to loop().
static SemaphoreHandle_t audioMx = nullptr;
struct AMx { AMx() { if (audioMx) xSemaphoreTake(audioMx, portMAX_DELAY); } ~AMx() { if (audioMx) xSemaphoreGive(audioMx); } };
#define AEV_N 6
static String aev[AEV_N]; static int aevN = 0;
static void audioEvt(const String &e) { if (aevN < AEV_N) aev[aevN++] = e; }   // called with audioMx held
static void pqPush(const PlayItem &it) { AMx g; if (pqCount >= PQ_N) return; pq[(pqHead + pqCount) % PQ_N] = it; pqCount++; }
static void playTone(int t) { PlayItem it; it.type = IT_TONE; it.tone = t; it.buf = nullptr; it.len = 0; pqPush(it); }
static void playBuf(const int16_t *b, size_t n, const char *evtId) { PlayItem it; it.type = IT_BUF; it.tone = 0; it.buf = b; it.len = n; it.evtId = evtId ? evtId : ""; pqPush(it); }
static void audioStopAll() { AMx g; pqCount = 0; if (playing && cur.type == IT_FILE) curFile.close(); playing = false; }

static String phrasePath(const String &id) { return "/phrases/" + lang + "/" + id + ".wav"; }
static bool phraseExists(const String &id) { return ffatOk && FFat.exists(phrasePath(id)); }

// Play a phrase: chime + clip. emitEvt -> EVT,played / EVT,error,no_clip. Returns false if no clip.
static bool playPhrase(const String &id, bool emitEvt) {
  if (id == "CHIME") { PlayItem it; it.type = IT_TONE; it.tone = T_CHIME; it.buf = nullptr; it.len = 0; it.evtId = emitEvt ? "CHIME" : ""; pqPush(it); return true; }
  if (!phraseExists(id)) { if (emitEvt) evt("error,no_clip"); return false; }
  playTone(T_CHIME);
  PlayItem it; it.type = IT_FILE; it.tone = 0; it.path = phrasePath(id); it.evtId = emitEvt ? id : ""; it.buf = nullptr; it.len = 0; pqPush(it);
  return true;
}

// Walk RIFF chunks to "data" (App. C). Leaves the file positioned at the first sample. Returns data size or -1.
static int32_t wavOpen(File &f) {
  uint8_t h[12]; if (f.read(h, 12) != 12 || memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4)) return -1;
  bool fmtOk = false;
  while (f.available()) {
    uint8_t c[8]; if (f.read(c, 8) != 8) return -1;
    uint32_t sz = c[4] | (c[5] << 8) | (c[6] << 16) | ((uint32_t)c[7] << 24);
    if (!memcmp(c, "fmt ", 4)) {
      uint8_t fm[16]; if (sz < 16 || f.read(fm, 16) != 16) return -1;
      uint16_t fmtTag = fm[0] | (fm[1] << 8), ch = fm[2] | (fm[3] << 8), bits = fm[14] | (fm[15] << 8);
      uint32_t rate = fm[4] | (fm[5] << 8) | (fm[6] << 16) | ((uint32_t)fm[7] << 24);
      if (fmtTag != 1 || ch != 1 || rate != 16000 || bits != 16) return -1;
      fmtOk = true; if (sz > 16) f.seek(f.position() + sz - 16 + (sz & 1));
    } else if (!memcmp(c, "data", 4)) { return fmtOk ? (int32_t)sz : -1; }
    else f.seek(f.position() + sz + (sz & 1));
  }
  return -1;
}
// Same RIFF walk over a RAM buffer (downloaded clips). Returns sample offset (bytes) and size.
static bool wavParseBuf(const uint8_t *b, size_t n, size_t &off, size_t &sz) {
  if (n < 12 || memcmp(b, "RIFF", 4) || memcmp(b + 8, "WAVE", 4)) return false;
  size_t p = 12; bool fmtOk = false;
  while (p + 8 <= n) {
    uint32_t s = b[p + 4] | (b[p + 5] << 8) | (b[p + 6] << 16) | ((uint32_t)b[p + 7] << 24);
    if (!memcmp(b + p, "fmt ", 4) && p + 24 <= n) {
      uint16_t tag = b[p + 8] | (b[p + 9] << 8), ch = b[p + 10] | (b[p + 11] << 8), bits = b[p + 22] | (b[p + 23] << 8);
      uint32_t rate = b[p + 12] | (b[p + 13] << 8) | (b[p + 14] << 16) | ((uint32_t)b[p + 15] << 24);
      if (tag != 1 || ch != 1 || rate != 16000 || bits != 16) return false;
      fmtOk = true;
    } else if (!memcmp(b + p, "data", 4)) { off = p + 8; sz = min((size_t)s, n - off); return fmtOk; }
    p += 8 + s + (s & 1);
  }
  return false;
}

static void toneParams(int t, uint32_t i, float &f, float &amp) {
  // durations in samples at 16 kHz
  amp = 5000;
  switch (t) {
    case T_CHIME: f = i < 1920 ? 880 : 1320; break;                    // 120 ms + 180 ms
    case T_RISING: f = 600 + 600.f * i / toneTotal; break;              // 600 ms sweep up
    case T_FALLING: f = 1200 - 600.f * i / toneTotal; break;
    case T_TICK: f = 1000; amp = 2500; break;                           // 40 ms
    case T_BEEP: f = 1000; amp = 3500; break;                           // 80 ms
    default: f = 500; break;                                            // OK 150 ms
  }
}
static uint32_t toneLen(int t) { switch (t) { case T_CHIME: return 4800; case T_RISING: case T_FALLING: return 9600; case T_TICK: return 640; case T_BEEP: return 1280; default: return 2400; } }

static void paEnable() { if (!paOn) { digitalWrite(PA, HIGH); paOn = true; delay(10); } paOffAt = 0; }

static void finishItem() {
  if (cur.type == IT_FILE) curFile.close();
  if (cur.evtId.length()) audioEvt("played," + cur.evtId);
  playing = false;
}
static bool startItem() {
  playing = true;   // before pqCount-- so audioBusy() never reads idle between items (loop() runs on the other core)
  cur = pq[pqHead]; pqHead = (pqHead + 1) % PQ_N; pqCount--;
  if (cur.type == IT_FILE) {
    curFile = FFat.open(cur.path, "r");
    int32_t sz = curFile ? wavOpen(curFile) : -1;
    if (sz < 0) { if (curFile) curFile.close(); if (cur.evtId.length()) audioEvt("error,bad_wav"); playing = false; return false; }
    curRemain = sz;
  } else if (cur.type == IT_TONE) { toneSample = 0; toneTotal = toneLen(cur.tone); tonePhase = 0; }
  else bufPos = 0;
  playStartedAt = millis(); paEnable();
  return true;
}
static bool audioStep() {   // one 16 ms chunk; i2s.write blocks while the DMA is full, which paces the task
  static int16_t chunk[256];
  AMx g;
  {
    if (!playing) {
      if (pqCount == 0) { if (paOn && !paOffAt) paOffAt = millis() + 50; if (paOn && paOffAt && millis() >= paOffAt) { digitalWrite(PA, LOW); paOn = false; paOffAt = 0; } return false; }
      if (!startItem()) return true;
    }
    size_t n = 0;
    if (cur.type == IT_FILE) {
      size_t want = min<uint32_t>(sizeof chunk, curRemain);
      n = curFile.read((uint8_t *)chunk, want) / 2; curRemain -= n * 2;
      if (n == 0) curRemain = 0;
    } else if (cur.type == IT_TONE) {
      while (n < 256 && toneSample < toneTotal) {
        float f, a; toneParams(cur.tone, toneSample, f, a);
        float env = min(1.f, min(toneSample, toneTotal - toneSample) / 80.f);
        tonePhase += 2 * PI * f / 16000.f; if (tonePhase > 2 * PI) tonePhase -= 2 * PI;
        chunk[n++] = (int16_t)(sinf(tonePhase) * a * env); toneSample++;
      }
    } else {
      n = min((size_t)256, cur.len - bufPos); memcpy(chunk, cur.buf + bufPos, n * 2); bufPos += n;
    }
    if (n) {
      double s = 0; for (size_t i = 0; i < n; i++) s += (double)chunk[i] * chunk[i]; playLevel = sqrt(s / n);
      i2s.write((uint8_t *)chunk, n * 2);
    }
    bool done = cur.type == IT_FILE ? curRemain == 0 : cur.type == IT_TONE ? toneSample >= toneTotal : bufPos >= cur.len;
    if (done) finishItem();
  }
  return true;
}
static void audioTask(void *) { for (;;) { if (!audioStep()) vTaskDelay(pdMS_TO_TICKS(5)); } }
static void audioTaskStart() { audioMx = xSemaphoreCreateMutex(); xTaskCreatePinnedToCore(audioTask, "audio", 6144, nullptr, 6, nullptr, 0); }
static void audioService() {   // loop(): emit events produced by the audio task
  String e[AEV_N]; int n;
  { AMx g; n = aevN; for (int i = 0; i < n; i++) e[i] = aev[i]; aevN = 0; }
  for (int i = 0; i < n; i++) evt("%s", e[i].c_str());
}

// ---------- store (App. D) ----------
static void storeInit() {
  ffatOk = FFat.begin(true);
  if (!ffatOk) return;
  File f = FFat.open("/cfg.json", "r");
  if (f) { String s = f.readString(); f.close(); int i = s.indexOf("\"lang\":\""); if (i >= 0) { String l = s.substring(i + 8, i + 10); if (l == "de" || l == "en" || l == "ar") lang = l; } }
}
static void storeSaveLang() { if (!ffatOk) return; File f = FFat.open("/cfg.json", "w"); if (f) { f.printf("{\"lang\":\"%s\"}", lang.c_str()); f.close(); } }
static String phrasesJsonList() {
  String s = "[";
  for (int i = 0; i < N_PHRASES; i++) { if (i == 0 || phraseExists(PHRASE_IDS[i])) { if (s.length() > 1) s += ","; s += "\""; s += PHRASE_IDS[i]; s += "\""; } }
  return s + "]";
}

static void syncPhrases(String base) {
  if (!ffatOk) { evt("error,ffat"); return; }
  if (FFat.freeBytes() < 1500000) { evt("error,ffat_full"); return; }
  if (WiFi.status() != WL_CONNECTED) { evt("error,no_wifi"); return; }
  while (base.endsWith("/")) base.remove(base.length() - 1);
  FFat.mkdir("/phrases"); FFat.mkdir("/phrases/" + lang);
  int ok = 0, fail = 0; static uint8_t b[4096];
  for (int i = 1; i < N_PHRASES; i++) {   // CHIME is a tone, never downloaded
    HTTPClient http; String url = base + "/api/phrases/" + lang + "/" + PHRASE_IDS[i] + ".wav";
    http.setTimeout(5000);
    if (!http.begin(url)) { fail++; continue; }
    int code = http.GET();
    if (code != 200) { http.end(); fail++; continue; }
    String tmp = phrasePath(PHRASE_IDS[i]) + ".part";
    File f = FFat.open(tmp, "w"); WiFiClient *st = http.getStreamPtr(); int total = http.getSize(), got = 0; uint32_t t0 = millis();
    while (f && http.connected() && (total < 0 || got < total) && millis() - t0 < 15000) {
      size_t a = st->available(); if (!a) { delay(2); continue; }
      int r = st->readBytes(b, min(a, sizeof b)); f.write(b, r); got += r;
    }
    if (f) f.close(); http.end();
    if (got > 44 && (total < 0 || got == total)) { FFat.remove(phrasePath(PHRASE_IDS[i])); FFat.rename(tmp, phrasePath(PHRASE_IDS[i])); ok++; }
    else { FFat.remove(tmp); fail++; }
  }
  evt("phrases_synced,%d,%d", ok, fail);
}
