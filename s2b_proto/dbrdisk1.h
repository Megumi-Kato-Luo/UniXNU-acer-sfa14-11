/* DBRDISK1 packer/validator, mirroring the two pinned implementations byte for byte:
   - loader side:  UniXNU/DarwinBoot 980cb3c6 DarwinBootPkg/Driver/PackedRamdisk.h RamdiskLayout()
   - kernel side:  UniXNU/RamBlock   847e7207 SparseDisk.h ramPackedLayout()
   If either upstream changes, this file must change with it (the two must stay equal). */
#ifndef S2B_DBRDISK1_H
#define S2B_DBRDISK1_H
#include "s2b_std.h"
#define S2B_BLOB_MAX   0x10000000ULL   /* 256 MiB (both upstreams) */
#define S2B_LOGICAL_MAX (1ULL << 40)
#define S2B_MAX_EXTENTS 65536
#define S2B_PAGE         4096

typedef struct { uint64_t at, len; } s2b_extent;  /* bytes, 4096-aligned, ascending, disjoint */

/* validate a candidate blob; on 1, *logical holds the expanded size. 0 = reject. */
int s2b_dbr_validate(const uint8_t *p, uint64_t n, uint64_t *logical);

/* Page read callback: fills one 4 KiB page at logical page index. */
typedef int (*s2b_page_read)(void *ctx, uint64_t pageIdx, uint8_t *page);

/* s2b_dbr_pack failure reasons (written through why/whyPage; both nullable).
   Added 2026-12-26 after the board printed one lumped "pack failed" line and
   we could not tell a media read error from a geometry/cap overflow. */
#define S2B_PACK_OK   0
#define S2B_PACK_WIN  1   /* window geometry invalid (not page-aligned / beyond logical) */
#define S2B_PACK_READ 2   /* page read callback failed; whyPage = logical page index */
#define S2B_PACK_EXTN 3   /* more extents than S2B_MAX_EXTENTS */
#define S2B_PACK_CAP  4   /* blob would not fit in cap */

/* Two-pass pack: pass 1 counts nonzero pages and merges runs into extents (needs exBuf),
   pass 2 writes header + extent table + data. Returns blob size or (uint64_t)-1.
   Zero pages are omitted (their content is real zeros, per upstream comment). */
uint64_t s2b_dbr_pack(s2b_page_read rd, void *ctx, const s2b_extent *windows, uint32_t nwin,
                      uint64_t logical, uint8_t *out, uint64_t cap, s2b_extent *exBuf,
                      uint32_t *outExtents, uint32_t *why, uint64_t *whyPage);

/* seedIdentity (UniXNU/RamBlock SeedDisk.h): <=2 GiB logical hashes every page of the
   expanded image (zeros included); larger hashes "SHNGSEED2" + size + (index,page) of
   each nonzero page. Input is the validated blob; out is 32 bytes. */
int s2b_seed_identity(const uint8_t *blob, uint64_t n, uint8_t out[32]);
#endif
