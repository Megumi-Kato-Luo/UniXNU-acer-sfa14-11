/* Channel B handoff block (docs/S2B_RAMBLOCK_INTERFACE.md section 4):
   RbHeader + RbDescriptor[] laid out as serialized little-endian records.
   This is OUR board-side extension (no upstream consumer exists yet): the
   kernel adapter class is still to be written, so everything here is
   design-inference level until that adapter lands and the device round runs.
   Wire layout mirrors the C structs in the interface doc exactly. */
#ifndef S2B_RBDESC_H
#define S2B_RBDESC_H
#include "s2b_std.h"
#ifdef __cplusplus
extern "C" {
#endif

/* 'URB1' as bytes U,R,B,1 in stream order */
#define S2B_RB_MAGIC      0x31425255u   /* bytes 55 52 42 31 */
#define S2B_RB_VERSION    1u
#define S2B_RB_HDR_SIZE   40u
#define S2B_RB_DESC_SIZE  104u
#define S2B_RB_MAX        65536u        /* handoff block cap (interface 4) */
#define S2B_RB_MAX_DESC   ((S2B_RB_MAX - S2B_RB_HDR_SIZE) / S2B_RB_DESC_SIZE)

#define S2B_RB_COV_FULL    1u
#define S2B_RB_COV_PARTIAL 2u

typedef struct {
  uint8_t  partGuid[16];
  uint64_t partLbaStart;
  uint64_t windowLbaOff;
  uint64_t windowLbaCount;
  uint64_t bufferPhys;
  uint64_t bufferBytes;
  uint32_t blockSize;
  uint32_t mediaId;
  uint8_t  sha256[32];
  uint32_t coverage;
  uint32_t reserved;          /* must be 0 */
} s2b_rb_desc;

/* serialize header + descs into out; returns total size or (uint64_t)-1 */
uint64_t s2b_rb_pack(const uint8_t diskGuid[16], uint64_t wholeDiskLbaCount,
                     uint32_t flags, const s2b_rb_desc *descs, uint32_t n,
                     uint8_t *out, uint64_t cap);

/* structural self-consistency ONLY (kernel pre-check list, interface section 7):
   magic/version/geometry/alignment/ranges/enum fields. Returns 1 ok, 0 reject.
   Content integrity (per-descriptor SHA-256, buffer liveness in the memory
   map) is checked by the kernel adapter separately. */
int s2b_rb_validate(const uint8_t *p, uint64_t n);

/* accessors after validation (kernel-side adapter use) */
uint32_t s2b_rb_descCount(const uint8_t *p);
void     s2b_rb_getDesc(const uint8_t *p, uint32_t i, s2b_rb_desc *d);
#ifdef __cplusplus
}
#endif
#endif
