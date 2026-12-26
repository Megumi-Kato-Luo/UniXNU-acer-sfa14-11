#include "rbdesc.h"

static void w32(uint8_t *p, uint32_t v) { int i; for (i = 0; i < 4; i++) p[i] = (uint8_t)(v >> (8 * i)); }
static void w64(uint8_t *p, uint64_t v) { int i; for (i = 0; i < 8; i++) p[i] = (uint8_t)(v >> (8 * i)); }
static uint32_t r32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static uint64_t r64(const uint8_t *p) { uint64_t i, v = 0; for (i = 0; i < 8; i++) v |= ((uint64_t)p[i]) << (8 * i); return v; }

static void packDesc(uint8_t *d, const s2b_rb_desc *s) {
  s2b_copy(d, s->partGuid, 16);
  w64(d + 16, s->partLbaStart);
  w64(d + 24, s->windowLbaOff);
  w64(d + 32, s->windowLbaCount);
  w64(d + 40, s->bufferPhys);
  w64(d + 48, s->bufferBytes);
  w32(d + 56, s->blockSize);
  w32(d + 60, s->mediaId);
  s2b_copy(d + 64, s->sha256, 32);
  w32(d + 96, s->coverage);
  w32(d + 100, s->reserved);
}

uint64_t s2b_rb_pack(const uint8_t diskGuid[16], uint64_t wholeDiskLbaCount,
                     uint32_t flags, const s2b_rb_desc *descs, uint32_t n,
                     uint8_t *out, uint64_t cap) {
  uint64_t total;
  uint32_t i;
  if (!diskGuid || !descs || !out || !n || n > S2B_RB_MAX_DESC) return (uint64_t)-1;
  total = S2B_RB_HDR_SIZE + (uint64_t)n * S2B_RB_DESC_SIZE;
  if (total > cap || total > S2B_RB_MAX) return (uint64_t)-1;
  w32(out + 0, S2B_RB_MAGIC);
  w32(out + 4, S2B_RB_VERSION);
  w32(out + 8, n);
  w32(out + 12, flags);
  s2b_copy(out + 16, diskGuid, 16);
  w64(out + 32, wholeDiskLbaCount);
  for (i = 0; i < n; i++) {
    packDesc(out + S2B_RB_HDR_SIZE + (uint64_t)i * S2B_RB_DESC_SIZE, &descs[i]);
  }
  return total;
}

int s2b_rb_validate(const uint8_t *p, uint64_t n) {
  uint32_t count, i;
  uint64_t whole;
  if (!p || n < S2B_RB_HDR_SIZE || n > S2B_RB_MAX) return 0;
  if (r32(p + 0) != S2B_RB_MAGIC || r32(p + 4) != S2B_RB_VERSION) return 0;
  count = r32(p + 8);
  if (!count || count > S2B_RB_MAX_DESC) return 0;
  if (n != S2B_RB_HDR_SIZE + (uint64_t)count * S2B_RB_DESC_SIZE) return 0;
  whole = r64(p + 32);
  if (!whole) return 0;
  for (i = 0; i < count; i++) {
    const uint8_t *d = p + S2B_RB_HDR_SIZE + (uint64_t)i * S2B_RB_DESC_SIZE;
    uint64_t start = r64(d + 16), off = r64(d + 24), cnt = r64(d + 32);
    uint64_t phys = r64(d + 40), bytes = r64(d + 48);
    uint32_t bs = r32(d + 56), cov = r32(d + 96);
    if (bs != 512 && bs != 1024 && bs != 2048 && bs != 4096) return 0;
    if (!cnt || bytes != cnt * bs) return 0;
    if (bytes / bs != cnt) return 0;                 /* overflow guard */
    if (phys & 4095u) return 0;                      /* 4 KiB page aligned */
    /* window must fit inside a partition that fits the disk; subtraction
       form avoids uint64 overflow. Without the staged GPT this is the
       loosest sound bound. */
    if (start >= whole) return 0;
    if (off > whole - start) return 0;
    if (cnt > whole - start - off) return 0;
    if (cov != S2B_RB_COV_FULL && cov != S2B_RB_COV_PARTIAL) return 0;
    if (cov == S2B_RB_COV_FULL && off != 0) return 0;
    if (r32(d + 100) != 0) return 0;                 /* reserved */
  }
  return 1;
}

uint32_t s2b_rb_descCount(const uint8_t *p) { return r32(p + 8); }

void s2b_rb_getDesc(const uint8_t *p, uint32_t i, s2b_rb_desc *d) {
  const uint8_t *s = p + S2B_RB_HDR_SIZE + (uint64_t)i * S2B_RB_DESC_SIZE;
  s2b_copy(d->partGuid, s, 16);
  d->partLbaStart = r64(s + 16);
  d->windowLbaOff = r64(s + 24);
  d->windowLbaCount = r64(s + 32);
  d->bufferPhys = r64(s + 40);
  d->bufferBytes = r64(s + 48);
  d->blockSize = r32(s + 56);
  d->mediaId = r32(s + 60);
  s2b_copy(d->sha256, s + 64, 32);
  d->coverage = r32(s + 96);
  d->reserved = r32(s + 100);
}
