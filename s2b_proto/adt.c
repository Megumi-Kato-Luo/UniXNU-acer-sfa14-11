#include "adt.h"

#define ADT_NAME_MAX 31u
#define ADT_MAX_LIST 1024u   /* sanity bound on nprops/nchildren per node */

typedef struct { const uint8_t *b; uint64_t n; } AdtCur;

static uint32_t ld32(const uint8_t *p) {
  return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static unsigned pad4(unsigned v) { return (v + 3u) & ~3u; }

/* fixed 32B name field: must equal s and be NUL to the end */
static int nameEq(const uint8_t *f, const char *s, unsigned slen) {
  unsigned i;
  if (slen > ADT_NAME_MAX) return 0;
  for (i = 0; i < 32u; i++) {
    uint8_t c = (i < slen) ? (uint8_t)s[i] : 0u;
    if (f[i] != c) return 0;
  }
  return 1;
}

static int hdr(AdtCur *c, uint64_t at, uint32_t *np, uint32_t *nc) {
  if (at + 8 > c->n) return 0;
  *np = ld32(c->b + at);
  *nc = ld32(c->b + at + 4);
  if (*np > ADT_MAX_LIST || *nc > ADT_MAX_LIST) return 0;
  return 1;
}

/* walk props, return end-of-props cursor */
static int propsEnd(AdtCur *c, uint64_t at, uint32_t np, uint64_t *p) {
  uint32_t i;
  *p = at + 8;
  for (i = 0; i < np; i++) {
    uint32_t len;
    if (*p + 36 > c->n) return 0;
    len = ld32(c->b + *p + 32) & 0xffffffu;
    if (len > c->n - (*p + 36)) return 0;
    *p += 36u + pad4(len);
  }
  return 1;
}

static int nodeEnd(AdtCur *c, uint64_t at, uint64_t *end) {
  uint32_t np, nc, i;
  uint64_t p;
  if (!hdr(c, at, &np, &nc)) return 0;
  if (!propsEnd(c, at, np, &p)) return 0;
  for (i = 0; i < nc; i++) {
    uint64_t e;
    if (!nodeEnd(c, p, &e)) return 0;
    p = e;
  }
  *end = p;
  return 1;
}

static int findProp(AdtCur *c, uint64_t at, const char *nm, unsigned nlen, s2b_adt_slot *out) {
  uint32_t np, nc, i;
  uint64_t p;
  if (!hdr(c, at, &np, &nc)) return 0;
  p = at + 8;
  for (i = 0; i < np; i++) {
    uint32_t len;
    if (p + 36 > c->n) return 0;
    len = ld32(c->b + p + 32) & 0xffffffu;
    if (len > c->n - (p + 36)) return 0;
    if (nameEq(c->b + p, nm, nlen)) {
      out->payloadOff = p + 36;
      out->payloadLen = len;
      return 1;
    }
    p += 36u + pad4(len);
  }
  return 0;
}

/* child node name may or may not carry a trailing NUL (dtb-sourced vs real ADT) */
static int childNameEq(AdtCur *c, const s2b_adt_slot *ns, const char *seg, unsigned slen) {
  const uint8_t *v = c->b + ns->payloadOff;
  if (ns->payloadLen == slen) return slen && s2b_memeq(v, seg, slen);
  if (ns->payloadLen == slen + 1u) return slen && s2b_memeq(v, seg, slen) && v[slen] == 0;
  return 0;
}

int s2b_adt_find(const uint8_t *blob, uint64_t size, const char *path, s2b_adt_slot *out) {
  AdtCur c;
  uint64_t at = 0, end;
  const char *seg;
  if (!blob || !path || !out || size < 8) return 0;
  c.b = blob; c.n = size;
  if (!nodeEnd(&c, 0, &end) || end != size) return 0;   /* whole-tree span rule */
  seg = path;
  for (;;) {
    char nm[32];
    const char *nxt;
    unsigned slen = 0;
    for (nxt = seg; *nxt && *nxt != '/'; nxt++) {
      if (slen >= ADT_NAME_MAX) return 0;
      nm[slen++] = *nxt;
    }
    nm[slen] = 0;
    if (*nxt == '/') {
      uint32_t np, nc, i;
      uint64_t p;
      int found = 0;
      if (!hdr(&c, at, &np, &nc) || !propsEnd(&c, at, np, &p)) return 0;
      for (i = 0; i < nc; i++) {
        uint64_t ce;
        s2b_adt_slot ns;
        if (!nodeEnd(&c, p, &ce)) return 0;
        if (findProp(&c, p, "name", 4, &ns) && childNameEq(&c, &ns, nm, slen)) {
          at = p;
          found = 1;
          break;
        }
        p = ce;
      }
      if (!found) return 0;
      seg = nxt + 1;
    } else {
      return findProp(&c, at, nm, slen, out);
    }
  }
}
