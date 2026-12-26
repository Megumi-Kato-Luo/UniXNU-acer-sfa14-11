#include "crc32.h"
static uint32_t T[256];
static int ready;
uint32_t s2b_crc32(const void *data, unsigned long len) {
  const uint8_t *p = data; uint32_t c = 0xFFFFFFFFu; unsigned long i;
  if (!ready) {
    for (i = 0; i < 256; i++) {
      uint32_t v = (uint32_t)i; int k;
      for (k = 0; k < 8; k++) v = (v & 1) ? (0xEDB88320u ^ (v >> 1)) : (v >> 1);
      T[i] = v;
    }
    ready = 1;
  }
  for (i = 0; i < len; i++) c = T[(c ^ p[i]) & 0xFF] ^ (c >> 8);
  return c ^ 0xFFFFFFFFu;
}
