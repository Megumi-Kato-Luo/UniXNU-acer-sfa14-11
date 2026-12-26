#include "gpt.h"
#include "crc32.h"

static uint32_t u32(const uint8_t *p){return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint64_t u64(const uint8_t *p){uint64_t i,v=0;for(i=0;i<8;i++)v|=((uint64_t)p[i])<<(8*i);return v;}

/* File-level buffers: UEFI application stacks can be small (this project saw
   a suspected overflow at 16-32 KiB on the target firmware), so the parse
   working set must not live on the caller's stack. Single-threaded use only
   (host probe and the loader are both strictly sequential). */
static S2B_ALIGN uint8_t gpt_mbr[512];
static S2B_ALIGN uint8_t gpt_hdr[512];
static S2B_ALIGN uint8_t gpt_scratch[512];
static S2B_ALIGN uint8_t gpt_entries[128 * 128];

int s2b_gpt_parse(s2b_read_fn rd, void *ctx, uint32_t bs, s2b_gpt *g) {
  uint8_t *mbr = gpt_mbr, *hdr = gpt_hdr, *scratch = gpt_scratch, *entries = gpt_entries;
  uint32_t hcrc, ecrc, np, spe, i;
  uint64_t entriesLba;
  if (bs != 512) return 1;
  if (rd(ctx, 0, 1, mbr)) return 2;
  if (mbr[510] != 0x55 || mbr[511] != 0xAA) return 3;
  if (mbr[446 + 4] != 0xEE) return 4;               /* protective MBR type byte */
  if (rd(ctx, 1, 1, hdr)) return 5;
  if (!s2b_memeq(hdr, "EFI PART", 8)) return 6;
  hcrc = u32(hdr + 16);
  s2b_copy(scratch, hdr, 512);
  s2b_zero(scratch + 16, 4);
  if (s2b_crc32(scratch, u32(hdr + 12)) != hcrc) return 7;
  g->firstUsable = u64(hdr + 40);
  g->lastUsable  = u64(hdr + 48);
  s2b_copy(g->diskGuid, hdr + 56, 16);
  entriesLba = u64(hdr + 72);
  np  = u32(hdr + 80);
  spe = u32(hdr + 84);
  ecrc = u32(hdr + 88);
  if (np > 128 || spe != 128) return 8;
  if (rd(ctx, entriesLba, np * spe / bs, entries)) return 9;
  if (s2b_crc32(entries, np * spe) != ecrc) return 10;
  g->nparts = 0;
  for (i = 0; i < np; i++) {
    const uint8_t *e = entries + i * spe;
    static const uint8_t zero16[16];
    /* UEFI 2.11 entry layout: +0 PartitionTypeGUID, +16 unique PartitionGUID
       (the one UEFI device paths show as HD(n,GPT,<guid>,...)), +32/+40 LBAs,
       +48 attrs. An entry is empty iff its TYPE GUID (+0) is all zero.
       Board bug caught on device 2026-12-26: +0 was copied as the identity,
       so every manifest GUID lookup failed ("not in GPT"); the host fixture
       had stored unique GUIDs at +0 as well, masking it in tests. */
    if (s2b_memeq(e, zero16, 16)) continue;
    s2b_copy(g->parts[g->nparts].guid, e + 16, 16);
    g->parts[g->nparts].firstLba = u64(e + 32);
    g->parts[g->nparts].lastLba  = u64(e + 40);
    g->parts[g->nparts].attrs    = u64(e + 48);
    g->nparts++;
  }
  return 0;
}

void s2b_guid_text(const uint8_t g[16], char *out) { s2b_hextext(g, out); }
