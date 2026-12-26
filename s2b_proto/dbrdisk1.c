#include "dbrdisk1.h"
#include "sha256.h"

static uint32_t u32(const uint8_t *p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint64_t u64(const uint8_t *p){uint64_t i,v=0;for(i=0;i<8;i++)v|=((uint64_t)p[i])<<(8*i);return v;}
static void w32(uint8_t *p,uint32_t v){int i;for(i=0;i<4;i++)p[i]=(uint8_t)(v>>(8*i));}
static void w64(uint8_t *p,uint64_t v){int i;for(i=0;i<8;i++)p[i]=(uint8_t)(v>>(8*i));}

int s2b_dbr_validate(const uint8_t *p, uint64_t n, uint64_t *logical) {
  uint64_t size, count, cursor, end = 0, i;
  if (!p || n < 32 || n > S2B_BLOB_MAX) return 0;
  if (!s2b_memeq(p, "DBRDISK1", 8)) return 0;
  if (u32(p + 8) != 1 || u32(p + 12) != S2B_PAGE) return 0;
  size = u64(p + 16); count = u64(p + 24);
  if (!size || size > S2B_LOGICAL_MAX || (size & (S2B_PAGE - 1)) ||
      count > S2B_MAX_EXTENTS || count > (n - 32) / 16) return 0;
  cursor = 32 + count * 16;
  for (i = 0; i < count; i++) {
    uint64_t at = u64(p + 32 + i * 16), len = u64(p + 40 + i * 16);
    if (!len || ((at | len) & (S2B_PAGE - 1)) || at < end || at > size ||
        len > size - at || len > n - cursor) return 0;
    end = at + len;
    cursor += len;
  }
  if (cursor != n) return 0;
  *logical = size;
  return 1;
}

/* One page staging buffer per routine at file scope (see gpt.c note: keep
   big working sets off UEFI application stacks; single-threaded use only). */
static S2B_ALIGN uint8_t pack_page[S2B_PAGE];
static S2B_ALIGN uint8_t ident_page[S2B_PAGE];

uint64_t s2b_dbr_pack(s2b_page_read rd, void *ctx, const s2b_extent *windows, uint32_t nwin,
                      uint64_t logical, uint8_t *out, uint64_t cap, s2b_extent *exBuf,
                      uint32_t *outExtents, uint32_t *why, uint64_t *whyPage) {
  uint8_t *page = pack_page;
  uint32_t w, exN = 0;
  uint64_t total = 0, i, at, end;
  uint64_t cursor;
  if (why) *why = S2B_PACK_OK;
  for (w = 0; w < nwin; w++) {
    at = windows[w].at; end = at + windows[w].len;
    if (at % S2B_PAGE || end > logical) { if (why) *why = S2B_PACK_WIN; return (uint64_t)-1; }
    for (i = at; i < end; i += S2B_PAGE) {
      uint64_t j; int any = 0;
      if (rd(ctx, i / S2B_PAGE, page)) {
        if (why) *why = S2B_PACK_READ;
        if (whyPage) *whyPage = i / S2B_PAGE;
        return (uint64_t)-1;
      }
      for (j = 0; j < S2B_PAGE; j++) if (page[j]) { any = 1; break; }
      if (!any) continue;
      if (exN && exBuf[exN - 1].at + exBuf[exN - 1].len == i) exBuf[exN - 1].len += S2B_PAGE;
      else { exBuf[exN].at = i; exBuf[exN].len = S2B_PAGE; exN++; }
      total += S2B_PAGE;
    }
  }
  if (exN > S2B_MAX_EXTENTS) { if (why) *why = S2B_PACK_EXTN; return (uint64_t)-1; }
  if (32 + exN * 16 + total > cap) { if (why) *why = S2B_PACK_CAP; return (uint64_t)-1; }
  s2b_copy(out, "DBRDISK1", 8);
  w32(out + 8, 1); w32(out + 12, S2B_PAGE);
  w64(out + 16, logical); w64(out + 24, exN);
  for (i = 0; i < exN; i++) { w64(out + 32 + i * 16, exBuf[i].at); w64(out + 40 + i * 16, exBuf[i].len); }
  cursor = 32 + exN * 16;
  for (i = 0; i < exN; i++) {
    uint64_t j;
    for (j = 0; j < exBuf[i].len; j += S2B_PAGE) {
      if (rd(ctx, (exBuf[i].at + j) / S2B_PAGE, page)) {
        if (why) *why = S2B_PACK_READ;
        if (whyPage) *whyPage = (exBuf[i].at + j) / S2B_PAGE;
        return (uint64_t)-1;
      }
      s2b_copy(out + cursor + j, page, S2B_PAGE);
    }
    cursor += exBuf[i].len;
  }
  *outExtents = exN;
  return cursor;
}

int s2b_seed_identity(const uint8_t *blob, uint64_t n, uint8_t out[32]) {
  s2b_sha256 c;
  uint64_t logical, i, count, cursor, next;
  uint8_t *page = ident_page;
  if (!s2b_dbr_validate(blob, n, &logical)) return 0;
  count = u64(blob + 24); cursor = 32 + count * 16;
  s2b_sha256_init(&c);
  if (logical <= 0x80000000ULL) {
    static const uint8_t zero[S2B_PAGE];
    next = 0;
    for (i = 0; i < count; i++) {
      uint64_t at = u64(blob + 32 + i * 16), len = u64(blob + 40 + i * 16), j;
      for (; next * S2B_PAGE < at; next++) s2b_sha256_update(&c, zero, S2B_PAGE);
      for (j = 0; j < len; j += S2B_PAGE) s2b_sha256_update(&c, blob + cursor + j, S2B_PAGE);
      next += len / S2B_PAGE;
      cursor += len;
    }
    for (; next * S2B_PAGE < logical; next++) s2b_sha256_update(&c, zero, S2B_PAGE);
  } else {
    uint8_t head[17];
    for (i = 0; i < 9; i++) head[i] = (uint8_t)"SHNGSEED2"[i];
    for (i = 0; i < 8; i++) head[9 + i] = (uint8_t)(logical >> (8 * i));
    s2b_sha256_update(&c, head, 17);
    cursor = 32 + count * 16;
    for (i = 0; i < count; i++) {
      uint64_t at = u64(blob + 32 + i * 16), len = u64(blob + 40 + i * 16), j, k;
      for (j = 0; j < len; j += S2B_PAGE) {
        uint8_t idx[8];
        uint64_t pg = (at + j) / S2B_PAGE;
        int any = 0;
        s2b_copy(page, blob + cursor + j, S2B_PAGE);
        /* SeedDisk.h seedImportSparse: all-zero pages inside extents are not
           resident and never enter the identity stream (ramPackedLayout
           allows such pages; blobs from s2b_dbr_pack never have them). */
        for (k = 0; k < S2B_PAGE; k++) if (page[k]) { any = 1; break; }
        if (!any) continue;
        for (k = 0; k < 8; k++) idx[k] = (uint8_t)(pg >> (8 * k));
        s2b_sha256_update(&c, idx, 8);
        s2b_sha256_update(&c, page, S2B_PAGE);
      }
      cursor += len;
    }
  }
  s2b_sha256_final(&c, out);
  return 1;
}
