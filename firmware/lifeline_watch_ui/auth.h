// CAIRN watch — ACTIVATE / DISARM authentication (WATCH.md App. F).
#pragma once
#include "core.h"
#include "mbedtls/md.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"   // test key only
#endif

static uint32_t nonceRing[ACT_NONCE_CACHE]; static int nonceN = 0, nonceIdx = 0;
static bool hexParse(const String &s, int digits, uint32_t &out) {
  if ((int)s.length() != digits) return false;
  out = 0; for (char c : s) { int v = isdigit(c) ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1; if (v < 0) return false; out = (out << 4) | v; }
  return true;
}
// args: <area hex4>,<nonce hex8>,<ts decimal>,<tag hex8>
static bool authCheck(uint8_t type, const String &args, const char **err) {
  String f[4]; int k = 0, p = 0;
  while (k < 3) { int c = args.indexOf(',', p); if (c < 0) break; f[k++] = args.substring(p, c); p = c + 1; }
  f[k++] = args.substring(p);
  uint32_t area, nonce, tag; *err = "bad_args";
  if (k != 4 || !hexParse(f[0], 4, area) || !hexParse(f[1], 8, nonce) || !hexParse(f[3], 8, tag)) return false;
  char *end; uint32_t ts = strtoul(f[2].c_str(), &end, 10); if (*end || !f[2].length()) return false;
  uint8_t msg[11] = {type, (uint8_t)area, (uint8_t)(area >> 8), (uint8_t)nonce, (uint8_t)(nonce >> 8), (uint8_t)(nonce >> 16), (uint8_t)(nonce >> 24),
                     (uint8_t)ts, (uint8_t)(ts >> 8), (uint8_t)(ts >> 16), (uint8_t)(ts >> 24)};
  uint8_t mac[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), CAIRN_ACT_KEY, 16, msg, 11, mac);
  uint32_t want = ((uint32_t)mac[0] << 24) | (mac[1] << 16) | (mac[2] << 8) | mac[3];
  if (want != tag) { *err = "bad_tag"; return false; }
  for (int i = 0; i < nonceN; i++) if (nonceRing[i] == nonce) { *err = "replay"; return false; }
  if (timeSet) { long d = (long)ts - (long)nowUnix(); if (labs(d) > ACT_FRESH_S) { *err = "stale"; return false; } }
  nonceRing[nonceIdx] = nonce; nonceIdx = (nonceIdx + 1) % ACT_NONCE_CACHE; if (nonceN < ACT_NONCE_CACHE) nonceN++;
  return true;
}
