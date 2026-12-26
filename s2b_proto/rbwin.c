#include "rbwin.h"
#include "sha256.h"

/* extract one window from a validated descriptor; 1 = accepted */
static int takeDesc(const uint8_t *block, uint32_t i, s2b_map_fn map, void *ctx,
                    uint32_t *uniformBs, s2b_rb_win *w) {
  s2b_rb_desc d;
  s2b_rb_getDesc(block, i, &d);
  if (*uniformBs == 0) *uniformBs = d.blockSize;
  else if (*uniformBs != d.blockSize) return 0;          /* mixed geometry */
  w->absLbaStart = d.partLbaStart + d.windowLbaOff;
  w->lbaCount = d.windowLbaCount;
  w->bufferBytes = d.bufferBytes;
  w->buffer = (const uint8_t *)map(ctx, d.bufferPhys, d.bufferBytes);
  if (!w->buffer) return 0;
  s2b_copy(w->sha256, d.sha256, 32);
  return 1;
}

int s2b_rb_setup(const uint8_t *block, uint64_t n, s2b_map_fn map, void *ctx,
                 s2b_rb_state *st) {
  uint32_t count, i, j;
  uint32_t bs = 0;
  if (!map || !st) return S2B_RBWIN_EBAD;
  if (!s2b_rb_validate(block, n)) return S2B_RBWIN_EBAD;
  count = s2b_rb_descCount(block);
  st->wholeDiskLbaCount = 0;
  {
    /* header fields: read via the same little-endian layout as rbdesc.c */
    const uint8_t *h = block;
    uint64_t whole = 0;
    int k;
    for (k = 0; k < 8; k++) whole |= (uint64_t)h[32 + k] << (8 * k);
    st->wholeDiskLbaCount = whole;
  }
  st->nwin = count;
  for (i = 0; i < count; i++) {
    if (!takeDesc(block, i, map, ctx, &bs, &st->win[i])) return S2B_RBWIN_EBAD;
  }
  st->blockBytes = bs;
  /* sort by absLbaStart (insertion; nwin <= S2B_RB_MAX_DESC) */
  for (i = 1; i < count; i++) {
    s2b_rb_win key = st->win[i];
    j = i;
    while (j > 0 && st->win[j - 1].absLbaStart > key.absLbaStart) {
      st->win[j] = st->win[j - 1];
      j--;
    }
    st->win[j] = key;
  }
  /* disjointness and bounds inside the virtual disk */
  for (i = 0; i < count; i++) {
    if (st->win[i].absLbaStart >= st->wholeDiskLbaCount) return S2B_RBWIN_EBAD;
    if (st->win[i].lbaCount > st->wholeDiskLbaCount - st->win[i].absLbaStart)
      return S2B_RBWIN_EBAD;
    if (i && st->win[i].absLbaStart <
             st->win[i - 1].absLbaStart + st->win[i - 1].lbaCount)
      return S2B_RBWIN_EBAD;                       /* overlapping windows */
  }
  return S2B_RBWIN_OK;
}

/* find the window covering p, or NULL */
static const s2b_rb_win *cover(const s2b_rb_state *st, uint64_t p) {
  uint32_t i;
  for (i = 0; i < st->nwin; i++) {
    if (p >= st->win[i].absLbaStart &&
        p < st->win[i].absLbaStart + st->win[i].lbaCount)
      return &st->win[i];
  }
  return S2B_NULL;
}

int s2b_rb_read(const s2b_rb_state *st, uint64_t lba, uint32_t nblk, void *dst) {
  uint64_t p = lba, rem = nblk, done = 0;
  uint8_t *d = (uint8_t *)dst;
  if (!st || !nblk || !dst) return S2B_RBWIN_EBAD;
  if (lba >= st->wholeDiskLbaCount ||
      nblk > st->wholeDiskLbaCount - lba) return S2B_RBWIN_EIO;
  /* pass 1: full coverage? (EIO without touching dst) */
  while (rem) {
    const s2b_rb_win *w = cover(st, p);
    uint64_t run;
    if (!w) return S2B_RBWIN_EIO;
    run = w->absLbaStart + w->lbaCount - p;
    if (run > rem) run = rem;
    p += run; rem -= run;
  }
  /* pass 2: copy runs */
  p = lba; rem = nblk;
  while (rem) {
    const s2b_rb_win *w = cover(st, p);
    uint64_t run, off;
    if (!w) return S2B_RBWIN_EIO;   /* unreachable after pass 1; defensive */
    run = w->absLbaStart + w->lbaCount - p;
    if (run > rem) run = rem;
    off = (p - w->absLbaStart) * st->blockBytes;
    s2b_copy(d + done, w->buffer + off, (unsigned long)(run * st->blockBytes));
    done += run * st->blockBytes;
    p += run; rem -= run;
  }
  return S2B_RBWIN_OK;
}

int s2b_rb_verify(const s2b_rb_state *st, uint32_t *mismatchIdx) {
  uint32_t i;
  if (!st) return -1;
  for (i = 0; i < st->nwin; i++) {
    s2b_sha256 c;
    uint8_t dg[32];
    s2b_sha256_init(&c);
    s2b_sha256_update(&c, st->win[i].buffer, (unsigned long)st->win[i].bufferBytes);
    s2b_sha256_final(&c, dg);
    if (!s2b_memeq(dg, st->win[i].sha256, 32)) {
      if (mismatchIdx) *mismatchIdx = i;
      return 0;
    }
  }
  return 1;
}
