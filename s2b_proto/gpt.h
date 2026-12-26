/* Minimal GPT reader for staging prototypes: protective MBR sanity, header + entries with CRC32. */
#ifndef S2B_GPT_H
#define S2B_GPT_H
#include "s2b_std.h"
typedef struct {
  uint8_t  guid[16];      /* unique PartitionGUID (GPT entry +16, raw mixed-end
                             bytes); text form via s2b_guid_text is canonical
                             8-4-4-4-12, matching UEFI device-path printouts */
  uint64_t firstLba, lastLba;   /* inclusive */
  uint64_t attrs;
} s2b_part;
typedef struct {
  uint8_t  diskGuid[16];
  uint64_t firstUsable, lastUsable;
  uint32_t nparts;
  s2b_part parts[128];
} s2b_gpt;
/* blockSize must be 512 for these prototypes. Returns 0 on success. */
typedef int (*s2b_read_fn)(void *ctx, uint64_t lba, uint32_t nblk, void *out);
int s2b_gpt_parse(s2b_read_fn rd, void *ctx, uint32_t blockSize, s2b_gpt *g);
/* canonical lowercase text form of a GUID; out must hold >= 37 bytes. */
void s2b_guid_text(const uint8_t g[16], char *out);
#endif
