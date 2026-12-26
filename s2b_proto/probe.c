/* s2b_proto probe: host-side CLI exercising the S2b staging logic (interface doc sections 3-5).
   UEFI-facing glue (BlockIo reads, DarwinBoot protocol) stays out of this file on purpose. */
#include "gpt.h"
#include "dbrdisk1.h"
#include "rbdesc.h"
#include "rbwin.h"
#include "adt.h"
#include "identify.h"
#include "sha256.h"
#include "crc32.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static FILE *IMG;
static void hexout(const uint8_t *b, size_t n) { size_t i; for (i = 0; i < n; i++) printf("%02x", b[i]); }

/* raw block read (for GPT) */
static int file_rd(void *ctx, uint64_t lba, uint32_t nblk, void *out) {
  (void)ctx;
  if (fseeko(IMG, (off_t)lba * 512, SEEK_SET)) return 1;
  return fread(out, 512, nblk, IMG) == nblk ? 0 : 1;
}

/* page read mapped through a partition base (logical page index -> file bytes) */
typedef struct { uint64_t baseBytes; } MapCtx;
static int map_page_rd(void *ctx, uint64_t pageIdx, uint8_t *page) {
  MapCtx *m = ctx;
  if (fseeko(IMG, (off_t)(m->baseBytes + pageIdx * S2B_PAGE), SEEK_SET)) return 1;
  return fread(page, S2B_PAGE, 1, IMG) == 1 ? 0 : 1;
}

static void *id_map(void *ctx, uint64_t phys, uint64_t len) {
  (void)ctx; (void)len; return (void *)(uintptr_t)phys;
}
typedef struct { uint64_t bad; } BadMap;
static void *bad_map(void *ctx, uint64_t phys, uint64_t len) {
  BadMap *b = (BadMap *)ctx; (void)len;
  if (phys == b->bad) return 0;
  return (void *)(uintptr_t)phys;
}
static void sha_of(const void *p, unsigned long n, uint8_t out[32]) {
  s2b_sha256 c; s2b_sha256_init(&c); s2b_sha256_update(&c, p, n); s2b_sha256_final(&c, out);
}
/* page-read that fails exactly at logical page 2 (packer why-report test) */
static int fail2_rd(void *ctx, uint64_t idx, uint8_t *page) {
  (void)ctx;
  if (idx == 2) return 1;
  s2b_zero(page, S2B_PAGE);
  return 0;
}

static int cmd_selftest(void) {
  s2b_sha256 c; uint8_t out[32];
  const uint8_t expect[32] = {0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23,
                              0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad};
  s2b_sha256_init(&c); s2b_sha256_update(&c, "abc", 3); s2b_sha256_final(&c, out);
  if (memcmp(out, expect, 32)) { printf("SELFTEST sha256(abc) MISMATCH\n"); return 1; }
  if (s2b_crc32("123456789", 9) != 0xCBF43926u) { printf("SELFTEST crc32 MISMATCH\n"); return 1; }
  { /* GUID text form: mixed-endian canonical 8-4-4-4-12. Raw bytes below are
       the G1 run4 ESP partition (HD2) GUID as stored in GPT; the text must
       equal the device-path string the shell printed (provenance:
       evidence/g1/run4/09_map_r.txt). This caught a real device bug on
       2026-12-26: the 4th dash sat at byte 12, giving 8-4-4-8-8 groups and
       failing every manifest partition lookup on the board. */
    const uint8_t raw[16] = {0x97,0xF9,0x4B,0x87,0xF2,0x8E,0x8B,0x48,
                             0xBD,0x4D,0xEA,0xF8,0x02,0x34,0xAA,0x18};
    char txt[40];
    s2b_guid_text(raw, txt);
    if (strcmp(txt, "874bf997-8ef2-488b-bd4d-eaf80234aa18")) {
      printf("SELFTEST guid text MISMATCH: %s\n", txt); return 1;
    }
  }
  { /* packer why-report (round 31): read failure at page 2 must surface as
       why=READ, whyPage=2 — the board previously got one lumped message */
    s2b_extent wins1[1], exb[8];
    uint32_t exn = 0, why = 0;
    uint64_t badp = 0, gotp;
    static uint8_t pout[4 * S2B_PAGE];
    wins1[0].at = 0; wins1[0].len = 4 * S2B_PAGE;
    gotp = s2b_dbr_pack(fail2_rd, 0, wins1, 1, 4 * S2B_PAGE, pout,
                        sizeof pout, exb, &exn, &why, &badp);
    if (gotp != (uint64_t)-1 || why != S2B_PACK_READ || badp != 2) {
      printf("SELFTEST pack why=%u page=%" PRIu64 "\n", why, badp); return 1;
    }
  }
  if (!s2b_path_is_internal_nvme("PcieRoot(0x6)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,95-EE-AA-BB-CC-DD-EE-00)")) { printf("SELFTEST identify accept\n"); return 1; }
  if (s2b_path_is_internal_nvme("PcieRoot(0x4)/Pci(0x0,0x0)/Pci(0x0,0x0)/NVMe(0x1,1)")) { printf("SELFTEST identify reject seg\n"); return 1; }
  if (s2b_path_is_internal_nvme("Pci(0x83,0x0)/USB(0x6,0x0)/USB(0x0,0x0)")) { printf("SELFTEST identify reject usb\n"); return 1; }
  { /* channel B handoff block: pack/validate/roundtrip + adversarial */
    s2b_rb_desc d[2], got;
    uint8_t blk[512], g16[16], sha[32];
    uint64_t tot;
    uint32_t i;
    s2b_zero(d, sizeof d);
    for (i = 0; i < 16; i++) g16[i] = (uint8_t)(0xA0 + i);
    for (i = 0; i < 32; i++) sha[i] = (uint8_t)(0x10 + i);
    d[0].partLbaStart = 0x282800ull;           /* HD3-shaped */
    d[0].windowLbaOff = 0;
    d[0].windowLbaCount = 0x10000ull;
    d[0].bufferPhys = 0x880000000ull;
    d[0].bufferBytes = 0x10000ull * 512;
    d[0].blockSize = 512;
    d[0].mediaId = 1;
    d[0].coverage = S2B_RB_COV_FULL;
    s2b_copy(d[0].partGuid, g16, 16);
    s2b_copy(d[0].sha256, sha, 32);
    d[1] = d[0];
    d[1].partLbaStart = 0x292800ull;
    d[1].windowLbaOff = 2048;
    d[1].windowLbaCount = 4096;
    d[1].bufferBytes = 4096ull * 512;
    d[1].coverage = S2B_RB_COV_PARTIAL;
    tot = s2b_rb_pack(g16, 0x76543210ull, 0, d, 2, blk, sizeof blk);
    if (tot != 40 + 2 * 104) { printf("SELFTEST rb pack size\n"); return 1; }
    if (!s2b_rb_validate(blk, tot)) { printf("SELFTEST rb validate\n"); return 1; }
    if (s2b_rb_descCount(blk) != 2) { printf("SELFTEST rb count\n"); return 1; }
    s2b_rb_getDesc(blk, 1, &got);
    if (got.partLbaStart != d[1].partLbaStart || got.windowLbaOff != 2048 ||
        got.windowLbaCount != 4096 || got.bufferPhys != d[1].bufferPhys ||
        got.bufferBytes != d[1].bufferBytes || got.blockSize != 512 ||
        got.mediaId != 1 || got.coverage != S2B_RB_COV_PARTIAL ||
        !s2b_memeq(got.partGuid, g16, 16) || !s2b_memeq(got.sha256, sha, 32)) {
      printf("SELFTEST rb roundtrip\n"); return 1;
    }
    {
      struct { const char *why; unsigned off; uint8_t b; } hacks[] = {
        { "magic",            0,      0x00 },
        { "version",          5,      0x02 },
        { "desccount0",       8,      0x00 },
        { "coverage-enum",    40+96,  0x09 },
        { "reserved",         40+100, 0x01 },
        { "phys-unaligned",   40+40,  0x01 },
        { "bytes-mismatch",   40+48,  0x03 },
        { "full-with-off",    40+24,  0x01 },
      };
      unsigned k;
      for (k = 0; k < sizeof(hacks) / sizeof(hacks[0]); k++) {
        uint8_t t[512];
        s2b_copy(t, blk, tot);
        t[hacks[k].off] = hacks[k].b;
        if (s2b_rb_validate(t, tot)) { printf("SELFTEST rb adversarial %s\n", hacks[k].why); return 1; }
      }
      if (s2b_rb_validate(blk, tot - 104)) { printf("SELFTEST rb len-mismatch\n"); return 1; }
      if (s2b_rb_validate(blk, tot + 8)) { printf("SELFTEST rb trailing\n"); return 1; }
    }
  }
  { /* channel B adapter core (rbwin): setup/read/verify/liveness */
    static uint8_t bufA[256 * 512] __attribute__((aligned(4096)));
    static uint8_t bufB[128 * 512] __attribute__((aligned(4096)));
    static uint8_t out[320 * 512];
    uint8_t blk[1024], dguid[16];
    s2b_rb_desc dd[3];
    s2b_rb_state st;
    BadMap bm;
    uint64_t tot, k;
    uint32_t mi;
    for (k = 0; k < sizeof bufA; k++) bufA[k] = (uint8_t)(k * 3 + 1);
    for (k = 0; k < sizeof bufB; k++) bufB[k] = (uint8_t)(k * 5 + 2);
    for (k = 0; k < 16; k++) dguid[k] = (uint8_t)(0x20 + k);
    memset(dd, 0, sizeof dd);
    dd[0].partLbaStart = 0;   dd[0].windowLbaOff = 0;   dd[0].windowLbaCount = 256;
    dd[0].bufferPhys = (uint64_t)(uintptr_t)bufA; dd[0].bufferBytes = sizeof bufA;
    dd[0].blockSize = 512; dd[0].mediaId = 1; dd[0].coverage = S2B_RB_COV_FULL;
    sha_of(bufA, sizeof bufA, dd[0].sha256);
    dd[1].partLbaStart = 128; dd[1].windowLbaOff = 128; dd[1].windowLbaCount = 128;
    dd[1].bufferPhys = (uint64_t)(uintptr_t)bufB; dd[1].bufferBytes = sizeof bufB;
    dd[1].blockSize = 512; dd[1].mediaId = 1; dd[1].coverage = S2B_RB_COV_PARTIAL;
    sha_of(bufB, sizeof bufB, dd[1].sha256);
    tot = s2b_rb_pack(dguid, 2048, 0, dd, 2, blk, sizeof blk);
    if (tot == (uint64_t)-1) { printf("SELFTEST rbwin pack\n"); return 1; }
    if (s2b_rb_setup(blk, tot, id_map, 0, &st) != S2B_RBWIN_OK) { printf("SELFTEST rbwin setup\n"); return 1; }
    if (s2b_rb_verify(&st, &mi) != 1) { printf("SELFTEST rbwin verify clean\n"); return 1; }
    memset(out, 0xAA, sizeof out);
    if (s2b_rb_read(&st, 0, 256, out) != S2B_RBWIN_OK || memcmp(out, bufA, sizeof bufA)) { printf("SELFTEST rbwin readA\n"); return 1; }
    /* cross adjacent windows: abs LBA [240,272) = 16 blocks of A + 16 of B */
    memset(out, 0xAA, sizeof out);
    if (s2b_rb_read(&st, 240, 32, out) != S2B_RBWIN_OK ||
        memcmp(out, bufA + 240 * 512, 16 * 512) ||
        memcmp(out + 16 * 512, bufB, 16 * 512)) { printf("SELFTEST rbwin cross\n"); return 1; }
    /* gap read: EIO, dst untouched (two-pass contract) */
    memset(out, 0xAA, sizeof out);
    if (s2b_rb_read(&st, 384, 16, out) != S2B_RBWIN_EIO || out[0] != 0xAA) { printf("SELFTEST rbwin gap\n"); return 1; }
    if (s2b_rb_read(&st, 380, 8, out) != S2B_RBWIN_EIO) { printf("SELFTEST rbwin straddle\n"); return 1; }
    if (s2b_rb_read(&st, 2040, 16, out) != S2B_RBWIN_EIO) { printf("SELFTEST rbwin beyond\n"); return 1; }
    /* overlapping windows rejected at setup */
    dd[2] = dd[0];
    dd[2].partLbaStart = 0; dd[2].windowLbaOff = 100; dd[2].windowLbaCount = 10;
    dd[2].bufferPhys = (uint64_t)(uintptr_t)bufB; dd[2].bufferBytes = 10 * 512;
    dd[2].coverage = S2B_RB_COV_PARTIAL;
    sha_of(bufB, 10 * 512, dd[2].sha256);
    tot = s2b_rb_pack(dguid, 2048, 0, dd, 3, blk, sizeof blk);
    if (tot == (uint64_t)-1) { printf("SELFTEST rbwin overlap pack\n"); return 1; }
    if (s2b_rb_setup(blk, tot, id_map, 0, &st) != S2B_RBWIN_EBAD) { printf("SELFTEST rbwin overlap\n"); return 1; }
    /* dead range (map refuses) => EBAD */
    tot = s2b_rb_pack(dguid, 2048, 0, dd, 2, blk, sizeof blk);
    bm.bad = (uint64_t)(uintptr_t)bufB;
    if (s2b_rb_setup(blk, tot, bad_map, &bm, &st) != S2B_RBWIN_EBAD) { printf("SELFTEST rbwin liveness\n"); return 1; }
    /* tampered buffer => verify fails naming the window */
    if (s2b_rb_setup(blk, tot, id_map, 0, &st) != S2B_RBWIN_OK) { printf("SELFTEST rbwin reset\n"); return 1; }
    bufA[1000] ^= 0xFF;
    if (s2b_rb_verify(&st, &mi) != 0 || mi != 0) { printf("SELFTEST rbwin tamper\n"); return 1; }
    bufA[1000] ^= 0xFF;
    if (s2b_rb_verify(&st, &mi) != 1) { printf("SELFTEST rbwin restore\n"); return 1; }
  }
  printf("SELFTEST PASS\n");
  return 0;
}

static int cmd_gpt(const char *img) {
  s2b_gpt g; char txt[40]; uint32_t i;
  IMG = fopen(img, "rb"); if (!IMG) { perror("open"); return 1; }
  if (s2b_gpt_parse(file_rd, 0, 512, &g)) { printf("GPT parse failed\n"); fclose(IMG); return 1; }
  s2b_guid_text(g.diskGuid, txt);
  printf("disk %s usable %" PRIu64 "-%" PRIu64 "\n", txt, g.firstUsable, g.lastUsable);
  for (i = 0; i < g.nparts; i++) {
    s2b_guid_text(g.parts[i].guid, txt);
    printf("p%u %s lba %" PRIu64 "..%" PRIu64 "\n", i + 1, txt, g.parts[i].firstLba, g.parts[i].lastLba);
  }
  fclose(IMG);
  return 0;
}

static int cmd_pack(const char *img, int argc, char **argv) {
  s2b_gpt g; uint32_t part = 0, i, exN = 0, nwin = 0;
  const char *outPath = 0;
  s2b_extent windows[64], exBuf[70000];
  IMG = fopen(img, "rb"); if (!IMG) { perror("open"); return 1; }
  if (s2b_gpt_parse(file_rd, 0, 512, &g)) { printf("GPT parse failed\n"); fclose(IMG); return 1; }
  for (i = 0; i < (uint32_t)argc; i++) {
    if (!strcmp(argv[i], "--part") && i + 1 < (uint32_t)argc) part = (uint32_t)atoi(argv[++i]);
    else if (!strcmp(argv[i], "--win") && i + 1 < (uint32_t)argc) {
      unsigned long long a, n;
      if (sscanf(argv[++i], "%llu,%llu", &a, &n) != 2 || nwin >= 64) { printf("bad --win\n"); fclose(IMG); return 1; }
      windows[nwin].at = a * 512; windows[nwin].len = n * 512; nwin++;
    } else if (!strcmp(argv[i], "--out") && i + 1 < (uint32_t)argc) outPath = argv[++i];
  }
  if (!part || part > g.nparts || !nwin || !outPath) {
    printf("usage: pack img --part N --win partLba,nblk [--win ...] --out f (window LBA partition-relative, sectors)\n");
    fclose(IMG); return 1;
  }
  {
    s2b_part *p = &g.parts[part - 1];
    uint64_t partBytes = (p->lastLba - p->firstLba + 1) * 512;
    MapCtx mc = { p->firstLba * 512 };
    uint8_t *blob = malloc(S2B_BLOB_MAX);
    uint64_t got;
    for (i = 0; i < nwin; i++) {
      windows[i].at &= ~(uint64_t)(S2B_PAGE - 1); /* floor-align to pages for the prototype */
      if (windows[i].at + windows[i].len > partBytes) { printf("window beyond partition\n"); free(blob); fclose(IMG); return 1; }
    }
    got = s2b_dbr_pack(map_page_rd, &mc, windows, nwin, partBytes, blob, S2B_BLOB_MAX, exBuf, &exN, 0, 0);
    if (got == (uint64_t)-1) { printf("pack failed\n"); free(blob); fclose(IMG); return 1; }
    {
      FILE *o = fopen(outPath, "wb");
      uint8_t sha[32];
      if (!o || fwrite(blob, 1, (size_t)got, o) != got) { printf("write failed\n"); free(blob); fclose(IMG); return 1; }
      fclose(o);
      if (!s2b_seed_identity(blob, got, sha)) { printf("identity failed\n"); free(blob); fclose(IMG); return 1; }
      printf("packed %s: blob=%" PRIu64 " extents=%u logical=%" PRIu64 "\n", outPath, got, exN, partBytes);
      printf("seed_identity "); hexout(sha, 32); printf("\n");
    }
    free(blob);
  }
  fclose(IMG);
  return 0;
}

static int cmd_validate(const char *path) {
  FILE *f = fopen(path, "rb"); uint64_t logical; long sz;
  uint8_t *b;
  if (!f) { perror("open"); return 1; }
  fseek(f, 0, SEEK_END); sz = ftell(f); fseek(f, 0, SEEK_SET);
  if (sz <= 0 || (unsigned long)sz > S2B_BLOB_MAX) { printf("size reject\n"); fclose(f); return 1; }
  b = malloc((size_t)sz);
  if (fread(b, 1, (size_t)sz, f) != (size_t)sz) { free(b); fclose(f); return 1; }
  fclose(f);
  if (!s2b_dbr_validate(b, (uint64_t)sz, &logical)) { printf("VALIDATE REJECT\n"); free(b); return 1; }
  printf("VALIDATE OK logical=%" PRIu64 "\n", logical);
  free(b);
  return 0;
}

static int cmd_identity(const char *path) {
  FILE *f = fopen(path, "rb"); uint8_t *b, sha[32]; long sz;
  if (!f) { perror("open"); return 1; }
  fseek(f, 0, SEEK_END); sz = ftell(f); fseek(f, 0, SEEK_SET);
  if (sz <= 0 || (unsigned long)sz > S2B_BLOB_MAX) { printf("size reject\n"); fclose(f); return 1; }
  b = malloc((size_t)sz);
  if (fread(b, 1, (size_t)sz, f) != (size_t)sz) { free(b); fclose(f); return 1; }
  fclose(f);
  if (!s2b_seed_identity(b, (uint64_t)sz, sha)) { printf("identity reject\n"); free(b); return 1; }
  printf("identity "); hexout(sha, 32); printf("\n");
  free(b);
  return 0;
}

static int cmd_handoff(const char *path) {
  uint8_t buf[S2B_RB_MAX]; FILE *f; size_t n; uint32_t cnt, i;
  f = fopen(path, "rb"); if (!f) { perror("open"); return 1; }
  n = fread(buf, 1, sizeof buf, f); fclose(f);
  if (!n) { printf("empty\n"); return 1; }
  printf("handoff file=%zu bytes\n", n);
  if (!s2b_rb_validate(buf, (uint64_t)n)) { printf("HANDOFF REJECT (structural)\n"); return 1; }
  cnt = s2b_rb_descCount(buf);
  printf("HANDOFF VALID descCount=%u (40 + %u*104 = %u)\n", cnt, cnt,
         (unsigned)(S2B_RB_HDR_SIZE + cnt * S2B_RB_DESC_SIZE));
  for (i = 0; i < cnt; i++) {
    s2b_rb_desc d; char gtxt[40], htxt[65]; int j;
    s2b_rb_getDesc(buf, i, &d);
    s2b_guid_text(d.partGuid, gtxt);
    for (j = 0; j < 32; j++) {
      static const char H[] = "0123456789abcdef";
      htxt[j * 2] = H[d.sha256[j] >> 4]; htxt[j * 2 + 1] = H[d.sha256[j] & 15];
    }
    htxt[64] = 0;
    printf("desc[%u] guid=%s partStart=0x%" PRIx64 " off=0x%" PRIx64 " cnt=0x%" PRIx64
           " phys=0x%" PRIx64 " bytes=0x%" PRIx64 " bs=%u media=0x%x cov=%s\n",
           i, gtxt, d.partLbaStart, d.windowLbaOff, d.windowLbaCount,
           d.bufferPhys, d.bufferBytes, d.blockSize, d.mediaId,
           d.coverage == S2B_RB_COV_FULL ? "FULL" : "PARTIAL");
    printf("desc[%u] sha256=%s\n", i, htxt);
  }
  return 0;
}

static int read_file_all(const char *path, uint8_t **out, long *sz) {
  FILE *f = fopen(path, "rb"); long n; uint8_t *b;
  if (!f) { perror("open"); return 1; }
  fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
  if (n <= 0 || n > (16L << 20)) { printf("size reject\n"); fclose(f); return 1; }
  b = malloc((size_t)n);
  if (fread(b, 1, (size_t)n, f) != (size_t)n) { free(b); fclose(f); return 1; }
  fclose(f); *out = b; *sz = n; return 0;
}

static int cmd_adtfind(const char *path, const char *prop) {
  uint8_t *b; long sz; s2b_adt_slot s;
  if (read_file_all(path, &b, &sz)) return 1;
  if (!s2b_adt_find(b, (uint64_t)sz, prop, &s)) { printf("ADT not found: %s\n", prop); free(b); return 1; }
  printf("ADT %s off=%" PRIu64 " len=%u\n", prop, s.payloadOff, s.payloadLen);
  free(b);
  return 0;
}

static int cmd_adtpatch(const char *in, const char *outp, const char *prop, uint64_t phys, uint64_t len) {
  uint8_t *b; long sz; s2b_adt_slot s; FILE *o; int i;
  if (read_file_all(in, &b, &sz)) return 1;
  if (!s2b_adt_find(b, (uint64_t)sz, prop, &s)) { printf("ADT not found: %s\n", prop); free(b); return 1; }
  if (s.payloadLen != 16) { printf("ADT slot not 16 bytes: %u\n", s.payloadLen); free(b); return 1; }
  for (i = 0; i < 8; i++) { b[s.payloadOff + i] = (uint8_t)(phys >> (8 * i)); b[s.payloadOff + 8 + i] = (uint8_t)(len >> (8 * i)); }
  o = fopen(outp, "wb");
  if (!o || fwrite(b, 1, (size_t)sz, o) != (size_t)sz) { printf("write failed\n"); free(b); if (o) fclose(o); return 1; }
  fclose(o);
  printf("ADT patched %s at %" PRIu64 " <- 0x%" PRIx64 "/0x%" PRIx64 " (same length, in place)\n", prop, s.payloadOff, phys, len);
  free(b);
  return 0;
}

int main(int argc, char **argv) {
  if (argc < 2) { printf("usage: probe selftest|gpt IMG|pack IMG ...|validate BLOB|identity BLOB|handoff FILE|adtfind ADT PATH|adtpatch ADT OUT PATH PHYS LEN\n"); return 1; }
  if (!strcmp(argv[1], "selftest")) return cmd_selftest();
  if (!strcmp(argv[1], "gpt") && argc > 2) return cmd_gpt(argv[2]);
  if (!strcmp(argv[1], "handoff") && argc > 2) return cmd_handoff(argv[2]);
  if (!strcmp(argv[1], "pack") && argc > 3) return cmd_pack(argv[2], argc - 3, argv + 3);
  if (!strcmp(argv[1], "validate") && argc > 2) return cmd_validate(argv[2]);
  if (!strcmp(argv[1], "identity") && argc > 2) return cmd_identity(argv[2]);
  if (!strcmp(argv[1], "adtfind") && argc > 3) return cmd_adtfind(argv[2], argv[3]);
  if (!strcmp(argv[1], "adtpatch") && argc > 6)
    return cmd_adtpatch(argv[2], argv[3], argv[4], strtoull(argv[5], 0, 0), strtoull(argv[6], 0, 0));
  printf("usage error\n");
  return 2;
}
